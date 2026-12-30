"""Portable, metric USD materials and lighting. No Isaac imports required."""
from pathlib import Path
import os
from pxr import Usd, UsdGeom as G, UsdShade as S, UsdLux as L, Gf, Sdf

from .rendering import STANDARD

HERE = Path(__file__).resolve().parent
T = Sdf.ValueTypeNames

def stage(path):
    s = Usd.Stage.CreateNew(str(path))
    G.SetStageMetersPerUnit(s, 1.0)
    G.SetStageUpAxis(s, G.Tokens.z)
    return s

def material(s, name, color, roughness=.5, metallic=0., texture=None, emission=0., root='/Materials'):
    m = S.Material.Define(s, root + '/' + name)
    p = S.Shader.Define(s, str(m.GetPath()) + '/Preview')
    p.CreateIdAttr('UsdPreviewSurface')
    p.CreateInput('diffuseColor', T.Color3f).Set(Gf.Vec3f(*color))
    p.CreateInput('roughness', T.Float).Set(roughness)
    p.CreateInput('metallic', T.Float).Set(metallic)
    p.CreateInput('emissiveColor', T.Color3f).Set(Gf.Vec3f(*color) * emission)
    m.CreateSurfaceOutput().ConnectToSource(p.CreateOutput('surface', T.Token))
    mdl = S.Shader.Define(s, str(m.GetPath()) + '/PBR')
    mdl.SetSourceAsset('OmniPBR.mdl', 'mdl')
    mdl.SetSourceAssetSubIdentifier('OmniPBR', 'mdl')
    for k,t,v in [('diffuse_color_constant',T.Color3f,Gf.Vec3f(*color)),
                  ('reflection_roughness_constant',T.Float,roughness),
                  ('metallic_constant',T.Float,metallic),('round_edges_radius',T.Float,.0015)]:
        mdl.CreateInput(k,t).Set(v)
    if texture:
        tex=S.Shader.Define(s,str(m.GetPath())+'/Texture');tex.CreateIdAttr('UsdUVTexture')
        tex.CreateInput('file',T.Asset).Set(Sdf.AssetPath('./textures/'+texture))
        tex.CreateInput('sourceColorSpace',T.Token).Set(STANDARD['texture_mapping']['base_color_space'])
        uv=S.Shader.Define(s,str(m.GetPath())+'/UV');uv.CreateIdAttr('UsdPrimvarReader_float2')
        uv.CreateInput('varname',T.Token).Set(STANDARD['texture_mapping']['uv_set'])
        tex.CreateInput('st',T.Float2).ConnectToSource(uv.CreateOutput('result',T.Float2))
        p.GetInput('diffuseColor').ConnectToSource(tex.CreateOutput('rgb',T.Float3))
        mdl.CreateInput('diffuse_texture',T.Asset).Set(Sdf.AssetPath('./textures/'+texture))
        mdl.CreateInput('diffuse_tint',T.Color3f).Set(Gf.Vec3f(1))
        mdl.CreateInput('texture_scale',T.Float2).Set(Gf.Vec2f(1))
    if emission:
        mdl.CreateInput('enable_emission',T.Bool).Set(True)
        mdl.CreateInput('emissive_color',T.Color3f).Set(Gf.Vec3f(*color))
        mdl.CreateInput('emissive_intensity',T.Float).Set(emission)
        if texture:
            mdl.CreateInput('emissive_color_texture',T.Asset).Set(Sdf.AssetPath('./textures/'+texture))
            et=S.Shader.Define(s,str(m.GetPath())+'/EmissionTexture');et.CreateIdAttr('UsdUVTexture')
            et.CreateInput('file',T.Asset).Set(Sdf.AssetPath('./textures/'+texture))
            et.CreateInput('sourceColorSpace',T.Token).Set(STANDARD['texture_mapping']['base_color_space'])
            et.CreateInput('st',T.Float2).ConnectToSource(uv.GetOutput('result'))
            et.CreateInput('scale',T.Float4).Set(Gf.Vec4f(emission,emission,emission,1))
            p.GetInput('emissiveColor').ConnectToSource(et.CreateOutput('rgb',T.Float3))
    m.CreateSurfaceOutput('mdl').ConnectToSource(mdl.CreateOutput('out',T.Token))
    return m

