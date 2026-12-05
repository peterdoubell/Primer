import { aorticSourcesFor } from './aortic-report-sources.mjs';
import { lumbarCTSources } from './lumbar-ct-report-sources.mjs';
import { renalSourcesFor } from './renal-report-sources.mjs';
import { sourcesFor as spineSourcesFor } from './spine-report-sources.mjs';

// Render only reviewed report/section matches. The report editor works independently of teaching links.
export function renderAdditionalRow(container, exam, section) {
  const entry = renalSourcesFor(exam, section) || spineSourcesFor(exam, section) || lumbarCTSources(exam, section) || aorticSourcesFor(exam, section);
  if (!entry) {
    container.remove();
    return;
  }
  const description = document.createElement('span');
  description.textContent = entry.note;
  container.append(description);
  for (const { label, href } of entry.links) {
    const link = document.createElement('a');
    link.textContent = label;
    link.href = href;
    link.target = '_blank';
    link.rel = 'noopener';
    container.append(' · ', link);
  }
  container.hidden = false;
}
