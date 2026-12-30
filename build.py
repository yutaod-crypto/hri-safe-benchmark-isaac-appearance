"""Build the actor-free HRI prep kitchen and shared appearance layers."""
from pathlib import Path
import argparse, json, math, hashlib, shutil, xml.etree.ElementTree as E
import numpy as np
from PIL import Image
from pxr import Usd, UsdGeom as G, UsdShade as S, UsdPhysics as P, Gf, Sdf, Vt, Tf
from shared.rendering import STANDARD
from shared.appearance import stage, build_materials, bind, apply_lighting, rect, material, apply_review_camera, add_sun, add_home_ceiling_light, set_lighting_mode

ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,default=ROOT/'source'/'fixtures.xml')
parser.add_argument('--preset',choices=['neutral','warm'],default='neutral')
parser.add_argument('--window-view',choices=['city','daylight'],default='city')
args=parser.parse_args()
if not args.source.exists():
    raise SystemExit('Missing source fixture snapshot; specify --source assets/generated/workcell_v1.xml')
source=E.parse(args.source).getroot()
world=source.find('worldbody') if source.tag=='mujoco' else source
geoms=[e for e in world.findall('geom') if e.get('name','').startswith(('fixture_','caster_','food_','jar_','plate_')) or e.get('name')=='floor']
snapshot=E.Element('fixtures')
for e in geoms: snapshot.append(E.fromstring(E.tostring(e)))
E.indent(snapshot);E.ElementTree(snapshot).write(ROOT/'source'/'fixtures.xml',encoding='unicode')

# Original deterministic, tileable texture assets. No third-party images are edited.
rng=np.random.default_rng(127);n=1024;y,x=np.mgrid[:n,:n]/n
noise=rng.normal(0,1.3,(n,n))
stone=197+noise+3*np.sin(2*np.pi*(x*3+y*2))+2*np.cos(2*np.pi*y*7)
vein=np.exp(-((np.sin(2*np.pi*(x*2+y+0.035*np.sin(2*np.pi*y*4))))/.035)**2)
stone-=vein*15
Image.fromarray(np.uint8(np.clip(np.stack([stone,stone-3,stone-10],-1),0,255))).save(ROOT/'shared/textures/stone.png')
floor=160+rng.normal(0,2,(n,n))+2*np.sin(2*np.pi*x*3)*np.cos(2*np.pi*y*2)
Image.fromarray(np.uint8(np.clip(np.stack([floor,floor+1,floor-2],-1),0,255))).save(ROOT/'shared/textures/floor.png')
build_materials()
s=stage(ROOT/'geometry.usda');w=G.Xform.Define(s,'/World');s.SetDefaultPrim(w.GetPrim())
s.DefinePrim('/World/Looks','Scope').GetReferences().AddReference('./shared/materials.usda')
P.Scene.Define(s,'/World/Physics').CreateGravityMagnitudeAttr(9.81)
G.Xform.Define(s,'/World/SourceFixtures');G.Xform.Define(s,'/World/Room');G.Xform.Define(s,'/World/Props')
T=Sdf.ValueTypeNames

def xf(o,pos=(0,0,0),q=None):
    o.AddTranslateOp().Set(Gf.Vec3d(*map(float,pos)))
    if q is not None: o.AddOrientOp().Set(Gf.Quatf(float(q[0]),Gf.Vec3f(*map(float,q[1:]))))

def finish(o,mat,physical=False):
    bind(s,o.GetPrim(),mat)
    if physical:
        P.CollisionAPI.Apply(o.GetPrim())
        if o.GetPrim().IsA(G.Mesh):P.MeshCollisionAPI.Apply(o.GetPrim()).CreateApproximationAttr('none')
    return o

def box(name,pos,size,mat='Steel',physical=False,q=None,group='Room'):
    # Explicit face-varying metric UVs; one texture repeat per meter.
    a,b,c=size;vs=[(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),(-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)]
    faces=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    o=G.Mesh.Define(s,f'/World/{group}/{Tf.MakeValidIdentifier(name)}')
    o.CreatePointsAttr(vs);o.CreateFaceVertexCountsAttr([4]*6);o.CreateFaceVertexIndicesAttr([v for f in faces for v in f]);o.CreateSubdivisionSchemeAttr('none')
    tile=STANDARD["texture_mapping"]["meters_per_tile"]
    uv=[]
    for i,f in enumerate(faces):
        axes=(0,1) if i<2 else (0,2) if i in (2,4) else (1,2)
        uv.extend([(vs[j][axes[0]]/tile,vs[j][axes[1]]/tile) for j in f])
    G.PrimvarsAPI(o).CreatePrimvar(STANDARD['texture_mapping']['uv_set'],T.TexCoord2fArray,'faceVarying').Set(uv)
    xf(o,pos,q);return finish(o,mat,physical)

