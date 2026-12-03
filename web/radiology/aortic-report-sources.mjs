const casePage = '/app/radiology/aortic-dissection-cta/index.html';
const reviewedSections = new Set([
  'dissection-class',
  'proximal-descending-thoracic-aorta',
  'mid-descending-thoracic-aorta',
  'aorta-at-diaphragm'
]);

export function aorticSourcesFor(exam, key) {
  if (exam !== 'ra.ct-acute-aortic-syndrome' || !reviewedSections.has(key)) return null;
  const study = casePage + '?from=ra.ct-acute-aortic-syndrome';
  return {
    note: 'Compare the two source-labelled channels in Graz case 17. The regional report landmarks and entry tears have no separate masks.',
    links: [
      { label: 'True lumen on CTA', href: study + '&structure=1&view=raw' },
      { label: 'False lumen on CTA', href: study + '&structure=2&view=raw' },
      { label: 'Inspect the paired section masks', href: study + '&structure=2&view=map' },
      { label: 'Rotate both lumens and cut through the CTA', href: study + '&view=model#model' }
    ]
  };
}
