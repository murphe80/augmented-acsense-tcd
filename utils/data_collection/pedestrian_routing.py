"""Route on the pedestrian area extracted from the campus map (no network calls)."""
import heapq
import json
import math
from pathlib import Path
import zlib


class PedestrianGrid:
    def __init__(self, directory):
        directory = Path(directory)
        self.metadata = json.loads((directory / 'pedestrian-grid.json').read_text())
        self.width, self.height = self.metadata['width'], self.metadata['height']
        self.cells = zlib.decompress((directory / 'pedestrian-grid.bin').read_bytes())
        assert len(self.cells) == self.width * self.height
        bounds = self.metadata['bounds']
        self.south, self.north = min(b[0] for b in bounds), max(b[0] for b in bounds)
        self.west, self.east = min(b[1] for b in bounds), max(b[1] for b in bounds)
        self.top, self.bottom = self.mercator(self.north), self.mercator(self.south)

    @staticmethod
    def mercator(lat):
        return math.log(math.tan(math.pi/4 + math.radians(lat)/2))

    def project(self, coordinate):
        lon, lat = coordinate
        return ((lon-self.west)/(self.east-self.west)*self.width-.5,
                (self.top-self.mercator(lat))/(self.top-self.bottom)*self.height-.5)

    def coordinate(self, cell):
        x, y = cell
        lon = self.west+(x+.5)/self.width*(self.east-self.west)
        m = self.top-(y+.5)/self.height*(self.top-self.bottom)
        return [lon, math.degrees(2*math.atan(math.exp(m))-math.pi/2)]

    def walkable(self, cell):
        x, y = cell
        return 0 <= x < self.width and 0 <= y < self.height and bool(self.cells[y*self.width+x])

    def nearest(self, coordinate):
        x, y = self.project(coordinate)
        if not (-.5 <= x < self.width and -.5 <= y < self.height):
            raise ValueError('Recording falls outside the campus pedestrian map')
        cx, cy = round(x), round(y)
        best, best_distance = None, math.inf
        for radius in range(max(self.width, self.height)):
            for dx in range(-radius, radius+1):
                for dy in ({-radius, radius} if abs(dx) != radius else range(-radius, radius+1)):
                    cell = cx+dx, cy+dy
                    squared = (cell[0]-x)**2+(cell[1]-y)**2
                    if squared < best_distance and self.walkable(cell):
                        best, best_distance = cell, squared
            if best is not None and radius > math.sqrt(best_distance)+1:
                return best
        raise ValueError('No connected pedestrian area found')

    def visible(self, a, b):
        # Dense supercover sampling plus corner checks prevents crossing thin obstacles.
        steps = max(abs(a[0]-b[0]), abs(a[1]-b[1]))*4
        previous = a
        for i in range(steps+1):
            t = i/steps if steps else 0
            cell = (round(a[0]+(b[0]-a[0])*t), round(a[1]+(b[1]-a[1])*t))
            if not self.walkable(cell):
                return False
            if cell[0] != previous[0] and cell[1] != previous[1]:
                if not self.walkable((cell[0], previous[1])) or not self.walkable((previous[0], cell[1])):
                    return False
            previous = cell
        return True

    def route(self, start, end):
        if self.visible(start, end):
            return [start, end]
        queue = [(math.dist(start,end), 0, start)]
        costs, parents = {start: 0}, {}
        while queue:
            _, cost, current = heapq.heappop(queue)
            if cost > costs[current]:
                continue
            if current == end:
                path = [end]
                while path[-1] != start:
                    path.append(parents[path[-1]])
                path.reverse()
                # Line-of-sight simplification stays entirely on pedestrian pixels.
                result, index = [start], 0
                while index < len(path)-1:
                    target = len(path)-1
                    while target > index+1 and not self.visible(path[index], path[target]):
                        target -= 1
                    result.append(path[target]); index = target
                return result
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                nxt = current[0]+dx, current[1]+dy
                if not self.walkable(nxt):
                    continue
                if dx and dy and (not self.walkable((current[0]+dx,current[1])) or not self.walkable((current[0],current[1]+dy))):
                    continue
                candidate = cost + (math.sqrt(2) if dx and dy else 1)
                if candidate < costs.get(nxt, math.inf):
                    costs[nxt], parents[nxt] = candidate, current
                    heapq.heappush(queue, (candidate+math.dist(nxt,end), candidate, nxt))
        raise ValueError('No pedestrian route between recorded points')