def primitive(name,kind,pos,size,mat='Steel',physical=False,q=None,group='Props'):
    cls={'cylinder':G.Cylinder,'capsule':G.Capsule,'sphere':G.Sphere,'ellipsoid':G.Sphere}[kind]
    o=cls.Define(s,f'/World/{group}/{Tf.MakeValidIdentifier(name)}')
    o.CreateRadiusAttr(float(size[0]) if kind!='ellipsoid' else 1.)
    if kind in ('cylinder','capsule'):o.CreateHeightAttr(float(size[1]*2))
    xf(o,pos,q)
    if kind=='ellipsoid':o.AddScaleOp().Set(Gf.Vec3f(*map(float,size)))
    return finish(o,mat,physical)

def rod(name,a,b,r=.01,mat='Steel',group='Props',physical=False):
    a=np.array(a,dtype=float);b=np.array(b,dtype=float);delta=b-a
    q=Gf.Rotation(Gf.Vec3d(0,0,1),Gf.Vec3d(*delta)).GetQuat()
    return primitive(name,'capsule',(a+b)/2,(r,np.linalg.norm(delta)/2),mat,physical,(q.GetReal(),*q.GetImaginary()),group)

def lathe(name,pos,profile,mat='Ceramic',segments=48,group='Props'):
    points=[];uv=[]
    for j,(r,z) in enumerate(profile):
        for i in range(segments+1):
            a=2*math.pi*i/segments;points.append((r*math.cos(a),r*math.sin(a),z));uv.append((i/segments,j/(len(profile)-1)))
    ids=[]
    for j in range(len(profile)-1):
        for i in range(segments):
            a=j*(segments+1)+i;ids.extend([a,a+1,a+segments+2,a+segments+1])
    o=G.Mesh.Define(s,f'/World/{group}/{name}');o.CreatePointsAttr(points);o.CreateFaceVertexCountsAttr([4]*(len(ids)//4));o.CreateFaceVertexIndicesAttr(ids);o.CreateSubdivisionSchemeAttr('none');o.CreateDoubleSidedAttr(True)
    G.PrimvarsAPI(o).CreatePrimvar(STANDARD['texture_mapping']['uv_set'],T.TexCoord2fArray,'vertex').Set(uv)
    # Smooth normals averaged along the profile; correct at both exterior and interior.
    normals=[]
    for j,(r,z) in enumerate(profile):
        r0,z0=profile[max(0,j-1)];r1,z1=profile[min(len(profile)-1,j+1)]
        nr,nz=z1-z0,-(r1-r0);length=max(math.hypot(nr,nz),1e-8)
        for i in range(segments+1):
            a=2*math.pi*i/segments;normals.append((nr*math.cos(a)/length,nr*math.sin(a)/length,nz/length))
    o.CreateNormalsAttr(normals);o.SetNormalsInterpolation('vertex');xf(o,pos);return finish(o,mat)

mapping={'wc_steel':'Steel','wc_black':'Black','wc_enamel':'Sage','wc_wall':'Plaster','wc_trim':'Sage','wc_white':'White','wc_board':'Oak','wc_tile':'Floor'}
replaced=[];imported=[]
for e in geoms:
    name=e.get('name');kind=e.get('type','sphere');pos=np.fromstring(e.get('pos','0 0 0'),sep=' ');size=np.fromstring(e.get('size','0.01'),sep=' ')
    center=np.fromstring(e.get('fromto'),sep=' ').reshape(2,3).mean(0) if e.get('fromto') else pos
    # Appliance integration frees the cooking bay and relocates decorative storage.
    if name.startswith('fixture_shelf_') or name in ('jar_0','jar_1','jar_lid_0','jar_lid_1') or name.startswith('plate_') or (name.startswith(('fixture_rear_door_','fixture_rear_pull_')) and (abs(center[1]+1.45)<.01 or abs(center[1]-.8)<.01)):
        replaced.append(name);continue
    if name=='floor' or name.startswith(('fixture_grout_','fixture_ceiling_panel_','fixture_wall_','fixture_splashback_')) or (name.startswith('fixture_rear_top_') and pos[1]>1.5) or (name.startswith('fixture_rear_unit_') and pos[1]>1.5):
        replaced.append(name);continue
    mat=mapping.get(e.get('material'),'Ceramic')
    if name.startswith('fixture_rear_door_'):mat='Oak'
    if name.startswith('fixture_rear_top_'):mat='Stone'
    if name.startswith('fixture_shelf_') and not name.startswith('fixture_shelf_bracket'):mat='Oak'
    if e.get('rgba'):
        color=[float(x)**2.2 for x in e.get('rgba').split()[:3]];key='Source_'+Tf.MakeValidIdentifier(name)
        # Stage-local material for original food and storage-jar colors.
        m=material(s,key,color,.55,root='/World/SourceLooks');bindpath=m.GetPath()
    else:bindpath=None
    physical=e.get('contype','1')!='0' or e.get('conaffinity','1')!='0'
    q=np.fromstring(e.get('quat'),sep=' ') if e.get('quat') else None
    if e.get('fromto'):
        pts=np.fromstring(e.get('fromto'),sep=' ');o=rod(name,pts[:3],pts[3:],size[0],mat,'SourceFixtures',physical)
    elif kind=='box':o=box(name,pos,size,mat,physical,q,'SourceFixtures')
    elif kind in ('capsule','cylinder','sphere','ellipsoid'):o=primitive(name,kind,pos,size,mat,physical,q,'SourceFixtures')
    else:raise ValueError((name,kind))
    if bindpath:S.MaterialBindingAPI(o.GetPrim()).Bind(S.Material.Get(s,bindpath))
    o.GetPrim().SetCustomDataByKey('mujocoName',name);imported.append(name)

# Architecture: original back-wall plane and clear approach to the island.
box('BackWall',(2.12,0,1.4),(.04,2.6,1.4),'Plaster',True)
box('BackSkirting',(2.065,0,.065),(.012,2.6,.065),'Black',True)
box('FloorFoundation',(-.78,0,-.042),(2.92,2.6,.05),'Floor',True)
box('Ceiling',(-.78,0,2.83),(2.92,2.6,.03),'Plaster',True)
for i in range(9):
    for j in range(8):
        box(f'FloorTile_{i}_{j}',(-3.375+i*.65,-2.275+j*.65,.004),(.323,.323,.004),'Floor')
# Side window wall with a genuine opening.
box('WindowLower',(-.78,2.60,.48),(2.92,.05,.48),'Plaster',True)
box('WindowUpper',(-.78,2.60,2.64),(2.92,.05,.16),'Plaster',True)
for x in (-3.55,1.83):box('WindowPier'+str(x),(x,2.60,1.72),(.15 if x<0 else .31,.05,.76),'Plaster',True)
box('DiningWindowDivider',(-1.72,2.60,1.72),(.07,.05,.76),'Plaster',True)
for z in (.98,2.46):box('WindowFrame'+str(z),(-.10,2.54,z),(1.62,.045,.025),'Black')
for x in (-1.72,-.91,-.10,.71,1.52):box('WindowMullion'+str(x),(x,2.54,1.72),(.018,.045,.74),'Black')
box('WindowSill',(-.10,2.51,.96),(1.68,.15,.025),'Stone',True)
box('SideSkirting',(-.78,2.53,.065),(2.92,.012,.065),'Black')
# The dining window repeats the white divided-light design from H1-03.
box('DiningTealLower',(-2.61,2.535,.48),(1.0,.012,.48),'Teal')
box('DiningTealUpper',(-2.61,2.535,2.64),(1.0,.012,.16),'Teal')
for z in (.98,2.46):box('DiningWindowRail'+str(z),(-2.56,2.54,z),(.84,.045,.025),'White')
for x in (-3.4,-2.98,-2.56,-2.14,-1.72):box('DiningWindowMullion'+str(x),(x,2.54,1.72),(.014,.045,.74),'White')
box('DiningWindowCross',(-2.56,2.53,1.78),(.84,.035,.014),'White')
box('DiningWindowSill',(-2.56,2.51,.96),(.88,.15,.025),'Stone',True)
# A uniform warm daylight appearance, as requested. Shadow rays pass through
# this visual backing so the physically placed sun still uses the real frames.
glow=box('WindowDaylight',(-.78,2.69,1.72),(2.92,.008,.76),'WindowDaylight')
G.PrimvarsAPI(glow).CreatePrimvar('doNotCastShadows',T.Bool,'constant').Set(not STANDARD['environment']['backdrop_casts_shadows'])
# Individual quiet backsplash tiles, staggered seams.
for row in range(9):
    for col in range(19):
        yy=-2.3+col*.25+(row%2)*.125
        lo=max(-2.425,yy-.123);hi=min(2.425,yy+.123)
        if hi<=lo:continue
        box(f'Backsplash_{row}_{col}',(2.068,(lo+hi)/2,.97+row*.125),(.009,(hi-lo)/2,.061),'Ceramic')
box('BackWallCap',(2.045,0,2.77),(.035,2.6,.025),'Oak')
# Cabinet reveals, plinth, and oak end panels.
box('RearPlinth',(1.79,.05,.09),(.24,1.89,.07),'Black',True)
for yy in (-1.83,1.94):box('EndPanel'+str(yy),(1.79,yy,.46),(.26,.015,.39),'Oak',True)
for j,z in enumerate((1.48,1.93)):
    box('OpenShelf'+str(j),(1.88,.55,z),(.19,1.5,.016),'Oak',True)
    for yy in (-.8,.55,1.9):rod(f'ShelfSupport{j}_{yy}',(2.04,yy,z-.19),(1.73,yy,z-.02),.012,'Steel',group='Room',physical=True)

# Sink replaces the final rear unit's top and solid carcass. Opening stays hollow.
cx,cy=1.78,1.55
for name,p,half in [
 ('SinkFront',(1.495,cy,.86),(.025,.375,.025)),('SinkBack',(2.065,cy,.86),(.025,.375,.025)),
 ('SinkLeft',(cx,cy-.315,.86),(.26,.060,.025)),('SinkRight',(cx,cy+.315,.86),(.26,.060,.025))]:box(name,p,half,'Stone',True)
box('BasinBottom',(cx,cy,.675),(.245,.25,.008),'Steel',True)
for dx in (-.25,.25):box('BasinSideX'+str(dx),(cx+dx,cy,.77),(.006,.25,.095),'Steel',True)
for dy in (-.25,.25):box('BasinSideY'+str(dy),(cx,cy+dy,.77),(.25,.006,.095),'Steel',True)
primitive('Drain','cylinder',(cx,cy,.685),(.028,.002),'Black')
for i in range(7):rod('DrainSlit'+str(i),(cx-.02,cy-.018+i*.006,.688),(cx+.02,cy-.018+i*.006,.688),.001,'Steel')
rod('FaucetStem',(2.00,cy,.89),(2.00,cy,1.18),.014,'PolishedSteel')
for i in range(18):
    a=math.pi*i/18;b=math.pi*(i+1)/18
    rod('FaucetArc'+str(i),(1.90+.10*math.cos(a),cy,1.18+.10*math.sin(a)),(1.90+.10*math.cos(b),cy,1.18+.10*math.sin(b)),.014,'PolishedSteel')
rod('FaucetSpout',(1.80,cy,1.18),(1.80,cy,1.12),.014,'PolishedSteel')
rod('FaucetLever',(2.00,cy+.05,.91),(2.00,cy+.05,1.02),.008,'PolishedSteel')

# Food preparation props, kept off the benchmark cutting surface and targets.
for i in range(3):
    lathe('Bowl'+str(i),(1.76,.15,.89+i*.027),[(0,0),(.065,0),(.11,.045),(.12,.072),(.115,.077),(.103,.048),(.06,.012),(0,.012)])
for i,(yy,h) in enumerate([(-.35,.20),(-.12,.25)]):
    lathe('OilBottle'+str(i),(1.93,yy,.885),[(0,0),(.041,0),(.044,.02),(.044,h*.7),(.021,h*.8),(.017,h),(.0,h)],'Sage')
    primitive('BottleCap'+str(i),'cylinder',(1.93,yy,.885+h+.012),(.020,.013),'Black')
lathe('UtensilCrock',(1.82,.65,.885),[(0,0),(.065,0),(.07,.12),(.067,.14),(.059,.14),(.057,.015),(0,.015)],'Terracotta')
for i in range(5):
    a=(1.80+.018*(i%2),.62+i*.014,.91);b=(1.77+.025*i,.60+i*.024,1.17+.015*(i%2))
    rod('UtensilHandle'+str(i),a,b,.006,'Oak')
    primitive('Spoon'+str(i),'ellipsoid',b,(.022,.009,.038),'Oak')
# Folded cloths on supply cart.
for i in range(3):box('FoldedTowel'+str(i),(.54,-1.28,.505+i*.012),(.20,.16,.006),'Fabric',False,group='Props')
# Upper shelf canisters and a restrained group of cookbooks.
for i in range(4):
    lathe('Canister'+str(i),(1.87,-.65+i*.26,1.947),[(0,0),(.073,0),(.073,.20),(.069,.208),(.064,.20),(.064,.015),(0,.015)],'Ceramic')
    primitive('CanisterLid'+str(i),'cylinder',(1.87,-.65+i*.26,2.16),(.075,.008),'Oak')
for i in range(5):box('Cookbook'+str(i),(1.88,.50+i*.045,2.08),(.115,.018,.13),'Sage' if i%2 else 'Terracotta',False,group='Props')
# Herbs on the window sill; stems and individual leaves are actual geometry.
for k,xx in enumerate((.15,.55)):
    lathe('HerbPot'+str(k),(xx,2.48,.985),[(0,0),(.065,0),(.09,.14),(.095,.15),(.082,.15),(.075,.025),(0,.025)],'Terracotta')
    primitive('Soil'+str(k),'cylinder',(xx,2.48,1.11),(.079,.008),'Black')
    for j in range(12):
        a=j*2.4;top=(xx+.085*math.cos(a),2.48+.085*math.sin(a),1.20+.10*(j%3)/2)
        rod(f'HerbStem{k}_{j}',(xx,2.48,1.10),top,.002,'Leaf')
        primitive(f'HerbLeaf{k}_{j}','ellipsoid',top,(.045,.020,.006),'Leaf',q=(math.cos(a/2),0,0,math.sin(a/2)))
# Physical housings for light sources.
for i,yy in enumerate((-.65,.35)):
    rod('PendantCord'+str(i),(.5,yy,2.30),(.5,yy,2.78),.003,'Black',group='Room')
    lathe('PendantShade'+str(i),(.5,yy,2.27),[(.17,0),(.17,.025),(.08,.10),(.035,.12)],'Sage',group='Room')
    primitive('PendantDiffuser'+str(i),'cylinder',(.5,yy,2.273),(.155,.004),'Light',group='Room')
for i,zz in enumerate((1.455,1.905)):
    box('ShelfLEDHousing'+str(i),(1.76,.55,zz),(.016,1.45,.009),'Black')
    box('ShelfLEDLens'+str(i),(1.76,.55,zz-.010),(.012,1.43,.002),'Light')

# Standard appliances, explicitly modeled as static fixtures in this scene.
G.Xform.Define(s,'/World/Appliances')
def appliance_box(name,pos,size,mat='Steel',physical=True):return box(name,pos,size,mat,physical,group='Appliances')
# Four-zone induction stove on the retained cooking counter.
appliance_box('InductionHob',(1.78,-1.45,.892),(.245,.315,.007),'Black')
for i,(xx,yy) in enumerate([(1.64,-1.60),(1.92,-1.60),(1.64,-1.30),(1.92,-1.30)]):
    lathe('HobZone'+str(i),(xx,yy,.900),[(.065,0),(.067,.0005),(.070,.0005),(.072,0)],'Steel',group='Appliances')
for i in range(4):primitive('HobControl'+str(i),'cylinder',(1.56,-1.57+i*.075,.901),(.009,.0008),'White',group='Appliances')
# Oven door with glass center, surrounding trim, control knobs and handle.
appliance_box('OvenSurround',(1.49,-1.45,.47),(.025,.345,.34),'Steel')
appliance_box('OvenGlass',(1.462,-1.45,.435),(.006,.285,.225),'Black',False)
appliance_box('OvenGlassInset',(1.454,-1.45,.435),(.003,.245,.175),'Navy',False)
appliance_box('OvenControlBand',(1.460,-1.45,.755),(.008,.31,.045),'Black',False)
rod('OvenHandle',(1.410,-1.70,.67),(1.410,-1.20,.67),.013,'Steel',group='Appliances')
for yy in (-1.68,-1.22):primitive('OvenDial'+str(yy),'cylinder',(1.437,yy,.755),(.023,.012),'Steel',q=(.70710678,0,.70710678,0),group='Appliances')
appliance_box('OvenDisplay',(1.448,-1.45,.755),(.004,.055,.015),'Navy',False)
# Extractor hood: canopy, chimney, filter slots and work lights.
appliance_box('ExtractorCanopy',(1.80,-1.45,1.78),(.30,.42,.045),'Steel')
appliance_box('ExtractorChimney',(1.96,-1.45,2.29),(.13,.20,.465),'Steel')
appliance_box('ExtractorFilter',(1.80,-1.45,1.732),(.23,.33,.004),'Black',False)
for i in range(15):appliance_box('FilterSlat'+str(i),(1.80,-1.75+i*.043,1.726),(.22,.006,.003),'Steel',False)
for yy in (-1.75,-1.15):primitive('HoodLamp'+str(yy),'cylinder',(1.57,yy,1.729),(.025,.003),'Light',group='Appliances')
# HorizonLogic-inspired end-of-run placement: clear of windows, opening into
# the room. A hollow carcass and two real revolute doors replace the solid block.
fx,fy=1.73,-2.22
appliance_box('FridgeBack',(2.022,fy,1.059),(.018,.30,1.051),'Steel')
for side in (-1,1):appliance_box('FridgeSide'+str(side),(fx,fy+side*.2825,1.059),(.31,.0175,1.051),'White')
for name,z,half in [('Base',.043,.035),('Top',2.09,.02),('Divider',.752,.012)]:
    appliance_box('Fridge'+name,(fx,fy,z),(.31,.265,half),'White')
fridge_shelves=(1.08,1.43,1.78)
for i,z in enumerate(fridge_shelves):
    appliance_box('FridgeShelf'+str(i),(1.74,fy,z),(.26,.253,.009),'Ceramic')
appliance_box('FreezerShelf',(1.74,fy,.405),(.26,.253,.009),'White')
for yy in (fy-.273,fy+.273):appliance_box('FridgeSealSide'+str(yy),(1.425,yy,1.075),(.005,.007,1.00),'Black')
for zz in (.075,.75,2.075):appliance_box('FridgeSealRail'+str(zz),(1.425,fy,zz),(.005,.265,.007),'Black')
for name,z,half_height,mass in [('FridgeDoor',1.42,.665,10.),('FreezerDoor',.405,.335,5.)]:
    path='/World/Appliances/'+name;body=G.Xform.Define(s,path)
    hinge=Gf.Vec3d(1.389,-1.938,z);body.AddTranslateOp().Set(hinge);body.AddRotateZOp().Set(0.)
    P.RigidBodyAPI.Apply(body.GetPrim());P.MassAPI.Apply(body.GetPrim()).CreateMassAttr(mass)
    panel=box('Panel',(0,-.282,0),(.025,.282,half_height),'White',True,group='Appliances/'+name)
    P.MeshCollisionAPI.Apply(panel.GetPrim()).CreateApproximationAttr('convexHull')
    for suffix in ('Panel',):
        collider=s.GetPrimAtPath(path+'/'+suffix);collider.AddAppliedSchema('PhysxCollisionAPI')
        collider.CreateAttribute('physxCollision:contactOffset',T.Float).Set(.001)
        collider.CreateAttribute('physxCollision:restOffset',T.Float).Set(0.)
    if name=='FridgeDoor':
        rod('Handle',(-.057,-.49,-.2),(-.057,-.49,.30),.012,'Steel',group='Appliances/'+name,physical=True)
        box('Display',(-.029,-.282,.30),(.004,.06,.025),'Navy',False,group='Appliances/'+name)
    else:rod('Handle',(-.057,-.49,.23),(-.057,-.09,.23),.012,'Steel',group='Appliances/'+name,physical=True)
    joint=P.RevoluteJoint.Define(s,path+'Hinge');joint.CreateBody1Rel().SetTargets([path])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*hinge));joint.CreateLocalPos1Attr(Gf.Vec3f(0))
    joint.CreateAxisAttr('Z');joint.CreateLowerLimitAttr(-110.);joint.CreateUpperLimitAttr(0.)
    drive=P.DriveAPI.Apply(joint.GetPrim(),'angular');drive.CreateTypeAttr('force')
    drive.CreateTargetPositionAttr(0.);drive.CreateStiffnessAttr(80.);drive.CreateDampingAttr(20.);drive.CreateMaxForceAttr(100.)
