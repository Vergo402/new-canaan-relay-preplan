# Relay Pumping Pre-plan, New Canaan

This tool is an aid to plan a long supply hose lay with relay engines in New Canaan, Connecticut. It is pilot v0.36. No field check is done yet.

It is a copy of the Relay Pumping Pre-plan page for Westchester County, New York: https://github.com/Vergo402/relay-pumping-preplan

Live page: https://vergo402.github.io/new-canaan-relay-preplan/

## Use the page

1. Open the live page in a current browser. No install and no account are necessary.
2. Keep an internet connection. The page reads the map, the roads, the driveways, and the ground heights live.

To keep a copy on a device, download `dist/Relay Pumping Pre-plan - New Canaan.html` and open that file.

`.github/workflows/pages.yml` publishes the built page in `dist/` after each push to main. Build the page before a push.

The page is a planning aid only. Verify each plan on site. The pump operator sets pressures from the gauges on scene.

## What is different from the Westchester page

- One town, with no district step.
- Dry hydrants show on the map. A water source can snap to one.
- A side road that stops less than 50 ft from the next road is joined for the auto route.
- The auto route follows the mapped driveway when the building is 100 to 1,500 ft from a road.
- The street map and the aerial photo use the ready-made town tiles.

## Files

| Path | Content |
|---|---|
| `src/calculator.html` | The page source. |
| `data/` | The town line and the hydrant list (283 hydrants, 27 dry hydrants). |
| `dist/` | The built page. |
| `test_ui.py` | The page test, 236 checks. |
| `NOTES-build.md` | The build notes: each decision, test, and limit. |
| `proto/` | Prototypes and test data for each feature. |
| `mockups/` | Screenshots of each test and each accepted design. |

## Build

This folder does not build alone. `build.py` runs the `build.py` of the Westchester repo and uses its Leaflet map library. Put this folder in the Westchester repo folder with the name `new-canaan`, then run `python3 build.py`.

## Data

The map data comes from the Town of New Canaan GIS, hosted by Tighe & Bond. The town gives the data "as is" and does not guarantee that it is accurate, correct, or complete. The data is not a land survey. The hydrant survey is from 2005. Ground heights come from USGS 3DEP LiDAR.

This repo holds no owner names. The page does not read the owner fields of the parcel data.