def build_materials():
    s=stage(HERE/'materials.usda');root=s.DefinePrim('/Materials','Scope');s.SetDefaultPrim(root)
    palette=STANDARD['materials']
    for name,spec in palette.items(): material(s,name,**spec)
    s.GetRootLayer().Save()

def rect(s,path,position,target,width,height,intensity,temperature):
    light=L.RectLight.Define(s,path)
    light.CreateWidthAttr(width);light.CreateHeightAttr(height)
    light.CreateIntensityAttr(intensity);light.CreateExposureAttr(0.)
    light.CreateNormalizeAttr(False)
    light.CreateEnableColorTemperatureAttr(True);light.CreateColorTemperatureAttr(temperature)
    eye=Gf.Vec3d(*position);at=Gf.Vec3d(*target)
    up=Gf.Vec3d(0,1,0) if abs((at-eye).GetNormalized()[2])>.99 else Gf.Vec3d(0,0,1)
    G.Xformable(light).AddTransformOp().Set(Gf.Matrix4d().SetLookAt(eye,at,up).GetInverse())
    return light

def apply_lighting(s, center=(0,0,0), size=(4.4,5.2,2.8), preset='neutral', path='/World/Lighting'):
    """Center is floor center in meters; size is XYZ extent. Call once per scene.

    Idempotent: replaces only this owned rig. Existing unrelated lights must be
    removed/disabled by the caller to avoid double illumination.
    """
    if G.GetStageUpAxis(s) != G.Tokens.z or abs(G.GetStageMetersPerUnit(s)-1)>1e-8:
        raise ValueError('Lighting standard requires a Z-up, meter stage')
    cfg=STANDARD['lighting'][preset]
    if s.GetPrimAtPath(path): s.RemovePrim(path)
    G.Xform.Define(s,path)
    cx,cy,cz=center;w,d,h=size
    if min(size)<=0: raise ValueError('Room dimensions must be positive')
    rect(s,path+'/Window',(cx,cy+d*.49,cz+h*.64),(cx,cy,cz+.75),w*.53,h*.45,cfg['window'],cfg['daylight_kelvin'])
    rect(s,path+'/Ceiling',(cx,cy,cz+h-.09),(cx,cy,cz),w*.65,d*.55,cfg['ambient'],cfg['ambient_kelvin'])
    rect(s,path+'/FrontFill',(cx-w*.47,cy-d*.34,cz+h*.76),(cx,cy,cz+.7),d*.46,h*.54,cfg['fill'],cfg['daylight_kelvin'])
    dome=L.DomeLight.Define(s,path+'/Environment');dome.CreateIntensityAttr(cfg['dome'])
    dome.CreateColorAttr(Gf.Vec3f(*STANDARD['environment']['dome_color']));dome.CreateExposureAttr(0.)
    s.GetPrimAtPath(path).SetCustomDataByKey('appearanceStandard',STANDARD['version'])
    return cfg

def bind(s, prim, name, root='/World/Looks'):
    S.MaterialBindingAPI.Apply(prim).Bind(S.Material.Get(s,root+'/'+name))