# Dishwasher occupies a rear cabinet bay; it is closed/static here.
appliance_box('DishwasherDoor',(1.485,.8,.455),(.025,.343,.345),'Steel')
appliance_box('DishwasherControls',(1.456,.8,.775),(.007,.333,.035),'Black',False)
rod('DishwasherHandle',(1.415,.55,.71),(1.415,1.05,.71),.011,'Steel',group='Appliances')
for i in range(3):primitive('DishwasherButton'+str(i),'cylinder',(1.446,.65+i*.07,.775),(.008,.003),'White',q=(.70710678,0,.70710678,0),group='Appliances')
# Microwave on the upper open shelf.
appliance_box('MicrowaveCase',(1.87,1.28,2.105),(.18,.29,.155),'White')
appliance_box('MicrowaveFace',(1.682,1.28,2.105),(.009,.275,.137),'Black',False)
appliance_box('MicrowaveWindow',(1.670,1.22,2.105),(.004,.20,.105),'Navy',False)
rod('MicrowaveGrip',(1.644,1.445,2.025),(1.644,1.445,2.185),.008,'Steel',group='Appliances')
for zz in (2.04,2.15):primitive('MicrowaveDial'+str(zz),'cylinder',(1.66,1.515,zz),(.018,.006),'Steel',q=(.70710678,0,.70710678,0),group='Appliances')
# Kettle, relocated plate stack, paper towel roll, sockets and pedal bin.
lathe('Kettle',(1.77,-.45,.885),[(0,0),(.085,0),(.089,.04),(.08,.15),(.055,.19),(0,.19)],'Steel',group='Appliances')
primitive('KettleLid','cylinder',(1.77,-.45,1.08),(.055,.005),'Black',group='Appliances')
rod('KettleSpout',(1.72,-.45,.98),(1.63,-.45,1.055),.023,'Steel',group='Appliances')
for i in range(16):
    a=-math.pi/2+math.pi*i/16;b=-math.pi/2+math.pi*(i+1)/16
    rod('KettleGrip'+str(i),(1.85+.065*math.cos(a),-.45,.995+.075*math.sin(a)),(1.85+.065*math.cos(b),-.45,.995+.075*math.sin(b)),.008,'Black',group='Appliances')
