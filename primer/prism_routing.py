"""Exact Prism title ownership with an explicit screening intent boundary."""
import json
import re
from functools import lru_cache
from pathlib import Path
from .lung_rads import EXAM


def normalize(title):
    return re.sub(r'\s+', ' ', title.strip()).casefold()


@lru_cache(maxsize=1)
def title_owners():
    data = json.loads((Path(__file__).resolve().parents[1] / 'data/radiology/prism-titles.json').read_text())
    owners = {normalize(title): exam for exam, titles in data['titles'].items() for title in titles}
    owners.update({normalize(title): exam for title, exam in data['practice_studies'].items()})
    return owners


def route_title(title, exam_intent=None):
    """Generic low-dose wording alone establishes no screening indication.

    A diagnostic intent vetoes a screening title. The caller can fall back to
    its existing diagnostic workflow when this returns None.
    """
    title = normalize(title)
    owner = title_owners().get(title)
    if exam_intent == 'diagnostic':
        return None if owner == EXAM else owner
    if exam_intent == 'screening' and (owner == EXAM or title in {'low-dose ct chest', 'ldct chest'}):
        return EXAM
    return owner
