"""Keep a case-dependent contrast finding available in the editable report only."""
from primer.report_templates import quick_report


def test_postoperative_lumbar_mri_scar_requires_a_case_specific_choice():
    report = quick_report('msk.mri-spine-lumbar-postoperative')
    scar = 'Enhancing epidural fibrosis without mass effect.'
    assert scar in report['template']
    for draft in (report['normal'], report['dictation']['text']):
        assert scar not in draft
        assert 'No recurrent disc herniation.' in draft
    assert 'Epidural fibrosis encasing the [] nerve root.' in report['template']
