'use strict';
const query = new URLSearchParams(location.search);
const sourceReport = query.get('from');
if (sourceReport === 'gallbladder-panels') {
  const link = document.getElementById('study-return');
  link.href = '/app/radiology/gallbladder-panels/index.html';
  link.textContent = 'Return to the published gallbladder images';
} else if (['ra.biliary-duct-pathology','ra.ultrasound-gallbladder','ra.liver-masses','ra.liver-lirads','ct.liver-mass','ct.liver-lirads','ct.liver-lirads-calculated'].includes(sourceReport)) {
  const link = document.getElementById('study-return');
  link.href = '/app/#/radiology/' + sourceReport;
  link.textContent = 'Return to reporting reference';
}
