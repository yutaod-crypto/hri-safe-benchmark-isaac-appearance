"""Create a non-destructive appearance overlay for another meter/Z-up scene.

Example: python apply_appearance.py other.usda styled.usda --size 6 5 3
"""
from pathlib import Path
import argparse, os
from pxr import Usd, UsdGeom as G, UsdLux as L
from shared.rendering import STANDARD
from shared.appearance import (stage, apply_lighting, apply_camera_exposure, apply_review_camera,
                               add_sun, add_home_ceiling_light, set_lighting_mode, bind)

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('source',type=Path);p.add_argument('output',type=Path)
p.add_argument('--center',type=float,nargs=3,default=[0,0,0],metavar=('X','Y','Z'))
p.add_argument('--size',type=float,nargs=3,default=[4.4,5.2,2.8],metavar=('WIDTH','DEPTH','HEIGHT'))
p.add_argument('--preset',choices=['neutral','warm'],default='neutral')
p.add_argument('--lighting', choices=['home','sunlight','both'], default='both')
p.add_argument('--review-camera', help='USD camera path to receive the standard review lens and exposure')
p.add_argument('--bind', nargs=2, action='append', default=[], metavar=('PRIM_PATH','MATERIAL'),
               help='Bind a shared finish, e.g. --bind /World/Counter Stone. Can be repeated.')
p.add_argument('--keep-existing-lights',action='store_true')
p.add_argument('--home-light',action='store_true',help='Add the standard visible central ceiling fixture and DiskLight')
p.add_argument('--sun-direction',type=float,nargs=3,help='Sun ray travel direction; aim through your real window opening')
a=p.parse_args();a.source=a.source.resolve();a.output=a.output.resolve()
if a.source==a.output or a.output.exists():p.error('Output must be a new file; the source is never overwritten.')
original=Usd.Stage.Open(str(a.source))
if not original:p.error('Cannot open source stage')
if G.GetStageUpAxis(original)!=G.Tokens.z or abs(G.GetStageMetersPerUnit(original)-1)>1e-8:p.error('Convert the source to meters/Z-up first.')
if min(a.size)<=0:p.error('Room dimensions must be positive')
if a.review_camera and not G.Camera.Get(original,a.review_camera):
    p.error('Review camera must identify an existing camera')
for path, finish in a.bind:
    if not original.GetPrimAtPath(path) or finish not in STANDARD['materials']:
        p.error(f'Unknown target or finish: {path} {finish}')
s=stage(a.output);s.GetRootLayer().subLayerPaths=[os.path.relpath(a.source,a.output.parent)]
if original.GetDefaultPrim():s.SetDefaultPrim(s.GetPrimAtPath(original.GetDefaultPrim().GetPath()))
namespace=(str(original.GetDefaultPrim().GetPath()) if original.GetDefaultPrim() else '')+'/HRI_Appearance'
if not a.keep_existing_lights:
    lights=[x.GetPath() for x in s.Traverse() if x.HasAPI(L.LightAPI)]
    for path in lights:s.OverridePrim(path).SetActive(False)
apply_lighting(s,a.center,a.size,a.preset,path=namespace+'/Lighting')
if a.home_light:add_home_ceiling_light(s,a.center,a.size[2],a.preset,path=namespace+'/Lighting/HomeCeiling')
if a.sun_direction:add_sun(s,namespace+'/Lighting/Sun',a.sun_direction,a.preset)
for prim in s.Traverse():
    if prim.IsA(G.Camera):
        if not a.review_camera:
            apply_camera_exposure(G.Camera(prim))
        elif str(prim.GetPath()) == a.review_camera:
            apply_review_camera(G.Camera(prim))
materials=Path(__file__).resolve().parent/'shared/materials.usda'
s.DefinePrim(namespace+'/Materials','Scope').GetReferences().AddReference(os.path.relpath(materials,a.output.parent))
for path, finish in a.bind:
    bind(s, s.GetPrimAtPath(path), finish, root=namespace+'/Materials')
if a.lighting != 'both':
    set_lighting_mode(s, a.lighting, lighting_root=namespace+'/Lighting',
                      material_roots=(namespace+'/Materials', namespace+'/Lighting/HomeCeiling/Materials'))
s.GetRootLayer().customLayerData={'appearanceStandard':STANDARD['version'],'lightingMode':a.lighting,'preset':a.preset,'renderSettings':'Apply shared.appearance.apply_render_settings in Isaac Sim; see README.'}
s.GetRootLayer().Save();print(a.output)
