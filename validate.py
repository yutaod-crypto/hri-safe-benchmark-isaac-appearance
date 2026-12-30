"""Asset, geometry, provenance and reuse checks, without launching Isaac."""
from pathlib import Path
import json, xml.etree.ElementTree as E
import numpy as np
from pxr import Usd,UsdGeom as G,UsdShade as S,UsdPhysics as P,UsdLux as L,Sdf
from shared.appearance import apply_lighting
from shared.rendering import STANDARD
root=Path(__file__).resolve().parent;s=Usd.Stage.Open(str(root/'kitchen.usda'))
assert s and G.GetStageUpAxis(s)=='Z' and G.GetStageMetersPerUnit(s)==1
assert {str(p.GetPath()) for p in s.Traverse() if p.HasAPI(P.RigidBodyAPI)}=={'/World/Appliances/FridgeDoor','/World/Appliances/FreezerDoor'},'Only the two fridge doors are dynamic'
assert not any(any(t in p.GetName().lower() for t in ('mannequin','robot','human')) for p in s.Traverse())
missing=[];mesh_count=0
for p in s.Traverse():
    for attr in p.GetAttributes():
        if attr.GetTypeName()==Sdf.ValueTypeNames.Asset:
            value=attr.Get()
            if value and value.path and value.path!='OmniPBR.mdl' and not value.resolvedPath:missing.append(str(attr.GetPath()))
    if p.IsA(G.Mesh):
        m=G.Mesh(p);pts=m.GetPointsAttr().Get();ids=m.GetFaceVertexIndicesAttr().Get();counts=m.GetFaceVertexCountsAttr().Get()
        assert sum(counts)==len(ids) and min(ids)>=0 and max(ids)<len(pts),p.GetPath()
        assert np.isfinite(np.asarray(pts)).all();mesh_count+=1
    if p.HasAPI(S.MaterialBindingAPI):
        m,_=S.MaterialBindingAPI(p).ComputeBoundMaterial();assert m and m.GetPrim().IsValid(),p.GetPath()
assert not missing,missing
manifest=json.loads((root/'source/manifest.json').read_text());source={e.get('name'):e for e in E.parse(root/'source/fixtures.xml').getroot()}
preserved=0
for p in s.Traverse():
    name=p.GetCustomDataByKey('mujocoName')
    if not name:continue
    el=source[name]
    if el.get('fromto'):expected=np.fromstring(el.get('fromto'),sep=' ').reshape(2,3).mean(0)
    else:expected=np.fromstring(el.get('pos','0 0 0'),sep=' ')
    actual=G.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default()).ExtractTranslation()
    assert np.allclose(expected,actual,atol=1e-6),(name,expected,actual)
    preserved+=1
assert preserved==len(manifest['imported_fixtures'])
dining=E.parse(root/'source/dining.xml').getroot();dining_source={e.get('name'):e for e in dining.find('worldbody')};dining_preserved=0
for p in s.Traverse():
    name=p.GetCustomDataByKey('diningSourceName')
    if not name:continue
    el=dining_source[name]
    if el.get('fromto'):expected=np.fromstring(el.get('fromto'),sep=' ').reshape(2,3).mean(0)
    else:expected=np.fromstring(el.get('pos','0 0 0'),sep=' ')
    expected+=np.array(manifest['dining_translation_m'])
    actual=G.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default()).ExtractTranslation()
    assert np.allclose(expected,actual,atol=1e-6),(name,expected,actual)
    dining_preserved+=1
assert dining_preserved==manifest['dining_fixture_count']==75
assert s.GetPrimAtPath('/World/Lighting/Sun').IsA(L.DistantLight)
assert s.GetPrimAtPath('/World/Room/Ceiling')
# Validate task surface heights using actual composed world bounds.
cache=G.BBoxCache(Usd.TimeCode.Default(),['default'])
tops={}
for prefix,expected in [('fixture_countertop_',.835),('fixture_cutting_board_',.849)]:
    prim=next(p for p in s.Traverse() if p.GetName().startswith(prefix))
    top=cache.ComputeWorldBound(prim).ComputeAlignedRange().GetMax()[2]
    assert abs(top-expected)<1e-6;(tops.__setitem__(prefix,top))
# Reapplication must not duplicate the rig, including when room size changes.
tmp=Usd.Stage.CreateInMemory();G.SetStageMetersPerUnit(tmp,1);G.SetStageUpAxis(tmp,'Z')
apply_lighting(tmp,size=(6,4,3));first=len(list(tmp.Traverse()));apply_lighting(tmp,size=(3,5,2.6),preset='warm');assert len(list(tmp.Traverse()))==first
# Check the default-prim reference is self-contained, including source food colors.
ref=Usd.Stage.CreateInMemory();ref.DefinePrim('/Environment','Xform').GetReferences().AddReference(str(root/'kitchen.usda'))
for p in ref.Traverse():
    if p.HasAPI(S.MaterialBindingAPI):assert S.MaterialBindingAPI(p).ComputeBoundMaterial()[0],p.GetPath()
# The review cameras and lighting variants must retain the same look.
spec=STANDARD['review_camera']
cameras={}
for prim in s.Traverse():
    if not prim.IsA(G.Camera):continue
    cam=G.Camera(prim)
    lens=round(cam.GetFocalLengthAttr().Get()*100,3)
    assert spec['range_mm'][0] <= lens <= spec['range_mm'][1]
    assert cam.GetProjectionAttr().Get()==spec['projection']
    assert np.allclose(np.array([cam.GetHorizontalApertureAttr().Get(),cam.GetVerticalApertureAttr().Get()])*100,spec['sensor_mm'])
    for attr,value in STANDARD['camera_exposure'].items():
        assert np.isclose(prim.GetAttribute(attr).Get(),value)
    cameras[prim.GetName()]={'focal_length_mm':lens,'projection':spec['projection'],'exposure_compensation_stops':prim.GetAttribute('exposure').Get()}
assert len(cameras)==7
(root/'previews/cameras.json').write_text(json.dumps(cameras,indent=2))
for mode in ('home','sunlight'):
    variant=Usd.Stage.Open(str(root/f'kitchen_{mode}.usda'))
    for p in s.Traverse():
        if not p.HasAPI(L.LightAPI):continue
        daylight=p.GetName() in STANDARD['lighting_groups']['sunlight_sources']
        expected=p.GetAttribute('inputs:intensity').Get() if daylight==(mode=='sunlight') else 0
        assert variant.GetPrimAtPath(p.GetPath()).GetAttribute('inputs:intensity').Get()==expected,p.GetPath()
    for group in ('home','sunlight'):
        for name in STANDARD['lighting_groups'][group+'_emissive_materials']:
            shader=variant.GetPrimAtPath('/World/Looks/'+name+'/PBR')
            expected=STANDARD['materials'][name]['emission'] if mode==group else 0
            assert shader.GetAttribute('inputs:emissive_intensity').Get()==expected,shader.GetPath()
report={'passed':True,'prim_count':len(list(s.Traverse())),'mesh_count':mesh_count,'original_fixture_transforms_preserved':preserved,'original_dining_fixtures_preserved':dining_preserved,'task_surface_heights_m':tops,'missing_assets':missing,'lights':sum(p.HasAPI(L.LightAPI) for p in s.Traverse()),'colliders_total':sum(p.HasAPI(P.CollisionAPI) for p in s.Traverse()),'dynamic_fixture_bodies':2,'reuse_idempotent':True,'default_prim_reference_valid':True}
(root/'previews/validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
