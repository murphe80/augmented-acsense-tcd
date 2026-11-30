"""Build offline wheelchair routing and surface-display assets using the standard library."""
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from utils.data_collection.pedestrian_routing import PedestrianGrid
from utils.data_collection.build_surface_paths import distance
ROOT=Path(__file__).resolve().parents[2]
MAP=ROOT/'data/map'
PUBLIC=ROOT/'acsense-tcd/public/data'
OUTPUT=ROOT/'acsense-tcd/server/data/wheelchair-network.json'


def inside(point, polygon):
    x,y=point; result=False
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        if (a[1]>y)!=(b[1]>y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]: result=not result
    return result


def allowed(tags):
    if tags.get('highway') in ('steps','motorway','motorway_link','trunk','trunk_link','construction','proposed','raceway') or tags.get('wheelchair')=='no':return False
    if tags.get('indoor')=='yes' or tags.get('area')=='yes' or tags.get('locked')=='yes':return False
    if tags.get('barrier') in ('wall','fence','stile','turnstile','block','hedge'):return False
    if tags.get('foot') in ('no','private'):return False
    if tags.get('access') in ('no','private') and tags.get('foot') not in ('yes','designated','permissive'):return False
    if tags.get('highway') in ('cycleway','bridleway') and tags.get('foot') not in ('yes','designated','permissive'):return False
    if tags.get('sidewalk')=='no' and tags.get('highway') not in ('footway','path','pedestrian','service','living_street'):return False
    return True


class MeasuredSurface:
    """Only cells traversed by a measured interval have a roughness score."""
    def __init__(self, features, grid):
        self.grid = grid
        samples = {}
        for f in features:
            cs, zs = f['geometry']['coordinates'], f['properties']['zScores']
            for a,b,za,zb in zip(cs,cs[1:],zs,zs[1:]):
                if za is None or zb is None or a == b: continue
                pa,pb = grid.project(a),grid.project(b)
                steps = max(1,math.ceil(math.dist(pa,pb)*4))
                for i in range(steps+1):
                    t=i/steps
                    cell=tuple(round(pa[k]+(pb[k]-pa[k])*t) for k in (0,1))
                    if grid.walkable(cell): samples.setdefault(cell,[]).append(za+(zb-za)*t)
        self.scores={cell:round(sum(values)/len(values),4) for cell,values in samples.items()}

    def score(self,c):
        return self.scores.get(tuple(round(v) for v in self.grid.project(c)))


def clip_to_campus(coords, boundary):
    """Clip every segment, including crossings of concave boundary edges."""
    runs, run = [], []
    cross = lambda a, b: a[0]*b[1]-a[1]*b[0]
    for a, b in zip(coords, coords[1:]):
        delta = [b[i]-a[i] for i in (0,1)]
        cuts = [0., 1.]
        for c, d in zip(boundary, boundary[1:]+boundary[:1]):
            edge = [d[i]-c[i] for i in (0,1)]
            offset = [c[i]-a[i] for i in (0,1)]
            denominator = cross(delta, edge)
            if abs(denominator) < 1e-20: continue
            t, u = cross(offset, edge)/denominator, cross(offset, delta)/denominator
            if 0 < t < 1 and 0 <= u <= 1: cuts.append(t)
        cuts = sorted(set(cuts))
        point = lambda t: [a[i]+delta[i]*t for i in (0,1)]
        for start, end in zip(cuts, cuts[1:]):
            if inside(point((start+end)/2), boundary):
                first, last = point(start), point(end)
                if run and distance(run[-1], first) > 1e-5:
                    runs.append(run); run = []
                if not run: run = [first]
                run.append(last)
            elif run:
                runs.append(run); run = []
    if run: runs.append(run)
    return runs


def feature(coords,field,kind):
    return {'type':'Feature','geometry':{'type':'LineString','coordinates':coords},'properties':{'kind':kind,'approximated':False,'zScores':[field.score(c) for c in coords]}}


