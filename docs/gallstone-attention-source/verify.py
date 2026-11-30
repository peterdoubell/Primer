"""Verify the eight Murphy 2020 figure identities, source streams and panel boundaries."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.request import urlopen
from xml.etree import ElementTree
import zlib

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
DELIVERY = HERE.parents[1] / 'web/reference-media/lesson-sources/gallstone-imaging'
FIGURES = (1,3,4,5,9,10,11,12)
PDF = 'https://pmc-oa-opendata.s3.amazonaws.com/PMC7002643.1/PMC7002643.1.pdf'
XLINK = '{http://www.w3.org/1999/xlink}'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def thumbnail(image):
    return np.asarray(image.convert('L').resize((96,96),Image.Resampling.LANCZOS)).ravel()


def verify(original_pdf=False):
    ledger = json.loads((HERE/'figures.json').read_bytes())
    article = ledger['article']
    meta = (HERE/'PMC7002643.1.json').read_bytes()
    assert sha(meta) == article['metadataSHA256']
    metadata = json.loads(meta)
    assert metadata['version'] == 1 and metadata['pmcid'] == 'PMC7002643'
    assert metadata['doi'] == article['doi'] == '10.1186/s13244-019-0825-4'
    assert metadata['is_retracted'] is False and metadata['license_code'] == 'CC BY'
    xml = (HERE/'PMC7002643.1.xml').read_bytes()
    assert sha(xml) == article['xmlSHA256']
    doc = ElementTree.fromstring(xml)
    assert doc.find('.//article-meta/permissions/license/license-p/ext-link').get(XLINK+'href').rstrip('/') == 'http://creativecommons.org/licenses/by/4.0'
    names = [(a.findtext('name/given-names')+' '+a.findtext('name/surname'))
             for a in doc.findall('.//article-meta/contrib-group/contrib')]
    assert names == article['authors']
    assert [r['figure'] for r in ledger['figures']] == list(FIGURES)
    icc = (HERE/'pdf-streams/source-profile.icc').read_bytes()
    assert sha(icc) == article['pdfProfile']['sha256']
    if original_pdf:
        from pypdf import PdfReader
        from pypdf.generic import IndirectObject
        with urlopen(PDF, timeout=90) as response:
            pdf = response.read()
        assert sha(pdf) == article['pdf']['sha256']
        assert hashlib.md5(pdf).hexdigest() == article['pdf']['sourceMD5']
        reader = PdfReader(io.BytesIO(pdf))
        assert reader.get_object(IndirectObject(133,0,reader)).get_data() == icc
    for n, item in zip(FIGURES, ledger['figures']):
        data = (DELIVERY/f'murphy-2020-fig{n}.png').read_bytes()
        assert len(data) == item['bytes'] and sha(data) == item['sha256']
        source = Image.open(io.BytesIO(data))
        assert source.format == 'PNG' and source.mode == 'RGB' and list(source.size) == item['dimensions']
        assert sha(source.tobytes()) == item['rgbSHA256']
        assert item['url'] == f'/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig{n}.png'
        assert item['sourceMedia'] == f'https://media.springernature.com/full/springer-static/image/art%3A10.1186%2Fs13244-019-0825-4/MediaObjects/13244_2019_825_Fig{n}_HTML.png'
        fig = doc.find(f'.//body//fig[@id="Fig{n}"]')
        assert fig is not None and fig.find('attrib') is None and fig.find('permissions') is None
        assert not re.search(r'courtesy|permission|reproduced|adapted from|credit:',item['caption'],re.I)
        assert ' '.join(' '.join(fig.find('caption').itertext()).split()) == item['caption']
        assert fig.find('graphic').get(XLINK+'href') == f'13244_2019_825_Fig{n}_HTML.jpg'
        media = (HERE/'pmc-web'/f'fig{n}.jpg').read_bytes()
        assert sha(media) == item['pmcMedia']['sha256'] and hashlib.md5(media).hexdigest() == item['pmcMedia']['md5']
        assert any(url.endswith(f'/13244_2019_825_Fig{n}_HTML.jpg?md5='+item['pmcMedia']['md5'])
                   for url in metadata['media_urls'])
        pmc = Image.open(io.BytesIO(media))
        assert list(pmc.size)==item['pmcMedia']['dimensions']
        stream = (HERE/'pdf-streams'/f'fig{n}.flate').read_bytes()
        e = item['pdfImage']
        assert sha(stream) == e['encodedSHA256']
        raw = zlib.decompress(stream)
        assert sha(raw) == e['decodedRGBSHA256']
        pdf_image=Image.frombytes('RGB',tuple(e['dimensions']),raw)
        assert np.corrcoef(thumbnail(source),thumbnail(pdf_image))[0,1] > .99
        assert np.corrcoef(thumbnail(pmc),thumbnail(pdf_image))[0,1] > .99
        if original_pdf:
            ref = IndirectObject(e['object'],0,reader)
            im = reader.get_object(ref)
            assert im['/ColorSpace'][1].idnum == 133 and im['/Filter']=='/FlateDecode'
            assert (im['/Width'],im['/Height'],im['/BitsPerComponent'])==(*e['dimensions'],8)
            assert im._data == stream and im.get_data() == raw
            assert e['object'] in {v.idnum for v in reader.pages[e['page']-1]['/Resources']['/XObject'].values()}
        boxes = [p['rectXYWH'] for p in item['panels']]
        if n == 10:
            assert boxes == [[0,0,765,728],[765,0,653,728]]
            assert [p['id'] for p in item['panels']] == ['a','b']
            # Ignore the thin white frame around the published montage when measuring the gutter.
            profile = np.asarray(source)[2:-2].max(axis=(0,2))
            assert max(profile[755:776]) <= 4 and profile[754] > 4 and profile[776] > 4
        else:
            assert boxes == [[0,0,source.width,source.height]] and item['panels'][0]['id']=='whole'
        for panel in item['panels']:
            x,y,w,h = panel['rectXYWH']
            assert [w,h] == panel['dimensions']
            assert sha(source.crop((x,y,x+w,y+h)).tobytes()) == panel['rgbSHA256']
    print('Verified 8 full publisher PNGs, 8 PMC JPEGs, 8 native PDF RGB streams and 9 panel rectangles.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original-pdf',action='store_true',
                        help='Also retrieve the fixed PMC v1 PDF and verify its complete identity and embedded objects')
    verify(parser.parse_args().original_pdf)
