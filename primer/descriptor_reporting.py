"""Deterministic rendering of explicitly selected, source-backed descriptors.

This dependency-free module is shared with the reporting API. No selection,
measurement or normal statement is inferred from an unanswered control.
"""
import math
import re

MAX_REPEAT_INSTANCES = 50
ABSENT_LABEL = re.compile(r'(?:fracture|complications?|fistula|effusion|mass|lesion|collection|haematoma|haemorrhage|thrombosis|stenosis|foreign bod(?:y|ies)|hernia|aneurysm|tumour|spread|invasion|ossification|osteolysis|coalition|gas|air|blood|loose bodies|injury|mass effect|herniation)$|\b(?:fistula|fracture|foreign bod(?:y|ies))\b', re.I)
ABSENT_TAIL = r'(?:[.,]| (?:is|are|in|on|at|of|or|and|to|within|either|seen|identified)\b|$)'


def normal_line(label, text, group=''):
    """'Supraspinatus tendon: normal.' A heading that names a finding reads 'Fracture: none.'

    A label used twice in one study carries its group: 'Medial meniscus, anterior horn: normal.'
    A group that names the kind of structure gives 'Supraspinatus tendon' and 'Supraspinatus muscle'.
    """
    lowered = text.lower()
    absent = lowered.startswith('no ') and (
        re.match(re.escape(label.lower()) + '(?:e?s)?' + ABSENT_TAIL, lowered[3:]) or ABSENT_LABEL.search(label))
    kind = re.search(r' · ([a-z]+)s$', group)
    if kind:
        label += ' ' + kind.group(1)
    elif group:
        label = group + ', ' + re.sub(r'\b[A-Z][a-z]+\b', lambda word: word.group().lower(), label)
    return label + (': none.' if absent else ': normal.')


def section_scope_active(section, selections):
    """A scoped region exists only after its explicit acquisition choice."""
    scope = section.get('requires_scope')
    if not scope:
        return True
    control = selections.get(scope['section_id'], {})
    if not isinstance(control, dict) or control.get('normal') or control.get('not_assessed'):
        return False
    findings = control.get('findings', {})
    payload = findings.get(scope['finding_id'], {}) if isinstance(findings, dict) else {}
    return isinstance(payload, dict) and payload.get(scope['slot_id']) in scope['values']


def expand_repeated_sections(investigation, selections):
    """Expand explicit records without mutating the saved schema or selections."""
    expanded, values, issues = [], dict(selections), []
    for section in investigation['sections']:
        expanded.append(section)
        selected = selections.get(section['id'], {})
        if not isinstance(selected, dict) or 'instances' not in selected:
            continue
        location = {'section_id': section['id'], 'severity': 'error'}
        instances = selected['instances']
        if (not section.get('repeatable') or not isinstance(instances, list)
                or len(instances) > MAX_REPEAT_INSTANCES
                or set(selected) - {'normal', 'not_assessed', 'findings', 'instances'}
                or not isinstance(selected.get('findings', {}), dict)
                or any(type(selected.get(flag, False)) is not bool for flag in ('normal', 'not_assessed'))
                or selected.get('normal') or selected.get('not_assessed') or selected.get('findings')):
            issues.append({'code': 'invalid_repeat_instances', **location})
            values[section['id']] = {}
            continue
        values[section['id']] = {}
        for index, instance in enumerate(instances):
            key = section['id'] + '@' + str(index + 1)
            label = section.get('repeat_label', section['label']) + ' ' + str(index + 1)
            expanded.append(dict(section, id=key, label=label, normal=None, repeat_instance_label=label))
            values[key] = instance
            if isinstance(instance, dict) and not instance.get('not_assessed') and not instance.get('findings'):
                issues.append({'code': 'empty_repeat_instance', 'instance_index': index, **location})
    return dict(investigation, sections=expanded), values, issues



REPORT_FIELDS = ('clinical_history', 'comparison', 'protocol', 'impression', 'recommendation')


