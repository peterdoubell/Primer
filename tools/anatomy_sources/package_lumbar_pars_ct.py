"""Reproduce three illustrated CT figures from pinned PMC Open Access package versions.

Provide the downloaded article XML, JSON and PDF under SOURCE/PMC<id>.1/.
The source receipts include download URLs and SHA-256 hashes. Requires Poppler,
Pillow and pypdf. The offline --check compares decoded pixels with the shipped files.
"""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / 'web/reference-media/lesson-sources/lumbar-pars-ct'
DOCS = ROOT / 'docs/lumbar-pars-ct'
LICENSE = 'https://creativecommons.org/licenses/by/4.0/'
XLINK = '{http://www.w3.org/1999/xlink}href'
BASE = 'https://pmc-oa-opendata.s3.amazonaws.com/'
BILATERAL, PEDICLE = 'PMC5168473.1', 'PMC13110099.1'
# Absolute coordinates from the top left of printed page 2, in PDF points.
# Each rectangle includes the author's panel letters as well as the image frames.
CROPS = ((91, 73, 508, 260), (92, 308, 507, 495))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pixel_info(image):
    rgb = image.convert('RGB')
    return dict(width=rgb.width, height=rgb.height, decoded_rgb_sha256=sha(rgb.tobytes()))


# Full anatomical image frames in the independently deposited web composites and the PDF.
# Bounds exclude gutters and captions, in (left, top, right, bottom) image coordinates.
FRAMES = {
    'bilateral-baseline.png': [
        ('a', (7, 5, 446, 690), (8, 8, 192, 293)),
        ('b', (488, 5, 929, 690), (208, 8, 393, 293)),
        ('c', (970, 5, 1660, 690), (409, 8, 697, 293)),
    ],
    'bilateral-followup.png': [
        ('a', (7, 7, 445, 688), (8, 8, 191, 292)),
        ('b', (487, 7, 925, 688), (208, 8, 391, 292)),
        ('c', (967, 7, 1653, 688), (408, 8, 694, 292)),
    ],
    'left-pars-pedicle.jpg': [
        ('A', (8, 14, 1467, 1764), (2, 4, 380, 458)),
        ('B', (1474, 14, 2887, 1764), (382, 4, 749, 458)),
        ('C', (8, 1771, 1467, 3276), (2, 460, 380, 850)),
        ('D', (1474, 1771, 2887, 3276), (382, 460, 749, 850)),
    ],
}


def compare_panels(name, image, website):
    results = []
    for letter, pdf_box, web_box in FRAMES[name]:
        source = website.crop(web_box).convert('L')
        rendered = image.crop(pdf_box).convert('L').resize(source.size, Image.Resampling.LANCZOS)
        corr = float(np.corrcoef(np.asarray(rendered).ravel(), np.asarray(source).ravel())[0, 1])
        if not corr > 0.92:
            raise ValueError('Reviewed PDF panel differs from the publisher web figure: ' + letter)
        results.append(
            dict(
                panel=letter,
                pdf_figure_bounds=list(pdf_box),
                web_figure_bounds=list(web_box),
                grayscale_pearson_r=round(corr, 5),
            )
        )
    return results


