"""Open or render the kitchen using the installed Isaac Sim Python."""
from pathlib import Path
import argparse,json
from shared.rendering import CAPTURE, app_settings
parser=argparse.ArgumentParser();parser.add_argument('--render',action='store_true');parser.add_argument('--physics',action='store_true');parser.add_argument('--camera',default='Room');parser.add_argument('--width',type=int,default=CAPTURE['width']);parser.add_argument('--height',type=int,default=CAPTURE['height'])
parser.add_argument('--comparison',action='store_true');parser.add_argument('--lighting',choices=['sunlight','home','both'],default='both');parser.add_argument('--fridge-open',type=float,default=0)
args=parser.parse_args();root=Path(__file__).resolve().parent
from isaacsim import SimulationApp
app=SimulationApp(app_settings(args.render,args.width,args.height))
import omni.usd,carb
from fridge import set_opening, sync_interior_lights
from shared.appearance import apply_render_settings,set_lighting_mode
apply_render_settings(carb.settings.get_settings())
ctx=omni.usd.get_context();assert ctx.open_stage(str(root/'kitchen.usda'))
set_lighting_mode(ctx.get_stage(),args.lighting)
if args.fridge_open:
    set_opening(ctx.get_stage(),args.fridge_open,inspection=True)
for _ in range(30):app.update()
if args.render:
    import omni.replicator.core as rep
    import numpy as np
    from PIL import Image
    results={}
    jobs=[(args.lighting,name,('FridgeOpen' if args.fridge_open else name)) for name in args.camera.split(',')]
    if args.comparison:
        prefix='comparison_fridge_' if args.fridge_open else 'comparison_'
        jobs=[(mode,args.camera,prefix+mode) for mode in ('home','sunlight','both')]
    for mode,name,filename in jobs:
        set_lighting_mode(ctx.get_stage(),mode)
        product=rep.create.render_product('/World/Cameras/'+name,(args.width,args.height))
        rgb=rep.AnnotatorRegistry.get_annotator('rgb');rgb.attach(product)
        for _ in range(CAPTURE['steps']):rep.orchestrator.step(rt_subframes=CAPTURE['rt_subframes'],pause_timeline=False,delta_time=0.)
        a=np.asarray(rgb.get_data())[:,:,:3];assert a.size and a.std()>3
        Image.fromarray(a).save(root/'previews'/f'{filename}.png')
        results[filename]={'camera':name,'mode':mode,'shape':list(a.shape),'mean':float(a.mean()),'std':float(a.std()),'clipped_white_fraction':float(np.mean(np.all(a>250,axis=2)))}
        print('RENDERED',filename,results[filename],flush=True)
        rgb.detach(product);product.destroy()
    report=prefix+'report.json' if args.comparison else 'fridge_render_report.json' if args.fridge_open else 'render_report.json'
    (root/'previews'/report).write_text(json.dumps(results,indent=2))
elif not args.physics:
    from omni.kit.viewport.utility import get_active_viewport
    vp=get_active_viewport()
    if vp:vp.camera_path='/World/Cameras/'+args.camera
    import omni.ui as ui
    fridge_window=ui.Window('Fridge doors',width=280,height=135)
    with fridge_window.frame:
        with ui.VStack(spacing=8):
            ui.Label('Press Play to use the hinge drives.')
            ui.Button('Open into room',clicked_fn=lambda:set_opening(ctx.get_stage(),110))
            ui.Button('Close doors',clicked_fn=lambda:set_opening(ctx.get_stage(),0))
    while app.is_running():
        app.update()
        stage=ctx.get_stage()
        if stage:
            sync_interior_lights(stage)
if args.physics:
    from pxr import UsdGeom as G, UsdPhysics as P, Gf, Usd
    from isaacsim.core.simulation_manager import SimulationManager as sim
    st=ctx.get_stage();probes=[]
    for name,pos,target in [('Island',(.34,.10,1.10),.874),('Sink',(1.78,1.55,1.10),.708),('Floor',(-.8,0,.30),.033),('Dining',(-2.14,-.20,1.10),.793)]:
        o=G.Sphere.Define(st,'/World/Probe'+name);o.CreateRadiusAttr(.025);o.AddTranslateOp().Set(Gf.Vec3d(*pos))
        P.CollisionAPI.Apply(o.GetPrim());P.RigidBodyAPI.Apply(o.GetPrim());P.MassAPI.Apply(o.GetPrim()).CreateMassAttr(.05)
        probes.append((name,o,target))
    sim.setup_simulation(dt=1/120,device='cpu');sim.enable_fabric(False);sim.initialize_physics()
    for _ in range(360):sim.step(steps=1)
    results={}
    for name,o,target in probes:
        z=float(G.Xformable(o).ComputeLocalToWorldTransform(Usd.TimeCode.Default()).ExtractTranslation()[2])
        results[name]={'settled_z':z,'expected_z':target,'passed':abs(z-target)<.012}
    (root/'previews/physics_report.json').write_text(json.dumps(results,indent=2))
    print('PHYSICS',results,flush=True)
    assert all(x['passed'] for x in results.values()),results
    door_report={}
    for label,target in [('open',110),('close',0)]:
        set_opening(st,target)
        for _ in range(480):
            sim.step(steps=1)
            measured=sync_interior_lights(st)
        states={name:st.GetPrimAtPath('/World/Lighting/'+name+'Interior').GetAttribute('visibility').Get()=='inherited'
                for name in ('Fridge','Freezer')}
        passed=(len(measured)==2 and all(abs(v-target)<3 for v in measured.values())
                and all(v==(target>0) for v in states.values()))
        door_report[label]={'target_opening_deg':target,'measured_opening_deg':measured,
                            'interior_visible':states,'passed':passed}
    (root/'previews/fridge_physics.json').write_text(json.dumps(door_report,indent=2));print('FRIDGE PHYSICS',door_report,flush=True)
    assert all(x['passed'] for x in door_report.values()),door_report
app.close()
