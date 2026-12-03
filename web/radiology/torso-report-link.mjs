export function nativeCT(exam, label, representation, text, area) {
  const params = new URLSearchParams({
    exam: 'ct.chest-abdomen-pelvis',
    label,
    representation,
    from: exam
  });
  if (area) params.set('row', area);
  const anchor = representation === 'model' ? 'source-surface' : 'ct-section';
  return { label: text, href: '/app/anatomy/ct-torso-s0028/index.html?' + params + '#' + anchor };
}
