"""Rebuild pedestrian mask from the map's SVG and building geometry.

Optional asset-maintenance command; needs ImageMagick, Pillow, numpy, scipy.
Normal app startup reads the committed grid using Python's standard library.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zlib
import math
from PIL import Image, ImageDraw
import numpy as np
from scipy.ndimage import binary_erosion, label

ROOT = Path(__file__).resolve().parents[2] / 'data/map'
WIDTH = 2000
source = json.loads((ROOT / 'source.json').read_text())
with tempfile.TemporaryDirectory() as tmp:
    png = Path(tmp) / 'campus.png'
    subprocess.run(['convert', '-background', 'none', str(ROOT / 'campus.svg'),
                    '-resize', f'{WIDTH}x', str(png)], check=True)
    image = np.array(Image.open(png).convert('RGBA'))
height, width = image.shape[:2]
# Pick the pedestrian fill; exclude antialiased edges, grass, and buildings.
mask = np.all(np.abs(image[:, :, :3].astype(int) - [255, 240, 173]) <= 3, axis=2) & (image[:, :, 3] == 255)
(south, west), (north, east) = ([min(b[i] for b in source['bounds']) for i in range(2)],
                              [max(b[i] for b in source['bounds']) for i in range(2)])
def mercator(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
def pixel(c):
    return ((c[0]-west)/(east-west)*width,
            (mercator(north)-mercator(c[1]))/(mercator(north)-mercator(south))*height)
obstacles = Image.new('1', (width, height))
for feature in json.loads((ROOT / 'buildings.geojson').read_text())['features']:
    geometry = feature['geometry']
    polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
    for polygon in polygons:
        if not polygon or len(polygon[0]) < 3:
            continue
        shape = Image.new('1', (width, height))
        draw = ImageDraw.Draw(shape)
        draw.polygon([pixel(c) for c in polygon[0]], fill=1)
        for hole in polygon[1:]:
            if len(hole) >= 3:
                draw.polygon([pixel(c) for c in hole], fill=0)
        obstacles = Image.fromarray(np.asarray(obstacles) | np.asarray(shape))
mask &= ~np.asarray(obstacles)
# Keep a small clearance from building edges, then retain the connected campus network.
mask = binary_erosion(mask, iterations=2)
components, count = label(mask)
sizes = np.bincount(components.ravel()); sizes[0] = 0
mask = components == sizes.argmax()
raw = mask.astype('uint8').tobytes()
(ROOT / 'pedestrian-grid.bin').write_bytes(zlib.compress(raw, 9))
(ROOT / 'pedestrian-grid.json').write_text(json.dumps({**source, 'width':width, 'height':height,
    'walkableCells':int(mask.sum()), 'clearancePixels':2,
    'svgSha256':hashlib.sha256((ROOT/'campus.svg').read_bytes()).hexdigest(),
    'buildingsSha256':hashlib.sha256((ROOT/'buildings.geojson').read_bytes()).hexdigest()},indent=2)+'\n')
print('Pedestrian cells:', mask.sum(), 'Grid:', width, height)
