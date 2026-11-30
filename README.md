# TCD Sense Map — local development

## Run the existing public map locally

The frontend is in `acsense-tcd/`. Its original starter README omits the
Supabase configuration needed to load the map. For a local frontend using the
same live public data as https://tcdsensemap.ie/, run from this directory:

```sh
# The project declares Node 20.17+ (20.x) and npm 10.8.3+ (10.x).
cd acsense-tcd
npm ci
cd ..
node scripts/configure-public-map.mjs
npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:3000/. Internet access is required.
The setup script retrieves only the public Supabase URL and anonymous browser
key exposed by the hosted page and writes them to the ignored
`acsense-tcd/.env`. It preserves unrelated environment settings. It makes no
remote changes. Restart Nuxt after changing this file.

With the server running, verify the public data and main assets:

```sh
node scripts/check-public-map.mjs
```

The check reads published buildings and spaces, overlays, space styles,
flyovers, and welcome settings; checks the referenced overlay/style assets;
validates PMTiles range access; and checks the local homepage response. It does
not replace visual browser testing or check every gallery image/floorplan.

## Where the assets come from

| Content | Source |
| --- | --- |
| Buildings, spaces, overlays, categories, welcome text | Public Supabase tables, configured through `NUXT_SUPABASE_URL` and `NUXT_SUPABASE_KEY` |
| Campus artwork, category icons, photos, floorplans | URLs in the table records, generally public Supabase Storage |
| Geographic basemap | `https://acsense-assets.fra1.cdn.digitaloceanspaces.com/basemap.pmtiles`, currently hardcoded in `OverworldMap.client.vue` |
| Interface icons and other bundled images | `acsense-tcd/public/` |

This mode runs the frontend locally but keeps data and media hosted. It follows
changes to the live public data; it is not an offline snapshot. The anonymous
key is intended for public reads. No service-role key or administrator login
is needed to view the map.

## Before adding editable routes and stops

Use a separate local/development data store for new data and administrative
editing. Do not configure a production service-role key for development.
The repository contains Supabase migrations and sample seed data, but those
are not a current production export and are not required for the public-data
mode above. An independent replica needs public table snapshots, the referenced
Storage files, a basemap copy or reachable tile source, and rewritten asset URLs.
The existing `sbstart` command also resets its target local database and refers
to `.js` seed scripts although the checked-in files are `.ts`; it should be
reviewed before using that separate setup path.

## Verification on 2026-11-18

The local homepage returned HTTP 200 and rendered the welcome content. Public
reads returned 90 buildings, 80 spaces, 2 overlays, 7 space styles, 4 flyovers,
and 1 welcome setting. All 10 overlay/style URLs were reachable, and the
basemap returned a valid PMTiles header with HTTP 206 range support. The
installed dependencies ran under Node 22.23.1/npm 10.9.8; a fresh installation
should use the project's declared versions above. Rendered visual parity was
not checked because no browser was available in the verification environment.

## Recorded path surface layer

Surface roughness appears only on a recommended wheelchair route. Draw a route
by selecting two places or dragging a line; its measured sections use the
continuous green → yellow → red scale and unmeasured sections are grey.
Hover or tap for smooth, slight, severe, or unknown. There is no map-wide
surface layer or surface-layer toggle. Route selection minimises unknown-surface
distance first, then severe measured-surface distance, then smoothness-weighted
length. A measured detour is preferred over an unknown shortcut. Campus endpoints within
3 metres of a measured path prefer that path when the connection is walkable,
preventing small drawing offsets from selecting parallel unknown cells. Snapping
does not cross obstacles or assign measurements to unrecorded cells.

The complete filtered `2026-11-01` directory is copied unchanged into
`data/collected/filtered/`. Originals in `sensor-data-collection` are retained.
Only derived geometry and surface measurements are served to browsers; the
full sensor documents, device identifiers and credentials are not placed in
`public/`. The copied download/filter/quality tools live in
`utils/data_collection/`; the original source repository is not required to run
them. The two empty post-processing placeholder files are retained as copied.

### Surface calculation

1. Match acceleration to consecutive GPS fixes within the same device/session,
   preserving integer nanosecond timestamps. Use the half-open interval
   `[GPS start, GPS end)` so samples are not counted twice.
