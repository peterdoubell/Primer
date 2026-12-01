(async () => {
  const $ = id => document.getElementById(id), status = message => { $('status').textContent = message; };
  const response = await fetch('/api/radiology/reporting/lung-rads-review');
  if (!response.ok) { status('v2026 review is not enabled in this environment.'); return; }
  const data = await response.json(), exam = data.investigation_id;
  const key = 'primer-lung-rads-2026-synthetic-review';
  let builder;
  function open(initialState) {
    const next = window.PrimerStructuredReporting.render(data, {investigationId: exam, initialState});
    builder?.dispose(); builder = next; $('builder').replaceChildren(builder);
  }
  open(); status('v2026 review loaded. No category is selected.');
  $('save').onclick = () => { localStorage.setItem(key, JSON.stringify(builder.getState())); status('Saved synthetic draft including its schema version.'); };
  $('reopen').onclick = () => {
    const raw = localStorage.getItem(key);
    if (!raw) { status('No saved synthetic draft.'); return; }
    try { open(JSON.parse(raw)); status('Reopened saved draft with its original schema.'); } catch (error) { status(error.message); }
  };
  $('historical').onclick = () => {
    const [version, form] = Object.entries(data.descriptor_form.historical_versions)[0];
    const selected = form.investigations.find(i => i.id === exam), row = selected.sections.find(r => r.anatomy_id === 'lung-rads-category');
    open({descriptor_version: version, investigation_id: exam, selections: {[row.id]: {findings: {[row.findings[0].id]: {'slot-1': '4A'}}}}});
    status('Historical v2022 example opened with the unchanged v2022 schema.');
  };
  $('fast').onclick = () => { $('exported').value = data.quick_report.dictation.text; };
  $('normal').onclick = () => { $('exported').value = data.quick_report.normal; };
  $('save-text').onclick = () => { localStorage.setItem(key + '-text', $('exported').value); status('Saved exact exported text.'); };
  $('reopen-text').onclick = () => { $('exported').value = localStorage.getItem(key + '-text') || ''; status('Reopened exact exported text.'); };
  $('copy-text').onclick = async () => {
    try { await window.PrimerStructuredReporting.copyReport($('exported').value, data.quick_report.title); status('Exported report copied.'); }
    catch (error) { status(error.message); }
  };
  $('route').onclick = async () => {
    const params = new URLSearchParams({title: $('order').value, intent: $('intent').value});
    const result = await fetch('/api/radiology/reporting/lung-rads-review/route?' + params);
    const route = await result.json(); $('route-result').textContent = route.investigation_id || 'No automatic route; confirm exam intent / use the diagnostic workflow.';
  };
})().catch(error => { document.getElementById('status').textContent = error.message; });
