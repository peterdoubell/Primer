from hashlib import sha256
import json
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urlsplit
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'web/radiology/vertebral-numbering'
MEDIA = ROOT / 'web/reference-media/lesson-sources/vertebral-numbering'
PATH = '/app/radiology/vertebral-numbering/index.html'


def test_original_grayscale_published_figures_all_ten_panels_and_rights():
    record = json.loads((ROOT / 'docs/vertebral-numbering/source-comparison.json').read_bytes())
    figures = json.loads((APP / 'figures.json').read_bytes())
    assert (
        record['package'] == 'PMC4805617.1'
        and record['license'] == 'CC BY 4.0'
        and not record['clinicalApproval']
    )
    assert [f['pdfObject'] for f in record['figures']] == [16, 23, 37, 36]
    assert [len(f['panels']) for f in figures] == [3, 4, 2, 1]
    assert sha256((APP / 'figures.json').read_bytes()).hexdigest() in (APP / 'reader.js').read_text()
    for src, proof in zip(figures, record['figures']):
        raw = MEDIA / src['file']
        assert sha256(raw.read_bytes()).hexdigest() == src['sha256']
        with Image.open(raw) as image:
            assert image.mode == 'L' and image.size == (src['width'], src['height'])
            assert sha256(image.tobytes()).hexdigest() == proof['originalGrayscaleSHA256']
            assert image.width > proof['webSize'][0] and image.height > proof['webSize'][1]
            for panel, oracle in zip(src['panels'], proof['panels']):
                view = image.crop((panel['x'], 0, panel['x'] + panel['width'], image.height))
                assert (
                    panel['id'] == oracle['panel']
                    and sha256(view.tobytes()).hexdigest() == oracle['pixelSHA256']
                )
                assert oracle['grayscalePearsonR'] > 0.92


def test_context_appears_only_on_exact_numbering_rows():
    exams = [
        'ct.spine-lumbar',
        'ra.mri-lumbar-disc',
        'mri.spine-lumbar-contrast',
        'msk.mri-spine-lumbar-postoperative',
        'ct.chest-abdomen-pelvis',
    ]
    keys = ['numbering', 'pars-and-posterior-elements', 'l5-body', 'alignment', 'l4-l5-disc']
    script = """
      import {sourcesFor} from './web/radiology/spine-report-sources.mjs';
      import {lumbarCTSources} from './web/radiology/lumbar-ct-report-sources.mjs';
      import fs from 'node:fs';
      const {exams,keys}=JSON.parse(fs.readFileSync(0));
      console.log(JSON.stringify(exams.flatMap(e=>keys.map(k=>[e,k,(sourcesFor(e,k)||lumbarCTSources(e,k))?.links||[]]))));
    """
    result = subprocess.run(
        ['node', '--input-type=module', '-e', script],
        input=json.dumps({'exams': exams, 'keys': keys}),
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    seen = []
    for exam, key, links in json.loads(result.stdout):
        for link in links:
            url = urlsplit(link['href'])
            if url.path == PATH:
                assert (
                    key == 'numbering'
                    and parse_qs(url.query) == {'from': [exam]}
                    and not url.netloc
                    and not url.fragment
                )
                seen.append(exam)
                if exam == 'ct.spine-lumbar':
                    assert len(links) == 1
    assert seen == exams[:3]
    lesson = json.loads((ROOT / 'web/activities/registry.json').read_bytes())['rad.4.spine-imaging']
    assert sum(row['href'] == PATH for row in lesson) == 1