def build():
    inputs=[MAP/'walking-streets.json',MAP/'campus-entrances.json',MAP/'pedestrian-grid.bin',MAP/'pedestrian-grid.json',MAP/'pedestrian-centrelines.json',PUBLIC/'surface-paths.geojson',Path(__file__)]
    checksum=hashlib.sha256(b''.join(p.read_bytes() for p in inputs)).hexdigest()
    if OUTPUT.exists() and (PUBLIC/'routing-surfaces.geojson').exists():
        old=json.loads(OUTPUT.read_text())
        if old['version']==checksum:
            print('Wheelchair routing assets are current');return
    grid=PedestrianGrid(MAP);source=json.loads((MAP/'walking-streets.json').read_text());boundary=source['campusBoundary']
    samples=json.loads((PUBLIC/'surface-paths.geojson').read_text())['metadata']['surfaceSamples']
    if not samples:raise ValueError('No measured surface samples')
    measured=json.loads((PUBLIC/'surface-paths.geojson').read_text())['features']
    field=MeasuredSurface(measured,grid)
    # Remove mapped steps / explicitly inaccessible paths from the campus mask.
    blocked=bytearray(grid.cells)
    for way in source['ways']:
        if way['tags'].get('highway')!='steps' and way['tags'].get('wheelchair')!='no':continue
        for a,b in zip(way['nodes'],way['nodes'][1:]):
            na,nb=source['nodes'].get(str(a)),source['nodes'].get(str(b))
            if not na or not nb:continue
            pa,pb=grid.project(na['coordinate']),grid.project(nb['coordinate'])
            steps=max(1,math.ceil(math.dist(pa,pb)*2))
            for i in range(steps+1):
                x,y=(round(pa[k]+(pb[k]-pa[k])*i/steps) for k in (0,1))
                for dx in range(-2,3):
                    for dy in range(-2,3):
                        if 0<=x+dx<grid.width and 0<=y+dy<grid.height:blocked[(y+dy)*grid.width+x+dx]=0
    for i, value in enumerate(blocked):
        if value and not inside(grid.coordinate((i%grid.width,i//grid.width)),boundary): blocked[i]=0
    grid.cells=bytes(blocked)
    cells=[i for i,v in enumerate(grid.cells) if v]
    scores=[field.score(grid.coordinate((i%grid.width,i//grid.width))) for i in cells]
    coords=[];edges=[];osm_ids={};features=[]
    def node(c,key=None):
        if key is not None and key in osm_ids:return osm_ids[key]
        index=len(coords);coords.append(c)
        if key is not None:osm_ids[key]=index
        return index
    # Retain actual OSM topology. Geometric crossings do not imply junctions.
    for way in source['ways']:
        if not allowed(way['tags']):continue
        for a,b in zip(way['nodes'],way['nodes'][1:]):
            na,nb=source['nodes'].get(str(a)),source['nodes'].get(str(b))
            if not na or not nb or not allowed(na['tags']) or not allowed(nb['tags']):continue
            ca,cb=na['coordinate'],nb['coordinate'];length=distance(ca,cb)
            count=max(1,math.ceil(length/4))
            line=[[ca[k]+(cb[k]-ca[k])*i/count for k in (0,1)] for i in range(count+1)]
            # Campus can only be entered through the five configured portals.
            if any(inside(c,boundary) for c in line):continue
            ids=[node(c,a if i==0 else b if i==count else None) for i,c in enumerate(line)]
            directed=way['tags'].get('oneway:foot')
            for u,v in zip(ids,ids[1:]):edges.append([v,u,True] if directed=='-1' else [u,v,directed=='yes'])

    # Only keep the largest connected external network; don't snap to isolated stubs.
    adj=[[] for _ in coords]
    for a,b,_ in edges:adj[a].append(b);adj[b].append(a)
    seen=set();components=[]
    for i in range(len(coords)):
        if i in seen:continue
        stack=[i];seen.add(i);component=[]
        while stack:
            p=stack.pop();component.append(p)
            for n in adj[p]:
                if n not in seen:seen.add(n);stack.append(n)
        components.append(component)
    largest=set(max(components,key=len));mapping={old:new for new,old in enumerate(sorted(largest))}
    coords=[coords[i] for i in sorted(largest)]
    edges=[[mapping[a],mapping[b],d] for a,b,d in edges if a in largest and b in largest]
    # Configured entrances are explicit connections through gates/buildings that
    # the SVG path-fill mask does not represent. Keep them separate from the grid.
    entrances=[]
    for entry in json.loads((MAP/'campus-entrances.json').read_text()):
        line=entry['coordinates']
        external=min(range(len(coords)),key=lambda i:distance(coords[i],line[0]))
        if distance(coords[external],line[0])>25:
            raise ValueError(f"{entry['name']}: street connection too far")
        cell=grid.nearest(line[-1]);campus=grid.coordinate(cell)
        if distance(campus,line[-1])>30:
            raise ValueError(f"{entry['name']}: campus connection too far")
        path=[coords[external],*line,campus]
        entrances.append({**entry,'external':external,'cell':cell[1]*grid.width+cell[0],
                          'coordinates':path,'zScores':[None for _ in path]})
    centre=json.loads((MAP/'pedestrian-centrelines.json').read_text())
    if centre['gridSha256']!=hashlib.sha256((MAP/'pedestrian-grid.bin').read_bytes()).hexdigest():raise ValueError('Rebuild campus centrelines for the new pedestrian mask')
    for path in centre['paths']:
        run=[]
        for i in path:
            if grid.cells[i]:run.append(grid.coordinate((i%grid.width,i//grid.width)))
            else:
                if len(run)>1:features.append(feature(run,field,'campus'))
                run=[]
        if len(run)>1:features.append(feature(run,field,'campus'))
    features=[feature(run,field,f['properties']['kind']) for f in features for run in clip_to_campus(f['geometry']['coordinates'],boundary)]
    # Keep exact grid geometry: geometric simplification must not cut across
    # non-path fills, even when the deviation appears visually small.
    network={'version':checksum,'bounds':source['bounds'],'campusBoundary':boundary,
             'grid':{**grid.metadata,'cells':cells,'scores':scores},
             'street':{'coordinates':coords,'scores':[None for c in coords],'edges':edges},'entrances':entrances,
             'metadata':{'interpolation':'None outside measured path cells','approximationScope':'Unmeasured surfaces are unknown everywhere','sampleCount':len(samples),'streetSource':source['source'],'retrieved':source['retrieved']}}
    OUTPUT.write_text(json.dumps(network,separators=(',',':'))+'\n')
    (PUBLIC/'routing-surfaces.geojson').write_text(json.dumps({'type':'FeatureCollection','metadata':{'version':checksum},'features':features},separators=(',',':'))+'\n')
    print('Routing:',len(cells),'campus cells,',len(coords),'street vertices,',len(edges),'street edges,',len(entrances),'entrances')
    for e in entrances:print(e['name'],'connection:',round(sum(distance(a,b) for a,b in zip(e['coordinates'],e['coordinates'][1:])),1),'m')

if __name__=='__main__':build()
