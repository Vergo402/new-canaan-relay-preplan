# New Canaan build notes

Files: src/calculator.html (fork, v0.36), fetch_data.py, data/hydrants.json (283 NC + 27 DRY), data/boundary.geojson (id NC), build.py (calls ../build.py unchanged with an empty town file), test_ui.py (218 checks), dist/Relay Pumping Pre-plan - New Canaan.html.
Diff vs src/calculator.html: see the scratchpad file nc-src.diff (+75 / -82 lines). The `core` script has the same hydraulics and card code functions as the Westchester page. It adds the driveway code: `drivewayLine`, the `DRIVE_*` constants, and the `maxFt` far-check. Only `test_ui.py` covers that code.

## Decisions
- build.py: ../build.py runs unchanged through runpy. An empty temp town file skips the Greenburgh merge. A non-default --hydrants path skips its default asserts.
- District: removed the DISTRICT row and select. The town feature is read once from district-data. settings.district is gone from DEFAULTS, need(), Clear, renderFold and syncInputs. applyDistrict(fit) keeps its name and still rebuilds the layer control.
- Legend: a 4-line Leaflet control (top left, under zoom) plus 3 CSS lines. It is hidden on print with the other controls, so the card does not change.
- Hydrant count text sits in the Route section (#distCount, under the two route buttons, as in the mockup). It counts by code over all records, not by polygon test.
- Address: street-type map is STREET/ROAD/LANE/LN/DRIVE/AVENUE/COURT/PLACE/CIR/HWY. The live data uses ST, RD, LA, DR, AVE, CT, PL, CIRCLE, HIGHWAY, TERRACE, RIDGE. Only the first 1,000 of 7,555 parcels could be sampled (the layer has no pagination), so the map is data-checked, not complete. A bare trailing "CT" with no comma is read as Court, not Connecticut. The service rejects resultRecordCount ("Pagination is not supported"), so the query has no count limit; the LIKE prefix keeps it small.
- Ring mean drops the closing vertex (it repeats the first), so it is a true vertex mean.
- Added one renderFold() call after a found address. Before, the address row stayed "Enter address" until the next render (same in the Westchester page).
- Plan file: loadPlan now refuses any file whose app is not 'nc-relay-calculator'. The Westchester page had no app check, only a points check, so this line is new.
- Snap: nearestHydrant got an optional `dry` argument. The pixel limit (16 px) from the original still applies, so at zoom 18 the snap reaches about 31 ft, not 75 ft (same as the hydrant snap today).
- Auto draw for Hydrant filters DRY in the caller. Core is untouched.
- Contours: ExportLayer, show:40,41, minZoom 17. Buildings: show:1, minZoom 15.

## Not done or not verified
- No live browser run against the real Tighe & Bond servers: all map, parcel and road requests are mocked. Only the data download (fetch_data.py) and the parcel/road query shapes were checked live with curl.
- Export tiles at tileSize 512 and the layer ids 40, 41, 1 were taken from the task text, not re-checked in a render.
- Status text for a reverse-lay snap on a Draft site is unchanged (the reverse lay has no source status in the original).
- Mockup shows the count line without the 2005 sentence. The build follows the task text and adds it.
- The old Westchester tests/test_ui.py is not run on this copy.
- npm test at the repo root passed, dist SHA-256 equals the recorded value, git status --short printed nothing.

## Test output tail
PASS dry hydrant draws as a blue square  -> ['rgb(31, 95, 168)', '11px', '11px']
PASS a Westchester plan file is refused  -> The page could not open that file. This file is not a relay plan.
PASS a New Canaan plan file opens and the page keeps working  -> Plan opened. It has no route.
PASS storage keys start with nc-  -> ['nc-relay-defaults-v1']
PASS no unmocked request  -> []
PASS no console error in any page  -> []

ALL PASS

## Review by the main session, 2026-11-28
- Fixed: a trailing comment had swallowed `why = o.why;` in roadDraft, so every failed auto draw said "the road data did not answer".
- Fixed: contours minZoom 17 -> 18. The town draws contours only closer than 1:2400. Checked with a live export.
- Added street type words AV, TER, TERR, RDG. All suffix words were counted on the full parcel layer: ST, RD, LA, DR, AVE, CT, PL, CIRCLE, TERRACE, RIDGE, HIGHWAY, WAY, HILL.
- Live run in Chrome against the town servers: address search, hydrant auto draw, layers, legend, and count line work with no console error.
- Data limit, not fixed: about 45 side roads (2.3% of road length) do not share a point with the main road network in layer 29. An auto draw from or to those roads fails and the page says to draw manually. Example: Louises Lane, dry hydrant dh-7.
- Data limit, not fixed: 17 of 27 dry hydrants and 30 of 283 hydrants are more than 150 ft from a road line. The auto draw does not use them (the same 150 ft rule as the Westchester page). A manual route still snaps to them.
- The dry hydrant auto draw passed only in the mocked test. No live case passed, because the live cases tried hit the two limits above.
- Build: `python3 new-canaan/build.py`. Test: `.venv/bin/python new-canaan/test_ui.py` (218 checks). Data: `python3 new-canaan/fetch_data.py`.

## Road join prototype, 2026-11-28 (REPLACED: version 1 at 65 ft. Its numbers are not valid. See the next two sections.)
- Proposed fix: `proto/join-proto.js`, `joinBreaks(roads, 65)`, called on the roads before `RelayCore.draftRoute`. Core stays the same.
- Rule: a road piece that shares no point with the biggest road network in the search box is joined once, at its end nearest to that network, if the gap is 65 ft or less.
- Run on 40 roads with breaks plus dh-7 (`proto/proto-res.json`): 18 addresses go from no route to a route; 3 routes change (Siwanoy Lane, Glen Drive, Down River Road; all three checked on the map and correct, each now uses a closer hydrant); 5 stay the same; 15 still have no route because no hydrant is in 1 mile by road, or the 4 large gaps stay open.
- Before and after maps: `join-examples.html`, `mockups/join-example-1.png` to `-5.png`.

## Road join test, 2026-11-28 (Alex asked for a test of each issue before a decision)
- `proto/test_joins.py`: one case for each of the 44 road breaks and 6 cut-off hydrants, on live town data, in the built page. The source sits on the road 300 ft past the break, so hydrant coverage does not affect the test.
- Version 1 of the join (box-based) failed 18 of 50: a search box cuts the road network, so its "biggest network" is not the real one. Version 2 (`proto/join-proto.js`) joins loose road line ends, does not depend on the box, and never joins a parkway (Merritt Parkway has a median).
- Version 2 at 65 ft: 50 of 50 PASS, but the town-wide check found one false join: Husted Lane to Heritage Hill Road, 63.7 ft across a lawn and trees (the test route there was 121 ft, a false shortcut).
- Version 2 at 50 ft: 50 of 50 PASS (`proto/test_joins_50ft.txt`). Hillsey Road (62.1 ft) stays open. The 4 real gaps over 100 ft stay open.
- Town-wide at 50 ft the fix makes 117 joins: 58 under 3 ft (a road end on another road line), 59 over 3 ft. All 59 checked by eye on the map (`mockups/join-check-sheet-*.png`). 56 are cul-de-sac loops or T junctions inside the paved area. Doubtful: Whitney Avenue to Leslie Lane (34.8 ft), Bowery Road at the Pound Ridge line (61.9 ft at 65; dropped at 50).
- Not checked by eye: the 58 joins under 3 ft.

## Road join, final rule after the test, 2026-11-28
- Rule (version 2, `proto/join-proto.js`): join a loose road line end (no other line uses it; the start of a closed loop counts) to the nearest other road line within 50 ft. Never a parkway. Only an end inside the search box.
- Box guard: a simulation of 2,938 search boxes across the town found 21 false joins at box edges (for example Locust Avenue to Heritage Hill Road, 49.7 ft, in the town centre) before the guard, 0 after.
- Whitney Avenue to Leslie Lane (34.8 ft): checked on the 2023 state aerial and the 2019 town aerial. The join is inside the paved intersection. Correct.
- Tests at 50 ft with the guard: 50 of 50 PASS (`proto/test_joins_50ft.txt`). 39 of 44 breaks and 6 of 6 cut-off hydrants fixed. Hillsey Road (62.1 ft) and the 4 gaps over 100 ft stay open.
- Address run at 50 ft with the guard (`proto/run-proto-50ft.txt`, 41 addresses): 18 fixed, 3 changed to a closer hydrant (checked on the map), 5 the same, 15 still no route (no hydrant in 1 mile by road, or a real gap).
- Five examples redrawn with the final rule: `join-examples.html`, `mockups/join-example-1.png` to `-5.png`.

## Road join added to the page, 2026-11-28 (Alex: "Yes, add at 50 ft")
- `src/calculator.html`: `joinBreaks` and `JOIN_FT = 50` in the app script, called in `roadDraft` after `roadsIn`. The core script is unchanged.
- Found while testing: a closed loop's end was joined twice (two lines at one point). Fixed: each end joins once. `proto/join-proto.js` is now a copy of the page function.
- `test_ui.py`: 7 new road join checks (30 ft and 49 ft join, 60 ft does not, a parkway does not, one shared join point, the search box guard, a closed loop). 45 of 45 PASS.
- `proto/test_joins.py` on the final code, live data: 50 of 50 PASS. Search box simulation: 0 false joins.
- Live page run: 8 Husted La, 98 Dogwood La, 25 Shady La, and dry hydrant dh-7 at 34 Louises La all give an auto route now. No console error.
- Westchester build SHA-256 unchanged, `npm test` passes, Git is clean.

## Driveway line added to the page, v0.27, 2026-11-28 (Alex approved the plan and the mockup `mockups/driveway-mock-2-with-driveway.png`)
- Address point: the address search asks for the building outlines on the lot (planimetric layer 17, POST, `OBJECTID` only). The point is the middle of the largest building whose middle is in the lot. No building or no answer in 8 s: the lot middle, as before.
- Driveway line: `RelayCore.drivewayLine(addr, paths, feats)` in the core script. It paints the driveway and parking lot outlines (layer 18) on a 4 ft grid and finds the path from the building to a road line. The page does not request road pavement.
- Limits: the line is tried when the building is 100 to 1,500 ft from a road line (`SHORT_DRIVE_FT`, `DRIVE_MAX_FT`; the upper limit keeps the grid small, so the page cannot freeze). No line: the page works as in v0.26, with the same texts and the 500 ft rule.
- With a line, the 500 ft rule does not apply. The road route ends at the driveway entry, not at the nearest road point.
- Alex, 2026-11-28: the driveway counts toward the 1 mile draft limit. `draftRoute` has the option `o.maxFt`; the page gives it 5,280 ft minus the driveway length. The "far" text then says "by road and driveway".
- Not added (Alex did not approve them): a note that the driveway needs a check on site, and a note that the A marker is on the largest building.
- Open item: the water source end has no driveway line (a pond or a dry hydrant far from a road).
- Tests: `test_ui.py` 62 of 62 PASS (17 new). `proto/compare_js.py`: Python and JavaScript agree on 60 lots (57 lines each, largest length difference 2 ft, slowest JavaScript call 41 ms on this Mac).
- Live run, 54 Rocky Brook Rd (`proto/live_driveway_check.py`): route with a 919 ft driveway, 1,800 ft of hose, 6 s to the result. A source 6,700 ft away by road and driveway is refused. Card and phone width checked by screenshot (`mockups/driveway-built-1-desktop.png`, `-2-card.png`, `-3-phone.png`). A plan file saved and opened gives the same 18 points.
- Not checked: the speed on a real phone, and each of the 57 lines by eye.
- Westchester build SHA-256 unchanged, `npm test` passes, Git is clean.

## Ready-made town tiles for the street map and the aerial photo, v0.28, 2026-11-28 (Alex: "Yes, build it")
- Problem (Alex): the town street map was almost too slow to use. Cause, measured: the page asked the server to draw each map image new (`/export`). The "Street Pavement" layer costs about 1 s for each image at zoom 17 and closer, so one screen took 4 to 5 s. The browser did not keep the images.
- Fix: `TownTiles` in the app script of `src/calculator.html`. It uses the ready-made tiles of the town server (`/tile/level/row/column`): about 0.1 s for each tile, and the browser keeps a tile for one day.
- The town tile grid is not the standard web grid. Origin (-20037700, 30241100) in web mercator metres, 256 px tiles, 11 levels with the pixel sizes in the source. The layer picks the coarsest level that is not stretched more than 1.35 times and places each tile itself.
- Fallback: when no tile of a view loads, the layer changes to the export images of v0.27.
- Old tiles stay on the map until the tiles of the new view are complete.
- Prototype test (`proto/tile-proto.html`, `proto/tile_proto_test.py`): 27 views against the export picture. 26 with no shift, 1 with 1 px (aerial, zoom 20). Street map at zoom 17 to 20: 2.5 to 5.0 s before, 0.1 to 0.4 s with tiles.
- Live check of the built page (`proto/live_tile_check.py`): zoom 11 to 21, aerial, a drag, the card, the printed card (PDF), and a phone width all show tiles. 0 export requests for the two base maps. No console error.
- Known limits: the tiles were made at an earlier time than the live map and the server gives no date; a small number of sidewalk areas have a different grey. Tiles outside the tile area give a 404 answer, which is normal. The contour and building overlays still use export images.
- Not checked: a real phone, and the pinch zoom.
- `test_ui.py`: 65 of 65 PASS (the export check became a tile check; 3 new checks, one for the fallback).

## Four fixes from the adversarial review, v0.29, 2026-11-29 (Alex approved the plan)

- The review report is a private page: https://claude.ai/artifact/JRnTugokrY7S31cm29eUsh . It covers this page and the Westchester page. The same four fixes are in the Westchester page, v0.28.
- C1: the page never shows a result for a route that it does not belong to. While the page reads ground heights, and after a failed read, the result, the engine markers, and the profile do not show. Make card is disabled. A failed read shows "No result for this route" and a Try again button.
- H1: the card prints each caution in its flow block, in black: a downhill run above the hose limit, a section longer than the hose on one engine, and relays moved by hand. The function `cautions` gives the text to the planner and to the card.
- H3: Clear also removes the plan name and the notes.
- M1: the engine markers do not drag on the card preview.
- Wording (Alex, 2026-11-29): a PDP is the minimum for the flow. A higher pressure is acceptable when each intake stays at 20 PSI or more. The rules list says this. The card footer says "Each PDP is a minimum." The hydraulic rules did not change.
- Card footer (Alex, 2026-11-29, "reduce the rules in the bottom"): the footer holds the settings and the safety text only, about 2 lines. The friction and climb rules, the lay explanation, and the hydrant source (survey 2005) are not on the card. The Settings view keeps them.
- Notes box (Alex, 2026-11-29): when a card is too long with the map at 1.8 inch, the Notes box loses its 0.45 inch minimum height. A card that fits keeps the box for handwriting.
- Limit: a card with two caution lines in all three flow blocks is still about 31 px (0.3 inch) too long for one page. A card with cautions in one block stays on one page.
- `test_ui.py`: 79 of 79 PASS (14 new checks). Built results: `mockups/v0.29-card-caution-built.png`, `mockups/v0.29-card-cautions-all-blocks-built.png`.
- Not checked: a live run, a real phone, and a paper print.
- The review items that stay open are in the Westchester repo, `docs/handoff-2026-11-24.md`.

## v0.29 backup address search (Alex, 2026-11-29)

- Cause: the town lot list (`NewCanaanDynamic/MapServer/0`) has no record for some addresses. 35 Millport Ave is a building in a complex that the town files as 57 Millport Ave. Canaan Close is not in the lot list or in the road layer.
- Fix: with no town match, `esriFind(text)` asks the Esri world address finder (`geocode.arcgis.com`, `findAddressCandidates`, no key). Only the typed text goes out, plus ", New Canaan, CT".
- An answer is used only with a score of 90 or more, an exact address point (`PointAddress` or `Subaddress`), and a point inside the town line. The status says that the pin is approximate.
- A guess along a street (`StreetAddress`) is refused: Esri put 29 Canaan Close 3,925 ft from the real place, with a score of 100.
- `COMPLEX` is a list of street names that the town data does not have, each with its town lot. One entry: Canaan Close is the lot `289 NEW NORWALK RD #MAIN` (Alex gave the place, 2026-11-29). The pin goes on the largest building of that lot, and the status says so.
- The backup point gets no building snap, because no lot shape comes with it.
- Risk: the Esri terms for use with no account are not clear. If Esri stops the answers, the page gives the old "No match" status.
- `test_ui.py`: 7 new checks. 72 of 72 PASS.
- Joined with the four review fixes on 2026-11-29 (macOS, Google Chrome): `test_ui.py` 86 of 86 PASS.

## v0.30 plan file check (review item M4, Alex, 2026-11-29)

- Cause: `loadPlan` copied the values from a plan file into the page with no check.
- Fix: the same change as the Westchester page v0.29. `loadPlan` checks each setting, the lay, the source type, and each relay position. A value that is not valid is not used, and the status line names it in red.
- `test_ui.py`: 5 new checks. 91 of 91 PASS on macOS with Google Chrome.
- Details are in the Westchester repo, `docs/handoff-2026-11-24.md`.

## v0.31 port of the Westchester v0.30 and v0.31 (2026-12-02)
- Ported: the "What is new" list (seen mark key `nc-relay-seen-<version>`), optional engine pump capacity, automatic engine count with pump data, add and remove of a relay engine, the caution count line, the phone card rules (`screen`), the status line below the header, "2. Water Supply", "Pre-Plan Name", the 104 px label column, and the rules list additions.
- Not ported: the "Fire District" label and the district hint (this page has no district row). The list of updates holds v0.31, v0.30, and v0.29 only. The Westchester sections about water mains do not apply.
- The `core` script is the Westchester v0.31 core plus the New Canaan driveway line code, the `maxFt` option of `draftRoute`, and the `drivewayLine` and `DRIVE_MAX_FT` exports. The pump functions are the same.
- `test_ui.py`: 192 of 192 PASS. `node ../tests/test_core.js` on the built page: 90 of 90 PASS.

## v0.32 port of the Westchester v0.32 (2026-12-02)
- Ported from the Westchester commit `e6aac3e` (Alex asked for it): the "Nothing is saved online" popup, its two buttons, and the leave guard. The text is the same, except the subtitle "Relay Pumping Pre-plan &middot; New Canaan".
- The "never show" mark is `nc-relay-nocloud-off`. The list of updates opens after the warning closes.
- `test_ui.py`: 9 new checks, from the Westchester v0.32 checks. `SEEN`, the v0.30 pages, the header text, and the storage key list changed. 201 of 201 PASS. The `core` script did not change.
- SHA-256 of the build: `3d755b8b1932e188aba79319387542fd4613b64e35a302a079bba406f174474c`.
- Not done: no real phone check.

## v0.33 port of the Westchester v0.33 (2026-12-02)
- Ported from the Westchester commit `05705d5` (Alex asked for it): a QR code on each card. It holds the live page address `https://vergo402.github.io/new-canaan-relay-preplan/#p=` and the plan with no notes. A link above 660 characters prints no code.
- Link format: the same as Westchester (format 1, 19 fields). This plan has no district setting, so that field stays empty. A page opened with `#p=` gets the app name `nc-relay-calculator` added, because `loadPlan` here refuses a file with another app name.
- The build uses `../build.py`, which puts `qrcode-generator` from `../node_modules` into the `/*QR_JS*/` marker. The source has that marker now.
- `test_ui.py`: 10 new checks (QR size and place, QR text, one page in print, open from a link, status, leave guard, a bad code, too many points). The v0.29 Notes check reads the computed minimum height. The version texts changed. 211 of 211 PASS.
- `node ../tests/test_core.js` on the built page: 100 of 100 PASS (the 10 new checks are the card code checks).
- SHA-256 of the build: `70adc44d5eeab4f9de7e922dd090e9872f66056cae8efa9854052f351d480dc6`.
- Not done: no scan with a real phone, and no live run on the published page.

## v0.34 port of the Westchester v0.34 (2026-12-02)
- Ported from the Westchester commit `b0b1412` (Alex asked for it): on the card, each engine box has the colour of its map marker, a 2 px outline and a 17% fill. The source is blue, a relay is amber, and the attack engine is red. The text and the hose marks stay black.
- The box padding is 3 px and the row spacing is smaller, so the card is not higher than in v0.33.
- `test_ui.py`: 2 new checks (the three outline colours, a fill on each box). The version texts changed. 213 of 213 PASS.
- The user guide shows the box colours and says pilot v0.34.
- SHA-256 of the build: `547adc9bea8a2540aebf59333a719592d43ec58d4bb4dd87a47cf75994f07e3b`.
- Not done: no print or photocopy check on paper.

## v0.35 port of the Westchester v0.35 (2026-12-02)
- Ported four fixes: (1) `RelayCore.roundPts` rounds the route points to 6 decimals before the ground height samples, so a scanned card gives the same result as the page. (2) In drawing mode a route change hides the old result until Finish (`routeChanged`, a stale guard in `recalc`). (3) A click on the route in the card preview does not add a point. (4) A slow address search cannot replace a newer one.
- The address handler here has more awaits than the Westchester one. It now returns when `token !== geoToken` after the first parcel query, after the Esri backup, and after the building point, and first in its catch. Clear and `loadPlan` add `geoToken++`.
- The driveway code does not change `state.points` in drawing mode, and it does not call `densify`. No other change was necessary.
- `test_ui.py`: 4 new checks (stale text, Finish, card preview click, slow address reply) and one no-page-errors check. The version texts changed. No old check needed a change. 218 of 218 PASS.
- The user guide says pilot v0.35. Its PDF is printed again (2 pages).
- Not done: no print or phone check.
- SHA-256 of the build: `b6759344d97cc04813864b23d8e94d3eef18c219d5356c8cc4198fe0504e8c2b`.

## v0.36 port of the Westchester v0.36 (2026-12-03)
- Each fix was made in both pages in one session, then checked by a different reviewer.
- Ported: a plan file or card code with a bad route point or more than 400 points is refused; the card preview shows the default cursor on the route line and the engine markers; the built page holds the licence texts of Leaflet and `qrcode-generator` (from `../build.py`); a report sends `page`, "Relay Pumping Pre-plan · New Canaan" and the version; the hydrants and the dry hydrant marks are in the pane `hydrants`, above the lines and below the S, R, and A markers.
- Added on 2026-12-04 (Alex asked for it): the card diagram has the v0.33 spacing again, and each colour box is only as wide as its text. The side padding gets smaller on a narrow column.
- Not ported: the pipe size label pane. This page has no water mains.
- `test_ui.py`: 19 new checks. The version texts changed. 237 of 237 PASS.
- The user guide says pilot v0.36. Its PDF is printed again (2 pages).
- SHA-256 of the build: `be1690126cb721d47f2827d6ea8cb3fce20177cae4e794d10cab9959b124422b`.
- Pushed on 2026-12-04 (Alex asked for it). The live page shows v0.36 and has the SHA-256 of the local build.
- Not done: no print or phone check. The helper that prints the page name was published on 2026-12-04. No real report is sent yet.

## v0.37, 2026-12-04: hose in whole 100 ft lengths (port from the Westchester page)
- Alex asked for the push to both pages. The change is the Westchester commit `a6bfcc9`. The rule and the decisions are in `../CLAUDE.md`.
- Ported: the `core` math for whole 100 ft hose lengths (`ceil100`, `hose100`, `sec`, `reach`, `evaluate`, `solve`), "at N ft" as the sum of the "Lays" numbers, the "hose to lay" totals, the slack help text, the rule in the Settings list, the FL line in the grey flow cell of the card, and the news section.
- The `core` script has the same 83 different lines from the Westchester page as in v0.36.
- `test_ui.py`: 8 checks have new expected values, each with its reason. 1 new check for the pump limit of the source engine. 238 of 238 PASS.
- The user guide says pilot v0.37. Its PDF is printed again.
- SHA-256 of the build: `6c29604935991cfb70897ae02c8e3f63d0ef82467455a7cebc06bc38b6fd8195`.
- Not done: no print or phone check. No field check.

## v1.0, 2026-12-04: version label only
- Alex: "commit and push to WC/NC. Label this version 1.0". The version after v0.37 is v1.0. No v0.38 exists.
- The Westchester change (water mains from zoom 14, Yonkers source removed, commit `2decd80`) does not apply here. This page has no water main layer.
- Changed: the header version, one section in "What is new", the readme, and the user guide (PDF printed again). The header still says "Pilot".
- `test_ui.py`: the header check and the seen key check name v1.0. The version order check now compares the major number and the minor number. 238 of 238 PASS.
- SHA-256 of the build: `cd4bca83f4c0faeb1d9257b08ecff996ed236901522af70f57d0cf92dd369188`.
- Not done: no print or phone check. No field check.
