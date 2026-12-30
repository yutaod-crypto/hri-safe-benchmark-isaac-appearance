# HRI Safe Benchmark · Isaac Sim appearance standard

Use the same lighting, surface finishes and camera response across HRI Safe Benchmark environments. The [appearance guide](APPEARANCE.md) covers the eight shared visual conventions. Each scene author chooses the layout, geometry and individual objects.

The complete [kitchen and dining scene](KITCHEN.md) is the reference implementation. It includes the MuJoCo prep workcell and dining furniture snapshots, an upper-floor city backdrop, working fridge and freezer doors, and six door-controlled shelf lights. The reference scene contains no people or robots.

![Kitchen and dining room rendered with neutral interior lighting and daylight](previews/Overview.png)

## Compare the lighting

Each row uses one fixed camera, identical exposure and the neutral preset. Select a render to inspect it at full resolution.

| Home light only | Sun light only | Both |
| --- | --- | --- |
| [![Room with home lighting](previews/comparison_home.png)](previews/comparison_home.png) | [![Room with daylight](previews/comparison_sunlight.png)](previews/comparison_sunlight.png) | [![Room with both](previews/comparison_both.png)](previews/comparison_both.png) |
| [![Open fridge with home lighting](previews/comparison_fridge_home.png)](previews/comparison_fridge_home.png) | [![Open fridge in daylight](previews/comparison_fridge_sunlight.png)](previews/comparison_fridge_sunlight.png) | [![Open fridge with both](previews/comparison_fridge_both.png)](previews/comparison_fridge_both.png) |
| [Home stage](kitchen_home.usda) | [Sun stage](kitchen_sunlight.usda) | [Combined stage](kitchen.usda) |

Clone the repository and open `index.html` for the gallery or `lighting-comparison.html` for the interactive comparisons. Both pages work offline in a browser.

## Run in Isaac Sim

```bash
git clone https://github.com/yutaod-crypto/hri-safe-benchmark-isaac-appearance.git
cd hri-safe-benchmark-isaac-appearance
```

Open **kitchen.usda** in Isaac Sim to inspect the assembled scene. Keep the relative folders together. The repository includes textures, layers and source data. Isaac Sim supplies OmniPBR, the RTX renderer and PhysX. The reference renders used Isaac Sim 6.0 on Linux with an RTX GPU.

For the configured renderer and automatic door lighting, use an Isaac Sim Python environment. Set `ISAAC_SIM_PYTHON` to the executable or the installation's `python.sh`. The launcher defaults to `python3` in the active environment. Complete the Isaac Sim installation and license setup before launching.

```bash
export ISAAC_SIM_PYTHON=/path/to/isaac-sim/python.sh
bash open_kitchen.sh --camera Room
```

Press Play and use **Open into room** or **Close doors**. Select the Fridge camera for a close view. The [scene guide](KITCHEN.md) explains the hinge controls, collisions and limits. Open `kitchen_daylight.usda` for plain daylight windows without the city image.

To regenerate previews and run the physics checks, use the following commands. They write to `previews/` and replace files with matching names.

```bash
bash open_kitchen.sh --render --comparison --camera Room --physics
bash open_kitchen.sh --render --comparison --camera Fridge --fridge-open 110
bash open_kitchen.sh --render --camera Overview,Room,Prep,Sink,Dining,Cooking,Fridge
bash open_kitchen.sh --render --camera Fridge --fridge-open 110
```

## Reuse the standard

The [shared folder](shared/) contains the [settings](shared/standard.json), [materials](shared/materials.usda), [textures](shared/textures/), [lighting and camera helpers](shared/appearance.py) and [renderer configuration](shared/rendering.py). The overlay tool can apply them to another scene without changing its source. See [Applying the standard](APPEARANCE.md#applying-the-standard) for a worked example.

## Build and validate offline

The USD tools use a separate Python environment from Isaac Sim. The commands below use Python 3.11. The checked-in stages are ready to open without rebuilding.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python build.py --preset neutral
python validate.py
python check_reuse.py
python check_fridge.py
```

The builder reads [source](source/) and writes the generated kitchen layers and shared material library. The checks cover asset resolution, camera parameters, lighting groups, material bindings, the original work surfaces, cross-scene reuse and door clearance. The [reports](previews/) include [USD validation](previews/validation.json), [cross-scene reuse](previews/reuse_report.json) and [measured door travel](previews/fridge_physics.json).

## Sources and credits

See [asset provenance](REFERENCES.md) for the benchmark sources, design references and CC0 Poly Haven textures. The [backdrop prompt](CITY_PROMPT.md) documents the generated city image. The original reference photographs and NVIDIA software are excluded from the repository.

## License

The code and documentation use the [MIT License](LICENSES/MIT.txt). Original scene assets are dedicated under [CC0 1.0](LICENSES/CC0-1.0.txt). See [license scope](LICENSE.md) for third-party materials.