for i in range(6):lathe('StoredPlate'+str(i),(1.78,1.04,.885+i*.008),[(0,0),(.08,0),(.115,.008),(.12,.015),(.115,.018),(.08,.005),(0,.005)],'Ceramic')
primitive('PaperTowel','cylinder',(1.83,.39,1.00),(.052,.115),'White')
primitive('PaperTowelBase','cylinder',(1.83,.39,.89),(.067,.006),'Oak')
for yy in (-.2,.6):
    appliance_box('Outlet'+str(yy),(2.048,yy,1.13),(.01,.04,.055),'White',False)
    for z in (1.105,1.15):appliance_box('OutletSlot'+str(yy)+str(z),(2.035,yy,z),(.004,.014,.005),'Black',False)
appliance_box('WasteBin',(.50,-2.05,.223),(.14,.17,.215),'Steel')
appliance_box('WasteBinLid',(.50,-2.05,.445),(.15,.18,.012),'Black')
appliance_box('WasteBinPedal',(.345,-2.05,.045),(.055,.07,.012),'Black')

# Preserve H1-03 dining furniture and centerpiece, translated as a group.
dining=E.parse(ROOT/'source/dining.xml').getroot();offset=np.array([-2.8,0,.008])
G.Xform.Define(s,'/World/Dining');dining_count=0
for e in dining.find('worldbody').findall('geom'):
    name=e.get('name');kind=e.get('type','sphere');pos=np.fromstring(e.get('pos','0 0 0'),sep=' ')+offset
    size=np.fromstring(e.get('size','0.01'),sep=' ');mat={'dining_wood':'Oak','dining_fabric':'Fabric','dining_rug':'Rug'}.get(e.get('material'),'Oak')
    if 'vase' in name:mat='Navy'
    if 'stem' in name:mat='Oak'
    if 'flower' in name:mat='Terracotta'
    physical=e.get('contype','1')!='0' or e.get('conaffinity','1')!='0'
    if kind=='mesh':
        spec=dining.find('asset').find("mesh[@name='%s']"%e.get('mesh'))
        pts=np.fromstring(spec.get('vertex'),sep=' ').reshape(-1,3)
        if spec.get('face'):
            ids=np.fromstring(spec.get('face'),sep=' ',dtype=int).tolist();counts=[3]*(len(ids)//3)
        else:
            # Source rounded table is a convex extrusion of two 36-vertex rings.
            n=len(pts)//2;faces=[list(reversed(range(n))),list(range(n,2*n))]
            faces += [[i,(i+1)%n,(i+1)%n+n,i+n] for i in range(n)]
            ids=[i for f in faces for i in f];counts=list(map(len,faces))
        o=G.Mesh.Define(s,'/World/Dining/'+name);o.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(pts.astype('f')));o.CreateFaceVertexCountsAttr(counts);o.CreateFaceVertexIndicesAttr(ids);o.CreateSubdivisionSchemeAttr('none');o.CreateDoubleSidedAttr(True)
        G.PrimvarsAPI(o).CreatePrimvar(STANDARD['texture_mapping']['uv_set'],T.TexCoord2fArray,'vertex').Set(Vt.Vec2fArray.FromNumpy((pts[:,:2]/STANDARD["texture_mapping"]["meters_per_tile"]).astype('f')))
        xf(o,pos);finish(o,mat,physical)
    elif e.get('fromto'):
        points=np.fromstring(e.get('fromto'),sep=' ').reshape(2,3)+offset;o=rod(name,points[0],points[1],size[0],mat,'Dining',physical)
    elif kind=='box':o=box(name,pos,size,mat,physical,group='Dining')
    else:o=primitive(name,kind,pos,size,mat,physical,group='Dining')
    o.GetPrim().SetCustomDataByKey('diningSourceName',name);dining_count+=1