2. For each usable GPS interval, calculate RMS gravity-free acceleration
   magnitude: `sqrt(mean(x² + y² + z²))`. Gravity is already excluded by the
   recording device. This is the segment's surface roughness measurement.
3. Calculate the population mean and standard deviation of those measurements
   over **all usable segments in every loaded date/session**. Calculate
   `z = (segment RMS − dataset mean) / dataset standard deviation`. A constant
   dataset receives z = 0. This is a global scale, not a per-session scale.
4. Interpolate RGB continuously between green `#1a9850` at z = −1,
   yellow `#ffff00` at z = 0, and red `#d73027` at z = +1. Clamp colours beyond
   those anchors; retain the actual z-score in the popup. These are relative
   standard-deviation anchors, not calibrated wheelchair-access thresholds.

Measured roughness is calculated only for valid GPS intervals up to 3 seconds,
apparent speeds up to 15 m/s, and movement of at least 0.1 m. Each measured
interval needs at least 80% of the expected 100 Hz accelerometer samples and no
accelerometer gap longer than 250 ms. Samples already marked uncertain are
excluded. These checks affect the measurements used in the global z-score;
they do not create holes in the displayed route. Missing scores remain null and
are displayed in grey as unknown; no values are inferred from nearby measurements. The provided copy has no uncertainty flags; optional quality annotation
changes the working copy.

Each recording is exported as one continuous GeoJSON LineString with a z-score
per vertex. Separate recording sessions are never joined. The renderer uses
touching colour strokes along that geometry to display the continuous gradient.
Hover/tap labels are `smooth` for z < −0.5, `slight` for −0.5 ≤ z < 0.5, and
`severe` for z ≥ 0.5 (the nearest green/yellow/red anchor).
Bike speed, mounting and riding behaviour can also affect vibration. The UI
uses the requested accessibility label while explaining what the measurements
represent.

### Generate or update paths

Python 3.10+ is needed for local path generation (standard library only).
`npm run dev` from this directory or the frontend directory regenerates the
GeoJSON before starting Nuxt. Frontend `build` and `generate` also regenerate it.
Production startup serves the built asset without Python or cloud credentials.
To rebuild explicitly after changing data:

```sh
npm run data:paths
npm run test:data
```

Output: `acsense-tcd/public/data/surface-paths.geojson`, including dataset
statistics, source checksums, and processing parameters. Refresh the browser
after regenerating while Nuxt is running. The supplied dataset uses 380 measured roughness intervals and generates one
continuous path with unmeasured connections marked unknown.

Downloading is an explicit operation, never performed by app startup. To fetch
another date, from the repository root:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-data.txt
.venv/bin/python utils/data_collection/download_raw_data.py \
  --date 2026-11-01 --timezone Europe/Dublin \
  --credentials /absolute/path/to/service-account.json
.venv/bin/python utils/data_collection/filter_data.py --date 2026-11-01
# Optional quality annotation; changes only this repository's filtered copy:
.venv/bin/python utils/data_collection/post_processing/flag_uncertain.py --date 2026-11-01
npm run data:paths
```

The downloader defaults to the existing `cycling-data-collection` bucket and
can instead use `SELF_COLLECTED_STORAGE_BUCKET_CRED` in the root `.env`.
Use `--overwrite` with the filter command only when intentionally replacing
an existing filtered day (including its annotations). No service-account file
has been copied into this repository. Raw downloads and Python environments
are ignored by Git; the filtered example and derived map asset are included.


### Pedestrian alignment and unknown surfaces

`data/map/` contains a snapshot of the hosted campus SVG, public building
geometry, source bounds/checksums, and a compressed pedestrian grid. The light
SVG's `#fff0ad` pedestrian fill corresponds to the pedestrian area in the dark
map too. The grid excludes other colours and building polygons (preserving
courtyard holes), adds approximately 1 metre of edge clearance, and keeps the
connected main-campus pedestrian area. Projection uses the same Web Mercator
bounds as Leaflet's image overlay.

