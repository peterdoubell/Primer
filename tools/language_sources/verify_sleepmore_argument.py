"""Recompute the activity's aggregate facts from the authors' pinned source revision."""

import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path
from statistics import median
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'web/language/evidence-paragraph/source.json'
BASE = 'https://raw.githubusercontent.com/delaiglesialab/Dunster-et-al.-2018-/7ee5a684fd686fe60026a1de7a6ec2c8f96cb4a9/'


def verified(url, checksum):
    with urlopen(url, timeout=35) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Source file checksum differs')
    return raw.decode('utf-8-sig')


def verify():
    source = json.loads(SOURCE.read_bytes())
    csv_text = verified(BASE + 'Sleep%20and%20Survey%20Summary.csv', source['sourceFiles'][0]['sha256'])
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    for n, cohort in enumerate(source['cohorts'], 1):
        group = [r for r in rows if r['Year'] == str(n)]
        if len(group) != cohort['students']:
            raise ValueError('Cohort size differs')
        for key, column in [
            ('medianSchooldayHours', 'Average Weekday Duration'),
            ('medianGradePercent', 'S2 Grade'),
        ]:
            value = median(float(row[column]) for row in group)
            if not math.isclose(value, cohort[key], rel_tol=0, abs_tol=1e-9):
                raise ValueError('Published summary differs for ' + key)
    attendance = verified(BASE + 'Tardy%20Chi%20Square%20Tests.R', source['sourceFiles'][1]['sha256'])
    values = dict(re.findall(r'^(\w+)\s*<-\s*(\d+(?:\.\d+)?)\s*$', attendance, re.M))
    for row in source['tardies']:
        prefix = row['school'][0] + 'T'
        for suffix, field in [
            ('16', 'earlierTotal'),
            ('17', 'laterTotal'),
            ('16S', 'earlierPerStudent'),
            ('17S', 'laterPerStudent'),
        ]:
            if float(values[prefix + suffix]) != row[field]:
                raise ValueError('Published attendance statistic differs for ' + field)
    print(
        'Verified 178 cohort rows, four medians and eight schoolwide statistics against both pinned source files.'
    )


if __name__ == '__main__':
    verify()
