# HRI Safe Benchmark · Interior appearance standard

Use [shared/standard.json](shared/standard.json) as the reference for **HRI-interior-1.0**. A clinic and a kitchen can use completely different objects while their white walls, brushed steel, wood grain and daylight respond consistently. The standard covers six essential settings and two high-priority design choices. Layout, geometry and object selection are scene-specific.

## Essential settings

| Area | Shared convention | How to apply it |
| --- | --- | --- |
| Rendering | RTX Path Tracing at 1440 × 1080, 32 samples per pixel per frame, six bounces, OptiX denoising. Fixed tone mapping and white point. | Start Isaac with `shared.rendering.app_settings()` and call `apply_render_settings` after startup. Use the same capture schedule for comparison images. |
| Lighting | Neutral preset with a 5600 K sun, 6500 K daylight fill, 4700 K overhead source and 4500 K ambient and task lights. | Keep the preset and exposure fixed. Place sources relative to the room and its openings. Compare home, sunlight and both. |
| Materials | OmniPBR with a UsdPreviewSurface fallback. Linear RGB values and shared roughness and metallic settings. | Bind the existing finish by name. A desk and a cabinet can both use `Oak`. |
| Textures | sRGB base color, `st` texture coordinates and one repeat per meter for tiled surfaces. Most reference tiles are 1024 × 1024. | Match grain scale and direction across adjacent surfaces. Use separate UV framing for images such as the backdrop. |
| Camera | Perspective review lens, 36 × 27 mm aperture, 44 mm default focal length within a 42–48 mm range. ISO 100, f/4, 1/50 s, +3 stops, automatic exposure disabled. | Select one review camera for all three renders. Preserve the calibration of robot and task sensors. |
| Shadows | Directional sunlight with a 1° angular diameter. The default ceiling emitter has a 0.324 m radius. | Keep window frames and opaque surfaces shadow casting. The decorative city card passes shadow rays through. Orient the sun through the opening. |

The kitchen's reference intensities are 9000 for direct sun, 2500 for the primary window light, 350 for the ceiling fill and 54000 for the central disk. These are renderer inputs. The disk and rectangle sources use normalization off, so changing emitter area changes output. Record any room-specific adjustment alongside the scene. The `warm` preset is an alternative for experiments. Use `neutral` for benchmark comparisons.

## High-priority design choices

**Color palette.** Start with the base finishes listed under `palette`. Plaster, stone and soft whites keep broad surfaces neutral. Use the same wood, steel and ceramic finishes across scenes. The reference uses sage, teal, navy and terracotta as accents. Check a white surface under each lighting mode before changing any material colors.

**Environment treatment.** Choose a background appropriate to the setting and camera height. Keep daylight direction, visible sky and shadows consistent. For the kitchen's +Y windows, sunlight travels along `(-0.35, -1, -0.65)`. Rotate this direction and reposition the window light for other orientations. Window cards should not block incoming sunlight. In home-only mode, switch off daylight sources and exterior emission. A visible backdrop can still reflect indoor light.

## Applying the standard

Use the [offline Python environment](README.md#build-and-validate-offline). The overlay tool takes a meter-scale, Z-up USD stage. The center is the floor center and the size is width, depth and height in meters, in the local frame of the source default prim. Replace the example paths with existing prim paths in your stage.

```bash
python apply_appearance.py room.usda styled.usda \
  --center 0 0 0 --size 6 5 3 --preset neutral --lighting both \
  --home-light --sun-direction -0.35 -1 -0.65 \
  --review-camera /World/Cameras/Review \
  --bind /World/Wall Plaster --bind /World/Desk Oak
```

The command creates a new layer and refuses to overwrite an existing output. Each `--bind` assigns one finish. Existing texture coordinates remain in place. The overlay references both the original scene and the shared library, so preserve their relative paths when moving it. With a default prim of `/World`, the new rig lives under `/World/HRI_Appearance/Lighting` and finishes under `/World/HRI_Appearance/Materials`.

- Use `--review-camera` to update only that camera's exposure and lens. Omitting it updates exposure on all cameras and leaves lenses unchanged.
- Use `--lighting home`, `--lighting sunlight` or `--lighting both` with distinct output files. The overhead fixture and directional sun are optional and enabled by the flags in the example.
- The overlay disables existing USD lights by default. The flag `--keep-existing-lights` preserves them. Check custom emissive materials separately, since the mode switch controls the shared materials and rig.
- The initial window light assumes a +Y opening. Move the area light by editing its transform in the overlay. The tool does not infer opening positions from a room mesh.

For scripted reuse, start the Isaac application before importing the USD helpers. From the repository root, the following opens the overlay with the benchmark settings.

```python
from shared.rendering import app_settings
from isaacsim import SimulationApp

app = SimulationApp(app_settings(headless=False))
import carb
import omni.usd
from pathlib import Path
from shared.appearance import apply_render_settings, set_lighting_mode

apply_render_settings(carb.settings.get_settings())
context = omni.usd.get_context()
context.open_stage(str(Path("styled.usda").resolve()))
stage = context.get_stage()
root = "/World/HRI_Appearance"
set_lighting_mode(stage, "both", lighting_root=root + "/Lighting",
                  material_roots=(root + "/Materials", root + "/Lighting/HomeCeiling/Materials"))
while app.is_running():
    app.update()
app.close()
```

## Comparing scenes

Use the [reference images](README.md#compare-the-lighting) to compare the same finishes at similar distances. Look for excessive glare on steel, inconsistent wood grain size, blocked daylight, colored whites and missing contact shadows. Keep the review camera still and switch only lighting groups. The shared capture settings use 12 steps of eight subframes with simulation time held fixed. The renderer controls the accumulation limit.

Run `python check_reuse.py` to exercise the overlay on a separate test stage. Run `python validate.py` to check the reference kitchen. These checks verify authored settings, dependencies and bindings. Judging the final appearance of a new room still requires comparing its renders.