GPS fixes outside that area snap to its nearest grid cell. Connections use a
straight line only when entirely walkable; otherwise A* routes around obstacles,
with no diagonal corner cutting. Line-of-sight simplification also checks the
pedestrian mask. This connects missing sections without drawing through buildings.
Campus routing scores are populated only in cells traversed by measured intervals.
All five configured entrances connect the street network to the campus path grid.
These explicit gate connections are retained even where the SVG path-fill mask
omits an entrance passage. Their surface roughness remains unknown.
The supplied recording has 151 off-path fixes corrected, a maximum adjustment of
13.36 metres, and 110 connections requiring detours. Every output edge is checked
against the mask in the regression test. The route is an estimate based on the
map artwork, not a surveyed route or independently verified access assessment.

Normal startup uses the committed grid with the Python standard library and
makes no network calls. The snapshot currently covers main campus only; new
recordings outside its bounds fail explicitly instead of snapping to a distant
campus location. To update the map snapshot, replace `campus.svg`,
`buildings.geojson`, and `source.json` together, then rebuild the grid and paths:

```sh
# Optional maintenance dependencies, not required for app startup:
# ImageMagick's convert executable, plus Python Pillow, numpy and scipy
python3 utils/data_collection/prepare_pedestrian_grid.py
npm run data:paths
npm run test:data
node --test tests/surface_paths.test.mjs
```

The frontend regression tests check gradient continuity and hover-label boundaries.
Python tests cover missing measurements, global normalization, obstacle routing, and
all edges of the actual continuous recording.

## Live transport departure boards

Stop popups show the next three reported departures as route, destination and
minutes remaining, with the stop name and a Dublin clock beneath. Hovering a stop for one second opens its departure popup without a separate
stop-name tooltip; clicking also opens it. Open boards refresh every minute. Cancelled, skipped, expired and untimed updates are excluded;
missing live coverage is explicitly shown.

NTA TripUpdates mostly supplies delays. The server joins exact trip IDs and stop
sequences to scheduled times and the trip service date. The timetable is loaded
as a Nitro server asset, avoiding a large compiled JavaScript bundle.

Keep the index current using the official timetable for realtime operators:
https://www.transportforireland.ie/transitData/Data/GTFS_Realtime.zip
Extract the download outside the repository and run:

```sh
python3 utils/gtfs_api/build_stops.py --input-dir /path/to/extracted/gtfs
node --test tests/transport.test.mjs
python3 -m unittest discover -s tests -p test_transport_stops.py
```

Restart Nuxt after replacing the index. The current snapshot was retrieved on
2026-11-20. Credentials remain in the ignored frontend `.env` as `NUXT_GTFS_KEY`.
Static timetable attribution: National Transport Authority, CC BY 4.0.


## Historical transport delays

The live transport popup includes a 28-day average delay per route, direction and
stop, or a dash when no eligible history exists. Cloud aggregation, backfill and
deployment instructions are in [cloud/transport-delays/README.md](cloud/transport-delays/README.md).

### Colour-blind-friendly map option

Open the map's overlay/layers menu and select **Colour-blind-friendly palette**.
The original palette remains the default on each page load; unticking the option
restores it without changing the viewport, visible layers or selected route.

The alternative uses the supplied [David Nichols palette](https://davidmathlogic.com/colorblind/#%23D81B60-%231E88E5-%23FFC107-%23004D40):
magenta `#D81B60`, blue `#1E88E5`, yellow `#FFC107` and dark teal `#004D40`.
Campus SVG artwork uses medium-grey buildings (`#A6A6A6`), light-grey accents
(`#D9D9D9`), dark teal green areas and neutral paths, keeping blue and yellow
reserved for route roughness rather than background features.
Route roughness uses blue (smooth), yellow (slightly rough), magenta (severely
rough) and grey (unknown), with textual labels and a matching legend. Unlike the
default continuous gradient, this mode uses discrete roughness categories.
Space icons retain their pictograms in greyscale and add numbered category badges;
the layer menu and legend use the same numbers. Transport stops retain B/L/R labels.
These additional cues avoid relying on colour alone, as the reference recommends.
Known light/dark campus SVG paints are recoloured; raster overlays and custom SVG
paints outside the campus palette retain their original colours.

Validation: `node --test tests/map_palette.test.mjs tests/surface_paths.test.mjs`
and `node tests/map_palette_render.test.mjs` (requires Chromium).