def add_home_ceiling_light(s, center=(0,0,0), ceiling_height=2.8,
                           preset='neutral', path='/World/Lighting/HomeCeiling'):
    """Reusable visible drum fixture plus its downward USD DiskLight.

    center is the room's floor center in world meters. ceiling_height is measured
    above that floor. Dimensions and output come only from standard.json.
    Replaces this owned subtree on repeated application. No kitchen dependency.
    """
    if G.GetStageUpAxis(s)!=G.Tokens.z or abs(G.GetStageMetersPerUnit(s)-1)>1e-8:
        raise ValueError('Home fixture requires a Z-up, meter stage')
    spec=STANDARD
    shape=spec['home_ceiling_fixture'];output=shape['presets'][preset]
    if ceiling_height<=shape['drop_m']:
        raise ValueError('Ceiling height must exceed the fixture drop')
    if s.GetPrimAtPath(path):s.RemovePrim(path)
    root=G.Xform.Define(s,path);root.AddTranslateOp().Set(Gf.Vec3d(*center))
    root.GetPrim().SetCustomDataByKey('appearanceStandard',spec['version'])
    root.GetPrim().SetCustomDataByKey('fixtureDefinition','home_ceiling_fixture')
    root.GetPrim().SetCustomDataByKey('lightingPreset',preset)
    looks=path+'/Materials'
    material_file=HERE/'materials.usda'
    reference=os.path.relpath(material_file,Path(s.GetRootLayer().realPath).parent) if s.GetRootLayer().realPath else str(material_file)
    s.DefinePrim(looks,'Scope').GetReferences().AddReference(reference)
    radius=shape['radius_m'];bottom=ceiling_height-shape['drop_m'];top=bottom+shape['shade_height_m']
    def cylinder(name,r,height,z,finish):
        obj=G.Cylinder.Define(s,path+'/'+name);obj.CreateRadiusAttr(r);obj.CreateHeightAttr(height)
        obj.AddTranslateOp().Set(Gf.Vec3d(0,0,z));bind(s,obj.GetPrim(),finish,looks)
        return obj
    def ring(name,profile,finish):
        import math
        n=64;points=[];indices=[];normals=[]
        # Separate quads preserve the crisp rim while smoothing around the circle.
        for (r0,z0),(r1,z1) in zip(profile,profile[1:]):
            dr,dz=r1-r0,z1-z0;length=max(math.hypot(dr,dz),1e-8)
            for i in range(n):
                a=2*math.pi*i/n;b=2*math.pi*(i+1)/n;base=len(points)
                for r,z,t in [(r0,z0,a),(r0,z0,b),(r1,z1,b),(r1,z1,a)]:
                    points.append((r*math.cos(t),r*math.sin(t),z))
                    normals.append((dz*math.cos(t)/length,dz*math.sin(t)/length,-dr/length))
                indices.extend([base,base+1,base+2,base+3])
        obj=G.Mesh.Define(s,path+'/'+name);obj.CreatePointsAttr(points)
        obj.CreateFaceVertexCountsAttr([4]*(len(indices)//4));obj.CreateFaceVertexIndicesAttr(indices)
        obj.CreateSubdivisionSchemeAttr('none');obj.CreateNormalsAttr(normals);obj.SetNormalsInterpolation('vertex')
        bind(s,obj.GetPrim(),finish,looks)
    cylinder('CeilingCanopy',.085,.024,ceiling_height-.012,'Black')
    cylinder('Stem',.009,ceiling_height-.024-top,(ceiling_height-.024+top)/2,'Steel')
    inner=radius-.012
    ring('CreamDrum',[(radius,bottom),(radius,top),(inner,top),(inner,bottom),(radius,bottom)],'HomeShade')
    for name,z in [('LowerRim',bottom),('UpperRim',top-.005)]:
        ring(name,[(radius+.002,z),(radius+.002,z+.005),(inner,z+.005),(inner,z),(radius+.002,z)],'Steel')
    cylinder('OpalDiffuser',inner,.006,bottom+.001,'HomeDiffuser')
    light=L.DiskLight.Define(s,path+'/Source')
    light.CreateRadiusAttr(inner-.004);light.CreateIntensityAttr(output['intensity'])
    light.CreateNormalizeAttr(False);light.CreateExposureAttr(0.)
    light.CreateEnableColorTemperatureAttr(True);light.CreateColorTemperatureAttr(output['kelvin'])
    G.Xformable(light).AddTranslateOp().Set(Gf.Vec3d(0,0,bottom-.006))
    return root

def add_sun(s,path,direction=None,preset='neutral'):
    """Direction is the travel direction of sunlight; window faces +Y here.

    A complete ceiling and real window openings are required for window shadows.
    The rig intentionally does not assume window orientation in other scenes.
    """
    cfg=STANDARD['lighting'][preset]
    if direction is None: direction=STANDARD['environment']['sun_ray_direction']
    light=L.DistantLight.Define(s,path)
    light.CreateIntensityAttr(cfg['sun_intensity']);light.CreateAngleAttr(cfg['sun_angle_degrees'])
    light.CreateEnableColorTemperatureAttr(True);light.CreateColorTemperatureAttr(cfg['sun_kelvin'])
    G.Xformable(light).AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(0),Gf.Vec3d(*direction),Gf.Vec3d(0,0,1)).GetInverse())
    return light

