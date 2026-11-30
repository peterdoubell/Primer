"""Build two WALS feature maps using exact codes, stable language IDs and released coordinates."""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'docs/wals-order-map'
OUT = ROOT/'web/reference-media/lesson-sources/wals-order-map/atlas.json'
FEATURES = ('81A','85A')


def build(root=ROOT):
    source = root/'docs/wals-order-map'
    receipt = json.loads((source/'provenance.json').read_bytes())

    def raw(name):
        data = gzip.decompress((source/'sources'/(name+'.gz')).read_bytes())
        record = receipt['sources'][name]
        if len(data) != record['bytes'] or hashlib.sha256(data).hexdigest() != record['sha256']:
            raise ValueError('Original file differs: '+name)
        return data

    def table(name):
        return csv.DictReader(io.StringIO(raw(name+'.csv').decode('utf-8-sig'),newline=''))

    metadata = json.loads(raw('StructureDataset-metadata.json'))
    if metadata['dc:license'] != 'https://creativecommons.org/licenses/by/4.0/':
        raise ValueError('Unexpected WALS release licence')
    features = {row['ID']:dict(name=row['Name'],chapter=row['Chapter_ID'],codes=[])
                for row in table('parameters') if row['ID'] in FEATURES}
    codes = {}
    for row in table('codes'):
        feature=row['Parameter_ID']
        if feature in features:
            code=int(row['Number'])
            codes[row['ID']] = (feature,code)
            features[feature]['codes'].append({'number':code,'name':row['Name']})
    assignments = {}
    for row in table('values'):
        feature=row['Parameter_ID']
        if feature not in FEATURES: continue
        language=row['Language_ID']
        group=assignments.setdefault(language,{})
        resolved,number=codes[row['Code_ID']]
        if feature in group or resolved!=feature or int(row['Value'])!=number:
            raise ValueError('Ambiguous source classification: '+row['ID'])
        group[feature]=dict(code=number,id=row['ID'],source=row['Source'],comment=row['Comment'])
    languages=[]
    for row in table('languages'):
        identifier=row['ID']
        if identifier not in assignments: continue
        lat,lon=float(row['Latitude']),float(row['Longitude'])
        if not (-90<=lat<=90 and -180<=lon<=180): raise ValueError('Invalid reference location')
        languages.append(dict(id=identifier,name=row['Name'],area=row['Macroarea'],family=row['Family'],genus=row['Genus'],
                              lat=lat,lon=lon,s100=row['Samples_100']=='true',s200=row['Samples_200']=='true',
                              values=assignments.pop(identifier)))
    if assignments:raise ValueError('Values reference a missing language')
    natural_earth=json.loads(raw('land.geojson'))
    if any(f['geometry']['type']!='Polygon' for f in natural_earth['features']):
        raise ValueError('Unexpected Natural Earth land geometry')
    return dict(release=receipt['walsRelease'],doi=receipt['walsDOI'],features=features,languages=languages,
                land=[f['geometry']['coordinates'] for f in natural_earth['features']])


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    atlas=build()
    content=(json.dumps(atlas,ensure_ascii=False,separators=(',',':'))+'\n').encode()
    if args.write:OUT.parent.mkdir(parents=True,exist_ok=True);OUT.write_bytes(content)
    elif OUT.read_bytes()!=content:raise SystemExit('Distributed map differs from its sources')
    print(len(atlas['languages']),'language records;',len(content),'bytes;',hashlib.sha256(content).hexdigest())
