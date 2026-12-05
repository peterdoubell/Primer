const primary = new Set(['ra.mri-lumbar-disc', 'mri.spine-lumbar-contrast']);
const injury = new Set(['mri.thoracolumbar-trauma', 'ra.thoracolumbar-injury']);
const labels = {
  vertebra: 'Inspect the labelled vertebrae on MRI and in 3D',
  disc: 'Inspect the numbered discs and their published grades',
  canal: 'Explore the spinal canal on MRI and in 3D'
};

export function numberingCaseLink(exam) {
  return {
    label: 'Compare four published whole-spine numbering cases',
    href: '/app/radiology/vertebral-numbering/index.html?' + new URLSearchParams({ from: exam })
  };
}

export function sourcesFor(exam, key) {
  const plexusRoot = exam === 'msk.mri-brachial-plexus' && /^(?:right|left)-(c[5-8]|t1)-root$/.exec(key);
  const cervicalCord = exam === 'neuro.mri-spine-cervical' && key === 'neural';
  if (plexusRoot || cervicalCord) {
    const level = plexusRoot ? plexusRoot[1].toUpperCase() : 'cord';
    const path = '/app/radiology/cervical-rootlets-mri/index.html?' + new URLSearchParams({ from: exam, level });
    return {
      note: plexusRoot
        ? 'This reference groups dorsal and ventral rootlets from both sides at the indicated spinal level. Assess the individual exiting root and any injury on the patient examination.'
        : 'The source scan has a manual spinal cord mask and separate level-specific rootlet annotations.',
      links: [{label: plexusRoot ? 'Inspect ' + level + ' rootlets on MRI and in 3D' : 'Inspect the cervical cord on MRI and in 3D', href: path}]
    };
  }
  let group;
  if (primary.has(exam)) {
    if (key === 'numbering' || /^l[1-5]-body$/.test(key)) group = 'vertebra';
    if (/^l[1-5]-(l[2-5]|s1)-disc$/.test(key)) group = 'disc';
    if (/^l[1-5]-(l[2-5]|s1)-canal$/.test(key)) group = 'canal';
  } else if (exam === 'msk.mri-spine-lumbar-postoperative') {
    if (key.endsWith('-disc-operative-bed')) group = 'disc';
    if (key.endsWith('-central-canal')) group = 'canal';
  } else if (injury.has(exam)) {
    if (key === 'disc' || key === 'canal') group = key;
    if (key === 'coverage' || /^l[1-5]$/.test(key)) group = 'vertebra';
  }
  if (!group) return null;
  const link = '/app/radiology/lumbar-source-mri/index.html?' + new URLSearchParams({ from: exam, group });
  let note = 'SPIDER uses source ordinals. Establish the clinical level from independent numbering evidence.';
  if (exam === 'msk.mri-spine-lumbar-postoperative') {
    note += ' This separate T2 study provides native anatomy. Hardware and the operative bed require the postoperative acquisition.';
  } else if (injury.has(exam)) {
    note += ' The source study comes from a low-back-pain cohort. Assess injury on the trauma examination.';
  } else if (group === 'canal') {
    note += ' The released canal mask shows extent. Canal stenosis and root compromise require patient-specific assessment.';
  }
  return {
    note,
    links: [
      { label: labels[group], href: link },
      { label: 'Rotate the corresponding source surfaces', href: link + '&view=model#model' },
      ...(primary.has(exam) && key === 'numbering' ? [numberingCaseLink(exam)] : [])
    ]
  };
}
