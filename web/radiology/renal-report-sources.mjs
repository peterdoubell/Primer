const reports = new Set([
  'ra.solid-renal-masses',
  'ra.renal-cysts-bosniak',
  'mri.renal-mass',
  'mri.renal-cyst'
]);
const kidneyRows = {
  'right-kidney': ['kidney_right', 'Right kidney', 'FMA7204'],
  'left-kidney': ['kidney_left', 'Left kidney', 'FMA7205'],
  'right-adrenal': ['adrenal_gland_right', 'Right adrenal gland'],
  'left-adrenal': ['adrenal_gland_left', 'Left adrenal gland'],
  bladder: ['urinary_bladder', 'Urinary bladder'],
  ivc: ['inferior_vena_cava', 'Inferior vena cava']
};
const atlasGroups = {
  'right-renal-vein': ['FMA14335', 'Right renal vein'],
  'left-renal-vein': ['FMA14336', 'Left renal vein'],
  'right-ureter': ['FMA15571', 'Right ureter'],
  'left-ureter': ['FMA15572', 'Left ureter']
};
function nativeCT(exam, label, representation, text) {
  const params = new URLSearchParams({
    exam: 'ct.chest-abdomen-pelvis',
    label,
    representation,
    from: exam
  });
  const anchor = representation === 'model' ? 'source-surface' : 'ct-section';
  return { label: text, href: '/app/anatomy/ct-torso-s0028/index.html?' + params + '#' + anchor };
}
function atlas(exam, group, name) {
  return {
    label: name + ' in BodyParts3D',
    href:
      '/app/anatomy/bp3d-renal-4.3/index.html?' +
      new URLSearchParams({ from: exam, group }) +
      '#surface'
  };
}
export function renalSourcesFor(exam, key) {
  if (!reports.has(exam)) return null;
  if (Object.hasOwn(kidneyRows, key)) {
    const [label, name, fma] = kidneyRows[key];
    const links = [
      nativeCT(exam, label, 'clinical_image', name + ' on CT'),
      nativeCT(exam, label, 'schematic', 'Section map'),
      nativeCT(exam, label, 'model', 'CT-derived surface')
    ];
    if (fma) links.push(atlas(exam, fma, name));
    return { note: 'These CT views show the same label in torso case s0028.', links };
  }
  if (Object.hasOwn(atlasGroups, key)) {
    const [fma, name] = atlasGroups[key];
    return {
      note: 'Inspect the labelled reference anatomy. Patency and tumour extension require patient images.',
      links: [atlas(exam, fma, name)]
    };
  }
  if (key === 'right-collecting-system') {
    const query = new URLSearchParams({ from: exam, group: 'collecting' });
    return {
      note: 'The HRA right kidney model includes separately labelled minor calyces, major calyces and renal pelvis.',
      links: [
        {
          label: 'Explore the right collecting system',
          href: '/app/anatomy/hra-kidney-interior/index.html?' + query + '#surface'
        }
      ]
    };
  }
  if (key === 'renal-lesion') {
    const params = new URLSearchParams({ from: exam });
    const cyst = exam === 'mri.renal-cyst' || exam === 'ra.renal-cysts-bosniak';
    return {
      note: 'Compare published acquisitions and their source annotations. Enhancement and classification require the patient’s imaging protocol.',
      links: [
        {
          label: 'Compare renal cystic masses on CT and MRI',
          href: '/app/radiology/renal-mass-comparison/index.html?' + params
        },
        cyst
          ? nativeCT(exam, 'kidney_cyst_left', 'model', 'Left renal cyst source surface · CT s0028')
          : {
              label: 'Right renal lesion · original CT and 3D contour stack',
              href: '/app/anatomy/cptac-renal-contours/index.html?' + params
            }
      ]
    };
  }
  return null;
}