def package(source, check=True):
    receipts = []
    files = []
    with TemporaryDirectory() as tempdir:
        for case in (BILATERAL, PEDICLE):
            directory = source / case
            article = {}
            for ext in ('json', 'xml', 'pdf'):
                path = directory / (case + '.' + ext)
                article[ext] = dict(url=BASE + case + '/' + path.name, sha256=sha(path.read_bytes()))
            metadata = json.loads((directory / (case + '.json')).read_bytes())
            for ext in ('pdf', 'xml'):
                archived = (directory / (case + '.' + ext)).read_bytes()
                address = 's3://pmc-oa-opendata/' + case + '/' + case + '.' + ext
                if metadata[ext + '_url'] != address + '?md5=' + hashlib.md5(archived).hexdigest():
                    raise ValueError('Source archive member differs: ' + case + '.' + ext)
            xml = ET.parse(directory / (case + '.xml'))
            (license_node,) = xml.findall('.//article-meta/permissions/license')
            if (
                metadata['license_code'] != 'CC BY'
                or not metadata['is_pmc_openaccess']
                or metadata['is_retracted']
                or metadata['version'] != 1
                or LICENSE not in [n.text for n in license_node.findall('{*}license_ref')]
            ):
                raise ValueError('Source rights or version differs: ' + case)
            authors = [
                n.findtext('given-names') + ' ' + n.findtext('surname')
                for n in xml.findall('.//article-meta/contrib-group/contrib[@contrib-type="author"]/name')
            ]
            ids = ('fig1', 'fig2') if case == BILATERAL else ('FIG1',)
            figures = {n.get('id'): n for n in xml.findall('.//fig')}
            pdf_path = directory / (case + '.pdf')
            pdf = PdfReader(pdf_path)
            receipt = dict(
                package=case,
                title=metadata['title'],
                doi=metadata['doi'],
                authors=authors,
                license='CC BY 4.0',
                license_url=LICENSE,
                source=article,
                figures=[],
            )
            for number, fid in enumerate(ids, 1):
                figure = figures[fid]
                if figure.find('permissions') is not None or figure.find('attrib') is not None:
                    raise ValueError('Review figure-specific rights: ' + fid)
                caption = ''.join(figure.find('caption').itertext())
                source_media = figure.find('graphic').get(XLINK)
                graphic = (directory / source_media).read_bytes()
                matching = [u for u in metadata['media_urls'] if u.split('?')[0].endswith('/' + source_media)]
                if matching != [
                    's3://pmc-oa-opendata/'
                    + case
                    + '/'
                    + source_media
                    + '?md5='
                    + hashlib.md5(graphic).hexdigest()
                ]:
                    raise ValueError('Source figure differs from versioned OA manifest')
                filename = {
                    ('fig1', BILATERAL): 'bilateral-baseline.png',
                    ('fig2', BILATERAL): 'bilateral-followup.png',
                    ('FIG1', PEDICLE): 'left-pars-pedicle.jpg',
                }[(fid, case)]
                if case == BILATERAL:
                    x, y, right, bottom = CROPS[number - 1]
                    stem = Path(tempdir) / fid
                    # Render the published page; the arrows and anatomical labels are vector overlays
                    # in the PDF and disappear if only the embedded CMYK JPEGs are extracted.
                    subprocess.run(
                        [
                            'pdftoppm',
                            '-f',
                            '2',
                            '-l',
                            '2',
                            '-singlefile',
                            '-png',
                            '-r',
                            '288',
                            '-x',
                            str(4 * x),
                            '-y',
                            str(4 * y),
                            '-W',
                            str(4 * (right - x)),
                            '-H',
                            str(4 * (bottom - y)),
                            str(pdf_path),
                            str(stem),
                        ],
                        check=True,
                    )
                    data = stem.with_suffix('.png').read_bytes()
                    im = Image.open(BytesIO(data))
                    method = dict(
                        method='Poppler page render at 288 dpi, complete annotated figure',
                        page=2,
                        plot_box_pdf_points_top_left=[x, y, right, bottom],
                        underlying_image_objects=list(range(56 + (number - 1) * 3, 59 + (number - 1) * 3)),
                    )
                    if im.size != (4 * (right - x), 4 * (bottom - y)):
                        raise ValueError('Incomplete figure render')
                else:
                    (item,) = [im for im in pdf.pages[2].images if im.indirect_reference.idnum == 45]
                    obj = item.indirect_reference.get_object()
                    if obj['/ColorSpace'] != '/DeviceRGB' or obj.get('/SMask') or obj.get('/Decode'):
                        raise ValueError('Unreviewed PDF colour transform or transparency')
                    data = obj.get_data()
                    im = Image.open(BytesIO(data))
                    if im.size != (2892, 3279) or im.mode != 'RGB':
                        raise ValueError('Figure dimensions changed')
                    method = dict(
                        method='Original PDF RGB DCT stream copied byte-for-byte', page=3, pdf_object=45
                    )
                info = pixel_info(im)
                target = MEDIA / filename
                if check:
                    if pixel_info(Image.open(target)) != info:
                        raise ValueError('Decoded source pixels differ: ' + filename)
                    if case == PEDICLE and target.read_bytes() != data:
                        raise ValueError('Original JPEG differs')
                else:
                    target.write_bytes(data)
                result = dict(
                    id=fid,
                    image=filename,
                    source_caption=caption,
                    independent_web_panel_comparison=compare_panels(
                        filename, im, Image.open(BytesIO(graphic))
                    ),
                    original_web_figure=dict(
                        url=BASE + case + '/' + source_media,
                        sha256=sha(graphic),
                        **pixel_info(Image.open(BytesIO(graphic))),
                    ),
                    **method,
                    **info,
                    sha256=sha(target.read_bytes()),
                )
                receipt['figures'].append(result)
                files.append(filename)
            receipts.append(receipt)
    data = dict(schema_version=1, clinical_approval=False, articles=receipts)
    path = DOCS / 'source-comparison.json'
    if check:
        if json.loads(path.read_bytes()) != data:
            raise ValueError('Reviewed source receipt differs')
    else:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    print(', '.join(package(args.source, check=not args.write)))