# Four place settings sit on the original 0.92 x 1.40 m rounded tabletop.
for i,(xx,yy) in enumerate([(-2.38,-.13),(-1.90,-.13),(-2.38,.46),(-1.90,.46)]):
    box('Placemat'+str(i),(xx,yy,.769),(.18,.21,.001),'White',False,group='Dining')
    lathe('DiningPlate'+str(i),(xx,yy,.771),[(0,0),(.076,0),(.117,.013),(.12,.018),(.112,.023),(.075,.009),(0,.009)],'Ceramic',group='Dining')
    box('DiningNapkin'+str(i),(xx,yy+.145,.778),(.052,.032,.006),'Fabric',False,group='Dining')
    rod('DiningFork'+str(i),(xx-.14,yy-.065,.775),(xx-.14,yy+.045,.775),.003,'PolishedSteel',group='Dining')
    for j in range(4):rod(f'DiningForkTine{i}_{j}',(xx-.146+j*.004,yy+.04,.775),(xx-.146+j*.004,yy+.065,.775),.0012,'PolishedSteel',group='Dining')
# Linear dining pendant and ceiling canopy.
for yy in (-.15,.75):rod('DiningPendantCable'+str(yy),(-2.14,yy,2.28),(-2.14,yy,2.80),.0025,'Black',group='Room')
box('DiningPendant',(-2.14,.3,2.28),(.06,.65,.035),'Black')
box('DiningPendantLens',(-2.14,.3,2.242),(.048,.63,.003),'Light')

