"""Conservative door sweep versus all static scene geometry, including trim."""
from pathlib import Path
import math,json
import numpy as np
from pxr import Usd,UsdGeom as G
from fridge import BODIES,set_opening
root=Path(__file__).resolve().parent;s=Usd.Stage.Open(str(root/'kitchen.usda'))
cache=G.BBoxCache(Usd.TimeCode.Default(),['default'])
geometries=[p for p in s.Traverse() if any(p.IsA(t) for t in (G.Mesh,G.Cube,G.Cylinder,G.Capsule,G.Sphere))]
static=[];moving=[]
for p in geometries:
    if any(p.GetPath().HasPrefix(b) for b in BODIES):moving.append(p);continue
    r=cache.ComputeWorldBound(p).ComputeAlignedRange();lo=np.array(r.GetMin());hi=np.array(r.GetMax())
    if np.all(hi>=[.70,-2.65,.05]) and np.all(lo<=[2.10,-1.25,2.1]):static.append((str(p.GetPath()),lo,hi))
def hull(points):
    pts=sorted(set(map(tuple,points)))
    def cross(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lower=[];upper=[]
    for p in pts:
        while len(lower)>1 and cross(lower[-2],lower[-1],p)<=1e-10:lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper)>1 and cross(upper[-2],upper[-1],p)<=1e-10:upper.pop()
        upper.append(p)
    return np.array(lower[:-1]+upper[:-1])
parts=[]
for p in moving:
    r=cache.ComputeUntransformedBound(p).GetRange();lo=np.array(r.GetMin());hi=np.array(r.GetMax())
    corners=np.array([[x,y,z] for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])])
    parts.append((p,np.column_stack([corners,np.ones(8)])))
minimum=float('inf');nearest=None;collisions=[];step=.25
for angle in np.arange(0,110+step/2,step):
    set_opening(s,float(angle),inspection=True)
    for p,corners in parts:
        matrix=np.array(G.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
        world=(corners@matrix)[:,:3];poly=hull(world[:,:2]);edges=np.roll(poly,-1,axis=0)-poly
        axes=np.vstack([np.eye(2),np.column_stack([-edges[:,1],edges[:,0]])])
        axes=axes[np.linalg.norm(axes,axis=1)>1e-8];axes/=np.linalg.norm(axes,axis=1)[:,None]
        a=poly@axes.T;amin=a.min(0);amax=a.max(0)
        for name,lo,hi in static:
            zsep=max(lo[2]-world[:,2].max(),world[:,2].min()-hi[2])
            if zsep>.03:continue
            other=np.array([[lo[0],lo[1]],[hi[0],lo[1]],[hi[0],hi[1]],[lo[0],hi[1]]])@axes.T
            sep=max(zsep,float(np.maximum(amin-other.max(0),other.min(0)-amax).max()))
            if sep<minimum:minimum=sep;nearest={'door_part':str(p.GetPath()),'obstacle':name,'angle_deg':float(angle)}
            if sep < -1e-6:collisions.append({'door_part':str(p.GetPath()),'obstacle':name,'angle_deg':float(angle)})
# Each point is within 0.70 m of its hinge. Half-step travel bounds the
# unchecked motion between samples, making this a conservative continuous check.
motion_bound=.70*math.radians(step/2)
report={'passed':not collisions and minimum>motion_bound,'range_degrees':[0,110],'sample_step_degrees':step,'minimum_sampled_separating_gap_mm':minimum*1000,'between_sample_motion_bound_mm':motion_bound*1000,'continuous_gap_lower_bound_mm':(minimum-motion_bound)*1000,'nearest_pair':nearest,'collisions':collisions[:20],'static_geometries_near_sweep':len(static),'method':'moving primitive boxes versus static world AABBs; conservative separating-axis check'}
(root/'previews/fridge_clearance.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));assert report['passed']
