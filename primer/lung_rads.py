"""Versioned screening content. v2026 is confined to opted-in review previews."""
import copy
import gzip
import json
import math
import os
from functools import lru_cache
from pathlib import Path

EXAM = 'chest.ct-lung-screening'
GUIDE = 'rad.4.pulmonary-nodule'
DATA = Path(__file__).resolve().parents[1] / 'data/radiology/lung-rads'


def review_enabled():
    # Production cannot adopt this release by inheriting a preview setting.
    return os.getenv('PRIMER_LUNG_RADS_REVIEW') == '2026' and os.getenv('VERCEL_ENV') != 'production'


def rounded_measurement(long_axis, short_axis):
    """Round positive axes, then their mean; exact halves round upward."""
    axes = (long_axis, short_axis)
    if any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in axes):
        raise ValueError('Two nonnegative finite axes are required')
    a, b = (math.floor(x + 0.5) for x in axes)
    return a, b, math.floor((a + b) / 2 + 0.5)


@lru_cache(maxsize=1)
def review_form():
    return json.loads(gzip.decompress((DATA / 'v2026-form.json.gz').read_bytes()))


def apply_review(catalogue):
    if not review_enabled():
        return catalogue
    result = copy.deepcopy(catalogue)
    result['forms'][GUIDE] = copy.deepcopy(review_form())
    return result


def render_review_payload(payload):
    """Validate the same version envelope before rendering a preview screening report."""
    from .descriptor_reporting import render_descriptors
    if not review_enabled():
        return None
    form = review_form()
    state = payload.get('descriptor_state')
    if not isinstance(state, dict) or state.get('investigation_id') != EXAM:
        return None
    version = payload.get('descriptor_version')
    if version != form['schema_hash']:
        # The production service continues to render every shipped historical version.
        return None
    from .reporting_bridge import structured_forms
    structured = structured_forms()
    base = structured['forms'][GUIDE]
    if (payload.get('guide_id') != GUIDE or payload.get('snapshot_id') != form['source_snapshot_id']
            or payload.get('template_id') != base['template_id']
            or payload.get('form_version') != structured.get('schema_hash', structured.get('version'))
            or payload.get('calculations') or payload.get('answers')):
        return {'valid': False, 'text': '', 'issues': [{'code': 'review_version_conflict', 'severity': 'error'}]}
    result = render_descriptors(form, state)
    return {**result, 'descriptor_report': {**result, 'kind': 'descriptor', 'investigation_id': EXAM},
            'descriptor_version': version, 'lung_rads_version': '2026', 'requires_clinician_signoff': True}
