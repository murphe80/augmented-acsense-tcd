"""Prepare campus centreline geometry. Maintenance only: numpy and scipy required."""
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
from scipy.ndimage import convolve
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.data_collection.pedestrian_routing import PedestrianGrid
ROOT = Path(__file__).resolve().parents[2]


def skeletonize(mask):
    # Zhang-Suen thinning preserves the connected pedestrian network.
    a = np.pad(mask.astype(bool), 1)
    while True:
        changed = False
        for phase in (0, 1):
            p = [a[:-2,1:-1],a[:-2,2:],a[1:-1,2:],a[2:,2:],a[2:,1:-1],a[2:,:-2],a[1:-1,:-2],a[:-2,:-2]]
            count = sum(v.astype(np.uint8) for v in p)
            transitions = sum((~p[i] & p[(i+1)%8]).astype(np.uint8) for i in range(8))
            remove = a[1:-1,1:-1] & (count>=2) & (count<=6) & (transitions==1)
            if phase == 0:
                remove &= ~(p[0]&p[2]&p[4]) & ~(p[2]&p[4]&p[6])
            else:
                remove &= ~(p[0]&p[2]&p[6]) & ~(p[0]&p[4]&p[6])
            changed |= bool(remove.any())
            a[1:-1,1:-1][remove] = False
        if not changed:
            return a[1:-1,1:-1]


def main():
    grid=PedestrianGrid(ROOT/'data/map')
    mask=np.frombuffer(grid.cells,dtype=np.uint8).reshape(grid.height,grid.width)
    skeleton=skeletonize(mask)
    cells=set(zip(*np.where(skeleton)[::-1]))
    def neighbours(c):
        x,y=c
        return sorted((x+dx,y+dy) for dx,dy in ((-1,0),(1,0),(0,1),(0,-1),(-1,-1),(1,-1),(-1,1),(1,1))
                      if (x+dx,y+dy) in cells and grid.visible(c,(x+dx,y+dy)))
    adjacency={c:neighbours(c) for c in cells}
    ends=sorted(c for c in cells if len(adjacency[c])!=2)
    seen=set();paths=[]
    for start in ends+sorted(cells):
        for nxt in adjacency[start]:
            edge=tuple(sorted((start,nxt)))
            if edge in seen:continue
            path=[start,nxt];seen.add(edge)
            while len(adjacency[path[-1]])==2:
                target=next(c for c in adjacency[path[-1]] if c!=path[-2])
                edge=tuple(sorted((path[-1],target)))
                if edge in seen:break
                seen.add(edge);path.append(target)
            if len(path)>2:
                paths.append([int(y*grid.width+x) for x,y in path])
    result={'gridSha256':hashlib.sha256((ROOT/'data/map/pedestrian-grid.bin').read_bytes()).hexdigest(),'paths':paths}
    (ROOT/'data/map/pedestrian-centrelines.json').write_text(json.dumps(result,separators=(',',':'))+'\n')
    print('Campus centreline paths:',len(paths),'vertices:',sum(map(len,paths)))

if __name__=='__main__':main()
