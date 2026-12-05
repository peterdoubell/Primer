"""Reproduce the original four enumeration figures from Tins and Balain (2016)."""

import argparse
from hashlib import md5, sha256
from io import BytesIO
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
CASE = 'PMC4805617.1'
S3 = 'https://pmc-oa-opendata.s3.amazonaws.com/' + CASE + '/'
DOC = ROOT / 'docs/vertebral-numbering'
APP = ROOT / 'web/radiology/vertebral-numbering'
MEDIA = ROOT / 'web/reference-media/lesson-sources/vertebral-numbering'
# Exact image frames, excluding white gutters, expressed as half-open X intervals.
# The original panel letters and side markers are within these intervals.
FIGURES = [
    (2, 16, [(0, 135), (142, 275), (280, 494)], [(0, 108), (113, 219), (223, 394)]),
    (3, 23, [(0, 129), (138, 275), (284, 401), (409, 651)], [(0, 103), (110, 220), (227, 320), (327, 520)]),
    (4, 37, [(0, 213), (225, 326)], [(0, 170), (179, 260)]),
    (4, 36, [(0, 231)], [(0, 184)]),
]
LABELS = [
    ['Sagittal T1 MRI', 'Coronal SPACE MRI', 'AP lumbar radiograph'],
    ['Sagittal T1 MRI', 'Coronal SPACE MRI', 'AP whole-spine radiograph', 'Magnified lumbar radiograph'],
    ['Sagittal T1 MRI', 'Coronal 3D SPACE MRI'],
    ['Sagittal T1 MRI'],
]


def emit(path, data, write):
    if write:
        path.write_bytes(data)
    elif path.read_bytes() != data:
        raise ValueError('Asset differs: ' + path.name)


def package(directory, write=False):
    metadata = json.loads((directory / (CASE + '.json')).read_bytes())
    xml = ET.parse(directory / (CASE + '.xml'))
    assert metadata['license_code'] == 'CC BY' and not metadata['is_retracted'] and metadata['version'] == 1
    license_text = ''.join(xml.find('.//article-meta/permissions/license').itertext())
    assert 'creativecommons.org/licenses/by/4.0/' in license_text
    sources = {}
    for ext in ('pdf', 'xml', 'json'):
        path = directory / (CASE + '.' + ext)
        raw = path.read_bytes()
        sources[ext] = dict(url=S3 + path.name, sha256=sha256(raw).hexdigest())
        if ext in ('pdf', 'xml'):
            assert metadata[ext + '_url'].endswith('/' + path.name + '?md5=' + md5(raw).hexdigest())
    doc = PdfReader(directory / (CASE + '.pdf'))
    manifest = []
    comparisons = []
    for n, (page, oid, pdf_frames, web_frames) in enumerate(FIGURES, 1):
        figure = xml.find(f'.//fig[@id="Fig{n}"]')
        assert figure.find('permissions') is None and figure.find('attrib') is None
        figlabel = figure.find('graphic').get('{http://www.w3.org/1999/xlink}href')
        web_raw = (directory / figlabel).read_bytes()
        web = Image.open(BytesIO(web_raw)).convert('L')
        assert any(
            u.endswith('/' + figlabel + '?md5=' + md5(web_raw).hexdigest()) for u in metadata['media_urls']
        )
        (obj,) = [
            x.indirect_reference.get_object()
            for x in doc.pages[page - 1].images
            if x.indirect_reference.idnum == oid
        ]
        assert obj['/Filter'] == '/DCTDecode' and obj['/ColorSpace'] == '/DeviceGray'
        assert not any(obj.get(k) for k in ('/Mask', '/SMask', '/Decode'))
        raw = obj.get_data()
        image = Image.open(BytesIO(raw))
        assert image.mode == 'L' and image.width > web.width and image.height > web.height
        path = f'figure-{n}.jpg'
        emit(MEDIA / path, raw, write)
        panels = []
        checks = []
        for k, ((x, r), (wx, wr), name) in enumerate(zip(pdf_frames, web_frames, LABELS[n - 1])):
            source = web.crop((wx, 0, wr, web.height))
            local = image.crop((x, 0, r, image.height))
            corr = float(
                np.corrcoef(
                    np.asarray(source).ravel(),
                    np.asarray(local.resize(source.size, Image.Resampling.LANCZOS)).ravel(),
                )[0, 1]
            )
            assert corr > 0.90, (n, k, corr)
            key = chr(97 + k) if n < 4 else 'whole'
            panels.append(dict(id=key, name=name, x=x, width=r - x))
            checks.append(
                dict(
                    panel=key,
                    webX=[wx, wr],
                    pixelSHA256=sha256(local.tobytes()).hexdigest(),
                    grayscalePearsonR=round(corr, 5),
                )
            )
        manifest.append(
            dict(
                figure=n,
                file=path,
                sha256=sha256(raw).hexdigest(),
                width=image.width,
                height=image.height,
                panels=panels,
            )
        )
        comparisons.append(
            dict(
                figure=n,
                page=page,
                pdfObject=oid,
                webURL=S3 + figlabel,
                webSHA256=sha256(web_raw).hexdigest(),
                originalGrayscaleSHA256=sha256(image.tobytes()).hexdigest(),
                webSize=list(web.size),
                sourceCaptionSHA256=sha256(''.join(figure.find('caption').itertext()).encode()).hexdigest(),
                panels=checks,
            )
        )
    receipt = dict(
        package=CASE,
        doi=metadata['doi'],
        license='CC BY 4.0',
        authors=['Bernhard J. Tins', 'Birender Balain'],
        files=sources,
        figures=comparisons,
        clinicalApproval=False,
    )
    for path, data in [(APP / 'figures.json', manifest), (DOC / 'source-comparison.json', receipt)]:
        emit(path, (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode(), write)
    print('Index SHA-256', sha256((APP / 'figures.json').read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    package(args.source, args.write)
