"""Prism writes ultrasound as U/S (2026-11-30).

Peter's Prism titles read "U/S BREAST/S": the practice abbreviates ultrasound as U/S, so no ultrasound
template was chosen by its title. Every Prism title that begins "ultrasound" gains the same title beginning
"U/S", listed straight after it. Two titles seen on his screen are listed as Prism writes them: a paired organ
with "/S" where one or both may be scanned (U/S BREAST/S), and U/S WHOLE ABDOMEN INC PELVIS.

Usage: python3 tools/authoring/ultrasound_us_titles_20261130.py   (idempotent)
"""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / 'data' / 'radiology' / 'prism-titles.json'
AS_WRITTEN = {'ra.ultrasound-breast': ['U/S breast/s'], 'us.abdomen': ['U/S whole abdomen inc pelvis', 'U/S whole abdomen']}


def rewrite(text):
    data = json.loads(text)
    taken = {title.lower() for titles in data['titles'].values() for title in titles}
    for identifier, titles in data['titles'].items():
        out = []
        for title in titles:
            out.append(title)
            short = 'U/S ' + title[len('ultrasound '):]
            if title.lower().startswith('ultrasound ') and short.lower() not in taken:
                out.append(short)
                taken.add(short.lower())
        for title in AS_WRITTEN.get(identifier, []):
            if title.lower() not in taken:
                out.append(title)
                taken.add(title.lower())
        data['titles'][identifier] = out
    return json.dumps(data, ensure_ascii=False, indent=1) + '\n'


def main():
    before = PATH.read_text(encoding='utf-8')
    after = rewrite(before)
    if after != before:
        PATH.write_text(after, encoding='utf-8')
    print('U/S titles', 'written' if after != before else 'already written')


if __name__ == '__main__':
    main()