for name,eye,at,lens in [('Overview',(-6.5,-8.3,2.72),(-.70,.1,1.22),48),('Prep',(-1.6,-2.6,1.95),(.55,-.08,.85),45),('Sink',(-.25,-.05,1.85),(1.80,1.4,1.06),45),('Room',(-5.8,-6.7,2.65),(-.65,.1,1.28),44),('Dining',(-3.8,-3.7,1.9),(-2.10,.35,.85),48),('Cooking',(-.7,-2.7,2.0),(1.80,-.9,1.18),42),('Fridge',(-2.6,-4.9,2.4),(1.55,-2.15,1.08),48)]:
    cam=G.Camera.Define(s,'/World/Cameras/'+name);cam.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*at),Gf.Vec3d(0,0,1)).GetInverse());cam.CreateClippingRangeAttr(Gf.Vec2f(.02,100));apply_review_camera(cam,lens)
s.GetRootLayer().Save()

lights=stage(ROOT/'lighting.usda');G.Xform.Define(lights,'/World')
cfg=apply_lighting(lights,(-.78,0,0),(5.84,5.2,2.8),args.preset)
add_home_ceiling_light(lights,center=(-.78,0,0),ceiling_height=2.8,preset=args.preset)
add_sun(lights,'/World/Lighting/Sun',preset=args.preset)
rect(lights,'/World/Lighting/DiningWindow',(-2.56,2.50,1.72),(-2.14,0,1.0),1.60,1.42,cfg['window'],cfg['daylight_kelvin'])
rect(lights,'/World/Lighting/DiningPendant',(-2.14,.3,2.236),(-2.14,.3,.768),.09,1.25,1800,cfg['ambient_kelvin'])
for i,z in enumerate((1.442,1.892)):
    rect(lights,f'/World/Lighting/TaskStrip{i}',(1.76,.55,z),(1.76,.55,0),.025,2.86,cfg['task_intensity'],cfg['task_kelvin'])