def format_study_report(investigation, fields, sections, assessments=()):
    """Compose the document in reading order using only supplied observations."""
    acquisition = investigation.get('report_protocol')
    selected_options = fields.get('protocol_options', [])
    confirmed_only = bool(acquisition and acquisition.get('confirmed_only'))
    if confirmed_only and not (selected_options or fields.get('protocol')):
        acquisition = None
    standard = (acquisition or {}).get('standard_text', '')
    protocol = [fields.get('protocol', standard if not selected_options else ''), *selected_options]
    findings = []
    examination = []
    for section in sections:
        if section['label'].casefold() in ('technique', 'protocol'):
            if acquisition:
                protocol.append(section['text'])
            else:
                examination.append(section['text'])
        else:
            label = section['label'].capitalize() if section['label'].isupper() else section['label']
            findings.append(label + ':\n' + section['text'])
    findings.extend(assessments)
    explicit_blank = 'protocol' in fields and not confirmed_only
    if not any(fields.values()) and not explicit_blank and not sections and not assessments:
        return ''
    def block(label, body):
        return label + ':\n' + (body or '[]')
    study = [investigation.get('report_title', investigation['title'])]
    if acquisition:
        heading = acquisition.get('heading') or ('Protocol' if investigation['modality'] == 'MRI' else 'Technique')
        study[0] += '\n' + block(heading, '\n'.join(filter(None, protocol)))
        study.append(block('Findings', '\n\n'.join(findings)))
    else:
        study.extend(examination + findings)
    return '\n\n'.join((block('Clinical history', fields.get('clinical_history')),
                        block('Comparison', fields.get('comparison')), '\n\n'.join(study),
                        block('Impression', fields.get('impression')),
                        block('Recommendation', fields.get('recommendation'))))

def classification_conflicts(investigation, selections):
    """Identify explicit incompatible observations without changing the reader's selections."""
    constraint = investigation.get('classification_constraint')
    if not constraint or not isinstance(selections, dict):
        return []
    def answers(key):
        row = selections.get(key)
        if isinstance(row, dict) and not row.get('normal') and not row.get('not_assessed'):
            fields = row.get('findings')
            if isinstance(fields, dict):
                return fields
        return {}
    control = answers(constraint['section_id']).get(constraint['finding_id'])
    if not isinstance(control, dict):
        return []
    value = control.get(constraint['slot_id'])
    issues = []
    for rule in constraint['rules']:
        if value not in rule['values']:
            continue
        for observation in rule['observations']:
            row = selections.get(observation['section_id'])
            if observation.get('normal'):
                selected = isinstance(row, dict) and row.get('normal') is True and not row.get('not_assessed')
            else:
                selected = isinstance(answers(observation['section_id']).get(observation['finding_id']), dict)
            if selected:
                issues.append({'code': 'conflicting_dissection_classification', 'severity': 'error',
                               'section_id': constraint['section_id'], 'finding_id': constraint['finding_id'],
                               'slot_id': constraint['slot_id'], 'conflicting_finding_id': observation['finding_id'],
                               'label': value + ' conflicts with ' + observation['label']})
    return issues


