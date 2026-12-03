"""Attach enhancement assessment to the actual lumbar MRI acquisition."""
SOURCE = {'id': 'acr-asnr-adult-spine', 'title': 'ACR–ASNR–SABI–SSR Practice Parameter for MRI of the Adult Spine',
          'url': 'https://www.acr.org/-/media/ACR/Files/Practice-Parameters/MR-Adult-Spine.pdf'}
NO_CONTRAST = 'unenhanced lumbar MRI only'
DIAGNOSTIC = 'matched precontrast and diagnostic postcontrast T1-weighted lumbar images'
LIMITED = 'IV contrast administration with nondiagnostic postcontrast lumbar images'


def apply(exam):
    sections = exam['sections']
    by_id = {section['id']: section for section in sections}
    technique = by_id['examination']
    method = next(field for field in technique['findings'] if field['id'] == 'method')
    method.update(label='Performed acquisition', text='The examination included [' + ' / '.join([NO_CONTRAST, DIAGNOSTIC, LIMITED]) + '].',
                  scope_change_prompt='Changing the acquisition clears contrast-dependent observations. Continue?')
    if SOURCE['id'] not in technique['source_ids']:
        technique['source_ids'] = [*technique['source_ids'], SOURCE['id']]
    cauda = by_id['cauda']
    cauda['findings'] = [field for field in cauda['findings'] if field['id'] != 'enhancement']
    panel = {
        'id': 'enhancement', 'label': 'Abnormal lumbar enhancement', 'group': 'Enhancement',
        'normal': 'No abnormal lumbar enhancement is seen on the acquired postcontrast images.',
        'source_ids': [SOURCE['id']], 'exclude_from_bulk_normal': True,
        'requires_scope': {'section_id': 'examination', 'finding_id': 'method', 'slot_id': 'slot-1', 'values': [DIAGNOSTIC]},
        'findings': [
            {'id': 'lesion', 'label': 'Enhancing lesion', 'text': 'An enhancing [vertebral / discal / epidural / intradural / paraspinal] lesion shows [rim / solid / nodular / heterogeneous] enhancement.'},
            {'id': 'size', 'label': 'Lesion size', 'text': 'The enhancing lesion measures __ mm.', 'requires_any': ['lesion'],
             'slot_overrides': {'slot-1': {'minimum': 0}}},
            {'id': 'pattern', 'label': 'Distribution', 'text': 'There is abnormal [discal / epidural / leptomeningeal / paraspinal] enhancement.'},
            {'id': 'cauda-enhancement', 'label': 'Cauda equina root enhancement', 'text': 'There is [smooth / nodular] cauda equina enhancement.'},
        ],
    }
    if 'enhancement' in by_id:
        sections[sections.index(by_id['enhancement'])] = panel
    else:
        sections.append(panel)
    exam['reviewed_at'] = '2026-12-03'