rect(lights,'/World/Lighting/ExtractorTask',(1.70,-1.45,1.719),(1.70,-1.45,.89),.25,.58,1600,cfg['task_kelvin'])
for i,yy in enumerate((-.65,.35)):
    rect(lights,f'/World/Lighting/Pendant{i}',(.5,yy,2.265),(.5,yy,0),.25,.25,1000,cfg['ambient_kelvin'])
# One recessed strip under each opaque shelf or compartment roof.
strip=json.loads((ROOT/'source/appliance_strip.json').read_text())
for compartment,undersides in [('Fridge',[2.07]+[z-.009 for z in fridge_shelves]),
                               ('Freezer',[.74,.405-.009])]:
    path='/World/Lighting/'+compartment+'Interior'
    group=G.Xform.Define(lights,path)
    group.CreateVisibilityAttr(G.Tokens.invisible)
    group.GetPrim().SetCustomDataByKey('doorThresholdDegrees',strip['door_threshold_degrees'])
    for i,top in enumerate(undersides):
        width,depth=strip['width_m'],strip['depth_m']
        x=fx-.18
        lens=G.Cube.Define(lights,path+f'/Diffuser{i}')
        lens.CreateSizeAttr(1)
        lens.AddTranslateOp().Set(Gf.Vec3d(x,fy,top-.003))
        lens.AddScaleOp().Set(Gf.Vec3f(depth,width,.006))
        S.MaterialBindingAPI.Apply(lens.GetPrim()).GetDirectBindingRel().SetTargets(['/World/Looks/ShelfLED'])
        rect(lights,path+f'/Strip{i}',(x,fy,top-.016),(x+.19,fy,top-.25),
             width,depth,strip['intensity'],strip['kelvin'])