def render_descriptors(form, state):
    issues = []

    def problem(code, **location):
        issues.append({'code': code, 'severity': 'error', **location})

    if not isinstance(state, dict) or set(state) - {'investigation_id', 'selections', 'report_fields'}:
        return {'valid': False, 'text': '', 'sections': [], 'issues': [{'code': 'invalid_descriptor_state', 'severity': 'error'}]}
    investigation = next((x for x in form['investigations'] if x['id'] == state.get('investigation_id')), None)
    if investigation is None:
        return {'valid': False, 'text': '', 'sections': [], 'issues': [{'code': 'unknown_investigation', 'severity': 'error'}]}
    fields = state.get('report_fields', {})
    if 'report_fields' in state:
        protocol = investigation.get('report_protocol')
        valid_keys = set(REPORT_FIELDS) | {'protocol_options'}
        if investigation.get('report_format') != 3 or not isinstance(fields, dict) or set(fields) - valid_keys:
            problem('invalid_report_fields')
            fields = {}
        else:
            options = fields.get('protocol_options', [])
            if (not isinstance(options, list) or any(not isinstance(value, str) for value in options)
                    or len(options) != len(set(options))
                    or set(options) - set((protocol or {}).get('options', []))
                    or (not protocol and ('protocol' in fields or 'protocol_options' in fields))):
                problem('invalid_report_protocol')
                fields = {}
            elif any(not isinstance(value, str) or len(value) > 4000
                     or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', value)
                     for key, value in fields.items() if key != 'protocol_options'):
                problem('invalid_report_fields')
                fields = {}
            else:
                fields = {key: value.strip() for key, value in fields.items() if key != 'protocol_options' and (value.strip() or key == 'protocol')}
                if options:
                    fields['protocol_options'] = [item for item in protocol['options'] if item in options]
    selections = state.get('selections', {})
    if not isinstance(selections, dict) or len(selections) > 1000:
        return {'valid': False, 'text': '', 'sections': [], 'issues': [{'code': 'invalid_descriptor_selections', 'severity': 'error'}]}
    protocol = investigation.get('report_protocol') or {}
    verbatim_confirmed = bool(fields.get('protocol_options')) or any(
        option in fields.get('protocol', '') for option in protocol.get('options', []))
    if protocol.get('confirmed_only') and verbatim_confirmed:
        for scope in protocol.get('incompatible_scopes', []):
            if section_scope_active({'requires_scope': scope}, selections):
                section = next(row for row in investigation['sections'] if row['id'] == scope['section_id'])
                value = selections[scope['section_id']]['findings'][scope['finding_id']][scope['slot_id']]
                problem('conflicting_report_protocol', section_id=scope['section_id'],
                        finding_id=scope['finding_id'], slot_id=scope['slot_id'],
                        label='Confirmed acquisition conflicts with ' + section['label'] + ' (' + value +
                              '). Clear that selection or unconfirm the acquisition.')
    issues.extend(classification_conflicts(investigation, selections))
    original_ids = {section['id'] for section in investigation['sections']}
    for key in selections:
        if key not in original_ids:
            problem('unknown_descriptor_section', section_id=key)
    scoped_sections = []
    for section in investigation['sections']:
        if section_scope_active(section, selections):
            scoped_sections.append(section)
        else:
            selected = selections.get(section['id'], {})
            if (not isinstance(selected, dict) or set(selected) - {'normal','not_assessed','findings','instances'}
                    or any(type(selected.get(flag, False)) is not bool for flag in ('normal','not_assessed'))
                    or not isinstance(selected.get('findings', {}), dict)
                    or ('instances' in selected and not isinstance(selected['instances'], list))
                    or selected.get('normal') or selected.get('not_assessed')
                    or selected.get('findings') or selected.get('instances')):
                problem('inactive_descriptor_section', section_id=section['id'])
    investigation = dict(investigation, sections=scoped_sections)
    investigation, selections, repeated_issues = expand_repeated_sections(investigation, selections)
    issues.extend(repeated_issues)

    def active(finding, chosen, definitions, chain=None):
        chain = set() if chain is None else chain
        if finding['id'] in chain: return False
        return not finding.get('requires_any') or any(
            key in chosen and key in definitions and active(definitions[key], chosen, definitions, chain | {finding['id']})
            for key in finding['requires_any'])

    blocked_normals = set()
    for section in investigation['sections']:
        selected = selections.get(section['id'], {})
        chosen = selected.get('findings', {}) if isinstance(selected, dict) else {}
        if not isinstance(chosen, dict): continue
        definitions = {item['id']:item for item in section['findings']}
        for finding in section['findings']:
            if finding['id'] in chosen and active(finding, chosen, definitions):
                blocked_normals.update(finding.get('invalidates_normal', []))

    def statement(descriptor, values, section_id):
        location = {'section_id': section_id, 'finding_id': descriptor['id']}
        if not isinstance(values, dict) or len(values) > 100:
            problem('invalid_descriptor_values', **location)
            return None
        slots = {x['id']: x for x in descriptor['slots']}
        count = len(issues)
        for key in values:
            if key not in slots:
                problem('unknown_descriptor_slot', slot_id=key, **location)
        rendered = {}
        for key, slot in slots.items():
            value = values.get(key)
            if value is None or value == '':
                problem('missing_descriptor_value', slot_id=key, label=slot['label'], **location)
                continue
            if slot['kind'] == 'choice':
                if not isinstance(value, str) or value not in {x['value'] for x in slot['options']}:
                    problem('invalid_descriptor_choice', slot_id=key, **location)
                    continue
                rendered[key] = value
            elif slot['kind'] == 'number':
                try:
                    finite = type(value) in (int, float) and math.isfinite(value)
                except OverflowError:
                    finite = False
                if not finite:
                    problem('invalid_descriptor_number', slot_id=key, **location)
                    continue
                if ('minimum' in slot and value < slot['minimum']) or ('maximum' in slot and value > slot['maximum']):
                    problem('descriptor_number_out_of_range', slot_id=key, **location)
                    continue
                rendered[key] = format(value, '.15g')
            elif slot['kind'] == 'context':
                if not isinstance(value, str) or not value.strip() or len(value) > 4000 or re.search(r'[\x00-\x1f\x7f\[\]]|_{2,}|\b(?:TODO|TBD)\b', value, flags=re.I):
                    problem('invalid_descriptor_context', slot_id=key, **location)
                    continue
                rendered[key] = value.strip()
            else:
                problem('unsupported_descriptor_slot', slot_id=key, **location)
        if len(issues) != count:
            return None
        return ''.join(part.get('text', '') if 'text' in part else rendered[part['slot']] for part in descriptor['segments'])

    compact = investigation.get('report_format') in (2, 3)
    normal_summaries = {}
    if compact:
        active_sections = {section['id'] for section in investigation['sections']}
        for summary in investigation.get('normal_summaries', []):
            members = summary['section_ids']
            if all(key in active_sections and key not in blocked_normals
                   and isinstance(selections.get(key), dict)
                   and selections[key].get('normal') is True for key in members):
                normal_summaries.update({
                    key: summary['text'] if index == 0 else ''
                    for index, key in enumerate(members)
                })

    grouped = {}
    selected_count = 0
    normal_labels = [section['label'] for section in investigation['sections'] if section.get('normal')]
    for section in investigation['sections']:
        key = section['id']
        selection = selections.get(key, {})
        if not isinstance(selection, dict) or set(selection) - {'normal', 'not_assessed', 'findings'}:
            problem('invalid_descriptor_selection', section_id=key)
            continue
        if any(type(selection.get(flag, False)) is not bool for flag in ('normal', 'not_assessed')):
            problem('invalid_descriptor_selection', section_id=key)
            continue
        chosen = selection.get('findings', {})
        if not isinstance(chosen, dict) or len(chosen) > 100:
            problem('invalid_descriptor_findings', section_id=key)
            continue
        normal, unassessed = selection.get('normal', False), selection.get('not_assessed', False)
        if sum((normal, unassessed, bool(chosen))) > 1:
            problem('conflicting_descriptor_status', section_id=key)
            continue
        lines = []
        if normal:
            if key in blocked_normals:
                problem('conflicting_anatomic_normal', section_id=key)
                continue
            if not section.get('normal'):
                problem('normal_not_available', section_id=key)
            else:
                line = statement(section['normal'], {}, key)
                if line:
                    if not investigation.get('use_authored_normals'):
                        line = normal_line(section['label'], line, section.get('group', '')
                                           if normal_labels.count(section['label']) > 1 else '')
                    if line: lines.append(line)
        elif unassessed:
            lines.append(section['label'] + ': not assessed.')
        else:
            definitions = {x['id']: x for x in section['findings']}
            exclusive = {}
            for finding_id in chosen:
                if finding_id not in definitions:
                    problem('unknown_descriptor_finding', section_id=key, finding_id=finding_id)
            for descriptor in section['findings']:
                if descriptor['id'] not in chosen: continue
                if not active(descriptor, chosen, definitions):
                    problem('inactive_descriptor_finding', section_id=key, finding_id=descriptor['id'])
                    continue
                group = descriptor.get('exclusive_group')
                if group:
                    if group in exclusive:
                        problem('conflicting_descriptor_findings', section_id=key, finding_id=descriptor['id'])
                    exclusive[group] = descriptor['id']
                if descriptor.get('report') is not False:
                    selected_count += 1
                line = statement(descriptor, chosen[descriptor['id']], key)
                if line and descriptor.get('report') is not False: lines.append(line)
        if lines:
            if section.get('repeat_instance_label') and not unassessed:
                lines = [section['repeat_instance_label'] + ':\n' + '\n'.join(lines)]
            report_id = section.get('report_section_id') or key
            group = grouped.setdefault(report_id, {'section_id': report_id, 'label': section.get('report_section_label') or section['label'], 'lines': [], 'status': 'not_assessed' if unassessed else 'provided'})
            if not unassessed: group['status'] = 'provided'
            for line in lines:
                if line not in group['lines']: group['lines'].append(line)
    rendered_sections = [{'section_id': x['section_id'], 'label': x['label'], 'text': '\n'.join(('• ' + line if compact else line) for line in x['lines']), 'status': x['status']} for x in grouped.values()]
    valid = not issues
    text = ('\n\n'.join(x['label'] + (':\n' if compact else '\n') + x['text'] for x in rendered_sections)
            if investigation.get('report_format') != 3 else format_study_report(investigation, fields, rendered_sections))
    return {'valid': valid, 'issues': issues, 'sections': rendered_sections,
            'text': text if valid else '',
            'investigation_id': investigation['id'], 'selected_finding_count': selected_count}
