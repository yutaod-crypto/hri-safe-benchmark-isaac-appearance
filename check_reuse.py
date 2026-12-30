"""Exercise reuse on a second USD stage without modifying the kitchen."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from pxr import Usd, UsdGeom, UsdLux, UsdShade
from shared.appearance import stage
from shared.rendering import STANDARD

root = Path(__file__).resolve().parent
with TemporaryDirectory() as directory:
    folder = Path(directory)
    src = folder / 'room.usda'
    original = stage(src)
    original.SetDefaultPrim(UsdGeom.Xform.Define(original, '/Room').GetPrim())
    UsdGeom.Cube.Define(original, '/Room/Surface')
    UsdLux.DomeLight.Define(original, '/Room/OldLight')
    UsdGeom.Camera.Define(original, '/Room/Review')
    sensor = UsdGeom.Camera.Define(original, '/Room/Sensor')
    sensor.CreateFocalLengthAttr(0.22)
    original.GetRootLayer().Save()
    before = src.read_bytes()

    for mode in ('both', 'home', 'sunlight'):
        output = folder / f'{mode}.usda'
        subprocess.run([
            sys.executable, str(root / 'apply_appearance.py'), str(src), str(output),
            '--size', '6', '5', '3', '--home-light', '--lighting', mode,
            '--sun-direction', '-0.35', '-1', '-0.65', '--review-camera', '/Room/Review',
            '--bind', '/Room/Surface', 'Stone'
        ], check=True)
        assert src.read_bytes() == before
        scene = Usd.Stage.Open(str(output))
        assert not scene.GetPrimAtPath('/Room/OldLight').IsActive()
        assert UsdGeom.Camera.Get(scene, '/Room/Sensor').GetFocalLengthAttr().Get() == sensor.GetFocalLengthAttr().Get()
        review = UsdGeom.Camera.Get(scene, '/Room/Review')
        assert round(review.GetFocalLengthAttr().Get() * 100, 3) == STANDARD['review_camera']['focal_length_mm']
        assert review.GetPrim().GetAttribute('exposure').Get() == STANDARD['camera_exposure']['exposure']
        instance = Usd.Stage.CreateInMemory()
        instance.DefinePrim('/Environment', 'Xform').GetReferences().AddReference(str(output))
        prefix = '/Environment/HRI_Appearance'
        material, _ = UsdShade.MaterialBindingAPI(instance.GetPrimAtPath('/Environment/Surface')).ComputeBoundMaterial()
        assert str(material.GetPath()) == prefix + '/Materials/Stone'
        assert instance.GetPrimAtPath(prefix + '/Materials/Stone/Texture').GetAttribute('inputs:file').Get().resolvedPath
        for light, enabled in [('Sun', mode != 'home'), ('HomeCeiling/Source', mode != 'sunlight')]:
            source = instance.GetPrimAtPath(prefix + '/Lighting/' + light)
            assert (source.GetAttribute('inputs:intensity').Get() > 0) == enabled

report = dict(passed=True, source_unchanged=True, existing_light_disabled_in_overlay=True,
              camera_exposure_applied=True, sensor_lens_preserved=True, materials_available=True,
              default_prim_reference_preserves_new_lighting=True, modes=['both','home','sunlight'])
(root / 'previews/reuse_report.json').write_text(json.dumps(report, indent=2) + '\n')
print('All three appearance overlays passed.')