def apply_render_settings(settings):
    """Fixed exposure and white balance; no frame-dependent auto exposure."""
    cfg=STANDARD['render_settings']
    for key,value in cfg.items(): settings.set(key,value)

def apply_review_camera(camera, focal_mm=None):
    """Apply the benchmark lens and exposure to a review camera on a meter stage."""
    spec = STANDARD['review_camera']
    focal_mm = spec['focal_length_mm'] if focal_mm is None else focal_mm
    low, high = spec['range_mm']
    if not low <= focal_mm <= high:
        raise ValueError(f'Review lens must be between {low} and {high} mm')
    # USD camera lengths are tenths of a scene unit.
    width, height = spec['sensor_mm']
    camera.CreateProjectionAttr(spec['projection'])
    camera.CreateFocalLengthAttr(focal_mm / 100)
    camera.CreateHorizontalApertureAttr(width / 100)
    camera.CreateVerticalApertureAttr(height / 100)
    apply_camera_exposure(camera)


def apply_camera_exposure(camera):
    cfg=STANDARD['camera_exposure']
    for key,value in cfg.items():camera.GetPrim().CreateAttribute(key,T.Float).Set(value)

def set_lighting_mode(s, mode='both', lighting_root='/World/Lighting',
                      material_roots=('/World/Looks','/World/Lighting/HomeCeiling/Materials')):
    """Controlled comparison: fixed exposure; switch sources AND emissive maps.

    Sunlight includes the directional sun and daylight/sky fill. Home includes
    the central fixture, room ambient, pendants and task lamps. City emission
    is disabled in home-only mode so the backdrop cannot light the room.
    """
    if mode not in ('sunlight','home','both'):raise ValueError(mode)
    groups=STANDARD['lighting_groups']
    def switch(attr,enabled):
        if not attr:return
        original=attr.GetCustomDataByKey('hriLightingOriginal')
        if original is None:
            original=attr.Get()
            if original is None:return
            attr.SetCustomDataByKey('hriLightingOriginal',original)
        attr.Set(original if enabled else original*0)
    for prim in s.Traverse():
        if prim.GetPath().HasPrefix(Sdf.Path(lighting_root)) and prim.HasAPI(L.LightAPI):
            category='sunlight' if prim.GetName() in groups['sunlight_sources'] else 'home'
            switch(prim.GetAttribute('inputs:intensity'),mode in ('both',category))
        if not any(prim.GetPath().HasPrefix(Sdf.Path(p)) for p in material_roots):continue
        material_name=prim.GetParent().GetName()
        if material_name in groups['sunlight_emissive_materials']:category='sunlight'
        elif material_name in groups['home_emissive_materials']:category='home'
        else:continue
        enabled=mode in ('both',category)
        for attr in ('inputs:emissive_intensity','inputs:emissiveColor'):switch(prim.GetAttribute(attr),enabled)
        if prim.GetName()=='EmissionTexture':switch(prim.GetAttribute('inputs:scale'),enabled)
