import { openNativeStudy } from '../native-sections/reader.mjs';

function gradesTable(record, { select }) {
  const names = [
    'Pfirrman grade',
    'Modic',
    'UP endplate',
    'LOW endplate',
    'Spondylolisthesis',
    'Disc herniation',
    'Disc narrowing',
    'Disc bulging'
  ];
  const binary = (v) => (v === '1' ? 'Present' : v === '0' ? 'Absent' : 'Unspecified');
  for (const r of record.grades) {
    const tr = document.createElement('tr'),
      th = document.createElement('th'),
      button = document.createElement('button');
    button.textContent = 'Disc ' + r['IVD label'];
    th.scope = 'row';
    button.type = 'button';
    button.onclick = () => select(200 + Number(r['IVD label']));
    th.append(button);
    tr.append(th);
    for (const value of [
      r[names[0]],
      r.Modic === '0' ? 'None recorded' : r.Modic,
      binary(r[names[2]]) + ' / ' + binary(r[names[3]]),
      ...names.slice(4).map((k) => binary(r[k]))
    ]) {
      const td = document.createElement('td');
      td.textContent = value;
      tr.append(td);
    }
    document.getElementById('grades').append(tr);
  }
}
openNativeStudy({
  modality: 'MRI',
  signature: 'f3359ff6f91c9631c89a5c3d63710d5a89773c713aa53b68c6a36ce23435aff4',
  codes: [1, 2, 3, 4, 5, 6, 7, 8, 100, 201, 202, 203, 204, 205, 206, 207, 208],
  shape: [126, 512, 675],
  prefix: '/source-media/reference-media/lesson-sources/spider-lumbar-011/',
  referrers: [
    'ra.mri-lumbar-disc',
    'mri.spine-lumbar-contrast',
    'msk.mri-spine-lumbar-postoperative',
    'msk.mri-lumbosacral-plexus',
    'mri.thoracolumbar-trauma',
    'ra.thoracolumbar-injury'
  ],
  returnLabel: 'Return to the referring spine report',
  groups: ['vertebra', 'disc', 'canal'],
  defaultCode: 202,
  onReady: gradesTable,
  describeSample(record, point, value) {
    const original = [record.shape[0] - 1 - point[0], record.shape[1] - 1 - point[1], point[2]];
    return 'Original MHA index ' + original.join(', ') + ' · stored MR signal ' + value;
  },
  describeSource(record) {
    return (
      'SPIDER validation series 11_t2_SPACE · 1.5 T · 3D T2 SPACE · TE 124 ms · TR 1000 ms. Released grid ' +
      record.shape.join(' × ') +
      ', spacing ' +
      record.spacingMm.map((v) => v.toLocaleString('en-US', { maximumFractionDigits: 4 })).join(' × ') +
      ' mm. The original MetaImage has left, posterior and superior positive axes. The display reverses the first two array axes losslessly. Intensities are stored MRI signal values.'
    );
  }
});
