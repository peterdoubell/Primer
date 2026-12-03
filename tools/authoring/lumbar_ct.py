"""Selectable findings for routine lumbar CT, including bone and soft-tissue reconstructions."""


def sections(row, finding):
    def ct_row(identifier, label, group, normal, findings, references=('acr-low-back',)):
        result = row(identifier, label, group, normal, findings)
        result['source_ids'] = list(references)
        if normal is None:
            result['exclude_from_bulk_normal'] = True
        return result

    # These are reporting designations, not a diagnosis of sacralisation or lumbarisation.
    schemes = ['L4–L5', 'L4–S1', 'L5–S1', 'L6–S1']
    uncertain = 'indeterminate on the available images'
    def numbered(section, allowed):
        section['requires_scope'] = {'section_id': 'numbering', 'finding_id': 'convention', 'slot_id': 'slot-1',
                                     'values': allowed}
        return section

    relative_body = 'the [first / second / third / fourth / fifth / sixth] vertebra cranial to the lowest mobile disc'
    rows = [
        ct_row('examination', 'Examination performed', 'Technique', None, [
            finding('quality', 'Technical limitation', 'Assessment is limited by [motion / metal artefact / incomplete coverage].')]),
        ct_row('numbering', 'Vertebral numbering for level-specific rows', 'Overview', None, [
            {**finding('convention', 'Lowest mobile disc designation', 'The designation of the lowest mobile disc is ['
                       + ' / '.join([*schemes, uncertain]) + '].'),
             'scope_change_prompt': 'Changing vertebral numbering clears findings entered for individual levels. Continue?'},
            finding('basis', 'Numbering basis', 'Level assignment is based on [counting inferiorly from C2 on whole-spine imaging / '
                    'correlation with a numbered prior examination / provisional numbering on regional imaging].'),
            finding('transition', 'Transitional anatomy', 'There is a transitional lumbosacral vertebra with '
                    '[unilateral pseudoarticulation / bilateral pseudoarticulation / unilateral fusion / bilateral fusion / '
                    'pseudoarticulation on one side and fusion on the other].')], ('whole-spine-count',)),
        ct_row('alignment', 'Lumbar alignment', 'Overview', 'Lumbar sagittal alignment is maintained.', [
            finding('listhesis', 'Listhesis', 'There is [anterolisthesis / retrolisthesis] at the [lowest / second-lowest / third-lowest] mobile disc space measuring __ mm.'),
            finding('curve', 'Coronal curve', 'There is a [right-convex / left-convex] lumbar curvature.')]),
        ct_row('cauda', 'Thecal sac and neural assessment', 'Neural structures', None, [
            finding('limit', 'Root assessment limited', 'Individual intrathecal roots are poorly delineated on this CT.'),
            finding('sac', 'Visible thecal sac effacement', 'There is visible thecal sac effacement at the [lowest / second-lowest / third-lowest] mobile disc space on the soft-tissue images.'),
            finding('obscured', 'Indistinct thecal sac', 'The thecal sac margins cannot be reliably delineated on this CT.')],
            ('acr-low-back', 'ct-thecal-sac')),
    ]
    # A descriptive location remains usable when the absolute numeric level is uncertain.
    relative = ct_row('relative-level', 'Finding relative to the lumbosacral junction', 'Overview', None, [
        finding('site', 'Disc space relative to sacrum', 'At the [lowest / second-lowest / third-lowest] mobile disc space '
                'there is [disc height loss / disc vacuum phenomenon / central canal narrowing / spondylolisthesis].'),
        finding('recess', 'Lateral recess relative to sacrum', 'There is [right / left / bilateral] lateral recess narrowing at the '
                '[lowest / second-lowest / third-lowest] mobile disc space.'),
        finding('foramen', 'Foramen relative to sacrum', 'There is [right / left / bilateral] foraminal narrowing at the '
                '[lowest / second-lowest / third-lowest] mobile segment.')], ('whole-spine-count', 'acr-low-back'))
    relative.update(repeatable=True, repeat_label='Additional relative level')
    rows.append(numbered(relative, [uncertain]))
    relative_fracture = ct_row('relative-vertebral-body', 'Vertebral body relative to the lowest mobile disc',
                               'Overview', None, [
        finding('fracture', 'Vertebral fracture', f'There is a [superior endplate / inferior endplate / posterior wall / burst] '
                f'fracture of {relative_body}.'),
        finding('height', 'Height loss', f'There is [anterior / central / posterior] height loss of __ % in {relative_body}.'),
        finding('retropulsion', 'Retropulsion', 'A fracture fragment projects __ mm into the canal.', ['fracture']),
        finding('lesion', 'Bone lesion', f'There is a [lytic / sclerotic / mixed-density] lesion in {relative_body}.'),
    ], ('whole-spine-count', 'acr-low-back'))
    relative_fracture.update(repeatable=True, repeat_label='Additional vertebral body')
    rows.append(numbered(relative_fracture, [uncertain]))
    for level in ('L1', 'L2', 'L3', 'L4', 'L5', 'L6', 'S1'):
        allowed = {'L5': ['L4–L5', 'L5–S1', 'L6–S1'], 'L6': ['L6–S1']}.get(level, schemes)
        rows.append(numbered(ct_row(level.lower() + '-body', level + ' vertebral body', 'Vertebrae',
                           f'The {level} vertebral body has preserved height and no visible fracture.', [
            {**finding('fracture', 'Body fracture', f'There is a [superior endplate / inferior endplate / posterior wall / burst] fracture of {level}.'),
             'invalidates_normal': ['sacrum-and-sacroiliac-joints'] if level == 'S1' else []},
            finding('height', 'Height loss', f'The {level} vertebral body has [anterior / central / posterior] height loss of __ %.'),
            finding('retropulsion', 'Retropulsion', f'A {level} fracture fragment projects __ mm into the canal.', ['fracture']),
            finding('lesion', 'Focal bone lesion', f'There is a [lytic / sclerotic / mixed-density] lesion in the {level} vertebral body.')]), allowed))
    disc_spaces = [
        ('L1', 'L2', schemes), ('L2', 'L3', schemes), ('L3', 'L4', schemes),
        ('L4', 'L5', ['L4–L5', 'L5–S1', 'L6–S1']), ('L4', 'S1', ['L4–S1']),
        ('L5', 'S1', ['L5–S1']), ('L5', 'L6', ['L6–S1']), ('L6', 'S1', ['L6–S1']),
    ]
    for upper, lower, allowed in disc_spaces:
        first = len(rows)
        level = upper + '–' + lower
        prefix = upper.lower() + '-' + lower.lower()
        rows.extend([
            ct_row(prefix + '-disc', 'Disc and endplates', level, f'Disc height is maintained at {level}.', [
                finding('height', 'Disc height loss', f'There is [mild / moderate / severe] disc height loss at {level}.'),
                finding('vacuum', 'Disc vacuum', f'There is intradiscal gas at {level}.'),
                finding('endplates', 'Endplate change', f'There is [endplate sclerosis / marginal osteophyte formation / endplate erosion] at {level}.'),
                finding('disc', 'Visible displaced disc material', f'At {level} displaced disc material extends into the '
                        '[central canal / right subarticular zone / left subarticular zone / right foramen / left foramen].')]),
            ct_row(prefix + '-canal', 'Central canal', level, f'There is no osseous central canal narrowing at {level}.', [
                finding('stenosis', 'Canal narrowing', f'There is [mild / moderate / severe] central canal narrowing at {level}.'),
                finding('cause', 'Contributing structure', f'At {level} the canal is narrowed by '
                        '[a disc-osteophyte complex / facet hypertrophy / retropulsed bone / thickened ligamentum flavum / epidural fat].', ['stenosis'])],
                ('acr-low-back', 'ct-thecal-sac'))])
        for side in ('right', 'left'):
            location = f'{side} {level}'
            for key, label, structure in (('recess', 'lateral recess', 'lateral recess'), ('foramen', 'foramen', 'neural foramen')):
                rows.append(ct_row(f'{prefix}-{side}-{key}', f'{side.title()} {label}', level,
                                   f'There is no osseous narrowing of the {location} {structure}.', [
                    finding('stenosis', 'Narrowing', f'There is [mild / moderate / severe] narrowing of the {location} {structure}.'),
                    finding('cause', 'Contributing structure', f'The {location} {structure} is narrowed by '
                            '[osteophytes / hypertrophic facet bone / displaced disc material / fracture fragments].', ['stenosis'])]))
            rows.append(ct_row(f'{prefix}-{side}-facet', side.title() + ' facet joint', level,
                               f'The {location} facet joint is aligned without significant arthropathy.', [
                finding('arthropathy', 'Facet arthropathy', f'There is [mild / moderate / severe] {location} facet arthropathy.'),
                finding('change', 'Facet detail', f'The {location} facet joint shows '
                        '[joint space narrowing / subchondral sclerosis / marginal osteophytes / vacuum phenomenon / joint widening].')]))
        for section in rows[first:]:
            numbered(section, allowed)
    rows.extend([
        ct_row('pars-and-posterior-elements', 'Pars and posterior elements', 'Vertebrae',
               'The pars interarticularis is intact bilaterally. The other posterior elements are intact.', [
                   finding('pars', 'Pars defect', f'There is a [right / left / bilateral] pars defect of {relative_body}.'),
                   finding('margins', 'Defect margins', 'The pars defect shows [sclerotic corticated margins / a thin cortical fissure].', ['pars']),
                   finding('union', 'Interval union', f'Compared with prior CT, bridging bone spans the previous [right / left / bilateral] '
                           f'pars defect of {relative_body}.'),
                   finding('fracture', 'Posterior element fracture', f'There is a [right pedicle / left pedicle / right lamina / left lamina / '
                           f'right transverse process / left transverse process / spinous process / right articular process / left articular process] fracture of {relative_body}.')],
               ('acr-low-back', 'ct-pars')),
        ct_row('paraspinal', 'Paraspinal tissues', 'Additional findings', 'No focal collection is seen in the visualised paraspinal tissues.', [
            finding('atrophy', 'Muscle atrophy', 'There is [right / left / bilateral] fatty atrophy of the paraspinal muscles.'),
            finding('collection', 'Collection', 'There is a [right / left / midline] [paraspinal / psoas / posterior subcutaneous] collection.')]),
        ct_row('sacrum-and-sacroiliac-joints', 'Sacrum and sacroiliac joints', 'Additional findings',
               'No fracture is seen in the imaged sacrum. The imaged sacroiliac joints are aligned.', [
                   finding('fracture', 'Sacral fracture', 'A fracture involves the [right sacral ala / left sacral ala / central sacrum].'),
                   finding('joint', 'Sacroiliac joint change', 'There is [right / left / bilateral] sacroiliac '
                           '[erosion / sclerosis / ankylosis / joint widening].')]),
    ])
    return rows
