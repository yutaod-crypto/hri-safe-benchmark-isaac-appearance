"""Fridge drive controls and geometric inspection poses, in opening degrees."""
import math
from pxr import Usd, UsdGeom as G, UsdPhysics as P

BODIES=('/World/Appliances/FridgeDoor','/World/Appliances/FreezerDoor')

def set_opening(stage, degrees, *, inspection=False):
    if not 0 <= degrees <= 110:raise ValueError('Opening must be 0–110 degrees')
    for path in BODIES:
        P.DriveAPI.Get(stage.GetPrimAtPath(path+'Hinge'),'angular').GetTargetPositionAttr().Set(-float(degrees))
        if inspection:stage.GetPrimAtPath(path).GetAttribute('xformOp:rotateZ').Set(-float(degrees))

    if inspection:
        sync_interior_lights(stage)


def sync_interior_lights(stage):
    """Track actual hinge angles independently, including partial openings.

    Visibility gates each compartment. The shared lighting mode separately
    controls both light intensity and lens emission for sun-only renders.
    """
    openings = {}
    for path in BODIES:
        name = path.rsplit('/', 1)[-1]
        door = stage.GetPrimAtPath(path)
        group = stage.GetPrimAtPath('/World/Lighting/' + name.removesuffix('Door') + 'Interior')
        if not door or not group:
            continue
        transform = G.Xformable(door).GetLocalTransformation(Usd.TimeCode.Default())
        angle = -math.degrees(math.atan2(transform[0][1], transform[0][0]))
        opened = angle > group.GetCustomDataByKey('doorThresholdDegrees')
        visibility = G.Imageable(group).GetVisibilityAttr()
        desired = G.Tokens.inherited if opened else G.Tokens.invisible
        if visibility.Get() != desired:
            visibility.Set(desired)
        openings[name] = angle
    return openings
