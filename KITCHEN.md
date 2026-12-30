# HRI kitchen and dining room · Isaac Sim

An actor-free environment combining the original **hri-benchmark prep workcell** and **H1-03 dining furniture**. Open `kitchen.usda`, or run `bash open_kitchen.sh` for the configured Isaac Sim viewer. Use the Overview, Room, Prep, Sink, Dining, Cooking, and Fridge cameras under `/World/Cameras`. All use conventional pinhole projection with 42–48 mm-equivalent lenses and more distant viewpoints to reduce wide-angle perspective distortion. `index.html` provides the rendered review.

The prep island remains at its original coordinates: center `(0.50, -0.20)`, worktop **0.835 m**, cutting surface **0.849 m**. The original five pans, task pads, and supply cart remain. Rear shelving is shortened to fit the cooking zone, and decorative plates are moved beside the sink. The dining room retains the original rounded 0.92 × 1.40 m tabletop, curved pedestal ends, four slatted chairs, patterned rug, navy vases, and flower branches. Dining furniture is translated by `(-2.8, 0, 0.008)` meters into the expanded room; it has not been scaled. The dining tabletop is 0.76 m above the new floor.

The room adds a real sink opening, faucet, stone counters, textured wood fronts, ceramic backsplash, framed windows, herbs, bowls, linens, and utensils. Appliances include a four-zone induction stove, extractor hood with filters and task lights, oven, fridge/freezer, dishwasher, microwave, kettle, paper towel holder, outlets, and a pedal bin. The fridge and freezer doors have real revolute joints; the other appliances remain static.

The fridge is at the non-window end of the counter run, following the arrangement and hinged-cabinet construction in `HorizonLogic/scenes/shared-environments/kitchen-isaac-v2`. Its center is `(1.73, -2.22)` m. Both hinges open into the room through 110°, away from the windows; the waste bin has been moved clear of the swing. The cabinet is hollow with fixed shelves. In the viewer, press Play and use **Open into room** / **Close doors**. For scripted drive control use `fridge.set_opening(stage, degrees)`; for a static inspection render use `bash open_kitchen.sh --render --camera Fridge --fridge-open 110`. The inspection option authors the open pose in memory; the separate physics test checks driven motion. `previews/fridge_clearance.json` records the conservative swept-clearance check and `previews/fridge_physics.json` records measured hinge travel.

Windows show an original generated daytime city panorama guided by the user's upper-floor city reference: pale architecture, a broad skyline, blue sky, and hazy distant hills. The backdrop is a flat visual surface, not a navigable 3D city. `city_view.usda` controls its material and UV framing; `kitchen_daylight.usda` opens the same scene with plain warm daylight windows instead. Both backdrops allow sunlight through without casting their own shadows. The physical window frames cast directional sunlight shadows into the room. A full ceiling and actual window openings constrain the sun. Ambient, window, shelf, and pendant lighting keep the interior legible. The generated asset is `shared/textures/city_daytime.png`; the built-in image-generation tool and exact prompt are recorded in [CITY_PROMPT.md](CITY_PROMPT.md).

## Running the scene

Follow the [installation and launch instructions](README.md#run-in-isaac-sim). The prepared stage loads directly in Isaac Sim. Rebuilding uses the bundled fixture snapshots and overwrites the generated layers and procedural textures. Run `python build.py --preset warm` to try the warm preset and `python build.py --preset neutral` to restore the benchmark appearance. Refresh the renders after changing a preset.

## Shared appearance standard

The central home light is a 680 mm cream drum fixture with an opal diffuser, centered at `(-0.78, 0)` below the 2.8 m ceiling. Its lowest visible surface is approximately 2.50 m above the floor. A downward `UsdLuxDiskLight` at `/World/Lighting/HomeCeiling/Source` runs at **4700 K** in the neutral preset with intensity **54000**, exposure **0** and normalization **off**. The warm preset uses 3000 K. The source radius, fixture dimensions, drop, and outputs come from `shared/standard.json` → `home_ceiling_fixture`; the diffuser's visual emission is separately defined as `HomeDiffuser` in the same file.

The fridge has four strip lights and the freezer has two. Each 5800 K strip illuminates one shelf bay. The kitchen settings in [source/appliance_strip.json](source/appliance_strip.json) define the size, intensity, color temperature and door threshold. The launcher checks each hinge independently and switches the corresponding lights and diffusers on above 2° and off at or below 2°. A standalone USD viewer starts with both compartments dark. In a custom simulation, call `fridge.sync_interior_lights(stage)` after each step with door transforms available in USD.

Open [lighting-comparison.html](lighting-comparison.html) to compare **Home light only**, **Sun light only** and **Both** from the room and open-fridge cameras. Each camera keeps the same exposure across all three modes. Home light includes the ceiling, pendants, task lights and door-controlled shelf lights. Sun light includes directional sun, daylight fill and city emission. In home-only mode the city image can reflect indoor light but emits none. Sun-only mode disables all indoor light sources and their material emission, even when the fridge doors are open.

Use `kitchen_home.usda`, `kitchen_sunlight.usda` or `kitchen.usda` for the saved modes. The launcher accepts `--lighting home`, `--lighting sunlight` or `--lighting both`. The shared `lighting_groups` lists daylight sources and emissive materials. All other rig lights belong to the home group. `set_lighting_mode(stage, mode)` switches light intensity and emissive surfaces together. To refresh both comparisons, run

```bash
bash open_kitchen.sh --render --comparison --camera Room
bash open_kitchen.sh --render --comparison --camera Fridge --fridge-open 110
```

The [appearance guide](APPEARANCE.md) explains how to reuse the light rig, materials and camera settings across other environments.

## Validation and limits

`previews/validation.json` records asset resolution, material bindings, mesh topology, 147 retained prep-fixture transforms, 75 dining-fixture transforms, work heights, and reference portability. `previews/physics_report.json` records successful Isaac PhysX drop checks on the island, sink basin, floor, and dining table. `previews/reuse_report.json` verifies appearance application to a separate scene while leaving its source unchanged. `previews/render_report.json` records seven actual rendered camera views. `previews/lighting_mode_validation.json` checks the independent lighting groups, saved variants, fixed exposure, and comparison controls. `previews/home_light_validation.json` checks the reusable fixture and cross-scene application. The source manifest lists preserved/replaced fixture names and the dining translation.

Furniture, pans, decorative props and the appliance carcasses are static. The two fridge doors are the only dynamic fixture bodies, with driven world-anchored Z hinges. No robot, mannequin, policy, task controller, fluid simulation, or dining interaction is included. Original collidable prep fixtures and major room surfaces have static collision. Many decorative props are visual only. Physics drop checks validate the tested support surfaces, not every possible future manipulation. Release or retune the fridge drives before contact-based manipulation; add independent collision and rigid-body properties when turning other dressing into task objects.

Design and texture provenance: [REFERENCES.md](REFERENCES.md). The user-supplied original dining photo was not archived in the benchmark; its recorded reference description and the existing modeled furniture were used.
