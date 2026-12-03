"""An intact publication figure and a selected panel stay traceable to the same source."""

from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from PIL import Image

from primer.server import app

ROOT = Path(__file__).resolve().parents[1]
ASSET_URL = '/source-media/reference-media/lesson-sources/lumbar-pars-ct/'
MEDIA = ROOT / 'web/reference-media/lesson-sources/lumbar-pars-ct'
RECEIPT = ROOT / 'docs/lumbar-pars-ct/source-comparison.json'


def test_registered_published_panels_and_attribution():
    data = json.loads(RECEIPT.read_bytes())
    assert data['clinical_approval'] is False
    assert [a['package'] for a in data['articles']] == ['PMC5168473.1', 'PMC13110099.1']
    expected = [('fig1', 1668, 748, 'abc'), ('fig2', 1660, 748, 'abc'), ('FIG1', 2892, 3279, 'ABCD')]
    with TestClient(app) as client:
        response = client.get('/app/radiology/lumbar-pars-ct/index.html')
        assert response.status_code == 200
        html = response.text
        reader = client.get('/app/radiology/lumbar-pars-ct/reader.js').text
        assert 'href="/app/#/radiology/ct.spine-lumbar"' in html
        for anchor in ('bilateral', 'pedicle'):
            assert 'id="' + anchor + '"' in html and 'href="#' + anchor + '"' in html
        for article in data['articles']:
            assert (
                article['authors']
                and article['license_url'] == 'https://creativecommons.org/licenses/by/4.0/'
            )
            for ext, asset in article['source'].items():
                assert urlsplit(asset['url']).hostname == 'pmc-oa-opendata.s3.amazonaws.com'
                assert asset['url'].endswith('/' + article['package'] + '/' + article['package'] + '.' + ext)
                assert len(asset['sha256']) == 64
            for figure in article['figures']:
                ident, width, height, letters = expected.pop(0)
                assert (figure['id'], figure['width'], figure['height']) == (ident, width, height)
                assert ''.join(p['panel'] for p in figure['independent_web_panel_comparison']) == letters
                content = client.get(ASSET_URL + figure['image'])
                assert content.status_code == 200 and sha256(content.content).hexdigest() == figure['sha256']
                with Image.open(MEDIA / figure['image']) as image:
                    assert image.size == (width, height)
                    assert sha256(image.convert('RGB').tobytes()).hexdigest() == figure['decoded_rgb_sha256']
                for panel in figure['independent_web_panel_comparison']:
                    assert panel['grayscale_pearson_r'] > 0.92
                    x, y, right, bottom = panel['pdf_figure_bounds']
                    assert 0 <= x < right <= width and 0 <= y < bottom <= height
                assert figure['source_caption'] and figure['sha256'] in reader
        assert not expected
