import { nativeCT } from './torso-report-link.mjs';
import { numberingCaseLink } from './spine-report-sources.mjs';

const report = 'ct.spine-lumbar';
const casePage = '/app/radiology/lumbar-pars-ct/index.html';
const boneViews = [
  ['clinical_image', 'Unmarked bone CT'],
  ['schematic', 'Section mask'],
  ['model', 'Rotate the source surface']
];

export function lumbarCTSources(exam, key) {
  if (exam !== report) return null;
  if (key === 'numbering') {
    return {
      note: 'These separate teaching cases show how whole-spine MRI and radiographs establish the published numbering convention. Confirm the reference on the patient study.',
      links: [numberingCaseLink(exam)]
    };
  }
  const body = /^(l[1-5]|s1)-body$/.exec(key);
  if (body || key === 'sacrum-and-sacroiliac-joints') {
    const lumbar = body && body[1] !== 's1';
    const level = lumbar ? body[1].toUpperCase() : 'sacrum';
    const label = lumbar ? 'vertebrae_' + level : 'sacrum';
    return {
      note: lumbar
        ? 'Case s0028 labels the whole ' + level + ' vertebra. The body and posterior elements share one mask.'
        : 'Case s0028 labels the whole sacrum. S1, the sacral alae and sacroiliac joint spaces have no separate masks.',
      links: boneViews.map(([mode, title]) => nativeCT(report, label, mode, title, 'bones'))
    };
  }
  if (key === 'relative-vertebral-body') {
    return {
      note: 'This teaching case shows a separately numbered L3 vertebra. The patient’s vertebral number remains indeterminate.',
      links: boneViews.map(([mode, title]) => nativeCT(report, 'vertebrae_L3', mode, title + ' · reference L3', 'bones'))
    };
  }
  if (key === 'pars-and-posterior-elements') {
    return {
      note: 'Compare author-marked fracture lines with follow-up CT. The separate s0028 model gives the bony landmarks.',
      links: [
        { label: 'Bilateral L5 pars defects and union', href: casePage + '#bilateral' },
        { label: 'Left L5 pars and pedicle fractures', href: casePage + '#pedicle' },
        nativeCT(report, 'vertebrae_L5', 'model', 'Whole L5 vertebra in 3D', 'bones')
      ]
    };
  }
  if (key === 'paraspinal') {
    return {
      note: 'The s0028 labels distinguish the two sides. Both intrinsic back muscle masks reach the upper scan boundary. Each link opens the CT and matching surface.',
      links: [
        ['autochthon_left', 'Left intrinsic back muscles'],
        ['autochthon_right', 'Right intrinsic back muscles'],
        ['iliopsoas_left', 'Left iliopsoas'],
        ['iliopsoas_right', 'Right iliopsoas']
      ].map(([label, name]) => nativeCT(report, label, 'clinical_image', name))
    };
  }
  return null;
}
