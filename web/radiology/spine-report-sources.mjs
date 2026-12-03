const primary = new Set(['ra.mri-lumbar-disc', 'mri.spine-lumbar-contrast']);
const injury = new Set(['mri.thoracolumbar-trauma', 'ra.thoracolumbar-injury']);
const labels = {
  vertebra: 'Inspect the labelled vertebrae on MRI and in 3D',
  disc: 'Inspect the numbered discs and their published grades',
  canal: 'Explore the spinal canal on MRI and in 3D'
};

export function sourcesFor(exam, key) {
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
      { label: 'Rotate the corresponding source surfaces', href: link + '&view=model#model' }
    ]
  };
}