lights.GetRootLayer().Save()
# City view is a removable material/UV override; sunlight is independent of it.
city=stage(ROOT/'city_view.usda')
cp=city.OverridePrim('/World/Room/WindowDaylight')
S.MaterialBindingAPI.Apply(cp).GetDirectBindingRel().SetTargets(['/World/Looks/CityView'])
G.PrimvarsAPI(cp).CreatePrimvar(STANDARD['texture_mapping']['uv_set'],T.TexCoord2fArray,'faceVarying').Set([(0,.38),(1,.38),(1,.77),(0,.77)]*6)
city.GetRootLayer().Save()
out=stage(ROOT/'kitchen.usda');out.GetRootLayer().subLayerPaths=(['./city_view.usda'] if args.window_view=='city' else [])+['./lighting.usda','./geometry.usda'];out.SetDefaultPrim(out.GetPrimAtPath('/World'))
out.GetRootLayer().customLayerData={'appearanceStandard':STANDARD['version'],'lightingPreset':args.preset,'windowView':args.window_view,'source':'hri-benchmark/assets/generated/workcell_v1.xml','actors':'none'}
out.GetRootLayer().Save()
plain=stage(ROOT/'kitchen_daylight.usda');plain.GetRootLayer().subLayerPaths=['./lighting.usda','./geometry.usda'];plain.SetDefaultPrim(plain.GetPrimAtPath('/World'));plain.GetRootLayer().Save()
for mode in ('sunlight','home'):
    variant=stage(ROOT/('kitchen_'+mode+'.usda'));variant.GetRootLayer().subLayerPaths=['./kitchen.usda']
    variant.SetDefaultPrim(variant.GetPrimAtPath('/World'));set_lighting_mode(variant,mode)
    variant.GetRootLayer().customLayerData={'lightingMode':mode,'cameraExposure':'unchanged'};variant.GetRootLayer().Save()
manifest={'source':'hri-benchmark/assets/generated/workcell_v1.xml','source_snapshot_sha256':hashlib.sha256((ROOT/'source/fixtures.xml').read_bytes()).hexdigest(),'imported_fixtures':imported,'replaced_fixtures':replaced,'island_worktop_z_m':.835,'cutting_surface_z_m':.849,'island_center_xy_m':[.5,-.2],'actors':[],'lighting_preset':args.preset,'all_props_static':True,'dining_source':'hri-benchmark/evaluations/h103_scene/scene.xml','dining_fixture_count':dining_count,'dining_translation_m':offset.tolist(),'dining_table_height_from_floor_m':.76,'dining_table_size_m':[.92,1.4],'sunlight_direction':STANDARD['environment']['sun_ray_direction']}
(ROOT/'source/manifest.json').write_text(json.dumps(manifest,indent=2))
manifest.update(fridge_center_xy_m=[fx,fy],fridge_door_swing_degrees=[0,110],fridge_door_direction='into room, away from windows',articulated_fixture_bodies=['/World/Appliances/FridgeDoor','/World/Appliances/FreezerDoor'])
(ROOT/'source/manifest.json').write_text(json.dumps(manifest,indent=2))
print('Built',len(list(out.Traverse())),'prims;',len(imported),'original fixtures preserved')
