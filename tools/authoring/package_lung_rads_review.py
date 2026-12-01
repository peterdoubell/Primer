"""Package the exact report engine/data for a small, synthetic review deployment.

This excludes unrelated teaching media and dependencies. It is not a production
release of the book. Usage: python3 tools/authoring/package_lung_rads_review.py DEST
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def package(destination):
    destination = Path(destination)
    if destination.exists():
        raise ValueError('Choose a new empty destination')
    destination.mkdir(parents=True)
    paths = [ROOT / 'primer' / name for name in (
        '__init__.py', 'lung_rads.py', 'prism_routing.py', 'descriptor_reporting.py',
        'descriptor_calculations.py', 'reporting_bridge.py', 'report_templates.py')]
    paths += [ROOT / 'web' / name for name in ('lung-rads-review.html', 'lung-rads-review.js',
                                               'radiology-structured.js', 'radiology-structured.css')]
    paths += list((ROOT / 'data/radiology/report-templates').glob('*.json'))
    paths += list((ROOT / 'data/radiology/lung-rads').glob('*'))
    paths += [ROOT / 'data/radiology' / name for name in (
        'descriptor-reporting.json.gz', 'structured-reporting.json.gz', 'prism-titles.json')]
    manifest = {}
    for source in paths:
        relative = source.relative_to(ROOT)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        manifest[str(relative)] = hashlib.sha256(source.read_bytes()).hexdigest()
    (destination / 'review-source-hashes.json').write_text(json.dumps(manifest, indent=2) + '\n')
    api = destination / 'api/index.py'; api.parent.mkdir()
    api.write_text('''import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['PRIMER_LUNG_RADS_REVIEW'] = '2026'
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from primer.reporting_bridge import router
app = FastAPI()
app.include_router(router)
@app.get('/')
def root():
    return RedirectResponse('/app/lung-rads-review.html')
''')
    (destination / 'requirements.txt').write_text('fastapi==0.143.0\nhttpx==0.28.1\n')
    (destination / '.python-version').write_text('3.12\n')
    (destination / 'vercel.json').write_text(json.dumps({
        'builds': [{'src':'api/index.py','use':'@vercel/python'}, {'src':'web/**','use':'@vercel/static'}],
        'routes': [{'src':'/app/(.*)','dest':'/web/$1'}, {'src':'/(.*)','dest':'/api/index.py'}]
    }, indent=2)+'\n')
    return manifest

if __name__ == '__main__':
    print(json.dumps({'source_files': len(package(sys.argv[1]))}))
