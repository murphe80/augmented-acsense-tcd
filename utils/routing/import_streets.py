"""Reduce downloaded OSM XML to the public walking graph source (no contributor data)."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
KEEP={'highway','name','access','foot','wheelchair','barrier','locked','sidewalk','sidewalk:left','sidewalk:right','indoor','area','oneway:foot','bridge','tunnel','layer'}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('files',nargs='+',type=Path);args=parser.parse_args()
    nodes={};ways={};campus=None
    for path in args.files:
        for event,e in ET.iterparse(path,events=('end',)):
            if e.tag not in ('node','way'):continue
            tags={t.get('k'):t.get('v') for t in e.findall('tag')}
            if e.tag=='node':nodes[int(e.get('id'))]={'coordinate':[float(e.get('lon')),float(e.get('lat'))],'tags':{k:v for k,v in tags.items() if k in KEEP}}
            elif tags.get('highway'):
                ways[int(e.get('id'))]={'nodes':[int(n.get('ref')) for n in e.findall('nd')],'tags':{k:v for k,v in tags.items() if k in KEEP}}
            elif e.get('id')=='311466843':campus=[int(n.get('ref')) for n in e.findall('nd')]
            e.clear()
    assert campus,'Trinity boundary missing'
    used={n for w in ways.values() for n in w['nodes']}
    data={'source':'https://www.openstreetmap.org','attribution':'© OpenStreetMap contributors, ODbL 1.0','retrieved':'2026-11-20',
          'bounds':[-6.272,53.334,-6.237,53.354], 'campusBoundary':[nodes[n]['coordinate'] for n in campus],
          'nodes':{str(n):nodes[n] for n in sorted(used) if n in nodes},'ways':[dict(id=k,**v) for k,v in sorted(ways.items())]}
    (ROOT/'data/map/walking-streets.json').write_text(json.dumps(data,separators=(',',':'))+'\n')
    print('Street source:',len(data['nodes']),'nodes,',len(ways),'ways')

if __name__=='__main__':main()
