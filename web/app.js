/* The Primer — front-end application. Vanilla JS, no build step.
   Accessible (keyboard, ARIA, focus, reduced-motion, dark mode), age-adaptive,
   hash-routed, and game-like. */
'use strict';

// A hosted copy keeps its reader for a month, and then the cookie lapses —
// mid-quiz, as often as not. The server answers 401 rather than summoning the
// browser's own credential box, so it falls to the app to walk the reader to
// the book's sign-in page and remember where they were. Anything else shows
// them the generic "lost its train of thought" card, from which the only
// escape is a reload they have no reason to try.
function toSignIn() {
  const here = location.pathname + location.search + location.hash;
  location.assign('/sign-in?next=' + encodeURIComponent(here));
}

const api = {
  async get(path) { const r = await fetch(path); if (r.status === 401) return toSignIn(), new Promise(() => {}); if (!r.ok) throw await r.json().catch(() => ({ error: r.statusText })); return radiologyPresentation(await r.json()); },
  async post(path, body) { const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }); if (r.status === 401) return toSignIn(), new Promise(() => {}); if (!r.ok) throw await r.json().catch(() => ({ error: r.statusText })); return r.json(); },
};

// Presentation policy: source records stay intact, but radiology views show no
// histology, microscopy slides, or publisher figures containing those panels.
function histologyFigure(asset) {
  if (!asset || typeof asset !== 'object' || !asset.src) return false;
  const context = asset.source_context || {};
  const types = [asset.modality, asset.image_type, asset.kind,
    ...Object.values(context.panel_types || {}),
    ...(asset.ancillary_panels || []).map(panel => panel.kind)];
  return types.some(type => /histolog|histopath|photomicrograph/i.test(type || ''))
    || /histolog|histopath|photomicrograph|original-microscopy/i.test([asset.id, asset.src].join(' '));
}

function withoutHistologyFigures(value) {
  if (Array.isArray(value)) return value.filter(item => !histologyFigure(item)).map(withoutHistologyFigures);
  if (!value || typeof value !== 'object') return value;
  return Object.fromEntries(Object.entries(value)
    .filter(([, item]) => !histologyFigure(item))
    .map(([key, item]) => [key, withoutHistologyFigures(item)]));
}

function radiologyPresentation(data) {
  if (!data || typeof data !== 'object') return data;
  if (Array.isArray(data)) return data.map(radiologyPresentation);
  if (data.radiology_reference) {
    const ref = data.radiology_reference = withoutHistologyFigures(data.radiology_reference);
    data.lesson_media = withoutHistologyFigures(data.lesson_media);
    const visible = new Set([...(ref.key_images || []), ...(ref.structure_atlas || [])].map(image => image.id));
    if (ref.walkthrough) for (const step of [ref.walkthrough.start, ...(ref.walkthrough.steps || [])]) {
      if (step && step.images) step.images = step.images.filter(id => visible.has(id));
    }
  }
  for (const key of ['nodes', 'node', 'modules', 'results']) if (data[key]) data[key] = radiologyPresentation(data[key]);
  return data;
}

const S = { state: null, domains: [], view: 'today', stage: 2, speak: true, curriculum: null,
  visualGallery: null, knowledgeMapIndex: null, restoreFocus: null, readerTitle: null };
// The review deck's document-level keydown handler, held here so leaving the
// page can remove it deterministically — its old self-removal only fired on
// the *next* keypress after the deck was gone.
let _reviewKeyHandler = null;
// Every route change retires the reader-context request that preceded it. A
// slow response for DNA must never repopulate the spine after the reader has
// already turned to Today (or to a different lesson that also links DNA).
let _readerContextSeq = 0;
const $ = (s, r = document) => r.querySelector(s);
const STAGE_NAMES = ['Seedling', 'Sprout', 'Sapling', 'Tree', 'Grove', 'Forest'];
const STAGE_SPANS = ['Ages 3–5 · preschool', 'Ages 6–9 · primary school',
  'Ages 10–13 · middle school', 'Ages 14–17 · secondary school',
  'Undergraduate level', 'Master’s level · graduate study'];
// Use the same stage metadata as the learner profile when it is available.
// The fallback keeps links and older saved state readable during an upgrade.
function learningStages() {
  return STAGE_NAMES.map((name, i) => {
    const stage = (S.state && S.state.stages || []).find(item => item.i === i);
    return { i, name: stage && stage.name || name, span: stage && stage.span || STAGE_SPANS[i] };
  });
}
function learningStage(stage, fallbackName) {
  const stages = learningStages();
  const index = stage != null && stage !== '' ? Number(stage) : null;
  return stages.find(item => item.i === index) || stages.find(item => item.name === fallbackName)
    || { name: fallbackName || 'Learning stage', span: '' };
}
function stageLabel(stage, fallbackName) {
  const info = learningStage(stage, fallbackName);
  return info.name + (info.span ? ' · ' + info.span : '');
}

function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null) continue;
    if (k === 'class') e.className = v;
    else if (k === 'html') e.innerHTML = v;
    else if (k === 'dataset') Object.assign(e.dataset, v);
    else if (k.startsWith('on') && typeof v === 'function') e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for (const kid of kids) { if (kid == null) continue; e.append(kid.nodeType ? kid : document.createTextNode(kid)); }
  return e;
}
// Semantic button helper — everything clickable is a real <button>.
function btn(props, ...kids) { return el('button', { type: 'button', ...props }, ...kids); }

/* ---------------- drawn glyphs ----------------
   The book's own plates, in the hand of its period: every mark is an engraved
   pictogram of the sort a neo-Victorian primer would carry — compass rose,
   reading glass, retort, pendulum, punched card, the rod of Asclepius — drawn
   for this book alone on one 24-unit plate. Two weights only: the main line
   (1.5) and a fine engraving line (0.85) for hatching, rules and detail, with
   small inked gems where the Diamond Age would put them. Everything inherits
   currentColor, so a mark gilds by day and phosphoresces at night, and each is
   a plain noun a child can name aloud — the only test an icon here must pass. */
const GLYPHS = {
  // A sun clearing a hatched horizon, a gem at its zenith: today's reading.
  today: '<path d="M2.8 17.6h18.4"/><path d="M6.8 17.6a5.2 5.2 0 0 1 10.4 0"/><path d="M12 6.6v2.6M5.7 9.4l1.7 1.7M18.3 9.4l-1.7 1.7M2.9 14.2h2.4M18.7 14.2h2.4"/><path stroke-width=".85" d="M6.2 20.3h11.6M9.2 22.6h5.6"/><path d="M12 3.3l0.72 0.9 -0.72 0.9 -0.72 -0.9 z" fill="currentColor" stroke="none"/>',
  // A compass rose on a fine ring: the whole map of what can be learned.
  atlas: '<circle cx="12" cy="12" r="7.6" stroke-width=".85"/><path d="M12.00 2.60 L13.70 10.30 L21.40 12.00 L13.70 13.70 L12.00 21.40 L10.30 13.70 L2.60 12.00 L10.30 10.30z"/><path stroke-width=".85" d="M12 2.6v18.8M2.6 12h18.8"/><path stroke-width=".85" d="M7.4 7.4l2.9 2.9M16.6 7.4l-2.9 2.9M7.4 16.6l2.9-2.9M16.6 16.6l-2.9-2.9"/><circle cx="12" cy="12" r="1.05" fill="currentColor" stroke="none"/>',
  // A gem-cornered frame around a small landscape: the plates and pictures.
  gallery: '<path d="M3.4 4.4h17.2v15.2H3.4z"/><path stroke-width=".85" d="M5.8 6.8h12.4v10.4H5.8z"/><path d="M7.4 15.6l3.2-3.9 2.3 2.6 1.6-1.8 2.4 3.1"/><circle cx="15.3" cy="9.6" r="1.25"/><path d="M3.4 3.5l0.72 0.9 -0.72 0.9 -0.72 -0.9 z" fill="currentColor" stroke="none"/><path d="M20.6 3.5l0.72 0.9 -0.72 0.9 -0.72 -0.9 z" fill="currentColor" stroke="none"/><path d="M3.4 18.7l0.72 0.9 -0.72 0.9 -0.72 -0.9 z" fill="currentColor" stroke="none"/><path d="M20.6 18.7l0.72 0.9 -0.72 0.9 -0.72 -0.9 z" fill="currentColor" stroke="none"/>',
  // A deck of index cards, the front one ruled: the cards that come back.
  review: '<path d="M7.6 5.6V4.4A1.4 1.4 0 0 1 9 3h9.6A1.4 1.4 0 0 1 20 4.4v11.2a1.4 1.4 0 0 1-1.4 1.4H17"/><path d="M4 8.4A1.4 1.4 0 0 1 5.4 7h10.2A1.4 1.4 0 0 1 17 8.4v11.2a1.4 1.4 0 0 1-1.4 1.4H5.4A1.4 1.4 0 0 1 4 19.6z"/><path stroke-width=".85" d="M7 11.4h7M7 14.2h7M7 17h4.2"/><path d="M14.2 16.4l0.64 0.8 -0.64 0.8 -0.64 -0.8 z" fill="currentColor" stroke="none"/>',
  // A brass-collared reading glass with a glint on the lens.
  lookup: '<circle cx="10" cy="10" r="6.2"/><path stroke-width=".85" d="M6.4 8.2a4 4 0 0 1 2.6-2.6"/><path d="M14.5 14.5l1.4 1.4"/><path stroke-width="2.6" d="M16.6 16.6l3.6 3.6"/><path stroke-width=".85" d="M14.7 16.9l2.2-2.2"/>',
  // The Primer itself: open, ribboned, a spark above the gutter.
  story: '<path d="M12 6.6C10 5.2 7 4.8 3.4 5.5v12.6c3.6-.7 6.6-.3 8.6 1.1"/><path d="M12 6.6c2-1.4 5-1.8 8.6-1.1v12.6c-3.6-.7-6.6-.3-8.6 1.1"/><path d="M12 6.6v12.6"/><path stroke-width=".85" d="M5.4 9c1.8-.3 3.6-.2 4.8.4M5.4 11.6c1.8-.3 3.6-.2 4.8.4M5.4 14.2c1.8-.3 3.6-.2 4.8.4M13.8 9.4c1.2-.6 3-.7 4.8-.4"/><path d="M15 18.4v3.4l1-.9 1 .9v-3.8"/><path d="M12 1.4l.6 1.3 1.3.6-1.3.6-.6 1.3-.6-1.3-1.3-.6 1.3-.6z" fill="currentColor" stroke="none"/>',
  // A rolled scroll, ruled: the chronicle of what the reader has done.
  journey: '<path d="M5 3.2h14a1.6 1.6 0 0 1 0 3.2H5a1.6 1.6 0 0 1 0-3.2z"/><path d="M5 17.6h14a1.6 1.6 0 0 1 0 3.2H5a1.6 1.6 0 0 1 0-3.2z"/><path d="M6.8 6.4v11.2M17.2 6.4v11.2"/><path stroke-width=".85" d="M9.4 9.4h5.2M9.4 12h5.2M9.4 14.6h3.4"/><path d="M15.6 13.9l0.56 0.7 -0.56 0.7 -0.56 -0.7 z" fill="currentColor" stroke="none"/>',
  // A fingerpost: the plan forks forward from here.
  path: '<path d="M12 3.6v17.4"/><path d="M8.6 21h6.8"/><path d="M12 5.4h6.6l2.2 2.2-2.2 2.2H12z"/><path d="M12 11.6H5.4l-2.2 2.2 2.2 2.2H12z"/><circle cx="12" cy="2.6" r="0.9" fill="currentColor" stroke="none"/><path stroke-width=".85" d="M14 7.6h3.4M7 13.8h3.4"/>',
  // Banded spines on a shelf, one leaning: the reader's library.
  shelf: '<path d="M2.4 20.6h19.2"/><path d="M4 6.2h3.6v14.4H4zM8.6 4h3.6v16.6H8.6z"/><path d="M13.2 20.6l3.4-13.8 3.4.8-3.4 13z"/><path stroke-width=".85" d="M4 9h3.6M4 17.8h3.6M8.6 7h3.6M8.6 17.6h3.6M15.7 10.2l3.3.8"/>',
  // A cameo in a double oval: whose book this is.
  account: '<ellipse cx="12" cy="12" rx="7.6" ry="9.6"/><ellipse cx="12" cy="12" rx="6.1" ry="8.1" stroke-width=".85"/><circle cx="12" cy="9.8" r="2.6"/><path d="M8.4 17.9c.8-2.4 2.1-3.6 3.6-3.6s2.8 1.2 3.6 3.6"/>',
  // A speaking trumpet with its bell rim, sounding.
  speak: '<path d="M3.2 10.2h3l8.6-5v13.6l-8.6-5h-3z"/><path d="M14.8 5.2c.9 0 1.6 3 1.6 6.8s-.7 6.8-1.6 6.8"/><path d="M19 9.3a3.8 3.8 0 0 1 0 5.4M21.1 7.2a6.8 6.8 0 0 1 0 9.6"/><path stroke-width=".85" d="M6.2 10.2v3.6"/>',
  // The same trumpet, struck silent.
  mute: '<path d="M3.2 10.2h3l8.6-5v13.6l-8.6-5h-3z"/><path d="M14.8 5.2c.9 0 1.6 3 1.6 6.8s-.7 6.8-1.6 6.8"/><path d="M18.4 9.6l4 4.8M22.4 9.6l-4 4.8"/><path stroke-width=".85" d="M6.2 10.2v3.6"/>',
  // A sun of long and short rays: day reading.
  sun: '<circle cx="12" cy="12" r="3.8"/><circle cx="12" cy="12" r="2" stroke-width=".85"/><path d="M12 2.2v3.4M12 18.4v3.4M2.2 12h3.4M18.4 12h3.4"/><path stroke-width=".85" d="M5.4 5.4l1.9 1.9M16.7 16.7l1.9 1.9M5.4 18.6l1.9-1.9M16.7 7.3l1.9-1.9"/>',
  // A crescent with a star: night reading.
  moon: '<path d="M19.6 14.8A8.4 8.4 0 0 1 9.2 4.4a8.5 8.5 0 1 0 10.4 10.4z"/><path stroke-width=".85" d="M10.4 9.4a5.6 5.6 0 0 0 4.2 6.6"/><path d="M17.4 3.4l.5 1.2 1.2.5-1.2.5-.5 1.2-.5-1.2-1.2-.5 1.2-.5z" fill="currentColor" stroke="none"/><circle cx="21" cy="8.4" r="0.6" fill="currentColor" stroke="none"/>',
  // The spine with its ruled index, folding away.
  panelClose: '<path d="M3.2 4.4h17.6v15.2H3.2z"/><path d="M8.6 4.4v15.2"/><path stroke-width=".85" d="M4.9 7.4h2M4.9 9.8h2M4.9 12.2h2"/><path d="M15.6 9.4L13 12l2.6 2.6"/>',
  // The spine with its ruled index, opening out.
  panelOpen: '<path d="M3.2 4.4h17.6v15.2H3.2z"/><path d="M8.6 4.4v15.2"/><path stroke-width=".85" d="M4.9 7.4h2M4.9 9.8h2M4.9 12.2h2"/><path d="M13 9.4l2.6 2.6-2.6 2.6"/>',
  // A candle on its dish: the streak kept alight.
  flame: '<path d="M12 2.8c1.9 2.3 2.8 3.8 2.8 5.3a2.8 2.8 0 0 1-5.6 0c0-1.5.9-3 2.8-5.3z"/><path stroke-width=".85" d="M12 6.4c.8 1 1.1 1.6 1.1 2.3a1.1 1.1 0 0 1-2.2 0c0-.7.3-1.3 1.1-2.3z"/><path d="M12 10.9v1.3"/><path d="M9.4 12.2h5.2v8.2H9.4z"/><path d="M5.8 20.4h12.4"/><path stroke-width=".85" d="M9.4 14.6c.8 0 .8 1.3 1.6 1.3M12.6 13.4v5.4"/>',
  // A barbed quill with a cut nib: write it in your own words.
  quill: '<path d="M20 3c-5.6 1-10 5.6-11.6 11.4l1.6 1.6C15.8 14.4 19.2 9 20 3z"/><path d="M20 3L5.2 17.8"/><path d="M6.6 16.4l-2.6 4.6 4.6-2.6"/><path stroke-width=".85" d="M15.4 8.6l1.9 1.3M13 11l1.9 1.2M10.8 13.4l1.6 1"/>',
  // A padlock with a ruled plate: not yet, rather than never.
  lock: '<path d="M8 10.6V7.8a4 4 0 0 1 8 0v2.8"/><path d="M5 10.6h14v10H5z"/><path stroke-width=".85" d="M6.6 12.2h10.8v6.8H6.6z"/><circle cx="12" cy="14.6" r="1.2" fill="currentColor" stroke="none"/><path d="M12 15.4v1.8"/>',
  // A ringed target with a fletched arrow home: aim and calibration.
  target: '<circle cx="12" cy="12.4" r="8.4"/><circle cx="12" cy="12.4" r="5.3"/><circle cx="12" cy="12.4" r="2.2" stroke-width=".85"/><path d="M12 12.4l7-7"/><path d="M17.2 3.6v2.6h2.6M19 1.8v2.6h2.6"/><circle cx="12" cy="12.4" r="0.9" fill="currentColor" stroke="none"/>',
  // A die turned on its corner, pips on three faces: somewhere unplanned.
  dice: '<path d="M12 3l8 4.2-8 4.2-8-4.2z"/><path d="M4 7.2v9.4l8 4.4v-9.6M20 7.2v9.4l-8 4.4"/><circle cx="12" cy="7.2" r="0.95" fill="currentColor" stroke="none"/><circle cx="6.4" cy="11.8" r="0.9" fill="currentColor" stroke="none"/><circle cx="9.6" cy="16.6" r="0.9" fill="currentColor" stroke="none"/><circle cx="14.4" cy="12.8" r="0.9" fill="currentColor" stroke="none"/><circle cx="16" cy="15.2" r="0.9" fill="currentColor" stroke="none"/><circle cx="17.6" cy="17.6" r="0.9" fill="currentColor" stroke="none"/>',
  // A terrestrial globe in its meridian ring, on a stand.
  globe: '<circle cx="11.6" cy="10" r="6.2"/><path stroke-width=".85" d="M5.4 10h12.4M11.6 3.8c-2 1.6-3 3.8-3 6.2s1 4.6 3 6.2M11.6 3.8c2 1.6 3 3.8 3 6.2s-1 4.6-3 6.2"/><path d="M18.4 3.6a8.6 8.6 0 0 1-12.2 12.2"/><path d="M11.6 18.6v2.4M7.8 21.2h7.6"/>',
  // A jewelled crown: the day is complete.
  crown: '<path d="M5.4 16L3.8 8.2l4.6 3.6L12 5.4l3.6 6.4 4.6-3.6L18.6 16z"/><path d="M5.4 16h13.2v2.8H5.4z"/><circle cx="3.8" cy="7.4" r="0.95" fill="currentColor" stroke="none"/><circle cx="12" cy="4.4" r="0.95" fill="currentColor" stroke="none"/><circle cx="20.2" cy="7.4" r="0.95" fill="currentColor" stroke="none"/><circle cx="9" cy="17.4" r="0.6" fill="currentColor" stroke="none"/><circle cx="12" cy="17.4" r="0.6" fill="currentColor" stroke="none"/><circle cx="15" cy="17.4" r="0.6" fill="currentColor" stroke="none"/>',
  // A question set in a ruled cartouche: not sure yet.
  unsure: '<circle cx="12" cy="12" r="8.8"/><circle cx="12" cy="12" r="7.2" stroke-width=".85"/><path d="M9.5 9.8a2.6 2.6 0 1 1 3.7 2.4c-.8.4-1.2 1-1.2 1.9v.5"/><circle cx="12" cy="16.8" r="0.85" fill="currentColor" stroke="none"/>',
  // The four-point star of the Diamond Age, with a sparkle: something new.
  spark: '<path d="M12 3c.8 5 3.2 7.6 8 9-4.8 1.4-7.2 4-8 9-.8-5-3.2-7.6-8-9 4.8-1.4 7.2-4 8-9z"/><path stroke-width=".85" d="M12 7.2v9.6M7.2 12h9.6"/><path d="M19.4 2.2l.5 1.3 1.3.5-1.3.5-.5 1.3-.5-1.3-1.3-.5 1.3-.5z" fill="currentColor" stroke="none"/><circle cx="4.6" cy="19.6" r="0.7" fill="currentColor" stroke="none"/>',
  // A single stroke of certainty.
  known: '<path d="M4.4 12.9l4.8 4.8L19.8 6.4"/>',
  // A saltire: not this one.
  wrong: '<path d="M6.4 6.4l11.2 11.2M17.6 6.4L6.4 17.6"/>',
  // A fletched arrow, onward.
  onward: '<path d="M3.4 12h16.4M15 7.4l4.8 4.6-4.8 4.6"/><path stroke-width=".85" d="M7.6 12L5.4 9.2M7.6 12l-2.2 2.8M5.2 12L3 9.2M5.2 12L3 14.8"/>',
  // A fletched arrow, back.
  backward: '<path d="M20.6 12H4.2M9 7.4L4.2 12 9 16.6"/><path stroke-width=".85" d="M16.4 12l2.2-2.8M16.4 12l2.2 2.8M18.8 12l2.2-2.8M18.8 12l2.2 2.8"/>',
  // An arrow leaving its frame: this goes outside the book.
  outside: '<path d="M10.4 5.2H5.6A1.4 1.4 0 0 0 4.2 6.6v11.8a1.4 1.4 0 0 0 1.4 1.4h11.8a1.4 1.4 0 0 0 1.4-1.4v-4.8"/><path d="M11.2 12.8L20 4M14.4 4H20v5.6"/>',
  // A sweep of the clock hand coming round again.
  refresh: '<path d="M19.4 12.6a7.5 7.5 0 1 1-2.1-5.9"/><path d="M19.6 3.6v4.6H15"/><path stroke-width=".85" d="M12 8.4v3.6l2.4 1.6"/>',
  // The clock hand swept back: start over.
  restart: '<path d="M4.6 12.6a7.5 7.5 0 1 0 2.1-5.9"/><path d="M4.4 3.6v4.6H9"/><path stroke-width=".85" d="M12 8.4v3.6l-2.4 1.6"/>',
  // A half-dark disc: begun, or slipped.
  half: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/>',
  // The other half: sat, and not yet passed.
  halfAlt: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 0 0 16z" fill="currentColor" stroke="none"/>',
  // A lozenge within a lozenge: assumed, not proved.
  assumed: '<path d="M12 3.2l8.8 8.8-8.8 8.8L3.2 12z"/><path stroke-width=".85" d="M12 8.6l3.4 3.4-3.4 3.4L8.6 12z"/>',
  // A star, outlined.
  star: '<path d="M12.00 3.40 L14.29 9.44 L20.75 9.76 L15.71 13.81 L17.41 20.04 L12.00 16.50 L6.59 20.04 L8.29 13.81 L3.25 9.76 L9.71 9.44z"/>',
  // A star, inked in.
  starFill: '<path fill="currentColor" d="M12.00 3.40 L14.29 9.44 L20.75 9.76 L15.71 13.81 L17.41 20.04 L12.00 16.50 L6.59 20.04 L8.29 13.81 L3.25 9.76 L9.71 9.44z"/>',
  // An instrument dial with its needle: a model you work by hand.
  interact: '<circle cx="12" cy="13" r="8.4"/><path stroke-width=".85" d="M6.36 10.95L5.05 10.47M7.40 9.14L6.33 8.24M9.00 7.80L8.30 6.59M10.96 7.09L10.72 5.71M13.04 7.09L13.28 5.71M15.00 7.80L15.70 6.59M16.60 9.14L17.67 8.24M17.64 10.95L18.95 10.47"/><path d="M12 13l4.2-4.8"/><circle cx="12" cy="13" r="1.5"/><path stroke-width=".85" d="M7.4 18.2h9.2"/>',
  // A cube with its shadow side hatched: a model you turn in space.
  cube: '<path d="M12 3.2l7.6 4.4-7.6 4.4-7.6-4.4z"/><path d="M4.4 7.6v8.8l7.6 4.4v-8.8M19.6 7.6v8.8L12 20.8"/><path stroke-width=".85" d="M14.5 10.6v8.8M17 9.1v8.8"/>',
  // A printer's hedera on its stem: the end of a chapter.
  fleuron: '<path d="M12 18.4c-4-2.4-6.4-5-6.4-7.9a3.2 3.2 0 0 1 6.4-1 3.2 3.2 0 0 1 6.4 1c0 2.9-2.4 5.5-6.4 7.9z"/><path stroke-width=".85" d="M12 9.6v7"/><path d="M2 12h3.6M18.4 12H22"/><path stroke-width=".85" d="M3.4 12c0-1.4-1.4-1.6-1.8-.8M20.6 12c0-1.4 1.4-1.6 1.8-.8"/>',
  // Euclid: a triangle inscribed in its circle.
  'd-math': '<circle cx="12" cy="12.6" r="8.4" stroke-width=".85"/><path d="M12 4.2l7.3 12.6H4.7z"/><path stroke-width=".85" d="M12 4.2v12.6"/><circle cx="12" cy="4.2" r="1" fill="currentColor" stroke="none"/><circle cx="19.3" cy="16.8" r="1" fill="currentColor" stroke="none"/><circle cx="4.7" cy="16.8" r="1" fill="currentColor" stroke="none"/>',
  // An inkwell and quill.
  'd-language': '<path d="M6 14.2h9v5.6a1.4 1.4 0 0 1-1.4 1.4H7.4A1.4 1.4 0 0 1 6 19.8z"/><path d="M8 14.2v-1.8h5v1.8"/><path stroke-width=".85" d="M6 16.8h9"/><path d="M11.4 12.4L19.6 3"/><path d="M19.6 3c-3.2.6-5.6 2.8-6.7 5.6l1.3 1.3c2.8-1.1 4.8-3.6 5.4-6.9z"/>',
  // A pendulum from a hatched beam, its arc dotted.
  'd-physics': '<path d="M5.4 3.6h13.2"/><path stroke-width=".85" d="M7.2 3.6L5.8 2.2M10.2 3.6L8.8 2.2M13.2 3.6l-1.4-1.4M16.2 3.6l-1.4-1.4"/><path d="M12 3.6l3.7 12.4"/><circle cx="16.3" cy="18.3" r="2.4"/><path stroke-width="1.1" stroke-dasharray=".01 2" d="M6.9 17.7A15 15 0 0 0 13.6 18.9"/><circle cx="12" cy="3.6" r="0.9" fill="currentColor" stroke="none"/>',
  // A botanical leaf with its veins.
  'd-biology': '<path d="M4.8 19.2C4.8 10.2 10.4 4.4 19.6 4.4c0 9.2-5.8 14.8-14.8 14.8z"/><path d="M4.8 19.2L15.6 8.4"/><path stroke-width=".85" d="M8.4 15.6l-.2-3.8M8.4 15.6l3.8.2M11.4 12.6l-.2-3.6M11.4 12.6l3.6.2"/><path d="M4.8 19.2l-1.6 1.6"/>',
  // A stoppered retort.
  'd-chemistry': '<path d="M10.2 9.7A5 5 0 1 0 13.1 12.3"/><path d="M10.2 9.7C13 8.8 16.4 10.6 21.2 15"/><path d="M13.1 12.3c2.6.3 4.8 1.7 7.5 3.9"/><path d="M21.2 15l-.6 1.2"/><path stroke-width=".85" d="M4 15.6h9.2"/><path d="M7.4 9.7V7.8h2.4v1.6"/><circle cx="7.4" cy="17.4" r="0.6" fill="currentColor" stroke="none"/><circle cx="10" cy="18.2" r="0.5" fill="currentColor" stroke="none"/><path d="M4.4 21h8.4"/>',
  // A punched card, after Jacquard and Babbage.
  'd-cs': '<path d="M5 3h11l4 4v14H5z"/><path stroke-width=".85" d="M16 3v4h4"/><path stroke-width="1.5" d="M8 8.4v1.2"/><path stroke-width="1.5" d="M11 8.4v1.2"/><path stroke-width="1.5" d="M17 8.4v1.2"/><path stroke-width="1.5" d="M8 12.4v1.2"/><path stroke-width="1.5" d="M14 12.4v1.2"/><path stroke-width="1.5" d="M11 16.4v1.2"/><path stroke-width="1.5" d="M14 16.4v1.2"/><path stroke-width="1.5" d="M17 16.4v1.2"/><path stroke-width=".85" d="M7 20h4"/>',
  // An hourglass in its posts.
  'd-history': '<path d="M5.6 3h12.8M5.6 21h12.8"/><path stroke-width=".85" d="M7.4 3v18M16.6 3v18"/><path d="M8.8 4.2c0 4.4 3.2 5.6 3.2 7.8s-3.2 3.4-3.2 7.8M15.2 4.2c0 4.4-3.2 5.6-3.2 7.8s3.2 3.4 3.2 7.8"/><path stroke-width=".85" d="M10.2 7.4h3.6"/><path d="M9.8 19.6c.8-1.5 1.5-2.2 2.2-2.2s1.4.7 2.2 2.2z"/><path stroke-width=".85" stroke-dasharray=".01 1.4" d="M12 12.6v4"/>',
  // A ringed planet, a moon and a star.
  'd-earth': '<circle cx="12" cy="12" r="5.2"/><path stroke-width=".85" d="M7.2 10.6c2.6.7 6.4.5 9.4-.7"/><path d="M5.9 14.6c-2.9 2.3-4 4.2-3 4.8 1.9 1.1 7.4-1.3 12-5.2s7.4-8.4 5.5-9.5c-1-.6-3.1.2-5.6 1.9"/><circle cx="19.6" cy="18.4" r="1.1"/><path d="M4.4 3.2l.5 1.2 1.2.5-1.2.5-.5 1.2-.5-1.2-1.2-.5 1.2-.5z" fill="currentColor" stroke="none"/>',
  // A lyre.
  'd-arts': '<path d="M7.6 20C5.4 16.4 5.2 12.6 6.6 9.8c1-2 2-3 2-4.8M16.4 20c2.2-3.6 2.4-7.4 1-10.2-1-2-2-3-2-4.8"/><path d="M7 20h10"/><path d="M8.6 6.2h6.8"/><path stroke-width=".85" d="M10.4 6.2V20M12 6.2V20M13.6 6.2V20"/><path d="M8.6 5c0-1.2-1.4-1.6-1.9-.6M15.4 5c0-1.2 1.4-1.6 1.9-.6"/>',
  // The lamp of learning.
  'd-mind': '<path d="M3.8 13.6c0 2.2 3.4 3.6 7.6 3.6s7.6-1.4 7.6-3.6z"/><path d="M19 13.6l2.2-2"/><path d="M3.8 13.6c-1.6 0-2.2-2.4-.4-2.8"/><path d="M9.2 17.2l-.6 2.6h5.6l-.6-2.6"/><path d="M11.4 13.6v-1.6"/><circle cx="11.4" cy="11.2" r="0.8"/><path d="M21.4 11.2c-1-1.4-1.1-2.6-.1-4.4 1 1.8.9 3 .1 4.4z"/><path stroke-width=".85" d="M5.4 15.4c3.2 1 8.8 1 12 0"/>',
  // A chest film on its lightbox clip.
  'd-radiology': '<path d="M4 3.4h16v17.4H4z"/><path d="M10 3.4V2.4h4v1"/><path stroke-width="1.15" d="M12 6v12.8"/><path stroke-width=".85" d="M12 8.4c-1.8-.6-3.6-.2-5 1.2M12 8.4c1.8-.6 3.6-.2 5 1.2M12 11.2c-1.9-.6-3.8-.1-5.2 1.4M12 11.2c1.9-.6 3.8-.1 5.2 1.4M12 14c-1.8-.5-3.4 0-4.6 1.4M12 14c1.8-.5 3.4 0 4.6 1.4M7.6 6.4c1.6-.5 3-.6 4.4-.2M16.4 6.4c-1.6-.5-3-.6-4.4-.2"/>',
  // A spoked gear.
  'd-engineering': '<path d="M19.17 10.16 L21.68 10.47 L21.68 13.53 L19.17 13.84 L18.37 15.77 L19.93 17.76 L17.76 19.93 L15.77 18.37 L13.84 19.17 L13.53 21.68 L10.47 21.68 L10.16 19.17 L8.23 18.37 L6.24 19.93 L4.07 17.76 L5.63 15.77 L4.83 13.84 L2.32 13.53 L2.32 10.47 L4.83 10.16 L5.63 8.23 L4.07 6.24 L6.24 4.07 L8.23 5.63 L10.16 4.83 L10.47 2.32 L13.53 2.32 L13.84 4.83 L15.77 5.63 L17.76 4.07 L19.93 6.24 L18.37 8.23z"/><circle cx="12" cy="12" r="5.2" stroke-width=".85"/><circle cx="12" cy="12" r="1.9"/><path stroke-width=".85" d="M12 6.8v3.3M12 13.9v3.3M6.8 12h3.3M13.9 12h3.3"/>',
  // The rod of Asclepius.
  'd-health': '<path d="M12 2.8v18.4"/><path d="M9.8 21.2h4.4"/><path d="M14.4 5.6c-1.8-.8-4 .2-3.5 1.9.5 1.6 4 1.5 4.2 3.5.2 2-3.6 2.2-3.6 4.2 0 1.8 3 1.6 3.2 3.4"/><circle cx="14.9" cy="5.2" r="0.9" fill="currentColor" stroke="none"/><path stroke-width=".85" d="M15.8 5l1.2-.6"/>',
  // A wheat sheaf.
  'd-environment': '<path d="M12 21.2V8.6"/><path d="M12 8.6c-1.6-.4-2.4-1.6-2.4-3 1.6.4 2.4 1.6 2.4 3zM12 8.6c1.6-.4 2.4-1.6 2.4-3-1.6.4-2.4 1.6-2.4 3zM12 12c-1.6-.4-2.4-1.6-2.4-3 1.6.4 2.4 1.6 2.4 3zM12 12c1.6-.4 2.4-1.6 2.4-3-1.6.4-2.4 1.6-2.4 3zM12 15.4c-1.6-.4-2.4-1.6-2.4-3 1.6.4 2.4 1.6 2.4 3zM12 15.4c1.6-.4 2.4-1.6 2.4-3-1.6.4-2.4 1.6-2.4 3z"/><path d="M12 5.6c-.8-1-.8-2.4 0-3.4.8 1 .8 2.4 0 3.4z"/><path stroke-width=".85" d="M12 18.2c-2 0-3.6 1.2-4.4 3M12 18.2c2 0 3.6 1.2 4.4 3"/>',
  // An Ionic column.
  'd-design': '<path d="M4.8 5h14.4"/><path d="M6.6 5c-1.4 0-1.9 2.4-.2 2.8 1 .2 1.4-.6 1.2-1.2M17.4 5c1.4 0 1.9 2.4.2 2.8-1 .2-1.4-.6-1.2-1.2"/><path d="M7.6 7.4h8.8"/><path d="M8 7.4v11.6M16 7.4v11.6"/><path stroke-width=".85" d="M10.6 8.2v10.4M13.4 8.2v10.4"/><path d="M6.8 19h10.4M5.4 21.2h13.2"/>',
  // A milled stack of coin.
  'd-business': '<ellipse cx="12" cy="7" rx="6" ry="2.2"/><path d="M6 7v10c0 1.2 2.7 2.2 6 2.2s6-1 6-2.2V7"/><path stroke-width=".85" d="M6 10.4c0 1.2 2.7 2.2 6 2.2s6-1 6-2.2M6 13.8c0 1.2 2.7 2.2 6 2.2s6-1 6-2.2"/><path d="M12 6.1l0.72 0.9 -0.72 0.9 -0.72 -0.9 z" fill="currentColor" stroke="none"/>',
  // The scales.
  'd-civics': '<path d="M4.6 6.6h14.8M12 4.2v16.2M8.6 20.4h6.8"/><circle cx="12" cy="3.2" r="1" fill="currentColor" stroke="none"/><path stroke-width=".85" d="M4.6 6.6l-2 6M4.6 6.6l2 6M19.4 6.6l-2 6M19.4 6.6l2 6"/><path d="M2.2 12.6a2.4 2.4 0 0 0 4.8 0zM17 12.6a2.4 2.4 0 0 0 4.8 0z"/>',
  // A mortarboard and tassel.
  'd-education': '<path d="M2.4 9.4L12 5l9.6 4.4L12 13.8z"/><path d="M6.4 11.4v4.4c1.7 1.6 3.5 2.3 5.6 2.3s3.9-.7 5.6-2.3v-4.4"/><path stroke-width=".85" d="M12 9.4l7 2.2v4.8"/><path d="M19 16.4l-.9 2.4h1.8z"/>',
  // A folded broadsheet.
  'd-media': '<path d="M4 4.8h13.2v13.8a1.4 1.4 0 0 0 1.4 1.4H5.4A1.4 1.4 0 0 1 4 18.6z"/><path d="M17.2 8.4h2.6v10.2a1.4 1.4 0 0 1-2.6.7"/><path stroke-width="1.7" d="M6.6 7.8h8"/><path stroke-width=".85" d="M6.6 11h3.4M6.6 13.6h3.4M6.6 16.2h3.4M11.4 11h3.2M11.4 13.6h3.2M11.4 16.2h3.2"/>',
};
function glyph(name, size) {
  const s = size || 20;
  // aria-hidden: every one of these sits beside its own visible text label,
  // so announcing it again would only make the nav twice as long to hear.
  return el('span', { class: 'glyph', 'aria-hidden': 'true',
    html: '<svg viewBox="0 0 24 24" width="' + s + '" height="' + s + '" fill="none" '
        + 'stroke="currentColor" stroke-width="1.5" stroke-linecap="round" '
        + 'stroke-linejoin="round">' + GLYPHS[name] + '</svg>' });
}
// The ✓/✗ a marked choice wears. Still never colour-only — the shape is the
// verdict — but drawn at the icon weight rather than borrowed from the font.
function verdictMark(ok) {
  const g = glyph(ok ? 'known' : 'wrong', 14);
  g.classList.add('verdict-mark');
  return g;
}
// The fallback for an unknown domain must not break the two systems every
// real domain obeys: icons are drawn glyph-adjacent marks (not emoji), and
// colours come from the theme so the tag stays legible when the night
// palette turns. '⊕' + hardcoded brown did neither.
const domainById = id => S.domains.find(d => d.id === id) || { name: id, color: 'var(--edge)', icon: '' };
// Authored domains ship their own character; the fallback has none, so it is
// drawn in the book's own hand rather than borrowed from the running text.
function domainMark(d, size) {
  return GLYPHS['d-' + d.id] ? glyph('d-' + d.id, size || 15) : d.icon ? d.icon : glyph('spark', size || 15);
}
// A label with its drawn arrow. Fragments rather than arrays because el()
// appends anything with a nodeType, and a fragment hands over its children.
function frag(...kids) {
  const f = document.createDocumentFragment();
  kids.forEach(k => { if (k != null) f.append(k.nodeType ? k : document.createTextNode(k)); });
  return f;
}
function onward(label) { return frag(label + ' ', glyph('onward', 16)); }
function backward(label) { return frag(glyph('backward', 16), ' ' + label); }
function esc(s) { return (s || '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

/* ---------------- haptics ----------------
   A book you hold should sometimes answer the hand that holds it. On devices
   with a vibration motor (Android; iOS ignores navigator.vibrate and loses
   nothing) the book taps back at the moments that already have a voice and a
   colour: a right answer, a wrong one, a ceremony. Three vocabulary items
   only — a grammar, not a drum kit — and all of it under prefers-reduced-
   motion, which is the closest thing the platform has to "please don't". */
const HAPTICS = {
  ok: [12],                     // a nod
  no: [50],                     // a firmer, single "hm"
  fanfare: [15, 60, 15, 60, 40], // the confetti, felt
  tap: [8]                       // a commitment made — a card graded
};
// Asked once, in one place. Four sites each held their own inline matchMedia
// call; the CSS side now zeroes every motion token under reduced motion, and
// this is the JS half of the same decision, so the two cannot drift apart.
function reducedMotion() {
  try {
    // Tri-state, and it has to be: the book offers its own `reduce_motion`
    // switch, and that switch was accepted by the API, written to the profile,
    // and then read by nothing at all — a setting the reader could turn on and
    // watch do nothing. An explicit choice now wins in BOTH directions (a
    // reader who unticks it on a machine whose OS asks for reduced motion has
    // said what they want, in this book, on purpose), and only an unset
    // preference falls through to the system.
    const set = ((S.state && S.state.profile && S.state.profile.settings) || {}).reduce_motion;
    if (set === true) return true;
    if (set === false) return false;
    return matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch (e) { return false; }
}
function haptic(kind, evenIfReduced) {
  try {
    if (!navigator.vibrate) return;
    // `prefers-reduced-motion` is about motion the eye tracks — vestibular,
    // on-screen. A vibration is neither, and for a ceremony it is the only
    // channel left once the animation is gone, so a ceremony may ask for it
    // anyway. Ordinary feedback still stays quiet.
    if (reducedMotion() && !evenIfReduced) return;
    navigator.vibrate(HAPTICS[kind] || []);
  } catch (e) { /* a silent motor is never worth an error */ }
}

function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove('show'), 2600); }

/* ---------------- speech ----------------
   Everything the book says goes through one queue. Long text is cut into
   sentence-bounded chunks and chained utterance to utterance: the 3,500-
   character ceiling that used to sit here (and again in speakArticle) stopped
   the book mid-clause at roughly 5% of a real article, with no way to resume.

   speakSeq is what makes chaining safe. speechSynthesis.cancel() fires `onend`
   on the utterance it kills, so a naive chain restarts itself the instant it is
   silenced — navigate away mid-read and the book keeps reading the page you
   left. Every stop bumps the sequence, and a chunk that finishes under a stale
   sequence drops the rest of its queue on the floor. */
const SpeechChunks = typeof module !== 'undefined' && module.exports
  ? require('./speech-chunks.js') : globalThis.PrimerSpeechChunks;
const SPEAK_CHUNK = SpeechChunks.SPEAK_CHUNK;
let speakSeq = 0;
// Whatever the voice leaves lit — a pulsing speaker button, the paragraph it is
// reading, the article's transport row — is only true while it is talking. The
// article read registers its own restorer here so that a stop from anywhere
// (the voice toggle, a navigation, a caption read in the lightbox) puts the
// page back rather than leaving a dead Pause button behind.
let _voiceRestore = null;

// Cut text into pieces no longer than SPEAK_CHUNK, never mid-sentence. A
// boundary inside a clause is exactly what made the old truncation sound like
// a fault rather than an ending.
function splitForSpeech(text) {
  return SpeechChunks.splitForSpeech(text);
}

// The only place an utterance is ever built. `parts` is spoken in order;
// onChunk(i) fires as each one begins and onEnd() once the last has finished —
// and neither fires again once a newer read or a stop has taken the voice.
function speakParts(parts, opts) {
  const o = opts || {};
  stopSpeaking();                       // bumps speakSeq, silences the old queue
  const seq = speakSeq;
  let i = 0;
  const next = () => {
    if (seq !== speakSeq) return;       // superseded: this queue is over
    if (i >= parts.length) { if (o.onEnd) o.onEnd(); return; }
    const k = i++;
    if (o.onChunk) o.onChunk(k);
    try {
      const u = new SpeechSynthesisUtterance(parts[k]);
      u.rate = S.stage <= 1 ? 0.9 : 0.98; u.pitch = 1.04;
      // onerror as well as onend, or one refused chunk ends the whole article.
      u.onend = next; u.onerror = next;
      speechSynthesis.speak(u);
    } catch (e) { if (o.onEnd) o.onEnd(); }
  };
  next();
}
function speakText(text, onEnd) {
  const parts = splitForSpeech(text);
  if (!parts.length) { if (onEnd) onEnd(); return; }
  speakParts(parts, { onEnd: onEnd });
}
function maybeSpeak(text, maxStage = 1) { if (S.speak && S.stage <= maxStage) speakText(text); }
function stopSpeaking() {
  speakSeq++;
  // cancel() on a paused engine leaves Chrome's queue wedged: the next speak()
  // is accepted and never sounds. Clearing the paused flag afterwards, on an
  // empty queue, costs nothing and is what makes Pause → Stop → Read work.
  try { speechSynthesis.cancel(); if (speechSynthesis.paused) speechSynthesis.resume(); } catch (e) {}
  // A queue that is dropped rather than finished never runs its onEnd, so the
  // marks it left have to be cleared from here or they stay lit forever.
  document.querySelectorAll('.speak-btn.speaking').forEach(b => b.classList.remove('speaking'));
  document.querySelectorAll('.reading-now').forEach(b => b.classList.remove('reading-now'));
  if (_voiceRestore) { const put = _voiceRestore; _voiceRestore = null; put(); }
}
// WCAG 1.4.2: any audio that starts automatically must be stoppable. The
// reader can silence the book entirely, and a stop button appears while it
// is speaking.
function setSpeakEnabled(on) {
  S.speak = on;
  if (!on) stopSpeaking();
  localStorage.setItem('primer-speak', on ? '1' : '0');
  api.post('/api/profile/settings', { speak: on }).catch(() => {});
  const b = $('#speak-toggle');
  if (b) {
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.setAttribute('aria-label', on ? 'Voice on — turn the reading voice off' : 'Voice off — turn the reading voice on');
    b.querySelector('.tt-label').textContent = on ? 'Voice on' : 'Voice off';
    b.querySelector('.tt-icon').replaceChildren(glyph(on ? 'speak' : 'mute', 15));
  }
}
function speakToggle() {
  const b = btn({ id: 'speak-toggle', class: 'chrome-toggle', 'aria-pressed': S.speak ? 'true' : 'false',
    'aria-label': S.speak ? 'Voice on — turn the reading voice off' : 'Voice off — turn the reading voice on',
    onclick: () => setSpeakEnabled(!S.speak) },
    el('span', { class: 'tt-icon', 'aria-hidden': 'true' }, glyph(S.speak ? 'speak' : 'mute', 15)),
    el('span', { class: 'tt-label' }, S.speak ? 'Voice on' : 'Voice off'));
  return b;
}
function speakBtn(getText, label) {
  const b = btn({ class: 'speak-btn', 'aria-label': label || 'Read aloud',
    // The pulse is added *after* the call: speakText stops whatever was
    // talking first, and stopSpeaking clears every .speaking mark on the page —
    // including, if it were added first, this one.
    onclick: () => { const t = typeof getText === 'function' ? getText() : getText; speakText(t, () => b.classList.remove('speaking')); b.classList.add('speaking'); } }, glyph('speak', 16));
  return b;
}

/* ---------------- routing (hash-based) ---------------- */
function hashFor(view, arg) {
  if (view === 'maps') return '#/maps' + (arg ? '/' + arg.map(encodeURIComponent).join('/') : '');
  if (view === 'node') return '#/node/' + encodeURIComponent(arg);
  if (view === 'radiology') return '#/radiology' + (arg ? '/' + encodeURIComponent(arg) : '');
  if ((view === 'atlas' || view === 'math-images') && arg) {
    return '#/' + view + '/' + encodeURIComponent(arg.domain || 'all')
      + (Number.isInteger(arg.stage) ? '/' + arg.stage : '');
  }
  // The short sitting is a route, not a mode flag, so it survives a reload and
  // can be linked to — a reader who has five minutes on a bus has them again
  // tomorrow.
  if (view === 'review' && arg === 'short') return '#/review/short';
  if (view === 'reader') { const a = typeof arg === 'string' ? { title: arg } : (arg || {});
    return '#/read/' + encodeURIComponent(a.title || '') + (a.node ? '/' + encodeURIComponent(a.node) : ''); }
  return '#/' + view;
}
// 'journey' — the view's real route name, as the sidebar and routes table
// spell it. This list said 'journal' (the API endpoint's name, not the
// view's), so the Journey nav button silently "corrected" itself to Today on
// every click and the view was unreachable by any path.
const KNOWN_VIEWS = new Set(['today', 'atlas', 'math-images', 'review', 'review-game', 'library-search', 'story',
                             'journey', 'roadmap', 'library', 'node', 'read', 'reader', 'account', 'radiology']);
function parseHash() {
  const h = (location.hash || '#/today').replace(/^#\/?/, '');
  let parts;
  try { parts = h.split('/').map(decodeURIComponent); }
  catch (e) { if (e instanceof URIError) return { view: 'today', corrected: true }; throw e; }
  const view = parts[0] || 'today';
  if (view === 'maps') return { view, arg: parts.slice(1) };
  if (view === 'node') return { view, arg: parts[1] };
  if (view === 'radiology') return { view, arg: parts[1] || null };
  if (view === 'atlas' || view === 'math-images') return { view, arg: {
    domain: parts[1] || 'all',
    stage: /^[0-5]$/.test(parts[2] || '') ? Number(parts[2]) : null,
  } };
  if (view === 'review') return { view, arg: parts[1] === 'short' ? 'short' : null };
  if (view === 'read') return { view: 'reader', arg: { title: parts[1], node: parts[2] || null } };
  // `reader` is the internal name for the article view and needs a title. Typed
  // on its own it rendered a blank page with no message and focus on an empty
  // <main> — a dead end with nothing to act on.
  if (view === 'reader' && !parts[1]) return { view: 'library-search', arg: null };
  if (!KNOWN_VIEWS.has(view)) return { view: 'today', arg: null, corrected: true };
  return { view, arg: null };
}
// Feedback is its own page; a suggestion made from a lesson is filed
// against that lesson.
function openFeedback() {
  const { view, arg } = parseHash();
  const node = view === 'node' ? arg : view === 'reader' && arg ? arg.node : null;
  location.assign('/feedback' + (node ? '?node=' + encodeURIComponent(node) : ''));
}
function go(view, arg) {
  const target = hashFor(view, arg);
  if (location.hash === target) renderRoute();
  else location.hash = target;
}
function renderRoute() {
  if (!S.state || !S.state.onboarded) return;
  // Any navigation unmounts whatever view was up — drop the review deck's
  // document listener now rather than lazily on the next keypress.
  if (_reviewKeyHandler) { document.removeEventListener('keydown', _reviewKeyHandler); _reviewKeyHandler = null; }
  // And silence the voice. Read-aloud can now run for the length of a whole
  // article, so leaving the page mid-read used to mean the book carried on
  // reading a page that no longer existed, marking paragraphs in a detached
  // DOM. Views that speak on arrival do so after this, from their own render.
  stopSpeaking();
  _readerContextSeq += 1;
  const navigationVersion = _readerContextSeq;
  if (!S.restoreFocus) setSidebarExpanded(false);
  const mobileLocation = $('#mobile-location');
  if (mobileLocation) mobileLocation.replaceChildren(el('span', {}, 'Opening page…'));
  const readerContext = $('#reader-context-slot');
  if (readerContext) {
    readerContext.replaceChildren();
    readerContext.hidden = true;
    readerContext.removeAttribute('aria-busy');
  }
  const { view, arg, corrected } = parseHash();
  // Falling back to Today while leaving the address bar on a bogus route left
  // no nav item marked current, and a reload landed nowhere.
  if (corrected) { location.replace('#/' + view); return; }
  if (view !== 'maps') S.knowledgeMapIndex = null;
  if (view === 'radiology' && (S.state.reader_tier || 'owner') !== 'owner') { location.replace('#/today'); return; }
  S.view = view;
  document.querySelectorAll('.navbtn').forEach(b => {
    const active = b.dataset.nav === view || (view === 'review-game' && b.dataset.nav === 'review')
      || (view === 'maps' && b.dataset.nav === 'atlas');
    b.classList.toggle('active', active);
    if (active) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  });
  const routes = { today: renderToday, atlas: renderAtlas, 'math-images': renderVisualGallery,
    maps: renderKnowledgeMaps,
    review: renderReview, 'review-game': renderMemoryGame, 'library-search': renderSearch, roadmap: renderRoadmap,
    library: renderLibrary, journey: renderJourney, story: renderStory, node: renderNode,
    reader: renderReader, account: renderAccount, radiology: renderRadiologyDesk };
  const page = $('#page'); if (!page) return;
  page.innerHTML = ''; page.scrollTop = 0;
  // The turn of the page. Removing and re-adding the class restarts the CSS
  // animation on every route; it is purely visual, so focus, announcement and
  // the title below are exactly as they were. Reduced motion zeroes it.
  page.classList.remove('turning'); void page.offsetWidth; page.classList.add('turning');
  // Keyboard users must land on the new view, not back at the document top.
  page.setAttribute('tabindex', '-1');
  const rendered = (routes[view] || renderToday)(page, arg);
  // Focus after the view exists so screen readers announce the new page, not an
  // empty container.
  Promise.resolve(rendered).finally(() => {
    if (navigationVersion !== _readerContextSeq) return;
    const h1 = page.querySelector('#article h1');
    const h = h1 || page.querySelector('.pagehead h2');
    page.setAttribute('aria-label', h ? h.textContent : view);
    const location = $('#mobile-location');
    if (location) {
      const kicker = page.querySelector('.pagehead .kicker');
      location.replaceChildren(el('span', {}, kicker ? kicker.textContent : 'The Primer'),
        el('strong', {}, h ? h.textContent : view));
    }
    // The one surface that never turned a page. A reader eight thousand words
    // into an article, or three questions into a quiz, saw the same masthead in
    // the tab as on the day they opened the book; with two copies open they had
    // no way to tell them apart. The heading the view already computed for the
    // accessible name is exactly the right words, so it does both jobs.
    setTitle(h ? h.textContent : null);
    // A control that caused this rebuild (the theme toggle) keeps focus, so the
    // reader is not thrown back to the top of the page for changing a setting.
    const restore = S.restoreFocus && $('#' + S.restoreFocus);
    S.restoreFocus = null;
    if (restore) { restore.focus(); restore.scrollIntoView({ block: 'nearest' }); }
    // Never pull focus out of an open dialog: a background repaint must not
    // break out of something that claims aria-modal.
    else if (!_modalStack.length) page.focus({ preventScroll: true });
  });
}
window.addEventListener('hashchange', () => {
  // Leaving the article ends its reading clock, whatever the destination.
  if (typeof stopReadingClock === 'function') stopReadingClock();
  renderRoute();
});
const TITLE_ROOT = 'The Primer';
function setTitle(leaf) {
  const t = (leaf || '').trim();
  document.title = t && t !== TITLE_ROOT ? t + ' · ' + TITLE_ROOT
                                         : TITLE_ROOT + ' — A Living Book of All Knowledge';
}

/* ---------------- the world coming and going ----------------
   The book's whole premise is that it works with no wire at all, and until now
   it never once said so: every disconnection was discovered by a failed
   request and reported as a generic apology, which reads like a fault. Losing
   the network is not a fault in this artifact. It is a condition, and the book
   should be the one to mention it first — calmly, and without implying the
   reader has lost anything, because they have not. */
function offlineBand() {
  let band = $('#offline-band');
  if (navigator.onLine) { if (band) band.remove(); return; }
  if (band) return;
  // Mounted empty and filled after it has landed — the same rule every other
  // live region in this file obeys: a role="status" node inserted with its
  // text already inside it is announced unreliably, or not at all.
  band = el('div', { id: 'offline-band', class: 'offline-band', role: 'status' });
  // Mounted into the shell rather than the page, so a route change does not
  // take it down while it is still true.
  const book = $('#book') || $('#root');
  if (!book) return;
  book.prepend(band);
  setTimeout(() => band.append(glyph('shelf', 14),
    ' The book is on its own for a while — no wire, no signal. Everything already bound in is still here, and it will reach out again when the world comes back.'), 30);
}
window.addEventListener('offline', () => { offlineBand(); });
// And once on arrival: opening the book already off the wire is the commonest
// case of all, and it fires no event. This early tick alone was not enough —
// renderShell() rebuilds #root wholesale, so a band mounted before the shell
// existed was thrown away with the spinner it stood beside; renderShell now
// re-checks after every rebuild (see its tail), and this tick covers pages
// that never build a shell at all, like onboarding.
window.addEventListener('DOMContentLoaded', () => setTimeout(offlineBand, 400));
window.addEventListener('online', () => { offlineBand(); toast('The world is back. The book will fetch what it was missing.'); });

/* ---------------- the reader's place ----------------
   The article view is the only page a reader can be eight thousand words into,
   and every route change rebuilds #page from nothing. Following a link and
   coming back therefore landed them at character zero of a page they had
   already read half of — the cost of curiosity, charged every time.

   Two details this has to get right. First, the window is the scroller on this
   layout (#page carries no overflow of its own and #sidebar is sticky at
   100vh), so `page.scrollTop` is a no-op here: the offset has to be taken from
   and given back to the document. Second, the place is recorded continuously
   rather than at the moment of leaving — the theme toggle rebuilds #page with
   no navigation at all, and that collapses the document and takes the scroll
   offset with it before any teardown hook could read it. */
const readerScroll = new Map();
function docScrollTop() { return window.scrollY || document.documentElement.scrollTop || 0; }
window.addEventListener('scroll', () => {
  if (S.view !== 'reader' || !S.readerTitle) return;
  readerScroll.set(S.readerTitle, docScrollTop());
}, { passive: true });

/* ---------------- bootstrap ---------------- */
async function boot() {
  applyScreenLayout();
  S.state = await api.get('/api/state');
  S.domains = S.state.domains;
  applyTheme(localStorage.getItem('primer-theme'));
  if (!S.state.onboarded) return renderOnboarding();
  // stage 0 is falsy — `||` would silently promote a preschooler to stage 2
  S.stage = Number.isFinite(S.state.profile.stage) ? S.state.profile.stage : 2;
  const localSpeak = localStorage.getItem('primer-speak');
  S.speak = localSpeak !== null ? localSpeak === '1' : (S.state.profile.settings?.speak !== false);
  renderShell();
  if (!location.hash || location.hash === '#') location.hash = '#/today';
  else renderRoute();
  // Ask once, after the book is on screen, if we do not actually know.
  setTimeout(askPronounsIfUnknown, 600);
}
// The reading palettes: value, the name the reader sees, its mark. Silvertone
// and Slate are monochrome (no gilt, no tint) for readers who want the page
// without the book's warmth.
const THEMES = [['light', 'Day', 'sun'], ['dark', 'Night', 'moon'],
  ['silvertone', 'Silvertone', 'half'], ['slate', 'Slate', 'halfAlt']];
function applyTheme(theme) {
  if (THEMES.some(([value]) => value === theme)) document.documentElement.setAttribute('data-theme', theme);
  else document.documentElement.removeAttribute('data-theme');
}

// Webkit will not expose a filled-track pseudo, so the fill is painted by a
// CSS variable the input keeps in sync with its own value. Shared by every
// range slider in the app, not only onboarding's.
function syncRangeFill(input) {
  const min = +input.min || 0, max = +input.max || 100, v = +input.value;
  input.style.setProperty('--range-fill', (100 * (v - min) / (max - min)) + '%');
}

/* ---------------- onboarding ---------------- */
function renderOnboarding() {
  const root = $('#root');
  const sel = new Set(['math', 'language', 'biology', 'physics', 'history']);
  let step = 0;
  // pronouns: the frame story speaks about the reader, so it has to know how.
  // Two sets are offered and one has to be pre-selected for the radiogroup to
  // have a starting point; the reader changes it here, or later from Today.
  // A family profile already has a name; the book calls them by it.
  const data = { name: (S.state && S.state.reader_name) || '', age: 8, hours_per_week: 6, breadth: 'balanced', pronouns: 'she', domains: [...sel] };

  function draw() {
    root.innerHTML = '';
    const wrap = el('div', { class: 'onboard', role: 'main', style: 'max-width:640px;margin:0 auto;min-height:100vh;display:flex;flex-direction:column;justify-content:center;padding:40px 24px' });
    const card = el('div', { class: 'card', role: 'group', 'aria-label': 'Set up your book', style: 'background:var(--paper);color:var(--ink);padding:34px' });
    // Each step replaces the whole screen. Without this, focus fell to <body>
    // on every Next and every Back.
    if (step > 0) setTimeout(() => {
      const h = card.querySelector('h1, h2');
      if (h) { h.setAttribute('tabindex', '-1'); h.focus(); }
    }, 20);
    // A four-step form with no sense of length reads as indefinite — a
    // reader can't tell "almost done" from "just started." Numbered like
    // chapters, in keeping with the book's own idiom, not a progress bar.
    const ROMAN = ['I', 'II', 'III', 'IV'];
    card.append(el('div', { class: 'onboard-steps', 'aria-hidden': 'true' },
      ...ROMAN.map((r, i) => el('span', { class: 'onboard-step' + (i === step ? ' on' : i < step ? ' done' : '') }, r))));

    if (step === 0) {
      const nameInput = el('input', { type: 'text', id: 'ob-name', placeholder: 'What shall the book call you?', value: data.name, oninput: e => data.name = e.target.value });
      card.append(
        el('div', { class: 'onboard-mark', 'aria-hidden': 'true' }, glyph('story', 56)),
        el('h1', { style: 'text-align:center;font-size:32px;margin:6px 0 2px' }, 'The Primer'),
        el('p', { style: 'text-align:center;color:var(--ink-soft);margin-top:0' }, 'A living book that teaches you everything — from your first letters to the frontier of what humankind knows.'),
        el('p', { class: 'dropcap', style: 'margin-top:18px;line-height:1.7' }, 'Welcome, reader. This book will grow with you over the next five to ten years, carrying you from preschool wonder to graduate-level mastery in whichever fields you choose. First, the book would like to know you.'),
        field('Your name', nameInput, 'ob-name'),
        el('div', { style: 'display:flex;gap:10px;align-items:center' },
          speakBtnAlways(() => 'Welcome, reader. This book will teach you everything. First, what is your name?'),
          btn({ class: 'btn gold', style: 'flex:1', onclick: () => { if (!data.name.trim()) data.name = 'Reader'; step = 1; draw(); } }, onward('Begin'))),
      );
      setTimeout(() => nameInput.focus(), 30);
    } else if (step === 1) {
      const ageOut = el('b', { id: 'ageout' }, data.age + ' years');
      const hrsOut = el('b', { id: 'hrsout' }, data.hours_per_week + ' hrs / week');
      card.append(
        el('h2', { style: 'margin-top:0' }, 'Where are you starting?'),
        el('p', { class: 'muted' }, 'The book meets you exactly where you are — there is no wrong answer.'),
        // 3–120: the book is for anyone, and a grandparent reading it beside a
        // grandchild should not find themselves off the end of the scale. The
        // fill helper is proportional, so the wider span needs nothing else.
        field2('Age', ageOut, el('input', { type: 'range', min: 3, max: 120, value: data.age, 'aria-label': 'Age',
          'aria-valuetext': data.age + ' years',
          oninput: e => { syncRangeFill(e.target); data.age = +e.target.value; ageOut.textContent = data.age + ' years'; e.target.setAttribute('aria-valuetext', data.age + ' years'); } })),
        field2('Time to read & learn each week', hrsOut, el('input', { type: 'range', min: 2, max: 30, value: data.hours_per_week, 'aria-label': 'Hours per week',
          'aria-valuetext': data.hours_per_week + ' hours per week',
          oninput: e => { syncRangeFill(e.target); data.hours_per_week = +e.target.value; hrsOut.textContent = data.hours_per_week + ' hrs / week'; e.target.setAttribute('aria-valuetext', data.hours_per_week + ' hours per week'); } })),
        pronounChoice(),
        navRow(() => { step = 0; draw(); }, () => { step = 2; draw(); }),
      );
    } else if (step === 2) {
      card.append(
        el('h2', { style: 'margin-top:0' }, 'How wide is your ambition?'),
        el('p', { class: 'muted' }, 'How much of human knowledge do you want to master? This sets the length of your journey.'),
        breadthChoice(),
        navRow(() => { step = 1; draw(); }, () => { step = 3; draw(); }),
      );
    } else if (step === 3) {
      card.append(
        el('h2', { style: 'margin-top:0' }, 'Where shall we go deepest?'),
        el('p', { class: 'muted' }, 'Choose the fields you most want to carry all the way to the frontier. You can still explore everything — these just get priority.'),
        domainPicker(),
        // The typographic '✦' is a character from the running text standing in
        // among drawn marks; the spark glyph is the same idea in the icon
        // system's own hand and one stroke weight. (Same swap below on every
        // other button that carried it.)
        navRow(() => { step = 2; draw(); }, finish, ['Open the book ', glyph('spark', 15)]),
      );
    }
    wrap.append(card); root.append(wrap);
    // Paint each slider's filled portion once it is in the document.
    card.querySelectorAll('input[type=range]').forEach(syncRangeFill);
  }
  function field(label, input, id) { const l = el('label', { class: 'field', for: id }); l.append(el('span', {}, label), input); return l; }
function field2(label, out, input) { const l = el('label', { class: 'field' }); const head = el('span', { style: 'display:flex;justify-content:space-between' }, el('span', {}, label), out); l.append(head, input); return l; }
  function navRow(back, next, nextLabel = onward('Continue')) {
    return el('div', { style: 'display:flex;gap:10px;margin-top:20px' },
      btn({ class: 'btn ghost', onclick: back }, backward('Back')),
      btn({ class: 'btn gold', style: 'flex:1', onclick: next }, ...[].concat(nextLabel)));
  }
  // The frame story is written *about* the reader, so it needs a pronoun for
  // them. Asked plainly, beside age, in the same radiogroup idiom as the
  // breadth chooser — roving tabindex, arrows and Home/End, aria-checked, and
  // a written ✓ mark so the choice reads without relying on the border colour.
  function pronounChoice() {
    const opts = [['she', 'she / her'], ['he', 'he / him']];
    const wrap = el('div', { style: 'display:block;margin-bottom:16px;font-family:var(--sans);font-size:13px;color:var(--ink-soft)' },
      el('span', { style: 'display:block;margin-bottom:5px;font-weight:600;letter-spacing:0.3px' }, 'The book will call you'));
    const box = el('div', { class: 'pronoun-row', role: 'radiogroup', 'aria-label': 'The book will call you' });
    opts.forEach(([id, label]) => {
      box.append(btn({ class: 'card pick' + (data.pronouns === id ? ' picked' : ''), role: 'radio',
        tabindex: data.pronouns === id ? '0' : '-1',
        'aria-checked': data.pronouns === id ? 'true' : 'false',
        onkeydown: e => {
          if (!['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
          e.preventDefault();
          const all = [...box.querySelectorAll('[role=radio]')];
          const cur = all.indexOf(e.currentTarget);
          const dir = (e.key === 'ArrowDown' || e.key === 'ArrowRight') ? 1 : -1;
          const nxt = e.key === 'Home' ? all[0]
                    : e.key === 'End' ? all[all.length - 1]
                    : all[(cur + dir + all.length) % all.length];
          nxt.focus(); nxt.click();
        },
        onclick: () => { data.pronouns = id; box.querySelectorAll('[role=radio]').forEach((n, i) => {
          const on = opts[i][0] === id;
          n.setAttribute('aria-checked', on ? 'true' : 'false');
          n.setAttribute('tabindex', on ? '0' : '-1');
          n.classList.toggle('picked', on);
        }); } },
        el('b', {}, label),
        el('span', { class: 'pick-mark', 'aria-hidden': 'true' }, glyph('known', 13), ' Chosen')));
    });
    wrap.append(box);
    return wrap;
  }
  function breadthChoice() {
    const opts = [['focused', 'Focused', 'A few fields, mastered completely. The shortest path to expertise.'],
      ['balanced', 'Balanced', 'A deep spine of chosen fields, with broad literacy across the rest.'],
      ['polymath', 'Polymath', 'Everything, everywhere, to the highest level. The longest, richest road.']];
    const box = el('div', { class: 'grid', role: 'radiogroup', 'aria-label': 'Breadth', style: 'gap:10px;margin-top:10px' });
    opts.forEach(([id, name, desc]) => {
      // Checked state is carried by a class plus a written "✓ Chosen" mark,
      // not inline colour mutation alone: a 1.5px border shift is the kind of
      // colour-only cue SC 1.4.1 exists for, and the mark reads in any palette.
      const c = btn({ class: 'card pick' + (data.breadth === id ? ' picked' : ''), role: 'radio', tabindex: data.breadth === id ? '0' : '-1',
        // Home/End are part of the ARIA radiogroup pattern, not extras: a
        // keyboard reader expects the ends of the group to be one key away.
        onkeydown: e => {
          if (!['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
          e.preventDefault();
          const all = [...box.querySelectorAll('[role=radio]')];
          const cur = all.indexOf(e.currentTarget);
          const dir = (e.key === 'ArrowDown' || e.key === 'ArrowRight') ? 1 : -1;
          const nxt = e.key === 'Home' ? all[0]
                    : e.key === 'End' ? all[all.length - 1]
                    : all[(cur + dir + all.length) % all.length];
          nxt.focus(); nxt.click();
        },
        'aria-checked': data.breadth === id ? 'true' : 'false',
        onclick: () => { data.breadth = id; box.querySelectorAll('[role=radio]').forEach((n, i) => { const on = opts[i][0] === id; n.setAttribute('aria-checked', on ? 'true' : 'false'); n.setAttribute('tabindex', on ? '0' : '-1'); n.classList.toggle('picked', on); }); } },
        el('b', { style: 'font-size:17px' }, name), el('p', { class: 'muted', style: 'margin:5px 0 0' }, desc),
        // aria-hidden: aria-checked already tells assistive tech; the written
        // mark is for eyes that would otherwise be squinting at border weight.
        el('span', { class: 'pick-mark', 'aria-hidden': 'true' }, glyph('known', 13), ' Chosen'));
      box.append(c);
    });
    return box;
  }
  function domainPicker() {
    const box = el('div', { class: 'chip-row', role: 'group', 'aria-label': 'Deep domains', style: 'margin-top:12px' });
    S.domains.forEach(d => {
      const chip = btn({ class: 'chip' + (sel.has(d.id) ? ' on' : ''), 'aria-pressed': sel.has(d.id) ? 'true' : 'false',
        onclick: () => { if (sel.has(d.id)) sel.delete(d.id); else sel.add(d.id); chip.classList.toggle('on'); chip.setAttribute('aria-pressed', sel.has(d.id) ? 'true' : 'false'); data.domains = [...sel]; } }, domainMark(d, 15), ' ' + d.name);
      box.append(chip);
    });
    return box;
  }
  async function finish() {
    data.domains = [...sel];
    try {
      await api.post('/api/profile', data);
      S.state = await api.get('/api/state');
      S.stage = Number.isFinite(S.state.profile.stage) ? S.state.profile.stage : 2;
      renderShell();
      location.hash = '#/today'; renderRoute();
      toast('Welcome, ' + data.name + '. Your book is open.');
      // The book now starts everyone at the beginning, so this offer is the
      // only route to a level that fits — gating it on S.stage would mean it
      // never appeared at all. Age decides whether to *ask*, never where to
      // start: someone past the first stages is invited to be measured.
      if (data.age >= 6) setTimeout(() => offerPlacement(data.domains), 700);
    } catch (e) { toast('The book could not save that just now — try once more.'); }
  }
  draw();
}
function speakBtnAlways(getText) { const b = btn({ class: 'speak-btn', 'aria-label': 'Read aloud', onclick: () => { speakText(typeof getText === 'function' ? getText() : getText, () => b.classList.remove('speaking')); b.classList.add('speaking'); } }, glyph('speak', 16)); return b; }

/* ---------------- placement check ---------------- */
// Placement is measured per field, credited per field, and settled per field —
// so it has to be *offered* per field. This used to read `domains[0]` and stop
// there: a reader who chose three fields could be measured in one and had no
// route to the other two but the Account slider, which is self-assertion, not
// measurement. In a book that distinguishes "assumed" from "proved" on every
// tile, leaving two thirds of a reader's fields to assertion was the wrong
// default. Every chosen field now gets its own door, and the door says whether
// the book has been through it already.
function offerPlacement(domains) {
  const chosen = (domains && domains.length) ? domains.slice() : ['math'];
  const placed = ((S.state && S.state.profile && S.state.profile.settings) || {}).placed || {};
  const measuredAt = id => (Number.isFinite(placed[id]) ? placed[id] : null);
  openModal({
    label: 'Check your level', dismissable: true,
    build: (modal, close) => {
      const only = chosen.length === 1 ? domainById(chosen[0]) : null;
      modal.append(
        el('div', { class: 'kicker' }, 'Optional'),
        el('h2', { style: 'margin-top:4px' }, 'Shall the book check your level?'),
        el('p', { class: 'muted' }, 'The book starts at the beginning and assumes nothing. A few questions' +
          (only ? ' in ' + only.name : ', one field at a time,') +
          ' can place you by what you actually know — you can skip this and do it any time.'));
      if (only) {
        modal.append(el('div', { style: 'display:flex;gap:10px;margin-top:16px' },
          btn({ class: 'btn ghost', style: 'flex:1', onclick: close }, 'Skip for now'),
          btn({ class: 'btn gold', style: 'flex:1',
            onclick: () => { close(); runPlacement(only.id, S.stage, measuredAt(only.id) !== null); } },
            onward('Check my level'))));
        return;
      }
      const list = el('div', { class: 'placement-fields' });
      chosen.forEach(id => {
        const d = domainById(id);
        const at = measuredAt(id);
        list.append(btn({
          class: 'btn ghost placement-field',
          'aria-label': 'Check my level in ' + d.name +
            (at === null ? ', not yet measured' : ', already measured at ' + STAGE_NAMES[at]),
          onclick: () => { close(); runPlacement(id, S.stage, at !== null); }
        },
          el('b', {}, d.name),
          el('span', { class: 'muted' }, at === null ? 'not yet measured' : 'measured — ' + STAGE_NAMES[at])));
      });
      modal.append(list);
      modal.append(el('div', { style: 'display:flex;margin-top:16px' },
        btn({ class: 'btn ghost', style: 'flex:1', onclick: close }, 'Skip for now')));
    }
  });
}

async function runPlacement(domain, stage, recheck) {
  // Placement had neither of the fixes the quiz path got: no heading to move
  // focus to, no live region, and `modal.innerHTML = ''` on every question —
  // so focus fell to <body> from the second question onward.
  const ov = spinnerOverlay('Preparing a few questions…');
  let data;
  try {
    // A field the book has already settled needs `recheck` to be re-opened at
    // all; without it the server answers 409 and always will. The server still
    // owns the decision — it re-measures only after the field has had its week
    // of rest — so asking is safe even when the answer is no.
    data = await api.get('/api/placement/next?domain=' + encodeURIComponent(domain) +
      '&stage=' + stage + '&n=5' + (recheck ? '&recheck=true' : ''));
  }
  catch (e) {
    ov.remove();
    // "Already settled" is not a network hiccup, and telling the reader to try
    // again in a moment was false: the cooling period is a week, and the retry
    // they were invited to make could not have succeeded. Say what is true.
    const settled = e && typeof e.error === 'string' && e.error.indexOf('already settled') !== -1;
    toast(settled
      ? 'The book has already measured you in ' + domainById(domain).name +
        ' — it rests a week before asking again, so that one bad morning cannot set your level for good.'
      : 'The book cannot reach its questions just now — try again in a moment. Nothing is lost.');
    return;
  }
  ov.remove();
  if (!data.questions.length) { toast('The book has no questions at that level yet — nothing to prove today, nothing lost.'); return; }
  // The server chooses the rung, not the caller: `/api/placement/next` runs
  // `_placement_rung()` and serves that, logging a warning if it differs from
  // what was asked for. The client used to keep asking with its own `stage`
  // anyway — so the header named the wrong level ("Seedling" over genuine
  // Sapling questions), and, worse, the final submit sent that stale number
  // and came back 409 "that is not the rung this check is on". The reader had
  // answered five questions and was told "likely the network, never you"
  // while their result was dropped, every time, for good. Take the rung the
  // book actually served; both the label and the submit read this.
  stage = data.stage;
  const answers = [];
  let i = 0;
  openModal({
    label: 'Placement check', dismissable: true, dismissLabel: 'Stop',
    build: (modal, close) => draw(modal, close)
  });
  function draw(modal, close) {
    const q = data.questions[i];
    modal.innerHTML = ''; modal.append(closeBtn(close));
    const progress = el('div', { class: 'q-progress', tabindex: '-1',
      role: 'heading', 'aria-level': '2' },
      'FINDING YOUR LEVEL · ' + domainById(domain).name + ' · ' + STAGE_NAMES[stage] +
      ' — ' + (i + 1) + ' of ' + data.questions.length);
    modal.append(progress);
    if (i > 0 && q.kind === 'choice') setTimeout(() => progress.focus(), 20);
    const card = el('div', { class: 'q-card' });
    if (S.stage <= 2 || q.say) card.append(el('div', { class: 'speak-row' }, speakBtn(() => q.say || q.prompt, 'Read aloud')));
    card.append(el('div', { class: 'q-prompt' }, q.prompt));
    if (q.kind === 'choice') {
      const box = el('div', { class: 'q-choices' });
      q.choices.forEach(ch => box.append(btn({ class: 'choice', onclick: () => next(ch, modal, close) }, ch)));
      card.append(box);
    } else {
      const inp = el('input', { type: 'text', 'aria-label': 'Your answer', placeholder: 'Your answer',
        style: 'padding:12px;font-size:20px;text-align:center;width:60%',
        onkeydown: e => { if (e.key === 'Enter') next(inp.value, modal, close); } });
      card.append(el('div', { class: 'q-numeric' }, inp, btn({ class: 'btn gold', onclick: () => next(inp.value, modal, close) }, 'Check')));
      setTimeout(() => inp.focus(), 40);
    }
    card.append(btn({ class: 'btn ghost small', style: 'margin-top:14px', onclick: () => next('', modal, close) }, "I don't know yet"));
    modal.append(card);
    if (S.stage <= 1) maybeSpeak(q.say || q.prompt);
  }
  async function next(ans, modal, close) {
    answers.push(String(ans));
    i++;
    if (i < data.questions.length) return draw(modal, close);
    // A bare unlabelled spinner here used to wipe the focused control from the
    // still-open, aria-modal dialog — focus fell to <body>, the Tab trap could
    // no longer match it, and nothing announced that the check was being
    // scored. The same failure mode was already fixed for per-question
    // grading via holdFocus(); mirrored here for the final submit.
    modal.innerHTML = '';
    const status = el('div', { class: 'spinner', role: 'status', 'aria-label': 'Scoring your answers…', tabindex: '-1' });
    modal.append(status);
    status.focus();
    let r;
    try { r = await api.post('/api/placement/submit', { domain, stage, answers, token: data.token || '' }); }
    catch (e) { close(); toast('The book could not mark this one — likely the network, never you. Your answers are safe; try again in a moment.'); return; }
    modal.innerHTML = ''; modal.append(closeBtn(close));
    const head = el('h2', { tabindex: '-1', class: 'result-heading' }, 'What the book learned about you');
    modal.append(head);
    setTimeout(() => head.focus(), 30);
    const splash = el('div', { class: 'result-splash' });
    /* This is, for most readers over six, the FIRST thing the book ever does
       with them — it fires 700ms after onboarding. It used to end on ★☆☆ and
       "This level is still ahead of you", which makes the opening beat of the
       whole product a failure verdict on a check the reader cannot fail.
       A placement is a measurement, not a performance, and a star rating is
       the wrong instrument for it: three stars for landing high implies one
       star for landing low, and where a reader starts is not an achievement.
       The mark is a compass now, and both outcomes are the same good news
       said twice — the book knows where to open. */
    splash.append(el('div', { class: 'stars', style: 'color:var(--gold)' }, glyph('atlas', 38)),
      // "A little below Forest" is a kind sentence about a field that HAS a
      // below. A specialist field does not: radiology begins where the general
      // spine ends and every one of its modules is Forest, so telling a reader
      // the book had found solid ground beneath it was simply untrue — and it
      // was the only thing the book said to them in their whole first session.
      el('p', {}, r.passed
        ? 'You are comfortable at ' + STAGE_NAMES[stage] + ' level in ' + domainById(domain).name + '. That is worth knowing, and now the book knows it.'
        : (r.single_rung
          ? domainById(domain).name + ' begins at ' + STAGE_NAMES[r.field_floor] + ' — it is a field the book opens at the far end of the journey, and there is no ground below it to start you on. Nothing here was a check you could fail; the door stays where it is until you are ready for it.'
          : 'The book has found where to open in ' + domainById(domain).name + ' — a little below ' + STAGE_NAMES[stage] + ', so the ground is solid under you. Nothing here was a check you could fail.')));
    if (r.suggest_stage != null && !r.settled) {
      splash.append(el('p', { class: 'muted' }, r.passed ? 'Let\'s try one level higher.' : 'Let\'s try one level down.'),
        btn({ class: 'btn gold', onclick: () => { close(); runPlacement(domain, r.suggest_stage); } }, onward('Continue')));
    } else {
      splash.append(el('p', { class: 'result-msg' }, 'The book has placed you. You can re-check any time.'),
        btn({ class: 'btn gold', onclick: async () => { close(); S.state = await api.get('/api/state'); S.stage = Number.isFinite(S.state.profile.stage) ? S.state.profile.stage : 2; document.body.dataset.stage = S.stage; renderShell(); renderRoute(); } }, 'Open my book ', glyph('spark', 15)));
    }
    modal.append(splash);
  }
}

/* ---------------- shell ---------------- */
// The side panel folds to a rail of icons so the page can take the width —
// for reading, mostly. Wide screens only (the narrow layout already tucks the
// panel behind its Menu button). The choice is the reader's and is kept on
// this device; the attribute lives on <html> so a rebuilt shell keeps it.
const SPINE_KEY = 'primer-spine';
function spineFolded() {
  try { return localStorage.getItem(SPINE_KEY) === 'folded'; } catch (e) { return false; }
}
function setSpineFolded(folded, { remember = true, resize = true } = {}) {
  document.documentElement.dataset.spine = folded && !document.documentElement.dataset.handheld ? 'folded' : 'open';
  if (remember) { try { localStorage.setItem(SPINE_KEY, folded ? 'folded' : 'open'); } catch (e) { /* kept for this visit only */ } }
  const toggle = $('#spine-toggle');
  if (toggle) {
    const name = folded ? 'Show the side panel' : 'Hide the side panel';
    toggle.setAttribute('aria-expanded', String(!folded));
    toggle.setAttribute('aria-label', name);
    toggle.title = name + ' (' + (/Mac|iP(hone|ad|od)/.test(navigator.platform) ? '⌘' : 'Ctrl') + ' \\)';
    toggle.replaceChildren(glyph(folded ? 'panelOpen' : 'panelClose', 18));
  }
  // Folded, the labels are hidden from sight (never from the accessibility
  // tree), so each icon says its name on hover.
  document.querySelectorAll('#sidebar .navbtn').forEach(b => {
    if (folded) b.title = b.querySelector('.label').textContent; else b.removeAttribute('title');
  });
  // Canvases and measured layouts size themselves on resize; the page just
  // changed width without the window changing, so tell them.
  if (resize) setTimeout(() => window.dispatchEvent(new Event('resize')), 260);
}
// Guarded: tests load this file in Node against a stub document.
if (document.documentElement) document.documentElement.dataset.spine = spineFolded() ? 'folded' : 'open';
document.addEventListener('keydown', event => {
  if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key === '\\'
      && $('#spine-toggle') && matchMedia('(min-width: 901px)').matches) {
    event.preventDefault();
    setSpineFolded(document.documentElement.dataset.spine !== 'folded');
  }
});
// A laptop and a handheld can have identical viewports. Use the touch display's
// aspect ratio (unaffected by browser toolbars) and keep overrides on this device.
const screenLayouts = [
  ['auto', 'Automatic'], ['standard', 'Standard'],
  ['ally-x', 'ROG Ally X · 7″'], ['legion-go-s', 'Lenovo Legion Go S · 8″'],
  ['ipad-pro-12', 'iPad Pro · 12.9″ second screen'],
];
// The width in CSS pixels each layout is drawn at, whatever the display scaling.
const layoutWidths = { 'ally-x': 1080, 'legion-go-s': 1200, 'ipad-pro-12': 1366 };
function savedLayout() {
  const saved = localStorage.getItem('primer-layout');
  return screenLayouts.some(([id]) => saved === id) ? saved : 'auto';
}
function detectHandheld() {
  if (!navigator.maxTouchPoints && !matchMedia('(any-pointer: coarse)').matches) return;
  const { width, height } = window.screen;
  // Allow rounding at fractional display scales, plus the reduced 720p/800p modes.
  const pixels = width * window.devicePixelRatio;
  // A 12.9 or 13-inch iPad Pro, as a handheld's second screen or on its own,
  // is the only 4:3 panel here. Safari reports the portrait size in landscape.
  const long = Math.max(width, height), short = Math.min(width, height);
  if (Math.abs(long / short - 4 / 3) < 0.01 && [2732, 1366].some(
    size => Math.abs(long * window.devicePixelRatio - size) <= size / 100)) return 'ipad-pro-12';
  if (Math.abs(pixels - 1920) > 8 && Math.abs(pixels - 1280) > 8) return;
  if (Math.abs(width / height - 16 / 9) < 0.01) return 'ally-x';
  if (Math.abs(width / height - 16 / 10) < 0.01) return 'legion-go-s';
}
function applyScreenLayout() {
  const root = document.documentElement;
  const choice = savedLayout();
  const layout = choice === 'auto' ? detectHandheld() : choice;
  if (!layout || layout === 'standard' || innerWidth < 760 || innerHeight >= innerWidth) {
    if (root.dataset.handheld) root.dataset.spine = spineFolded() ? 'folded' : 'open';
    delete root.dataset.handheld;
    root.style.removeProperty('--handheld-scale');
    return;
  }
  root.dataset.spine = 'open';
  root.dataset.handheld = layout;
  // At 100% OS scaling desktop-sized text is tiny on a 7-inch panel. Size the
  // book against the outer window so browser zoom can still enlarge the page.
  const width = Math.min(screen.width, outerWidth || innerWidth);
  const scale = width / layoutWidths[layout];
  // At 100% scaling the iPad's 2732 pixels need the book doubled.
  root.style.setProperty('--handheld-scale', Math.max(1, Math.min(layout === 'ipad-pro-12' ? 2 : 1.8, scale)));
}
window.addEventListener('resize', applyScreenLayout);

function layoutPicker() {
  const select = el('select', { id: 'layout-picker', onchange: () => {
    localStorage.setItem('primer-layout', select.value);
    // Keep the current lesson, model, report or quiz mounted.
    applyScreenLayout();
    if (document.documentElement.dataset.handheld) setSidebarExpanded(false, true);
    else select.scrollIntoView({ block: 'nearest' });
  } }, ...screenLayouts.map(([value, label]) => el('option', { value }, label)));
  select.value = savedLayout();
  return el('label', { class: 'layout-setting' }, 'Layout', select);
}

function setSidebarExpanded(expanded, restoreFocus = false) {
  const sidebar = $('#sidebar'), toggle = $('#navigation-toggle');
  if (!sidebar || !toggle) return;
  sidebar.dataset.navOpen = String(expanded);
  toggle.setAttribute('aria-expanded', String(expanded));
  toggle.textContent = expanded ? 'Close menu' : 'Menu';
  if (document.documentElement.dataset.handheld) sidebar.scrollTop = 0;
  if (restoreFocus) toggle.focus();
}

function renderShell() {
  const p = S.state.profile;
  const navigationWasOpen = $('#sidebar')?.dataset.navOpen === 'true';
  document.body.dataset.stage = p.stage;
  $('#root').innerHTML = '';
  const book = el('div', { id: 'book' });
  // Icons are deliberately distinct — four near-identical book glyphs are no
  // help to a child who cannot read the labels.
  const nav = [['today', 'today', 'Today'], ['atlas', 'atlas', 'The Atlas'],
    ['radiology', 'd-radiology', 'Radiology reference'],
    ['math-images', 'gallery', 'Visual Gallery'], ['review', 'review', 'Review'],
    ['library-search', 'lookup', 'Look Up'], ['story', 'story', 'Your Story'], ['journey', 'journey', 'Journey'],
    ['roadmap', 'path', 'Your Path'], ['library', 'shelf', 'The Shelf']];
  // The owner reads everything; other adults and children never see the
  // radiology field (the server hides it too). Adults suggest edits from the
  // Feedback page, and the owner answers them there.
  const tier = S.state.reader_tier || 'owner';
  if (tier !== 'owner') nav.splice(nav.findIndex(([id]) => id === 'radiology'), 1);
  if (S.state.reader_role && tier !== 'child')
    nav.push(['feedback', 'quill', tier === 'owner'
      ? 'Suggestions' + (S.state.feedback_open ? ' (' + S.state.feedback_open + ')' : '') : 'Feedback']);
  const sidebar = el('nav', { id: 'sidebar', 'aria-label': 'Main' },
    el('div', { class: 'brand' }, el('div', { class: 'mark', 'aria-hidden': 'true' }, glyph('story', 34)), el('h1', {}, 'The Primer'),
      el('div', { class: 'sub' }, p.title || p.stage_name),
      btn({ id: 'spine-toggle', 'aria-controls': 'sidebar',
        onclick: () => setSpineFolded(document.documentElement.dataset.spine !== 'folded') }),
      btn({ id: 'navigation-toggle', 'aria-expanded': 'false',
        'aria-controls': 'primary-nav navigation-stats reading-settings',
        onclick: () => setSidebarExpanded(sidebar.dataset.navOpen !== 'true') }, 'Menu')),
    el('div', { id: 'mobile-location' }),
    el('div', { id: 'reader-context-slot', hidden: '' }));
  sidebar.dataset.navOpen = 'false';
  sidebar.addEventListener('keydown', event => {
    if (event.key === 'Escape' && sidebar.dataset.navOpen === 'true') {
      event.preventDefault(); setSidebarExpanded(false, true);
    }
  });
  // The nav and the stats each get a container. Without them every button,
  // the brand and every stat chip were bare siblings of one flex parent, so
  // the narrow-screen rule (`flex-wrap: wrap`) had nothing to wrap *as* — it
  // shuffled all fourteen into a ragged grid with "Today" beside the title.
  const navlist = el('div', { class: 'navlist', id: 'primary-nav' });
  nav.forEach(([id, ic, label]) => {
    const b = btn({ class: 'navbtn', dataset: { nav: id }, onclick: () => id === 'feedback' ? openFeedback() : go(id) },
      el('span', { class: 'ic', 'aria-hidden': 'true' }, glyph(ic)), el('span', { class: 'label' }, label));
    // A pre-reader hears where they are going: focus or hover speaks the label.
    if (p.stage <= 1) {
      const say = () => maybeSpeak(label);
      b.addEventListener('focus', say);
      b.addEventListener('mouseenter', say);
    }
    navlist.append(b);
  });
  // Keep the trailing fade honest: drop it once the strip is scrolled out.
  const syncNavFade = () => {
    const atEnd = navlist.scrollLeft + navlist.clientWidth >= navlist.scrollWidth - 2;
    navlist.classList.toggle('at-end', atEnd);
  };
  navlist.addEventListener('scroll', syncNavFade, { passive: true });
  if (window._navFadeResize) window.removeEventListener('resize', window._navFadeResize);
  window._navFadeResize = syncNavFade;
  window.addEventListener('resize', syncNavFade);
  setTimeout(syncNavFade, 0);
  sidebar.append(navlist);
  sidebar.append(el('div', { class: 'spacer' }));
  // The foot of the spine holds two different kinds of thing: the record (who
  // you are, what you have earned) and the chrome (voice, light). They were
  // one undifferentiated stack, so the toggles read as two more stats and sat
  // hard against the bottom edge. Separated into their own row, ruled off, and
  // set side by side — settings look like settings, not like a score.
  sidebar.append(el('div', { class: 'statrow', id: 'navigation-stats' },
    el('div', { class: 'stat' }, el('span', {}, 'Reader'), el('b', {}, p.name)),
    el('div', { class: 'stat' }, el('span', {}, 'Mastered'), el('b', { id: 'stat-mastered' }, '—')),
    // "XP" is a two-letter acronym off an arcade cabinet, pinned over the page
    // of a three-year-old who cannot read it and a graduate who should not have
    // to. The mechanic underneath is Kim's and Okafor's and is untouched: only
    // the word the reader sees changes, to one the rest of this book would use.
    // Growth, because the ladder the reader climbs is Seedling to Forest.
    el('div', { class: 'stat' }, el('span', {}, 'Growth'), el('b', { id: 'stat-xp' }, p.xp || 0)),
    el('div', { class: 'stat' }, el('span', {}, 'Streak'), el('b', { id: 'stat-streak' }, String(p.streak || 0), glyph('flame', 13))),
  ));
  sidebar.append(el('div', { class: 'chrome-row', id: 'reading-settings', role: 'group', 'aria-label': 'Reading settings' },
    speakToggle(),
    themeToggle(),
    accountToggle(),
    layoutPicker(),
  ));
  book.append(sidebar, el('main', { id: 'page' }));
  // The open handheld menu covers part of the page. Dismiss it on a tap
  // outside or when keyboard focus moves back into the lesson.
  const dismissMenu = event => {
    if (document.documentElement.dataset.handheld && sidebar.dataset.navOpen === 'true'
        && !sidebar.contains(event.target)) setSidebarExpanded(false, event.type === 'click');
  };
  book.addEventListener('click', dismissMenu);
  book.addEventListener('focusin', dismissMenu);
  const skip = btn({ class: 'skip-link', onclick: () => { const m = $('#page'); if (m) { m.setAttribute('tabindex', '-1'); m.focus(); } } }, 'Skip to content');
  $('#root').append(skip, book);
  setSidebarExpanded(navigationWasOpen);
  setSpineFolded(spineFolded(), { remember: false, resize: false });
  // The shell was just rebuilt from nothing; if the world is still away, the
  // band must come back with it — this is the only path that can restore it
  // for a reader who opened the book already offline.
  offlineBand();
  refreshStats();
}
function effectiveTheme() {
  const set = document.documentElement.getAttribute('data-theme');
  if (set) return set;
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}
function themeToggle() {
  // Four palettes are a choice, not a polarity, so the control is a real
  // <select> under the toggle's face: native on every keyboard, screen reader
  // and phone, named "Reading theme" with the current palette as its value.
  const icon = el('span', { class: 'tt-icon', 'aria-hidden': 'true' });
  const label = el('span', { class: 'tt-label', 'aria-hidden': 'true' });
  const b = el('select', { id: 'theme-toggle', class: 'theme-select', 'aria-label': 'Reading theme', onchange: event => {
    const next = event.target.value;
    applyTheme(next); localStorage.setItem('primer-theme', next);
    // Some engines don't fully invalidate custom properties on an attribute
    // change, so elements can keep the old theme's colours. Rebuilding the view
    // guarantees every node resolves the new tokens.
    if (S.state && S.state.onboarded) {
      if (S.view === 'radiology') {
        // Reattach the same reporting workspace after refreshing the shell.
        // Textareas, checkmarks and model camera state must survive a theme
        // change; rebuilding the reference silently discards a report draft.
        const retainedPage = $('#page');
        const retainedLocation = $('#mobile-location');
        const scroll = { left: window.scrollX, top: window.scrollY };
        renderShell();
        if (retainedPage) $('#page').replaceWith(retainedPage);
        if (retainedLocation) $('#mobile-location')?.replaceWith(retainedLocation);
        const activeReference = document.querySelector('.navbtn[data-nav="radiology"]');
        activeReference?.classList.add('active');
        activeReference?.setAttribute('aria-current', 'page');
        $('#theme-toggle')?.focus({ preventScroll: true });
        requestAnimationFrame(() => window.scrollTo(scroll));
        return;
      }
      S.restoreFocus = 'theme-toggle';   // honoured once the view has rebuilt
      renderShell(); renderRoute();
    } else paint();
  } }, ...THEMES.map(([value, name]) => el('option', { value }, name)));
  function paint() {
    const now = effectiveTheme();
    const [value, name, mark] = THEMES.find(([v]) => v === now) || THEMES[0];
    b.value = value;
    label.textContent = name;
    icon.replaceChildren(glyph(mark, 15));
  }
  paint();
  return el('div', { class: 'chrome-toggle theme-control', title: 'Reading theme' }, icon, label, b);
}
function accountToggle() {
  return btn({ id: 'account-toggle', class: 'chrome-toggle',
    'aria-label': 'Account — sign in with Google and set your level by subject',
    'aria-current': S.view === 'account' ? 'page' : null,
    onclick: () => go('account') },
    el('span', { class: 'tt-icon', 'aria-hidden': 'true' }, glyph('account', 15)),
    el('span', { class: 'tt-label' }, 'Account'));
}
async function refreshStats() {
  try {
    const t = await api.get('/api/today');
    if ($('#stat-mastered')) $('#stat-mastered').textContent = t.mastered;
    if ($('#stat-xp')) $('#stat-xp').textContent = t.profile.xp;
    if ($('#stat-streak')) $('#stat-streak').replaceChildren(String(t.profile.streak || 0), glyph('flame', 13));
  } catch (e) { }
}
// A spinner says "wait"; ruled lines filling in say "the page is being
// written." It also holds roughly the shape of what arrives, so the layout
// does not jump when it does. Announcement is unchanged: one status node.
// A reader who cannot see the lines fill in hears that node instead, so it
// speaks in the book's voice and names what is coming: "Loading" told them
// neither. Callers that know the subject pass it; the rest get the page.
function skeleton(lines, subject) {
  const box = el('div', {
    class: 'book-skeleton', role: 'status',
    'aria-label': 'The book is writing ' + (subject || 'this page') + '…'
  });
  const widths = ['62%', '96%', '88%', '94%', '71%'];
  for (let i = 0; i < (lines || 5); i++) {
    box.append(el('i', { class: i === 0 ? 'sk-head' : '', style: 'width:' + widths[i % widths.length] }));
  }
  return box;
}
function loading(page, subject) { page.append(skeleton(5, subject)); }
// An empty state is an unwritten leaf, not a missing feature: the page that
// is waiting for the reader gets the same care as the page that has arrived.
function emptyLeaf(glyphName, title, body) {
  return el('div', { class: 'empty-leaf' },
    el('div', { class: 'el-mark', 'aria-hidden': 'true' }, glyph(glyphName, 34)),
    el('h3', {}, title),
    el('p', { class: 'muted' }, body));
}
// "no profile" is not a failure — it is the book's honest answer when there is
// nobody in it yet. The demo runs on ephemeral storage, so a reader mid-session
// can find the record gone; every data endpoint then answers 400 {"no profile"}
// and the whole app used to meet them with a generic error. A missing reader is an
// unwritten first page: go and write it. Genuine network/server trouble is a
// different animal and keeps the Guide's error card.
function isNoProfile(e) { return !!e && typeof e.error === 'string' && /no profile/i.test(e.error); }
function toOnboarding() {
  if (S.state) S.state.onboarded = false;   // stops renderRoute from repainting behind us
  renderOnboarding();
}
async function guard(page, fn) {
  loading(page);
  try { const v = await fn(); page.innerHTML = ''; return v; }
  catch (e) {
    page.innerHTML = '';
    if (isNoProfile(e)) { toOnboarding(); return null; }
    page.append(errCard(e, () => renderRoute()));
    return null;
  }
}
// Explain known failures plainly and offer a way forward. Unknown failures
// must not guess at a cause or promise that learner data was saved. Keep raw
// diagnostics in the console, rather than exposing server strings in the UI.
const SAID = {
  'no such node': 'That lesson is not among these pages.',
  'not found': 'That page is not on the shelf.',
  'article temporarily unavailable': 'Wikipedia is temporarily unavailable. Please try this page again shortly.',
  'unknown catalog key': 'That volume is not in the book\u2019s catalogue.',
  'unknown quiz token': 'That paper has been set aside — ask for a fresh one.',
  'unknown generator': 'That drill is not one the book knows how to set.',
};
function saidFor(e) {
  const tag = e && typeof e.error === 'string' ? e.error.toLowerCase() : '';
  if (!tag) return '';
  // Recognised or not said at all. A rule that tried to *infer* whether a
  // string was in voice — long enough, has a verb — would let the next
  // untranslated tag through, and a JS exception message already arrives here
  // by one path (the boot fallback below passes e.message). An allowlist
  // cannot be surprised.
  return SAID[tag] || '';
}
function errCard(e, retry) {
  if (e) console.warn('[primer]', e.error || e.message || e);
  const said = saidFor(e) || (navigator.onLine === false
    ? 'Your browser reports that it is offline. Check your connection and try again.'
    : 'This content could not be loaded right now.');
  const c = el('div', { class: 'card err-card', role: 'alert' },
    el('div', { class: 'dont-panic', 'aria-hidden': 'true' }, 'DON’T PANIC'),
    el('h3', { class: 'err-title' }, 'Unable to load content'),
    el('p', { class: 'err-lede' }, said),
    el('p', { class: 'muted err-note' }, retry
      ? 'Try again. If the problem continues, reopen this page.'
      : 'Reopen this page to try again.'));
  if (retry) c.append(btn({ class: 'btn ghost small', onclick: retry }, 'Try again'));
  return c;
}
function pagehead(kicker, title, sub) {
  // Deliberately no colour parameter: passing a domain colour here produced
  // unthemed text that failed contrast in 7 of 10 domains.
  const head = el('div', { class: 'pagehead' },
    el('div', { class: 'kicker' }, kicker),
    el('h2', {}, title), sub ? el('p', {}, sub) : null);
  if (S.stage <= 1) {
    // A pre-reader must be able to hear every page, not just articles.
    const row = el('div', { style: 'display:flex;align-items:center;gap:8px;margin-top:8px' },
      speakBtn(() => [kicker, title, sub].filter(Boolean).join('. '), 'Read this page aloud'),
      el('span', { class: 'muted' }, 'Read this page to me'));
    head.append(row);
  }
  return head;
}
// A running head, not a bare caption: the label sits on a hairline that runs
// out to the margin, which is how a book divides a page and how an atlas
// divides a plate. Cheap to draw, and it gives the long scrolling views an
// architecture they did not have.
function sectionLabel(text) { return el('h3', { class: 'section-label' }, el('span', {}, text)); }

/* ---------------- appointments ----------------
   The engine makes dated appointments with the reader: a lesson proved once
   cannot be sealed until a spaced window has elapsed, and the deck names the
   next moment it has anything to say. Every one of those arrives here as a
   UNIX timestamp from a server that is not in the reader's timezone, so the
   two rules below hold everywhere one is printed.

   Format through toLocale*, never by hand. And an appointment that has come
   round is not one that was missed: the book says "ready now", never "ready
   yesterday", because a reader who arrives late has lost nothing at all. */
// "about 1 minutes" is the sort of sentence that tells a reader a machine
// wrote the page. One helper, used everywhere a count meets a noun.
function plural(n, word) { return n + ' ' + word + (Math.abs(n) === 1 ? '' : 's'); }
function readyNow(ts) { return ts == null || ts * 1000 <= Date.now(); }
function dayStart(d) { const x = new Date(d); x.setHours(0, 0, 0, 0); return x; }
// Only time components, so toLocaleString renders the clock alone — and the
// reader's own clock, twelve- or twenty-four-hour as their locale has it.
function clockTime(d) { return d.toLocaleString(undefined, { hour: 'numeric', minute: '2-digit' }); }
// A moment, to the minute: this is a gate opening, and the minute is the point.
function whenReady(ts) {
  const d = new Date(ts * 1000);
  const days = Math.round((dayStart(d) - dayStart(new Date())) / 86400000);
  if (days <= 0) return 'today at ' + clockTime(d);
  if (days === 1) return 'tomorrow at ' + clockTime(d);
  if (days < 7) return d.toLocaleDateString(undefined, { weekday: 'long' }) + ' at ' + clockTime(d);
  return d.toLocaleDateString(undefined, { month: 'long', day: 'numeric' });
}
// A day, loosely: for a deck that refills overnight the hour is noise.
function whenDay(ts) {
  const d = new Date(ts * 1000);
  const days = Math.round((dayStart(d) - dayStart(new Date())) / 86400000);
  if (days <= 0) return 'later today';
  if (days === 1) return 'tomorrow';
  if (days < 7) return 'on ' + d.toLocaleDateString(undefined, { weekday: 'long' });
  return 'on ' + d.toLocaleDateString(undefined, { month: 'long', day: 'numeric' });
}

/* ---------------- Today ---------------- */

// The book speaks about the reader by name and pronoun all through the frame
// story, so getting this wrong is not cosmetic — it misgenders someone in
// their own book, on every page, until they can correct it. Two things follow:
// the reader is ASKED when the book does not know (a retired or missing
// value), never defaulted into one silently, and the choice is reachable
// afterwards from Today rather than being frozen at onboarding.
async function setPronouns(v) {
  await api.post('/api/profile/settings', { pronouns: v });
  S.state = await api.get('/api/state');
}
function pronounLine() {
  const cur = (S.state.profile && S.state.profile.pronouns) || 'she';
  const row = el('p', { class: 'pronoun-line' },
    el('span', {}, 'The book calls you '));
  [['she', 'she / her'], ['he', 'he / him']].forEach(([id, label]) => {
    const b = btn({ class: 'pronoun-swap' + (cur === id ? ' on' : ''),
      'aria-pressed': cur === id ? 'true' : 'false',
      onclick: async () => {
        try { await setPronouns(id); toast('The book will say ' + label + ' from here on.'); renderRoute(); }
        catch (e) { toast('Could not change that just now — nothing is lost.'); }
      } }, label);
    row.append(b);
  });
  return row;
}
function askPronounsIfUnknown() {
  if (!S.state || !S.state.profile || S.state.profile.pronouns_set) return;
  openModal({ label: 'How should the book speak about you?', build: (modal, close) => {
    modal.append(el('div', { class: 'ceremony' },
      el('div', { class: 'seal', 'aria-hidden': 'true' }, glyph('story', 40)),
      el('div', { class: 'sub' }, 'ONE SMALL THING'),
      el('h2', {}, 'How should the book speak about you?'),
      el('p', { class: 'muted' }, 'Your story is written about you by name, so the book needs to know which words to use. You can change this any time from Today.')));
    const row = el('div', { style: 'display:flex;gap:10px;justify-content:center;margin-top:6px' });
    [['she', 'she / her'], ['he', 'he / him']].forEach(([id, label]) => {
      row.append(btn({ class: 'btn gold', onclick: async () => {
        try { await setPronouns(id); close(); toast('Thank you — the book will say ' + label + '.'); renderRoute(); }
        catch (e) { toast('Could not save that just now — try once more.'); }
      } }, label));
    });
    modal.append(row);
  } });
}

// A day should end with a tomorrow — but only a truthful one. Every clause is
// assembled from data that actually exists and a clause with nothing behind it
// is not written at all, so a reader on their very first evening never meets
// "Tomorrow: , , and this becomes a 1-day streak". Everything named here is
// something WAITING; nothing here is a thing lost by not coming back, because
// a book that bills the reader for their absence is not one they reopen.
function tomorrowLine(tm) {
  if (!tm) return '';
  const parts = [];
  if (tm.due_tomorrow > 0) {
    parts.push(tm.due_tomorrow === 1 ? 'one card comes back'
      : tm.due_tomorrow + ' cards come back');
  }
  if (tm.next_ready != null) {
    // Bounded by the end of tomorrow at source, so it is either later today or
    // tomorrow — and it may already have elapsed, because pending_proofs never
    // nulls a past appointment and neither does this. Elapsed means READY, and
    // the clock is dropped rather than printed as a date that has gone by.
    const d = new Date(tm.next_ready * 1000);
    parts.push(readyNow(tm.next_ready) ? 'a lesson is ready to be sealed'
      : dayStart(d) <= dayStart(new Date())
        ? 'a lesson can be sealed later today, from ' + clockTime(d)
        : 'a lesson can be sealed from ' + clockTime(d));
  }
  const streak = tm.streak_next | 0;
  if (streak >= 2) {
    // "This becomes a 1-day streak" is not news; a milestone one day out is.
    const ms = tm.milestone;
    parts.push(ms && ms.away === 1
      ? 'this becomes a ' + streak + '-day streak — your ' + ms.days + '-day mark'
      : 'this becomes a ' + streak + '-day streak');
  }
  let out = '';
  if (parts.length) {
    const last = parts.pop();
    out = 'Tomorrow: ' + (parts.length ? parts.join(', ') + ', and ' + last : last) + '.';
  }
  // A deck whose next card falls further out than tomorrow is still something
  // waiting — it simply is not waiting TOMORROW, and filing it under a
  // "Tomorrow:" lead would be the exact kind of untruth this line exists to
  // avoid. It gets a sentence of its own, or it gets none.
  if (!(tm.due_tomorrow > 0) && tm.next_due != null) {
    out += (out ? ' ' : '') + 'The deck opens again ' + whenDay(tm.next_due) + '.';
  }
  return out;
}

// The reader who was gone is welcomed by what still stands, never by what was
// lost. No broken streak, no "don't let it slip again", no urging of any kind:
// this is a children's book, the reader may be five, and a book that scolds is
// a book that is not opened again. Every clause is strictly backward-looking —
// how long, what is still theirs, where the place was kept — and a clause with
// no data behind it is simply not written.
function returnCard(a) {
  const lines = ['You have been away ' + a.days_away + ' days, and I kept your place.'];
  if (a.standing) lines.push(a.standing === 1
    ? 'One topic you proved still stands, exactly as you left it.'
    : a.standing + ' topics you proved still stand, exactly as you left them.');
  if (a.chapter_title) lines.push('Your chapter is waiting at “' + a.chapter_title + '”.');
  if (a.best_streak >= 2) lines.push('Your longest run was ' + a.best_streak + ' days — that record is yours whatever happens next.');
  const text = lines.join(' ');
  const card = el('div', { class: 'card return-card' },
    el('div', { class: 'kicker' }, glyph('story', 15), ' The book kept your place'),
    el('p', { class: 'return-text' }, text));
  if (a.last_seen) card.append(el('p', { class: 'muted return-when' },
    'You were last here on ' + new Date(a.last_seen * 1000).toLocaleDateString(undefined,
      { weekday: 'long', month: 'long', day: 'numeric' }) + '.'));
  if (S.stage <= 1) card.append(el('div', { class: 'return-speak' }, speakBtn(() => text, 'Read this aloud')));
  return card;
}

async function renderToday(page) {
  const t = await guard(page, () => api.get('/api/today'));
  if (!t) return;
  const p = t.profile;
  const hour = new Date().getHours();
  const greet = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  // The book kept the reader's place. `absence` is null whenever there is
  // nothing honest to say — a first afternoon, or a gap older than the events
  // log can vouch for — and a day or two away is not an absence at all.
  const away = t.absence && t.absence.days_away >= 3 ? t.absence : null;
  // Once per return, not on every load for a week: the same sessionStorage
  // guard the milestone ceremony uses, keyed on the reader's own local date.
  const returnKey = 'return-' + new Date().toLocaleDateString('en-CA');
  const welcome = !!away && !sessionStorage.getItem(returnKey);
  if (welcome) sessionStorage.setItem(returnKey, '1');
  page.append(pagehead(welcome ? 'Welcome back, ' + p.name : greet + ', ' + p.name, "Today's Reading",
    p.stage_name + ' — ' + p.stage_span + '. ' + (t.mastered ? t.mastered + ' topics mastered so far.' : 'Your journey begins now.')));
  if (welcome) page.append(returnCard(away));
  page.append(pronounLine());

  // Daily quest checklist
  const quest = el('div', { class: 'quest', role: 'group', 'aria-label': "Today's quest" });
  Object.entries(t.quest).forEach(([qkey, q]) => {
    q.key = qkey;
    // A count that fills, not a checkbox that flips. `goal` is what the day
    // asks for and `done_count` how much of it is behind the reader, so the
    // widget meant to represent the day's work stops hiding it: a reader who
    // reviewed 1 of 40 cards was being shown a completed tile and a crown.
    //
    // An excused step keeps the hint it always had. The book already explains
    // an empty deck ("Deck is clear — nothing due", or how to start one), and
    // rendering that step as "0 of 0" would read like a broken counter rather
    // than the good news it is, on exactly the days a new reader most needs
    // encouraging.
    //
    // `excused` is the server's word and only the server's: a step can have a
    // goal of zero and still be DONE (the reader learned the last lesson on the
    // frontier this morning), and drawing that as "nothing waiting" would take
    // the day's work back off them. Read the flag, never re-derive it.
    const goal = q.goal | 0;
    const dc = Math.min(q.done_count | 0, goal);
    const counted = !q.excused && goal > 0;
    // A paper that was sat but did not land says so. "0 of 1" beside a lesson
    // the reader has just spent twenty minutes on reads as though nothing
    // happened; the day's step should acknowledge the sitting and name what is
    // still missing, which is a pass rather than an appearance.
    const status = q.excused ? (q.hint || 'nothing waiting today')
      : (q.sat && !q.done)
        ? (q.sat === 1 ? 'sat once — one pass and it counts'
                       : q.sat + ' sittings — one pass and it counts')
      : counted ? dc + ' of ' + goal
      : q.done ? 'done' : 'today';
    // What this step costs, in minutes. The book had never told a reader what
    // it was asking of them — not for a card, not for a quiz, not for the
    // evening — which makes every ask an open-ended one, and an open-ended ask
    // is the easiest thing in the world to put off. Server-priced (see the
    // pace block in /api/today) so the tile and the deck quote one number.
    const mins = (t.pace && t.pace.steps && t.pace.steps[q.key]) || 0;
    const item = el('div', { class: 'quest-item' + (q.done ? ' done' : q.excused ? ' excused' : '') },
      el('span', { class: 'tick', 'aria-hidden': 'true' }, q.excused && !q.done ? '—' : glyph('known', 15)),
      el('span', { class: 'qt' }, el('b', {}, q.label), status
        + (mins ? ' · about ' + mins + ' min' : '')));
    if (counted) {
      // The same role="img" + aria-label pattern the mastery bars use: a bar
      // that is aria-hidden says "58%" only to people who can see it.
      item.append(el('div', { class: 'bar quest-bar', role: 'img',
        'aria-label': q.label + ': ' + dc + ' of ' + goal + ' done' },
        el('span', { style: `width:${Math.round(100 * dc / goal)}%` })));
    }
    if (q.key === "practice" && q.node_id && !q.done) {
      item.append(btn({ class: "btn small", onclick: () =>
        startPractice(q.node_id, q.generator, q.stage) }, "Practise"));
    }
    quest.append(item);
  });
  page.append(quest);
  // The evening's whole cost, said once, plus the smallest door into it.
  // "Minimum effective dose" is a real idea and it needs a real control: a
  // reader with five minutes previously had to either take on the entire day
  // or take on nothing, and between those two the honest answer is nothing.
  if (t.pace && t.quest_done !== t.quest_total) {
    const row = el('div', { class: 'pace-row' });
    if (t.pace.minutes_left) {
      row.append(el('span', { class: 'pace-total' },
        glyph('target', 14), ' Tonight asks about ' + plural(t.pace.minutes_left, 'minute') + ' of you.'));
    }
    // Offering a smaller door when the room is already small is noise, and
    // "the rest keep" is a promise about cards that do not exist. The short
    // sitting appears only when it is genuinely shorter than the day.
    if (t.pace.short_minutes && t.pace.minutes_left > t.pace.short_minutes) {
      row.append(btn({ class: 'btn ghost small', onclick: () => {
        if (t.pace.short_kind === 'review') go('review', 'short');
        else if (t.lessons && t.lessons.length) go('node', t.lessons[0].id);
        else go('review', 'short');
      } }, 'I only have a few minutes'));
      row.append(el('span', { class: 'muted pace-note' },
        t.pace.short_kind === 'review'
          ? plural(t.pace.short_cards, 'card') + ', about ' + plural(t.pace.short_minutes, 'minute') + '.'
            + (t.pace.short_cards < (t.deck && t.deck.due || 0) ? ' The rest keep.' : '')
          : 'One lesson quiz, about ' + plural(t.pace.short_minutes, 'minute') + '.'));
    }
    // The book says which kind of number it just gave. An estimate presented
    // as a measurement is the sort of small lie this file has twice had to
    // back out of; it costs one clause to be straight about it.
    row.append(el('span', { class: 'muted pace-note' }, t.pace.measured
      ? 'Timed from how long these usually take you.'
      : t.pace.partly
        ? 'Partly timed from your own sittings — the rest the book still estimates.'
        : 'A first estimate — the book will time you and correct itself.'));
    page.append(row);
  }
  if (t.quest_done === t.quest_total) {
    // The crown named a number that can honestly be zero. Both non-review
    // channels pay nothing on their own terms and still tick their step: an
    // attempt below half score writes its event but earns no growth, and a
    // reading day with the daily cap already spent pays nothing either. So a
    // reader who finished everything the day asked of them was congratulated
    // with "0 growth today" — the one sentence that takes the day back off
    // them. When the number is zero, name the work instead of the number;
    // the steps are right there and know what they were.
    const crownWork = (t.quest && Object.keys(t.quest).length)
      ? Object.keys(t.quest)
          .filter(k => t.quest[k] && t.quest[k].done && !t.quest[k].excused)
          .map(k => ({ learn: 'a lesson sat', review: 'your memory strengthened', practice: 'a practice sitting',
                       read: 'an article read' })[k])
          .filter(Boolean)
      : [];
    const crownTail = t.xp_today > 0
      ? t.xp_today + ' growth today. Beautifully done.'
      : (crownWork.length
          ? crownWork.join(', ').replace(/, ([^,]*)$/, ' and $1') + '. Beautifully done.'
          : 'every step of it. Beautifully done.');
    page.append(el('div', { class: 'quest-crown' }, glyph('crown', 17), ' Today\'s quest complete — ' + crownTail));
    // The crown used to end in a full stop. A day should have a tomorrow.
    const tl = tomorrowLine(t.tomorrow);
    if (tl) page.append(el('p', { class: 'tomorrow-line' }, tl));
  }
  if (t.streak_milestone && !sessionStorage.getItem('milestone-' + t.streak_milestone)) {
    sessionStorage.setItem('milestone-' + t.streak_milestone, '1');
    setTimeout(() => streakCeremony(t.streak_milestone), 500);
  } else if (t.streak >= 2) {
    // The streak is the one number a reader checks daily and feels something
    // about. As a grey line of muted text it read like a footnote to the
    // quest tiles above it; as a struck badge it reads like something held.
    const rests = t.freezes_left < 2
      ? ' · ' + t.freezes_left + ' rest day' + (t.freezes_left === 1 ? '' : 's') + ' left' : '';
    page.append(el('div', { class: 'streak-badge' },
      glyph('flame', 16),
      el('b', {}, t.streak + '-day streak'),
      rests ? el('span', { class: 'rests' }, rests) : null));
  }

  // Story chapter — served at every stage, gated by proven mastery.
  if (t.story) {
    const s = t.story;
    const sc = el('div', { class: 'card chapter-card' });
    sc.append(
      el('div', { class: 'kicker', style: 'color:var(--gold-bright)' }, t.story_title + ' · Chapter ' + (t.story_progress + 1)),
      el('h3', { class: 'chapter-title' }, s.title),
      el('p', { class: 'chapter-lede' }, s.text[0]),
      btn({ class: 'btn gold', style: 'margin-top:8px', onclick: () => openStory(s, t.story_can_advance, t.story_needs) }, glyph('story', 18), ' Read the chapter'));
    if (t.story_can_advance) sc.append(el('p', { style: 'color:var(--gold-bright);font-family:var(--sans);font-size:13px;margin:10px 0 0' }, glyph('spark', 13), ' You have earned the next chapter.'));
    else if (t.story_needs) {
      const n = t.story_needs;
      let waiting = n.faded ? storyWaitingText(n) : 'The next chapter opens when you prove ' + storyWaitingText(n) + '.';
      if (n.ready_at) waiting += ' · ready ' + new Date(n.ready_at * 1000).toLocaleDateString(undefined, { weekday: 'long' });
      sc.append(el('p', { class: 'chapter-waiting' }, waiting));
    }
    page.append(sc);
  }

  page.append(sectionLabel('Your lessons for today'));
  const grid = el('div', { class: 'grid auto' });
  if (!t.lessons.length) grid.append(el('p', { class: 'muted' }, 'You have mastered every unlocked lesson — open the Atlas to go deeper, or Look Up anything you are curious about.'));
  t.lessons.forEach(n => grid.append(lessonCard(n)));
  page.append(grid);

  // The appointments that did not fit today's page. Named rather than dropped:
  // the cap on resumed lessons protects the shape of the day, and it should not
  // also cost the reader the knowledge that the work is there and still theirs.
  if (t.pending && t.pending.length) {
    page.append(sectionLabel('Waiting to be proved'));
    const pr = el('div', { class: 'refresh-row' });
    // "ready now" was said whatever the gates thought, so a lesson re-locked by
    // a failed sitting was still advertised as open and the lesson page then
    // refused it. The server now says whether the appointment is actually open;
    // when it is not, the chip names what is standing in front of it instead of
    // a time that has already passed.
    t.pending.forEach(w => pr.append(btn({ class: 'req-chip pending-chip' + (w.open === false ? ' blocked' : ''),
      onclick: () => go('node', w.id) },
      glyph('half', 14), ' ' + w.title + ' · ' + (w.open === false
        ? (w.blocked_by || 'waiting on earlier work')
        : (readyNow(w.ready_at) ? 'ready now' : 'ready ' + whenReady(w.ready_at))))));
    page.append(pr);
  }

  // Refresh chips (deck-driven mastery decay)
  if (t.refresh && t.refresh.length) {
    page.append(sectionLabel('Worth refreshing'));
    const rr = el('div', { class: 'refresh-row' });
    t.refresh.forEach(r => rr.append(btn({ class: 'req-chip', onclick: () => go('node', r.id) }, glyph('refresh', 14), ' ' + r.title)));
    page.append(rr);
  }

  const row = el('div', { class: 'grid two', style: 'margin-top:20px' });
  row.append(
    actionCard([glyph('review', 17), ' Review'],
      t.deck.due ? t.deck.due + ' cards ready to strengthen your memory.'
        // Not a dead end: an empty deck has a next moment, and the book knows it.
        : t.deck.next_due != null ? 'Every card is filed. The next one comes back ' + whenDay(t.deck.next_due) + '.'
        : 'No cards due. Master lessons to build your deck.', () => go('review'),
      (() => {
        const done = t.deck.total ? Math.round(100 * (t.deck.total - t.deck.due) / t.deck.total) : 0;
        return el('div', { class: 'bar', role: 'img',
          'aria-label': done + '% of today\'s deck reviewed' },
          el('span', { style: `width:${Math.min(100, done)}%` }));
      })()),
    actionCard([glyph('lookup', 17), ' Follow your curiosity'], 'The whole encyclopedia is inside this book. Look up anything at all.', () => go('library-search'),
      btn({ class: 'btn ghost small', style: 'margin-top:6px', onclick: surprise }, glyph('dice', 16), ' Surprise me')));
  page.append(row);
}
function actionCard(title, body, onclick, extra) {
  const c = el('div', { class: 'card lesson-card' });
  // `title` may be a string or a list of nodes (a drawn glyph plus its label),
  // so spread it rather than handing an array to a text node.
  const parts = Array.isArray(title) ? title : [title];
  c.append(el('h3', { style: 'margin:0 0 8px' }, btn({ class: 'unstyled card-open', onclick }, ...parts)),
    el('p', { class: 'muted' }, body), extra || null);
  return c;
}
function lessonCard(n) {
  const d = domainById(n.domain);
  // A card is a region with a link inside — never a <button> wrapping buttons,
  // which is invalid and produces a run-on accessible name.
  const c = el('div', { class: 'card lesson-card' });
  const open = el('h3', { style: 'font-size:18px;margin:0' },
    btn({ class: 'unstyled card-open', onclick: () => go('node', n.id) }, n.title));
  c.append(
    el('div', { class: 'lesson-meta' },
      // Domain hexes are authored for daylight in the curriculum JSON. Rather
      // than re-authoring ten files per theme, --domain-lift raises the fill
      // toward white at night (0% by day) so --on-fill keeps its contrast.
      el('span', { class: 'domain-tag', style: `background:color-mix(in srgb, ${d.color}, white var(--domain-lift, 0%))` }, domainMark(d, 14), ' ' + d.name),
      el('span', { class: 'stagepill', title: stageLabel(n.stage) }, stageLabel(n.stage))),
    open,
    el('p', { class: 'goal' }, n.goal || ''));
  // A lesson standing one earned pass short of mastery already has a dated
  // appointment, and until now the book never mentioned it — leaving the
  // reader's own open loop a coin flip to reappear. Only a resumed lesson
  // carries these keys; a fresh one has none of them at all.
  if (n.resume) {
    c.classList.add('resume');
    const ready = readyNow(n.ready_at);
    const passes = n.passes | 0;
    c.append(el('p', { class: 'resume-note' + (ready ? ' ready' : '') },
      el('b', {}, 'You started this one'),
      passes > 1 ? 'Proved ' + passes + ' times. ' : 'Proved once. ',
      ready ? 'Ready to seal now ✦' : 'It can be sealed after ' + whenReady(n.ready_at) + '.'));
  }
  if (S.stage <= 1) {
    const sp = speakBtn(() => n.title + '. ' + (n.goal || ''), 'Say ' + n.title);
    c.append(sp);
  }
  if (n.mastery) {
    // The bar was aria-hidden with nothing said in its place, so "58% mastered"
    // existed only for people who could see it.
    const pct = Math.round(n.mastery * 100);
    c.append(el('div', { class: 'bar', role: 'img',
      'aria-label': pct + '% mastered' }, el('span', { style: `width:${pct}%` })));
  }
  return c;
}

/* ---------------- story overlay ---------------- */
// A faded node's lifetime pass count is stale evidence — say the true thing
// ("proved once, needs a refresh") instead of a pass count that implies the
// page is nearly open when the gate is actually shut.
// The spoken variant of a chapter. The quiz bank carries q.say for exactly
// this reason; frame.json's chapters carry nothing, so a five-year-old had a
// nine-hundred-word chapter (story.friendship among them) read at them whole.
// For the stages that are actually listening, the spoken take is the opening
// movement plus the prompt — the part a young listener has to act on — and
// the printed page is unchanged, still there to be read at leisure.
function chapterSay(s) {
  const full = (s.text || []).join(' ');
  if (S.stage > 1 || full.length <= 420) return full;
  const opening = [];
  let n = 0;
  for (const par of s.text) { opening.push(par); n += par.length; if (n >= 320) break; }
  return opening.join(' ') + (s.prompt ? ' ' + s.prompt : '');
}
function storyWaitingText(n) {
  if (n.faded) return 'You proved “' + n.title + '” once — refresh it and the page turns.';
  return '“' + n.title + '” — ' + n.passes + ' of ' + n.passes_needed + ' passes';
}

// Page turns inside the last minute. Held at module scope so it survives the
// modal being closed and reopened, which is exactly how the spam happens.
let _pageTurns = [];
function pageTurnIsCheap() {
  const now = Date.now();
  _pageTurns = _pageTurns.filter(ts => now - ts < 60000);
  _pageTurns.push(now);
  return _pageTurns.length > 3;
}
function openStory(s, canAdvance, needs, onClose) {
  openModal({
    label: s.title, dismissable: true, dark: true, onClose: onClose || null,
    build: (modal, close) => {
      modal.append(el('div', { class: 'kicker', style: 'color:var(--gold-bright)' }, 'A Chapter'),
        el('h2', { class: 'chapter-title', style: 'margin-top:4px' }, s.title));
      // An illuminated opening: the first letter of a chapter is set large and
      // gold, the way the Primer's own pages would ink it.
      s.text.forEach((par, i) => modal.append(
        el('p', { class: 'story-par' + (i === 0 ? ' story-first' : '') }, par)));
      modal.append(el('div', { class: 'story-fleuron', 'aria-hidden': 'true' }, glyph('fleuron', 40)));
      modal.append(el('p', { class: 'story-prompt' }, s.prompt));
      const controls = el('div', { style: 'display:flex;gap:10px;margin-top:18px;flex-wrap:wrap' },
        btn({ class: 'btn ghost small', style: 'color:var(--gold-bright);border-color:var(--gold)', onclick: () => speakText(chapterSay(s)) }, glyph('speak', 16), ' Read aloud'));
      if (canAdvance) {
        // The lesson is genuinely mastered — turning the page is earned.
        controls.append(btn({ class: 'btn gold', style: 'flex:1', onclick: async () => {
          try {
            const r = await api.post('/api/story/advance', {});
            close();
            if (r.advanced) {
              // A reader placed into the middle of the curriculum can have a
              // dozen chapters standing open at once, and an identical confetti
              // storm paid out a dozen times in two minutes teaches the hand
              // that gold is a spam key. Above three page turns in a minute the
              // XP is still granted and still said out loud; only the animation
              // stops repeating, so the ceremony keeps meaning something.
              const cheap = pageTurnIsCheap();
              if (!cheap) { confetti(); if (r.xp_gained) flyXP(r.xp_gained); }
              toast('The next chapter has opened ✦'
                + (cheap && r.xp_gained ? ' +' + r.xp_gained + ' growth' : ''));
            }
            refreshStats();
            renderRoute();
          } catch (e) { close(); toast('The page would not turn just now — nothing is lost, and the chapter is still waiting. Try again in a moment.'); }
        } }, 'Turn the page ', glyph('spark', 15)));
      } else if (s.leads_to) {
        controls.append(btn({ class: 'btn gold', style: 'flex:1', onclick: () => { close(); go('node', s.leads_to); } }, onward("Let's learn it")));
        if (needs) modal.append(el('p', { style: 'color:var(--gold-bright);font-family:var(--sans);font-size:13px;margin-top:12px' },
          needs.faded ? storyWaitingText(needs) : 'This page turns when you prove ' + storyWaitingText(needs) + '.'));
      } else {
        // The epilogue: the arc is complete, so there is nothing to learn next.
        controls.append(btn({ class: 'btn gold', style: 'flex:1', onclick: close }, 'Close the book ', glyph('spark', 15)));
      }
      modal.append(controls);
      if (S.stage <= 1) maybeSpeak(chapterSay(s));
    }
  });
}

/* ---------------- Node / lesson ---------------- */
function lessonLongDescription(item) {
  const description = item && item.long_description;
  if (!description || typeof description !== 'object' || !Array.isArray(description.items)) return null;
  const id = 'lesson-diagram-text-' + String(item.id || 'plate').replace(/[^a-z0-9_-]+/gi, '-');
  const mode = String(description.mode || '').toLowerCase();
  const ordered = mode === 'flow' || mode === 'scale';
  const modeLead = {
    flow: 'Read these three steps in order.',
    compare: 'These three entries are peers to compare, not steps in a sequence.',
    map: 'These entries describe distinct locations or mapped relationships.',
    scale: 'Read these three positions as a progression.',
    physics: 'The three panels connect physical properties to visible evidence.',
  }[mode] || 'Read the diagram\u2019s three relationships.';
  const list = el(ordered ? 'ol' : 'ul', { class: 'lesson-diagram-steps' });
  description.items.forEach(part => {
    if (!part || !part.label || !part.detail) return;
    const role = part.heading && part.heading !== part.label ? part.heading + ' · ' : '';
    list.append(el('li', {},
      el('strong', {}, role + part.label),
      el('p', {}, part.detail)));
  });
  if (!list.childElementCount) return null;
  const body = el('div', { id, class: 'lesson-diagram-description' },
    el('p', { class: 'lesson-diagram-mode' }, modeLead), list);
  if (description.takeaway) body.append(
    el('p', { class: 'lesson-diagram-takeaway' }, description.takeaway));
  const openOnSmallScreen = typeof window.matchMedia === 'function'
    && window.matchMedia('(max-width: 720px)').matches;
  return {
    id,
    node: el('details', {
      class: 'lesson-diagram-details',
      open: openOnSmallScreen ? '' : null,
    }, el('summary', {}, 'Read this diagram as text'), body),
  };
}

// Every anchor that leaves the book, wherever it is drawn, gets the same
// treatment: a mark, a spoken warning, and the door. Factored out of the
// reader when specialist modules began citing their sources on the lesson
// page — the handler was bound to `#article` and nothing outside it was
// wired, so a citation there would have dropped the reader into a raw tab.
function wireOutsideLinks(root) {
  if (!root) return;
  root.querySelectorAll('a.primer-outside').forEach(link => {
    if (link.dataset.outsideWired) return;
    link.dataset.outsideWired = '1';
    const host = link.getAttribute('data-primer-outside') || 'another site';
    if (!link.querySelector('.outside-mark')) {
      link.append(el('span', { class: 'outside-mark', 'aria-hidden': 'true' }, glyph('outside', 12)));
    }
    const said = link.getAttribute('aria-label') || link.textContent.trim();
    link.setAttribute('aria-label', said + ' — leaves the book, on ' + host);
    link.addEventListener('click', e => {
      e.preventDefault();
      const href = link.getAttribute('href') || '';
      if (!href) return;
      openModal({ label: 'Leave the book?', dismissable: true, build: (modal, close) => {
        modal.append(
          el('div', { class: 'kicker' }, 'Outside the book'),
          el('h2', { style: 'margin-top:4px' }, 'This one leads off the shelf'),
          el('p', { class: 'muted' },
            'It opens ' + host + ' in your browser — outside the book, and outside what it keeps for you offline. The page you are on stays exactly where it is.'),
          el('div', { style: 'display:flex;gap:10px;margin-top:16px' },
            btn({ class: 'btn ghost', style: 'flex:1', onclick: close }, 'Stay here'),
            btn({ class: 'btn gold', style: 'flex:1', onclick: () => {
              close();
              window.open(href, '_blank', 'noopener,noreferrer');
            } }, onward('Open ' + host))));
      } });
    });
  });
}

// The reporting framework for a specialist module: the order to look in, what
// to measure, the table to land in, the words to say, and the traps. This is
// what a reference work is FOR — it is read standing up, mid-dictation, not
// studied — so it sits above the reading list rather than below it, and the
// template can be lifted in one tap.
function renderMusicStudy(n) {
  if (!n.music_path && !n.music_study) return null;
  const wrap = el('section', { class: 'card music-study', 'aria-label': 'Music study path' });
  wrap.append(el('h3', {}, n.music_grade ? 'Grade ' + n.music_grade + ' · Study and practise' : 'Your music path: Grades 1–8'));
  const nav = el('nav', { class: 'music-grade-path', 'aria-label': 'Music grades' });
  (n.music_path || []).forEach(item => nav.append(el('a', {
    href: hashFor('node', item.id), 'aria-current': item.id === n.id ? 'page' : null,
    'aria-label': item.title,
  }, 'Grade ' + item.grade)));
  wrap.append(nav);
  const study = n.music_study;
  if (!study) {
    wrap.append(el('p', {}, 'Begin with clear notation, then work through the eight grades. Each grade combines written understanding with listening, sight-reading, making music and composition.'));
    return wrap;
  }
  wrap.append(el('p', { class: 'muted' }, study.scope));
  study.units.forEach((unit, i) => wrap.append(el('section', { class: 'music-unit' },
    el('h4', {}, (i + 1) + '. ' + unit.title), el('p', {}, unit.explanation),
    el('p', { class: 'music-task' }, el('b', {}, 'Work it out: '), unit.task))));
  const practice = el('div', { class: 'music-practice-grid' });
  [['aural', 'Listen and sing'], ['sight_reading', 'Read at sight'], ['practical', 'Play or sing'], ['composition', 'Compose and revise']].forEach(([key, title]) =>
    practice.append(el('section', {}, el('h4', {}, title), el('p', {}, study[key]))));
  wrap.append(practice);
  const routine = el('details', { class: 'music-routine' }, el('summary', {}, 'A balanced practice session'));
  const list = el('ol', {}); study.routine.forEach(task => list.append(el('li', {}, task)));
  routine.append(list); wrap.append(routine);
  wrap.append(el('p', { class: 'music-checkpoint' }, el('b', {}, 'Before moving on: '), study.checkpoint));
  wrap.append(el('p', { class: 'muted' }, 'Primer quiz mastery records written understanding. Use separate musical feedback for performance, aural response and composition.'));
  wrap.append(el('a', { href: study.source.url, target: '_blank', rel: 'noopener noreferrer' }, study.source.title));
  return wrap;
}

function authoredDictationBlanks(text) {
  return text.replaceAll('[ ]', '[]');
}

function renderReference(ref, nodeTitle) {
  if (!ref || !ref.source) return null;
  const wrap = el('div', { class: 'card reference-card' });
  const host = (ref.source.url || '').replace(/^https:\/\/(www\.)?/, '').split('/')[0];

  wrap.append(el('div', { class: 'speak-row', style: 'margin-bottom:10px' },
    el('b', { style: 'font-family:var(--sans);font-size:13px;letter-spacing:.08em;color:var(--gold-ink)' },
      'AT THE WORKSTATION')));

  if (ref.approach && ref.approach.length) {
    wrap.append(el('h3', { class: 'ref-h' }, 'Look in this order'));
    const ol = el('ol', { class: 'ref-steps' });
    ref.approach.forEach(s => ol.append(el('li', {},
      el('b', {}, s.step), s.detail ? el('span', { class: 'muted' }, ' — ' + s.detail) : null)));
    wrap.append(ol);
  }

  if (ref.measure && ref.measure.length) {
    wrap.append(el('h3', { class: 'ref-h' }, 'Measure it like this'));
    const ul = el('ul', { class: 'ref-measure' });
    ref.measure.forEach(m => ul.append(el('li', {},
      el('b', {}, m.what), ' — ', m.how,
      m.cutoff ? el('span', { class: 'ref-cut' }, m.cutoff) : null)));
    wrap.append(ul);
  }

  if (ref.classify && ref.classify.rows) {
    wrap.append(el('h3', { class: 'ref-h' }, ref.classify.name));
    const scroll = el('div', { class: 'ref-scroll' });
    const table = el('table', { class: 'ref-table' });
    const thead = el('thead', {}); const htr = el('tr', {});
    ref.classify.columns.forEach(c => htr.append(el('th', {}, c)));
    thead.append(htr); table.append(thead);
    const tbody = el('tbody', {});
    ref.classify.rows.forEach(r => {
      const tr = el('tr', {});
      r.forEach((cell, i) => tr.append(el('td', i === 0 ? { class: 'ref-key' } : {}, cell)));
      tbody.append(tr);
    });
    table.append(tbody); scroll.append(table); wrap.append(scroll);
    if (ref.classify.note) wrap.append(el('p', { class: 'muted ref-note' }, ref.classify.note));
  }

  if (ref.modifiers && ref.modifiers.length) {
    wrap.append(el('h3', { class: 'ref-h' }, 'Modifiers'));
    const dl = el('div', { class: 'ref-mods' });
    ref.modifiers.forEach(m => dl.append(
      el('span', { class: 'ref-code' }, m.code), el('span', { class: 'ref-mean' }, m.meaning)));
    wrap.append(dl);
  }

  if (ref.template) {
    const templateText = authoredDictationBlanks(ref.template);
    const head = el('div', { class: 'ref-template-head' }, el('h3', { class: 'ref-h' }, 'Say it like this'));
    // A template you cannot lift is a template you retype, and a retyped
    // template drifts from the one the classification assumes.
    const copy = btn({ class: 'btn ghost small', onclick: () => {
      const done = () => toast('Template copied — paste it into your report.');
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(templateText).then(done).catch(() => selectTemplate());
      } else selectTemplate();
    } }, glyph('shelf', 14), ' Copy');
    head.append(copy);
    const pre = el('pre', { class: 'ref-template', tabindex: '0' }, templateText);
    function selectTemplate() {
      const r = document.createRange(); r.selectNodeContents(pre);
      const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(r);
      toast('Selected — press ⌘C to copy.');
    }
    wrap.append(head, pre);
  }

  if (ref.pitfalls && ref.pitfalls.length) {
    wrap.append(el('h3', { class: 'ref-h' }, 'Where it goes wrong'));
    const ul = el('ul', { class: 'ref-pitfalls' });
    ref.pitfalls.forEach(p => ul.append(el('li', {}, p)));
    wrap.append(ul);
  }

  // The citation, always last and always present: the schema refuses a
  // framework that does not say where it came from.
  const cite = el('p', { class: 'ref-source' }, 'From ',
    el('a', { href: ref.source.url, class: 'primer-outside', 'data-primer-outside': host,
      rel: 'noopener noreferrer' }, ref.source.title),
    ' · ' + ref.source.publisher);
  // A module that draws on more than one article says so. The reader checking
  // a threshold needs the page it came from, not the page most of it came from.
  (ref.also || []).forEach(s => {
    const h = (s.url || '').replace(/^https:\/\/(www\.)?/, '').split('/')[0];
    cite.append(el('span', {}, ' · also '),
      el('a', { href: s.url, class: 'primer-outside', 'data-primer-outside': h,
        rel: 'noopener noreferrer' }, s.title));
  });
  wrap.append(cite);
  wireOutsideLinks(wrap);
  return wrap;
}

function sourceStudyReference(asset, { createElement = el, sourceLink = radiologySourceLink } = {}) {
  return createElement('section', { class: 'card rad-source-study', 'aria-label': asset.title },
    createElement('h3', {}, asset.title), createElement('p', {}, asset.caption),
    createElement('a', { href: asset.src, target: '_blank', rel: 'noopener noreferrer', class: 'btn ghost small' }, 'Open native MRI frames'),
    createElement('p', {}, asset.limits), createElement('p', { class: 'rad-image-credit' }, asset.attribution),
    sourceLink('Source dataset', asset.source_url), ' · ', sourceLink(asset.license, asset.license_url));
}

function glioblastomaCaseViewer() {
  const details = el('details', { class: 'card' },
    el('summary', {}, 'Compare glioblastoma MRI sequences and 3D compartments'));
  details.addEventListener('toggle', () => {
    if (details.open && !details.querySelector('iframe')) {
      details.append(el('iframe', { src: '/app/anatomy/glioblastoma-ba2/index.html',
        title: 'Glioblastoma MRI and tumour compartments', loading: 'lazy',
        style: 'display:block;width:100%;height:850px;border:0' }));
    } else if (!details.open) {
      details.querySelector('iframe')?.remove();
    }
  });
  return details;
}

function sourceNativeInspector(asset) {
  const sourceCase = Boolean(asset.publication_url);
  const noduleCT = asset.id === 'lidc-idri-0525-native' && asset.modality === 'CT';
  const lungCT = asset.id === 'totalseg-s0028-lung-native' && asset.modality === 'CT';
  const basalCT = asset.id === 'totalseg-s0028-basal-context' && asset.modality === 'CT';
  const cardiacCT = asset.id === 'totalseg-v1-s0028-cardiac-native' && asset.modality === 'CT';
  const comparisonCT = asset.id === 'baskaran-2020-cardiac-comparisons' && asset.modality === 'CT image comparisons';
  const registeredMRI = asset.id === 'hippunfold-hcp101006-registered-reference';
  const epilepsyContextMRI = asset.id === 'spl-epilepsy-temporal-ventricular-source-context';
  const additionalMRI = asset.id === 'spl-additional-native-source-reference';
  const reportingMRI = asset.id === 'spl-nac-reporting-native-reference' || epilepsyContextMRI || additionalMRI;
  const temporalCBCT = asset.id === 'openear-zeta-native-reference';
  const sourceContacts = ['spl-cortical-source-contacts-reference', 'spl-sellar-source-interfaces-reference'].includes(asset.id);
  const dissectionPhotos = asset.id === 'mosteiro-cavernous-dissection-reference';
  const pituitaryCase = asset.id === 'pandit-pituitary-case1-processed-reference';
  const fcdMRI = asset.id === 'bonn-fcd-case4-native-reference';
  const hippocampalRaters = asset.id === 'dryad-hippocampal-case10-rater-reference';
  const exVivoMRI = asset.id === 'nextbrain-exvivo-reference';
  const vascularTemplate = asset.id === 'schirmer-vascular-template-reference';
  const templateMRI = asset.id === 'holiatlas-source-template-reference' || vascularTemplate;
  const limbicMRI = asset.id === 'spl-nac-limbic-native-reference' || reportingMRI;
  const nodalCT = ['recist-pelvic-015', 'recist-pelvic-023', 'lnq-case-0571', 'lynos-pat9'].includes(asset.id) && asset.modality === 'CT';
  const nativeCT = noduleCT || lungCT || basalCT || cardiacCT || nodalCT;
  const curatedSurface = ['bp3d-thoracic-original-surfaces', 'bp3d-cardiac-original-context'].includes(asset.id) && asset.modality === 'Curated 3D anatomy';
  const section = el('section', { class: 'rad-protocol source-native-inspector' },
    el('h3', {}, el('a', { href: asset.src, target: '_blank', rel: 'noopener noreferrer' }, asset.title)),
    el('p', {}, asset.caption), el('p', { class: 'rad-image-credit', style: 'overflow-wrap:anywhere' }, asset.attribution),
    radiologySourceLink(asset.source_label || (sourceContacts ? 'SPL source atlas publication' : fcdMRI ? 'Original FCD MRI and lesion dataset' : hippocampalRaters ? 'Original hippocampal MRI and annotations dataset' : temporalCBCT ? 'OpenEar CBCT and source anatomy dataset' : exVivoMRI ? 'Ex vivo MRI reference dataset' : vascularTemplate ? 'Vascular study-template dataset' : templateMRI ? 'Population brain template dataset' : limbicMRI ? 'SPL atlas publication' : registeredMRI ? 'Published registered MRI training dataset' : curatedSurface ? 'Original curated surface dataset' : comparisonCT ? 'Original CT comparison dataset' : nativeCT ? 'Original CT source dataset' : sourceCase ? 'Original MRI source dataset' : 'Original MRI templates'), asset.source_url),
    ...(curatedSurface || lungCT || basalCT || cardiacCT || comparisonCT ? [] : [' · ', radiologySourceLink(sourceContacts || fcdMRI || hippocampalRaters || templateMRI ? 'Source publication and methods' : limbicMRI ? 'Pinned original files and scene' : sourceCase ? 'Source publication and methods' : 'Original probabilistic atlas', asset.publication_url || asset.atlas_source_url)]), ' · ',
    radiologySourceLink(sourceCase ? asset.license + ' · data' : asset.license, asset.license_url));
  if (asset.report_area_links?.length) {
    const list = el('ul', {});
    for (const area of asset.report_area_links) {
      const name = area.present
        ? el('a', { href: area.src, target: '_blank', rel: 'noopener noreferrer' }, area.name)
        : el('strong', {}, area.name);
      const count = area.present ? ' · ' + area.present + ' nonempty source masks. ' : ' · ';
      list.append(el('li', {}, name, count + area.note));
    }
    section.append(el('details', { class: 'rad-protocol' }, el('summary', {}, 'Source anatomy by report area'), list));
  }
  if (asset.photographic_figures?.length) {
    asset.photographic_figures.forEach(figure => section.append(sourceAtlasFigure(figure)));
    attachPictureHandlers(section);
  }
  if (asset.id === 'lynos-pat9' && asset.structure_locator_url) {
    section.append(el('p', {}, el('a', { href: asset.structure_locator_url },
      'Source examples by reporting structure')));
  }
  if (asset.source_territory_contexts?.length) {
    section.append(el('table', { class: 'mrv-key source-territory-contexts' },
      el('caption', {}, 'Source-study territory context for stroke reporting'),
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Reporting territory'), el('th', { scope: 'col' }, 'Source-defined region'))),
      el('tbody', {}, ...asset.source_territory_contexts.map(row => el('tr', { 'data-requirement-parent': row.requirement_parent_id },
        el('th', { scope: 'row' }, row.requirement_name),
        el('td', {}, el('a', { href: row.src, target: '_blank', rel: 'noopener noreferrer' }, row.source_name + ' · source value ' + row.source_code)))))),
      el('p', {}, 'These links select labelled regions of the processed study template. They provide context for the named reporting territories; they do not establish actual tissue extent, arterial lumen or individual branches. MCA divisions and individual cerebellar arteries have no matching source class. Source value 19 remains uninterpreted.'));
  }
  if (asset.named_lobe_examples?.length) {
    section.append(el('table', { class: 'mrv-key' },
      el('caption', {}, 'Named lobe bodies in this source case'),
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Lobe'), el('th', { scope: 'col' }, 'Original label'))),
      el('tbody', {}, ...asset.named_lobe_examples.map(row => el('tr', {},
        el('th', { scope: 'row' }, row.name), el('td', {}, el('code', {}, row.source_label)))))),
      el('p', {}, 'Choose the matching label in the CT viewer to compare its original mask and surface.'));
  }
  if (asset.inline_label || nativeCT || curatedSurface || comparisonCT || registeredMRI || limbicMRI || templateMRI || exVivoMRI || temporalCBCT || hippocampalRaters || fcdMRI || sourceContacts || pituitaryCase || dissectionPhotos) {
    if (noduleCT) section.append(' · ', radiologySourceLink('Original standardized annotations', asset.annotation_source_url));
    const openLabel = asset.inline_label || (dissectionPhotos ? 'Inspect original dissection photographs inline' : pituitaryCase ? 'Inspect provided pituitary MRI and source annotations inline' : sourceContacts ? 'Inspect source-label contact surfaces inline' : fcdMRI ? 'Inspect FCD MRI and source lesion inline' : hippocampalRaters ? 'Inspect hippocampal MRI and compare annotations inline' : temporalCBCT ? 'Inspect source CBCT, masks and surfaces inline' : exVivoMRI ? 'Inspect ex vivo MRI, labels and source boundaries inline' : vascularTemplate ? 'Inspect vascular template MRI and regions inline' : templateMRI ? 'Inspect source brain templates and cell boundaries inline' : additionalMRI ? 'Inspect optic, pituitary and head/neck source anatomy inline' : epilepsyContextMRI ? 'Inspect temporal and ventricular source context inline' : reportingMRI ? 'Inspect native MRI and brain reporting relationships inline' : limbicMRI ? 'Inspect native SPL MRI and limbic surfaces inline' : registeredMRI ? 'Inspect registered hippocampal MRI and surfaces inline' : comparisonCT ? 'Inspect original CT comparison images inline' : cardiacCT ? 'Inspect original cardiac CT and source interfaces inline' : curatedSurface ? 'Inspect original surfaces inline' : basalCT ? 'Inspect matching CT, liver and spleen inline' : lungCT ? 'Inspect matching CT and lung surfaces inline' : 'Inspect source CT and models inline');
    const host = el('div', { class: 'source-native-inline-host' });
    let frame = null;
    const toggle = btn({ class: 'btn ghost small', 'aria-expanded': 'false', onclick: () => {
      if (frame) { frame.remove(); frame = null; toggle.textContent = openLabel; toggle.setAttribute('aria-expanded', 'false'); return; }
      frame = el('iframe', { src: asset.src, title: asset.title, loading: 'lazy',
        sandbox: 'allow-scripts allow-same-origin allow-popups allow-downloads',
        style: 'display:block;width:100%;height:850px;border:1px solid var(--border);border-radius:8px' });
      host.replaceChildren(frame); toggle.textContent = 'Close source viewer'; toggle.setAttribute('aria-expanded', 'true');
    } }, openLabel);
    section.append(el('p', {}, toggle), host);
  }
  return section;
}

function sourceContextDocuments(documents, createElement = el) {
  const section = createElement('section', { class: 'rad-protocol source-context-documents' },
    createElement('h3', {}, 'Original reporting documents'),
    createElement('p', {}, 'These publications and their original examples support the reporting definitions. They do not supply the current patient’s acquisitions or register different source cases to one another.'));
  for (const document of documents) {
    const format = document.src.split('.').at(-1).toUpperCase();
    section.append(createElement('p', {},
      createElement('a', { href: document.src, target: '_blank', rel: 'noopener noreferrer' }, document.title + ' · ' + format),
      ' · ' + (document.bytes / 1048576).toFixed(2) + ' MB'));
    section.append(createElement('p', { class: 'rad-image-credit' }, document.attribution));
    section.append(createElement('a', { href: document.source_url, target: '_blank', rel: 'noopener noreferrer' }, 'Original publication'), ' · ',
      createElement('a', { href: document.license_url, target: '_blank', rel: 'noopener noreferrer' }, document.license));
  }
  return section;
}

function lessonSourceGallery(item, { loadReference = id => api.get('/api/radiology/modules/' + encodeURIComponent(id)),
  createElement = el, createButton = btn, renderFigure = sourceAtlasFigure, renderStudy = sourceStudyReference, renderInspector = sourceNativeInspector,
  wirePictures = attachPictureHandlers } = {}) {
  const studyMode = item.kind === 'source-studies', nativeMode = item.kind === 'source-native-inspectors';
  const registeredMRI = nativeMode && item.investigation_ids.every(id => ['ra.mri-epilepsy', 'ra.mri-dementia'].includes(id));
  const label = registeredMRI ? 'MRI and limbic source references' : nativeMode ? 'native source inspections' : studyMode ? 'source studies' : 'source figures';
  const status = createElement('p', { role: 'status', 'aria-live': 'polite' });
  const groups = new Map();
  const gallery = createElement('section', { class: 'card lesson-source-gallery', 'aria-label': item.title },
    createElement('h3', {}, item.title), createElement('p', {}, item.instructions));
  const load = createButton({ class: 'btn ghost small', onclick: async () => {
    load.disabled = true;
    status.textContent = 'Loading original ' + label + '…';
    const missing = item.investigation_ids.filter(id => !groups.has(id));
    const results = await Promise.allSettled(missing.map(loadReference));
    results.forEach((result, index) => {
      if (result.status !== 'fulfilled') return;
      const reference = result.value;
      const figures = reference.radiology_reference?.[nativeMode ? 'source_native_inspectors' : studyMode ? 'source_study_references' : 'structure_atlas'];
      if (!Array.isArray(figures) || !figures.length || reference.id !== missing[index]) return;
      const section = createElement('details', {}, createElement('summary', {}, reference.title + ' · ' + figures.length + ' source references'));
      section.append(createElement('a', { href: '#radiology/' + encodeURIComponent(reference.id) }, 'Open reporting reference'));
      for (const figure of figures) section.append(nativeMode ? renderInspector(figure) : studyMode ? renderStudy(figure) : renderFigure(figure));
      if (!studyMode && !nativeMode && reference.radiology_reference.source_context_documents?.length)
        section.append(sourceContextDocuments(reference.radiology_reference.source_context_documents, createElement));
      groups.set(missing[index], section);
      wirePictures(section);
    });
    // Keep source-reader order after retries; each reader retains its own case context.
    for (const id of item.investigation_ids) if (groups.has(id)) gallery.append(groups.get(id));
    const complete = groups.size === item.investigation_ids.length;
    status.textContent = complete ? 'Original ' + label + ' loaded. Expand a reference to read its case context and source captions.'
      : 'Some ' + label + ' could not be loaded. Retry to load the missing references.';
    load.textContent = complete ? 'Source references loaded' : 'Retry missing source references';
    load.disabled = complete;
  } }, 'Load original ' + label);
  gallery.append(load, status);
  return gallery;
}

function renderLessonMedia(items) {
  if (!Array.isArray(items) || !items.length) return null;
  const media = el('div', { class: 'lesson-media' });
  let imageCount = 0;
  items.forEach(item => {
    if (item && ['source-gallery', 'source-studies', 'source-native-inspectors'].includes(item.kind)) {
      media.append(lessonSourceGallery(item));
      return;
    }
    if (item && item.kind === 'illustration') {
      if (!item.src || !item.alt) return;
      const firstImage = imageCount++ === 0;
      const image = el('img', {
        src: item.src,
        srcset: item.srcset || null,
        sizes: item.srcset ? '(max-width: 720px) calc(100vw - 36px), 960px' : null,
        alt: item.alt,
        width: item.width || 1600,
        height: item.height || 1000,
        loading: firstImage ? 'eager' : 'lazy',
        decoding: 'async',
        fetchpriority: firstImage ? 'high' : 'auto',
        dataset: { fullSrc: largestSrcFromSet(item.srcset, item.src) },
      });
      const figure = el('figure', { class: 'card lesson-illustration' }, image);
      if (item.caption) figure.append(el('figcaption', {}, item.caption));
      const longDescription = lessonLongDescription(item);
      if (longDescription) {
        image.setAttribute('aria-describedby', longDescription.id);
        figure.append(longDescription.node);
      }
      media.append(figure);
      return;
    }
    if (item && item.kind === 'model' && window.PrimerLessonModels) {
      const model = window.PrimerLessonModels.render(item, {
        speakButton: S.stage <= 2 ? (getText, label) => speakBtn(getText, label) : null,
      });
      if (model) media.append(model);
    }
  });
  if (!media.childElementCount) return null;
  // Explanatory labels remain available on small screens: the same accessible
  // viewer used by article and dashboard pictures can open a plate's 1600px
  // source and pan it at its authored size.
  attachPictureHandlers(media);
  return media;
}

/* ---------------- radiology reference workbench ----------------
   Foundation articles stay with their publisher. Our report drafts contain
   text and its bold, italic and underline only, held in the mounted editor:
   no storage, patient uploads, background requests, or generated conclusions. */
function radiologySourceLink(title, url, props = {}) {
  if (/^\/app\/illustrations\/[a-z0-9/_-]+\.webp$/.test(url || '')) {
    return el('a', { ...props, href: url, target: '_blank', rel: 'noopener noreferrer' }, title);
  }
  // Reference data is authored, but a malformed URL must never become an
  // executable link. Keeping these links external also avoids the wiki reader.
  try {
    const source = new URL(url);
    if (source.protocol === 'https:' || source.protocol === 'http:') {
      return el('a', { ...props, href: source.href, target: '_blank', rel: 'noopener noreferrer' }, title);
    }
  } catch (e) { /* Show the title if a source has no usable URL. */ }
  return el('span', props, title);
}

function radiologyReportText(template) {
  const sections = (template.sections || []).map(section => {
    const body = Array.isArray(section.body) ? section.body.join('\n') : (section.body || '');
    return [section.heading, body].filter(Boolean).join('\n');
  });
  return [template.title, ...sections].filter(Boolean).join('\n\n');
}

function renderRadiologyTemplate(template, index, nodeId, open) {
  const panel = el('details', { class: 'rad-template', open: open ? '' : null });
  panel.append(el('summary', {}, el('span', {}, template.title || 'Report template'),
    el('span', { class: 'rad-template-kind' }, 'Editable template')));
  const content = el('div', { class: 'rad-template-content' });
  if (template.description) content.append(el('p', {}, template.description));
  const uid = 'rad-report-' + nodeId + '-' + index;
  const original = template.text ?? radiologyReportText(template);
  const status = el('p', { class: 'rad-report-status', role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' },
    'Template ready. Changes last until you leave or reload this page.');
  const hint = el('p', { id: uid + '-hint', class: 'rad-report-hint' },
    'Educational drafting template. Replace the bracketed prompts using the imaging findings and clinical context; review the completed report before use. Keep patient identifiers out of this page.');
  // A rich-text editor: headings underlined and subheadings italic as they are copied.
  const editor = el('div', { id: uid, class: 'rad-report-editor rad-report-rich', contenteditable: 'true', role: 'textbox',
    'aria-multiline': 'true', 'aria-labelledby': uid + '-label', 'aria-describedby': uid + '-hint', spellcheck: 'false' });
  const wrap = body => '<div style="font-family:Arial,sans-serif;font-size:12pt;line-height:1.4">' + body + '</div>';
  const fill = () => {
    const formatter = window.PrimerStructuredReporting;
    if (!formatter || !formatter.reportHTML) { editor.textContent = original; return; }
    const holder = document.createElement('div');
    holder.innerHTML = formatter.reportHTML(original, template.studyTitle || template.title);
    editor.innerHTML = holder.firstChild.innerHTML;
  };
  fill();
  const initial = editor.innerHTML;
  const draftText = () => editor.innerText.replace(/\u00a0/g, ' ').replace(/\n+$/, '');
  const format = (command, label, name) => {
    const control = btn({ class: 'btn ghost small rad-report-format-' + command, title: name, 'aria-label': name,
      onclick: () => { editor.focus(); document.execCommand(command); } }, label);
    // Keep the selection in the editor when the control is pressed.
    control.addEventListener('mousedown', event => event.preventDefault());
    return control;
  };
  const toolbar = el('div', { class: 'rad-report-format', role: 'toolbar', 'aria-label': 'Text formatting' },
    format('bold', 'B', 'Bold'), format('italic', 'I', 'Italic'), format('underline', 'U', 'Underline'));
  // Pasted and dropped content arrives as plain text; a new line is a line break, not a new block.
  editor.addEventListener('paste', event => {
    event.preventDefault();
    const text = (event.clipboardData || window.clipboardData).getData('text/plain').replace(/\r\n?/g, '\n');
    if (!text.includes('\n')) document.execCommand('insertText', false, text);
    else {
      // insertText builds paragraph blocks for multiline pastes in Chrome,
      // which add blank lines to the report. Only escaped plain text and
      // explicit line breaks enter the editor; keep the native undo operation.
      const escaped = text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
      document.execCommand('insertHTML', false, escaped.replaceAll('\n', '<br>'));
    }
  });
  editor.addEventListener('drop', event => event.preventDefault());
  editor.addEventListener('keydown', event => {
    if (event.key !== 'Enter' || event.isComposing) return;
    event.preventDefault();
    document.execCommand('insertLineBreak');
  });
  let action = 0;
  const print = btn({ class: 'btn small rad-print-report', onclick: () => {
    action++;
    if (window.PrimerStructuredReporting?.printReport) window.PrimerStructuredReporting.printReport(editor, status);
    else status.textContent = 'The report printing tools could not load.';
  } }, 'Print report');
  print.disabled = !editor.textContent.trim();
  const reset = btn({ class: 'btn ghost small', disabled: '', onclick: () => {
    action++;
    fill();
    editor.scrollTop = 0;
    editor.scrollLeft = 0;
    reset.disabled = true;
    print.disabled = !editor.textContent.trim();
    status.textContent = 'Original template restored. Changes last until you leave or reload this page.';
  } }, 'Reset edits');
  editor.addEventListener('input', () => {
    action++;
    reset.disabled = editor.innerHTML === initial;
    print.disabled = !editor.textContent.trim();
    status.textContent = reset.disabled
      ? 'Original template. Changes last until you leave or reload this page.'
      : 'Edited on this page. Copy or download to keep this text.';
  });
  const copy = btn({ class: 'btn small', onclick: async () => {
    const attempt = ++action;
    // A line break typed in the editor is a newline character; rich text needs it as a break.
    const text = draftText(), html = wrap(editor.innerHTML.replace(/\n/g, '<br>'));
    copy.disabled = true;
    status.textContent = 'Copying template text…';
    let copied = false;
    try {
      if (navigator.clipboard && navigator.clipboard.write && typeof ClipboardItem !== 'undefined') {
        await navigator.clipboard.write([new ClipboardItem({
          'text/plain': new Blob([text], { type: 'text/plain' }),
          'text/html': new Blob([html], { type: 'text/html' }),
        })]);
        copied = true;
      } else if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        copied = true;
      }
    } catch (e) { /* Insecure contexts and denied clipboard access use selection. */ }
    // A pending clipboard request may resolve after editing or navigation.
    // Never replace the current status, selection or draft in that case.
    if (!panel.isConnected || attempt !== action) {
      copy.disabled = false;
      return;
    }
    if (!copied) {
      const priorFocus = document.activeElement;
      const selection = window.getSelection();
      const prior = selection.rangeCount ? selection.getRangeAt(0) : null;
      const all = document.createRange();
      all.selectNodeContents(editor);
      editor.focus();
      selection.removeAllRanges();
      selection.addRange(all);
      try { copied = !!document.execCommand && document.execCommand('copy'); } catch (e) { /* Manual copy remains available. */ }
      if (copied) {
        selection.removeAllRanges();
        if (prior) selection.addRange(prior);
        if (priorFocus && priorFocus.focus) priorFocus.focus();
      }
    }
    copy.disabled = false;
    status.textContent = copied
      ? 'Current template copied with its formatting.'
      : 'Text selected. Use your device’s Copy command, or download the text file.';
  } }, 'Copy text');
  const download = btn({ class: 'btn small', onclick: () => {
    action++;
    const base = String(template.id || template.title || 'radiology-report')
      .toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 100) || 'radiology-report';
    let url;
    let link;
    try {
      url = URL.createObjectURL(new Blob([draftText()], { type: 'text/plain;charset=utf-8' }));
      link = el('a', { href: url, download: base + '.txt', hidden: '' });
      document.body.append(link);
      link.click();
      status.textContent = 'Download requested: ' + base + '.txt. The file contains the current editor text without formatting.';
    } catch (e) {
      status.textContent = 'The download could not start. Use Copy text to keep your draft.';
    } finally {
      if (link) link.remove();
      if (url) setTimeout(() => URL.revokeObjectURL(url), 30000);
    }
  } }, 'Download .txt');
  content.append(hint, el('p', { id: uid + '-label', class: 'rad-report-label' }, 'Report text — ' + (template.title || 'template')),
    toolbar, editor, el('div', { class: 'rad-report-actions' }, copy, print, download, reset), status);
  if ((template.notes || []).length) content.append(el('div', { class: 'rad-template-notes' },
    el('h4', {}, 'Template notes'), el('ul', {}, ...template.notes.map(note => el('li', {}, note)))));
  if ((template.sources || []).length) content.append(el('div', { class: 'rad-template-sources' },
    el('h4', {}, 'References'), el('ul', {}, ...template.sources.map(source => el('li', {},
      radiologySourceLink(source.title, source.url))))));
  panel.append(content);
  return panel;
}

function renderQuickReport(report, nodeId) {
  const reports = [
    ['dictation', 'Dictation template', report.dictation?.text, report.dictation?.title, 'Fill the [] fields with your findings.'],
    ['template', 'Fast template', report.template, report.title, 'Choose the findings that apply.'],
    ['normal', 'Normal report', report.normal, report.title, 'Use after confirming normal findings.'],
  ].filter(([, , text]) => text);
  return reports.map(([kind, title, text, studyTitle, description], index) =>
    renderRadiologyTemplate({ title, description, text, studyTitle }, 'quick-' + kind, nodeId, index === 0));
}

function renderRadiologyReference(n) {
  const ref = n.radiology_reference;
  if (!ref) return null;
  const section = el('section', { class: 'radiology-reference', 'aria-label': 'Radiology reference and report templates' });
  const reading = ref.reading || [];
  const templates = ref.report_templates || [];
  const images = ref.key_images || [];
  const header = el('div', { class: 'rad-reference-head' },
    el('div', { class: 'kicker' }, 'Specialist reference'),
    el('h2', {}, ref.source_label || 'Radiology Assistant foundation'),
    el('p', {}, ref.overview || 'Study the linked foundation articles, then apply the structured approach in the report templates.'),
    el('p', { class: 'rad-reference-credit' },
      ref.source_label ? 'Society guidelines and original reporting worksheets' : radiologySourceLink('The Radiology Assistant', 'https://radiologyassistant.nl/'),
      ' · Articles, clinical images and complete explanations open at the source.',
      ref.reviewed_at ? ' Reference index reviewed ' + ref.reviewed_at + '.' : ''));
  section.append(header);
  if (ref.spine_neurology_map && !ref.investigation) section.append(renderSpineNeurologyMap(ref));
  if ((ref.learning_points || []).length) section.append(el('div', { class: 'rad-learning-points' },
    el('h3', {}, 'Learning focus'), el('ul', {}, ...ref.learning_points.map(point => el('li', {}, point)))));
  if (reading.length) {
    const sources = el('div', { class: 'rad-reading' }, el('h3', {}, 'Foundation reading'),
      el('p', { class: 'rad-reference-meta' }, plural(reading.length, 'source article') + ' · Open an outline to see its topics.'));
    const groups = new Map();
    reading.forEach(article => {
      const name = article.section || 'Foundation articles';
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name).push(article);
    });
    groups.forEach((articles, name) => {
      const group = el('div', { class: 'rad-reading-group' }, el('h4', {}, name));
      articles.forEach(article => {
        const row = el('div', { class: 'rad-source-article' },
          radiologySourceLink(article.title, article.url, { class: 'rad-source-title' }));
        if (article.topic && article.topic !== name) row.append(el('p', { class: 'rad-source-topic' }, article.topic));
        if ((article.headings || []).length) row.append(el('details', { class: 'rad-source-outline' },
          el('summary', {}, 'Article outline · ' + plural(article.headings.length, 'topic')),
          el('ul', {}, ...article.headings.map(heading => el('li', {}, heading)))));
        group.append(row);
      });
      sources.append(group);
    });
    section.append(sources);
  } else {
    section.append(el('p', { class: 'muted' },
      ref.supplementary ? 'Additional module extending the foundation reference.' : 'Open the source index above to explore the foundation reference.'));
  }
  if (templates.length || ref.quick_report) section.append(el('div', { class: 'rad-report-templates' },
    ...(ref.quick_report ? renderQuickReport(ref.quick_report, n.id) : []),
    ref.structured_form && window.PrimerStructuredReporting ? window.PrimerStructuredReporting.render(ref.structured_form) : null,
    ...(ref.quick_report || ref.structured_form?.descriptor_form && window.PrimerStructuredReporting ? [] : [
      el('h3', {}, 'Structured report templates'),
      el('p', { class: 'rad-reference-meta' }, 'Editable educational text. Copy and download use exactly the current editor contents. Notes and references remain below each template.'),
      ...templates.map((template, index) => renderRadiologyTemplate(template, index, n.id, index === 0))])));
  if (images.length) section.append(el('div', { class: 'rad-key-images' },
    el('h3', {}, 'Key image examples'),
    el('p', { class: 'rad-reference-meta' }, 'Independent teaching examples illustrate the report image slots. They are not a single patient study. Open a picture to inspect it at full size; report image references remain blank for your own study.'),
    el('div', { class: 'rad-image-grid' }, ...images.map(item => el('figure', { class: 'rad-image-example' },
      el('div', { class: 'rad-image-frame' },
        item.src ? el('img', { src: item.src, alt: item.alt || item.label,
          loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer',
          width: item.width || null, height: item.height || null,
          dataset: { fullSrc: item.src, sourceFigure: 'true' } })
          : null),
      el('figcaption', {}, el('strong', {}, item.label),
        el('span', { class: 'rad-image-type' },
          item.asset_role === 'video-cover' ? 'Video lecture cover' :
            { clinical: 'Clinical example', diagram: 'Teaching diagram', table: 'Reference table' }[item.image_type] || 'Teaching example'),
        el('p', {}, item.caption || item.description || ''),
        item.attribution ? el('p', { class: 'rad-image-credit' }, item.attribution) : null,
        item.source_url ? radiologySourceLink(item.src && item.src.startsWith('/app/illustrations/') ? 'Original lesson illustration' : 'Source and case details', item.source_url, {
          'aria-label': 'Source and case details for ' + item.label,
        }) : null,
        item.license_url ? el('span', { class: 'rad-image-license' }, ' · ',
          radiologySourceLink(item.license || 'Image license', item.license_url)) : null))))));
  attachPictureHandlers(section);
  return section;
}

/* Reporting desk: direct access to professional references without a quiz gate. */
async function reportingGuard(page, fn, {
  routeVersion = () => _readerContextSeq, routeHash = () => location.hash,
  showLoading = loading, missingProfile = isNoProfile, onboard = toOnboarding,
  errorCard = errCard, rerender = renderRoute,
} = {}) {
  const generation = routeVersion(), route = routeHash();
  const current = () => generation === routeVersion() && route === routeHash() && page.isConnected;
  showLoading(page);
  try {
    const value = await fn();
    if (!current()) return null;
    page.replaceChildren();
    return value;
  } catch (error) {
    if (!current()) return null;
    page.replaceChildren();
    if (missingProfile(error)) onboard();
    else page.append(errorCard(error, () => rerender()));
    return null;
  }
}

function sourceAtlasFigure(asset, { onExploreSource, createElement = el, sourceLink = radiologySourceLink } = {}) {
  const nativeVolume = asset.origin === 'native-volume-sections';
  const derived = asset.origin === 'source-derived' || nativeVolume;
  const panel = asset.source_panel || '';
  const tableArtwork = asset.source_table ? 'Table ' + asset.source_table + ' · artwork ' + asset.source_table_panel : null;
  const ancillary = asset.ancillary_panels || [];
  const modality = (asset.modality || 'Source anatomy') + (asset.contains_schematic_panels ? ' + schematic panels' : '')
    + [...new Set(ancillary.map(item => item.kind.toLowerCase()))].map(kind => ' + ' + kind + ' panels').join('');
  const figure = createElement('figure', { class: 'rad-anatomy-illustration' },
    createElement('h4', {}, (tableArtwork || (derived ? asset.figure_title : 'Figure ' + asset.figure_number + panel)) + ' · ' + modality),
    createElement('img', { src: asset.src, alt: asset.alt, width: asset.width, height: asset.height,
      loading: 'lazy', decoding: 'async', dataset: { fullSrc: asset.src, sourceFigure: 'true',
        ...(asset.source_background === 'white' ? { paperBackground: 'white' } : {}) } }),
    createElement('figcaption', {}, createElement('p', {}, asset.caption),
      createElement('p', {}, createElement('strong', {}, asset.contains_schematic_panels ? 'Identified in imaging panels: ' : 'Identified in this figure: '), asset.structures_visible.join('; ') + '.'),
      asset.schematic_structures_visible?.length ? createElement('p', {}, createElement('strong', {}, 'Identified in schematic panels: '),
        asset.schematic_structures_visible.join('; ') + '.') : null,
      ...ancillary.map(entry => createElement('p', {}, createElement('strong', {}, 'Identified in ' + entry.kind.toLowerCase()
        + ' panels (' + entry.panels.join(', ') + '): '), entry.structures_visible.join('; ') + '. ', entry.limits)),
      createElement('p', { class: 'rad-image-credit' }, asset.limits),
      createElement('p', { class: 'rad-image-credit' }, asset.attribution),
      sourceLink(derived ? 'Source dataset' : 'Source article', asset.source_url), ' · ',
      sourceLink(nativeVolume ? 'Source volume record' : derived ? 'Source geometry' : tableArtwork ? 'Original table' : 'Original figure', asset.figure_url), ' · ',
      sourceLink(asset.license, asset.license_url)));
  if (typeof asset.id === 'string' && asset.id.startsWith('open-acute-abdomen-ref-')) {
    figure.append(createElement('p', {class: 'rad-source-panel-link'}, createElement('a', {
      href: '/app/radiology/acute-abdomen-panels/index.html?figure=' + encodeURIComponent(asset.id),
      target: '_blank', rel: 'noopener',
    }, 'Inspect these source panels by report and anatomy target')));
  }
  if (asset.source_label_locator) {
    const locator = asset.source_label_locator;
    figure.dataset.sourceLabelFigure = locator.figure_id;
    const details = createElement('details', { class: 'rad-source-label-locator' },
      createElement('summary', {}, 'Inspect original image labels and marked observations'),
      createElement('p', {}, 'Publisher annotation locations and native pixel insets. Boxes are not tissue boundaries; signal panels do not identify valve leaflet morphology.'));
    let loaded = false;
    details.addEventListener('toggle', () => {
      if (!details.open || loaded) return;
      loaded = true;
      details.append(createElement('iframe', { src: locator.src, title: 'Original image label correspondence',
        loading: 'lazy', style: 'width:100%;height:760px;border:1px solid currentColor;display:block' }));
    });
    figure.append(details);
  }
  if (derived && onExploreSource) figure.append(btn({ class: 'btn ghost small',
    onclick: () => onExploreSource(asset) }, 'Explore this source knee in 3D'));
  if (asset.source_caption_full && asset.source_caption_full !== asset.caption) {
    figure.append(createElement('details', { class: 'rad-source-caption' },
      createElement('summary', {}, tableArtwork ? 'Complete source-table context' : 'Complete source-figure caption'), createElement('p', {}, asset.source_caption_full)));
  }
  return figure;
}

function sourceMotionFrameAtTime(times, time) {
  if (!Number.isFinite(time)) return 0;
  let index = 0;
  for (let i = 1; i < times.length && times[i] <= time; i++) index = i;
  return index;
}

function sourceMotionReference(asset) {
  const video = el('video', { controls: '', playsinline: '', preload: 'metadata', src: asset.src,
    width: asset.width, height: asset.height, 'aria-label': asset.title,
    style: 'display:block;width:100%;height:auto;max-height:70vh;object-fit:contain;background:#000' });
  const slider = el('input', { type: 'range', min: 1, max: asset.frames, step: 1, value: 1,
    'aria-label': 'Published movie frame' });
  const status = el('output', { 'aria-live': 'polite', style: 'flex-basis:100%;white-space:normal;overflow-wrap:anywhere' });
  const hasPresentedFrameCallback = typeof video.requestVideoFrameCallback === 'function';
  let ordinal = 0, requested = null;
  const previous = btn({ class: 'btn ghost small', onclick: () => seek((requested ?? ordinal) - 1) }, 'Previous frame');
  const next = btn({ class: 'btn ghost small', onclick: () => seek((requested ?? ordinal) + 1) }, 'Next frame');
  function update(index, presented = false) {
    requested = null;
    ordinal = Math.max(0, Math.min(asset.frames - 1, index)); slider.value = String(ordinal + 1);
    previous.disabled = ordinal === 0; next.disabled = ordinal === asset.frames - 1;
    status.textContent = (presented ? 'Exported frame ' : 'Approximate exported frame ') + (ordinal + 1) + ' of ' + asset.frames
      + ' · exported movie time ' + asset.source_pts_seconds[ordinal].toFixed(3) + ' s · ' + asset.modality + ' source movie';
  }
  function nearest(time) {
    let index = 0;
    for (let i = 1; i < asset.frames; i++)
      if (Math.abs(asset.transport_pts_seconds[i] - time) < Math.abs(asset.transport_pts_seconds[index] - time)) index = i;
    return index;
  }
  function seek(index) {
    video.pause(); requested = Math.max(0, Math.min(asset.frames - 1, index));
    slider.value = String(requested + 1);
    status.textContent = 'Loading published frame ' + (requested + 1) + '…';
    video.currentTime = asset.transport_pts_seconds[requested] + 0.001;
  }
  slider.addEventListener('input', () => seek(Number(slider.value) - 1));
  if (hasPresentedFrameCallback) {
    const displayFrame = (now, metadata) => {
      if (!video.isConnected) return;
      const index = nearest(metadata.mediaTime);
      update(index, Math.abs(asset.transport_pts_seconds[index] - metadata.mediaTime) <= 0.001);
      video.requestVideoFrameCallback(displayFrame);
    };
    video.requestVideoFrameCallback(displayFrame);
  } else {
    video.addEventListener('timeupdate', () => update(sourceMotionFrameAtTime(asset.transport_pts_seconds, video.currentTime)));
  }
  video.addEventListener('seeked', () => { if (!hasPresentedFrameCallback && video.readyState >= 2) update(sourceMotionFrameAtTime(asset.transport_pts_seconds, video.currentTime)); });
  video.addEventListener('error', () => { status.textContent = 'The source movie could not load. Open the original source below.'; });
  previous.disabled = true;
  status.textContent = 'Loading published source movie…';
  return el('section', { class: 'rad-structure-atlas', 'aria-label': 'Separate source motion reference' },
    el('h3', {}, asset.title), el('p', {}, asset.caption), video,
    el('div', { style: 'display:flex;flex-wrap:wrap;gap:12px;align-items:center' }, previous, next, el('label', { style: 'display:flex;flex-wrap:wrap;gap:8px;max-width:100%;align-items:center' }, 'Published movie frame ', slider), status),
    el('p', { class: 'rad-image-credit' }, asset.limits), el('p', { class: 'rad-image-credit' }, asset.attribution),
    radiologySourceLink('Source article', asset.source_url), ' · ',
    el('a', { href: asset.original_src, target: '_blank', rel: 'noopener noreferrer' }, 'Original published movie'), ' · ',
    radiologySourceLink(asset.license || 'Source licence', asset.license_url));
}

function renderMskAtlasFigures(items, { onExploreSource } = {}) {
  const atlas = el('section', { class: 'rad-structure-atlas', 'aria-label': 'Source anatomical atlas figures' },
    el('h3', {}, 'Source anatomical atlas'));
  for (const asset of items) atlas.append(sourceAtlasFigure(asset, { onExploreSource }));
  attachPictureHandlers(atlas);
  return atlas;
}

function referenceFrameIndex(index, count) {
  return Math.max(0, Math.min(count - 1, Math.round(Number(index) || 0)));
}

function renderAnnotatedCTStack(reference) {
  const stack = reference.stack;
  const panel = el('details', { class: 'rad-ct-stack' },
    el('summary', {}, 'Open scrollable reference · ' + stack.frame_count + ' frames · ' + stack.plane));
  const host = el('div', { class: 'rad-ct-stack-body' });
  panel.append(host);
  let pending = false, loaded = false;
  async function load() {
    if (pending || loaded) return;
    pending = true;
    host.replaceChildren(el('p', { role: 'status' }, 'Loading reference sequence…'));
    try {
      const manifest = await api.get(stack.manifest_url);
      if (!manifest.frames?.length || manifest.frames.length !== stack.frame_count) throw new Error('Reference sequence is incomplete.');
      if (!panel.isConnected) return;
      const frames = manifest.frames;
      let index = Math.floor((frames.length - 1) / 2), zoom = 100, generation = 0;
      const image = el('img', { alt: reference.title, referrerpolicy: 'no-referrer', decoding: 'async', draggable: 'false' });
      const stage = el('div', { class: 'rad-ct-stack-stage', tabindex: '0', role: 'group',
        'aria-label': reference.title + ' viewer. Use arrow keys or mouse wheel to change frames.' }, image);
      const status = el('p', { class: 'rad-ct-stack-status', role: 'status', 'aria-live': 'polite' });
      const slider = el('input', { type: 'range', min: 1, max: frames.length, value: index + 1, step: 1,
        'aria-label': reference.title + ' frame' });
      const jump = el('input', { type: 'number', min: 1, max: frames.length, value: index + 1, step: 1,
        'aria-label': reference.title + ' frame number', class: 'rad-ct-frame-number' });
      const previous = btn({ class: 'btn ghost small', onclick: () => show(index - 1) }, 'Previous frame');
      const next = btn({ class: 'btn ghost small', onclick: () => show(index + 1) }, 'Next frame');
      const zoomControl = el('input', { type: 'range', min: 100, max: 300, step: 25, value: 100,
        'aria-label': reference.title + ' zoom' });
      const zoomLabel = el('output', {}, '100%');
      function applyZoom() {
        image.style.width = zoom + '%';
        image.style.maxWidth = 'none';
        stage.classList.toggle('is-zoomed', zoom > 100);
        zoomControl.value = String(zoom); zoomLabel.textContent = zoom + '%';
      }
      function show(requested) {
        index = referenceFrameIndex(requested, frames.length);
        slider.value = String(index + 1); jump.value = String(index + 1);
        previous.disabled = index === 0; next.disabled = index === frames.length - 1;
        const attempt = ++generation;
        status.textContent = 'Loading frame ' + (index + 1) + ' of ' + frames.length + '…';
        image.classList.add('is-loading');
        const candidate = new Image();
        candidate.referrerPolicy = 'no-referrer';
        candidate.onload = () => {
          if (attempt !== generation || !panel.isConnected) return;
          image.src = candidate.src;
          image.alt = reference.title + ' — published ' + manifest.plane + ' frame ' + (index + 1) + ' of ' + frames.length;
          image.classList.remove('is-loading');
          status.textContent = 'Frame ' + (index + 1) + ' of ' + frames.length + ' · ' + manifest.plane;
        };
        candidate.onerror = () => {
          if (attempt !== generation || !panel.isConnected) return;
          image.removeAttribute('src'); image.classList.remove('is-loading');
          status.textContent = 'Frame ' + (index + 1) + ' could not load. Check your connection or open the source case.';
        };
        candidate.src = frames[index].src;
      }
      slider.addEventListener('input', () => show(Number(slider.value) - 1));
      jump.addEventListener('change', () => show(Number(jump.value) - 1));
      jump.addEventListener('keydown', event => {
        if (event.key === 'Enter') { event.preventDefault(); show(Number(jump.value) - 1); }
      });
      stage.addEventListener('keydown', event => {
        const keys = { ArrowDown: index + 1, ArrowRight: index + 1, ArrowUp: index - 1,
          ArrowLeft: index - 1, Home: 0, End: frames.length - 1 };
        if (event.key in keys) { event.preventDefault(); show(keys[event.key]); }
      });
      stage.addEventListener('wheel', event => {
        if (!event.deltaY || event.ctrlKey) return;
        const target = referenceFrameIndex(index + Math.sign(event.deltaY), frames.length);
        if (target === index) return;
        event.preventDefault(); show(target);
      }, { passive: false });
      zoomControl.addEventListener('input', () => { zoom = Number(zoomControl.value); applyZoom(); });
      const fit = btn({ class: 'btn ghost small', onclick: () => { zoom = 100; applyZoom(); stage.scrollTop = 0; stage.scrollLeft = 0; } }, 'Fit image');
      const fullscreen = btn({ class: 'btn ghost small', onclick: async () => {
        try {
          if (document.fullscreenElement === panel) await document.exitFullscreen();
          else await panel.requestFullscreen();
        } catch (_) { status.textContent = 'Fullscreen is unavailable; the inline viewer remains usable.'; }
      } }, 'Fullscreen');
      host.replaceChildren(el('p', { class: 'muted' }, 'Scroll over the image, use arrow keys, or drag the frame slider. Published annotations and image windows are preserved.'),
        stage, el('div', { class: 'rad-ct-stack-controls' }, previous, next,
          el('label', {}, 'Frame ', jump), el('span', {}, '/ ' + frames.length), fullscreen, fit),
        el('label', { class: 'rad-ct-stack-slider' }, 'Frame sequence ', slider),
        el('label', { class: 'rad-ct-stack-slider' }, 'Zoom ', zoomControl, zoomLabel), status,
        el('p', { class: 'rad-image-credit' }, manifest.contributor + ' · Radiopaedia · rID ' + manifest.source_case_id + '. ',
          radiologySourceLink('Original case and attribution', manifest.source_url), ' · ',
          radiologySourceLink('Non-commercial image-use terms', manifest.reuse_url)));
      loaded = true; show(index);
    } catch (error) {
      host.replaceChildren(el('p', { role: 'status' }, error.message || 'The reference sequence could not load.'),
        btn({ class: 'btn ghost small', onclick: load }, 'Retry reference'));
    } finally { pending = false; }
  }
  panel.addEventListener('toggle', () => { if (panel.open) load(); });
  return panel;
}

function renderAnnotatedAnatomy(ref) {
  return el('section', { class: 'rad-annotated-anatomy', 'aria-label': 'Annotated CT anatomy references' },
    el('h3', {}, 'Annotated CT anatomy'),
    ...ref.annotated_anatomy_links.map(reference => el('article', { class: 'rad-quick-branch' },
      el('h4', {}, radiologySourceLink(reference.title, reference.url)),
      el('p', { class: 'muted' }, reference.publisher + ' · ' + reference.modality),
      el('p', {}, reference.reporting_use),
      reference.stack ? renderAnnotatedCTStack(reference) : null,
      radiologySourceLink('Open annotated case', reference.url))));
}

function renderSpineNeurologyMap(ref) {
  const data = ref.spine_neurology_map;
  const root = el('section', { class: 'rad-neurology-map', 'aria-label': data.title },
    el('h3', {}, data.title), el('p', {}, data.scope));
  const level = el('select', { 'aria-label': 'Nerve level' },
    ...data.levels.map(row => el('option', { value: row.root }, row.root + ' · ' + row.sensory)));
  level.value = ref.investigation?.id === 'ra.cervical-spine-injury' ? 'C6' : 'L5';
  const mode = el('select', { 'aria-label': 'Map type' },
    el('option', { value: 'sensory' }, 'Dermatomes · sensory landmarks'),
    el('option', { value: 'motor' }, 'Myotomes · motor actions'));
  const detail = el('div', { class: 'rad-neurology-detail', role: 'status', 'aria-live': 'polite' });
  const drawing = el('div', { class: 'rad-neurology-drawing' });
  root.append(el('div', { class: 'rad-neurology-controls' },
    el('label', {}, 'Nerve level ', level), el('label', {}, 'Show ', mode)), drawing, detail);
  const ns = 'http://www.w3.org/2000/svg';
  function svgNode(tag, attrs, text) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, value);
    if (text) node.textContent = text;
    return node;
  }
  function show() {
    const selected = data.levels.find(row => row.root === level.value);
    const motor = mode.value === 'motor';
    const svg = svgNode('svg', { viewBox: '0 0 600 470', role: 'group', 'aria-label': motor ? 'Myotome action locations' : 'Anterior and posterior sensory landmarks' });
    svg.append(svgNode('title', {}, 'Approximate bilateral landmarks; select a dot or use the nerve level selector'));
    const outline = 'M135 77 L135 90 Q105 90 100 106 L75 183 L57 245 Q55 261 69 263 L88 251 L106 190 L115 158 L113 218 Q105 244 110 265 L109 309 L107 406 L99 432 Q114 443 137 432 L143 323 L150 277 L157 323 L163 432 Q186 443 201 432 L193 406 L191 309 L190 265 Q195 244 187 218 L185 158 L194 190 L212 251 L231 263 Q245 261 243 245 L225 183 L200 106 Q195 90 165 90 L165 77';
    for (const [index, view] of ['anterior', 'posterior'].entries()) {
      const group = svgNode('g', { transform: 'translate(' + index * 300 + ',0)' });
      group.append(svgNode('text', { x: 150, y: 20, 'text-anchor': 'middle' }, view === 'anterior' ? 'Anterior' : 'Posterior'),
        svgNode('ellipse', { cx: 150, cy: 56, rx: 23, ry: 29, class: 'rad-neurology-body' }),
        svgNode('path', { d: outline, class: 'rad-neurology-body' }));
      for (const row of data.levels) {
        if (motor ? !row.motor_point || view !== 'anterior' : row.view !== view) continue;
        const [x, y] = motor ? row.motor_point : row.point;
        for (const px of [x, 300 - x]) {
          const dot = svgNode('circle', { cx: px, cy: y, r: row === selected ? 7 : 4,
            class: 'rad-neurology-point' + (row === selected ? ' is-selected' : ''),
            role: 'button', tabindex: '0', 'aria-label': row.root + ': ' + (motor ? row.motor : row.sensory),
            'aria-pressed': String(row === selected) });
          dot.append(svgNode('title', {}, row.root + ': ' + (motor ? row.motor : row.sensory)));
          function choose() { level.value = row.root; show(); level.focus(); }
          dot.addEventListener('click', choose);
          dot.addEventListener('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); choose(); }
          });
          group.append(dot);
        }
      }
      svg.append(group);
    }
    drawing.replaceChildren(svg);
    detail.replaceChildren(el('h4', {}, selected.root),
      el('p', {}, 'Sensory landmark: ' + selected.sensory),
      el('p', {}, 'Motor action: ' + selected.motor + '. ' + selected.muscle + '.'),
      el('p', { class: 'muted' }, motor && !selected.motor_point ? 'No isolated key-muscle marker is plotted for this level.' :
        'Highlighted dots show the selected level on both sides. Positions are schematic.'));
  }
  level.addEventListener('change', show); mode.addEventListener('change', show); show();
  const table = el('table', { class: 'rad-measurement-table' },
    el('caption', {}, 'Sensory landmarks and representative motor actions'),
    el('thead', {}, el('tr', {}, ...['Level', 'Sensory landmark', 'Motor action', 'Representative muscles'].map(label => el('th', { scope: 'col' }, label)))),
    el('tbody', {}, ...data.levels.map(row => el('tr', {}, el('th', { scope: 'row' }, row.root),
      el('td', {}, row.sensory), el('td', {}, row.motor), el('td', {}, row.muscle)))));
  root.append(el('div', { class: 'rad-table-scroll', tabindex: '0', 'aria-label': 'Neurology reference table' }, table),
    el('h4', {}, 'Correlate with spine MRI'), el('ul', {}, ...data.mri_notes.map(note => el('li', {}, note))),
    el('p', { class: 'muted' }, data.limits), el('p', { class: 'rad-image-credit' },
      'Original schematic · Reviewed ' + data.reviewed_at + ' · Clinical references: ',
      ...data.sources.map(source => el('span', {}, radiologySourceLink(source.publisher + ' — ' + source.title, source.url), ' · '))));
  return root;
}

function renderCancerStaging(n, { openTab, usePrompts } = {}) {
  const ref = n.radiology_reference, systems = ref.cancer_staging;
  const root = el('section', { class: 'rad-cancer-staging', 'aria-label': 'Cancer staging tables and illustrations' },
    el('h3', {}, 'Staging and reporting reference'));
  const selector = el('select', { 'aria-label': 'Cancer staging system' },
    ...systems.map((system, index) => el('option', { value: String(index) }, system.title)));
  const body = el('div', { class: 'rad-staging-system' });
  if (systems.length > 1) root.append(el('label', { class: 'rad-filter-field' }, 'Choose the tumour or framework', selector));
  root.append(body);
  function show() {
    const system = systems[Number(selector.value) || 0];
    body.replaceChildren(el('h4', {}, system.title),
      el('p', { class: 'rad-classification-version' }, system.version + ' · Reviewed ' + system.reviewed_at),
      el('p', {}, system.scope));
    if (system.clinical_examples?.length) body.append(renderBladderStagingExamples(system));
    const search = el('input', { type: 'search', class: 'rad-desk-search',
      placeholder: 'Find a category, structure or reporting feature…', 'aria-label': 'Filter staging table' });
    const status = el('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    body.append(search, status);
    const rows = [];
    for (const table of system.tables) {
      const wrap = el('div', { class: 'rad-table-scroll', tabindex: '0', 'aria-label': table.title });
      const rendered = table.rows.map(row => {
        const node = el('tr', {}, el('th', { scope: 'row' }, row.category),
          el('td', {}, row.criteria), el('td', {}, row.report_note));
        rows.push({ node, text: [row.category, row.criteria, row.report_note].join(' ').toLowerCase() });
        return node;
      });
      wrap.append(el('table', { class: 'rad-measurement-table rad-staging-table' },
        el('caption', {}, table.title),
        el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Category / framework'),
          el('th', { scope: 'col' }, 'Criterion'), el('th', { scope: 'col' }, 'What to report'))),
        el('tbody', {}, ...rendered)));
      body.append(wrap);
    }
    function filter() {
      const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let visible = 0;
      for (const row of rows) {
        row.node.hidden = !terms.every(term => row.text.includes(term));
        if (!row.node.hidden) visible++;
      }
      status.textContent = visible + ' of ' + rows.length + ' reference rows';
    }
    search.addEventListener('input', filter); filter();
    const figure = system.illustration;
    const illustration = el('figure', { class: 'rad-anatomy-illustration rad-staging-illustration' },
      el('h4', {}, figure.title), el('img', { src: figure.src, alt: figure.alt, loading: 'lazy',
        width: 960, height: 600, dataset: { fullSrc: figure.src, sourceFigure: 'true', paperBackground: 'white' } }),
      el('figcaption', {}, figure.caption));
    body.append(illustration,
      el('section', {}, el('h4', {}, 'Stage-relevant report fields'),
        el('ul', {}, ...system.report_fields.map(field => el('li', {}, field)))),
      el('section', { class: 'rad-quick-note' }, el('h4', {}, 'Interpretation and scope'),
        el('ul', {}, ...system.limits.map(limit => el('li', {}, limit)))));
    if (usePrompts) body.append(btn({ class: 'btn small', onclick: () => usePrompts(system) }, 'Add staging prompts to report'));
    body.append(el('p', { class: 'rad-desk-source-list' }, ...system.sources.flatMap((source, index) =>
      [index ? ' · ' : '', radiologySourceLink(source.title, source.url)])));
    attachPictureHandlers(body);
  }
  selector.addEventListener('change', show); show();
  if (ref.annotated_anatomy_links?.length) root.append(renderAnnotatedAnatomy(ref));
  const examples = ref.key_images.filter(image => image.image_type === 'clinical').slice(0, 3);
  if (examples.length && !systems.some(system => system.clinical_examples?.length)) {
    const images = el('details', { class: 'rad-staging-examples' },
      el('summary', {}, 'Illustrative clinical reporting examples'),
      el('p', {}, 'Independent source cases illustrate reporting features. Read the case caption alongside the staging criteria.'));
    images.append(el('div', { class: 'rad-image-grid' }, ...examples.map(asset =>
      el('figure', { class: 'rad-image-example' },
        el('img', { src: asset.src, alt: asset.alt, loading: 'lazy', referrerpolicy: 'no-referrer',
          dataset: { fullSrc: asset.src, sourceFigure: 'true' } }),
        el('figcaption', {}, el('strong', {}, asset.label), el('p', {}, asset.caption),
          radiologySourceLink(asset.attribution || 'Source and case details', asset.source_url))))));
    root.append(images); attachPictureHandlers(images);
  }
  if (openTab) root.append(btn({ class: 'btn ghost small', onclick: () => openTab('images') }, 'View all reference images'));
  return root;
}

function renderBladderStagingExamples(system) {
  const root = el('section', { class: 'rad-bladder-examples', 'aria-label': 'Bladder MRI staging examples' },
    el('h3', {}, 'Compare published bladder MRI examples'),
    el('p', {}, 'Choose a VI-RADS score to inspect the original MRI panels. These source examples illustrate imaging likelihood; they do not establish a pathological TNM stage.'));
  const controls = el('div', { class: 'rad-report-actions', role: 'group', 'aria-label': 'Choose a VI-RADS example' });
  const gallery = el('div', { class: 'rad-bladder-case', 'aria-live': 'polite' });
  const buttons = system.clinical_examples.map((example, index) => {
    const button = btn({ class: 'btn ghost small', 'aria-pressed': 'false', onclick: () => show(index) }, 'VI-RADS ' + example.score);
    controls.append(button);
    return button;
  });
  root.append(controls, gallery);
  function show(index) {
    const example = system.clinical_examples[index];
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    gallery.replaceChildren(el('h4', {}, example.title),
      el('div', { class: 'rad-bladder-case-grid' }, ...example.figures.map(figure =>
        el('figure', { class: 'rad-image-example' },
          el('img', { src: figure.src, alt: figure.alt, loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer',
            width: figure.width, height: figure.height,
            dataset: { fullSrc: figure.src, sourceFigure: 'true' } }),
          el('figcaption', {}, figure.label)))),
      el('p', {}, radiologySourceLink('Radiology Assistant · original case and sequence descriptions', example.source_url)));
    attachPictureHandlers(gallery);
  }
  show(0);
  return root;
}

function renderReportingDiagrams(ref) {
  const root = el('section', { class: 'rad-reporting-diagrams' }, el('h3', {}, ref.source_label ? 'Reporting diagrams' : 'Classification diagrams'));
  for (const diagram of ref.reporting_diagrams || []) {
    root.append(el('figure', { class: 'rad-anatomy-illustration' },
      el('h4', {}, diagram.title),
      el('img', { src: diagram.src, alt: diagram.alt, loading: 'lazy',
        dataset: { fullSrc: diagram.src, sourceFigure: 'true', paperBackground: 'white' } }),
      el('figcaption', {}, el('p', {}, diagram.caption), radiologySourceLink(diagram.source.title, diagram.source.url))));
  }
  attachPictureHandlers(root);
  return root;
}

function renderReportingStart(n, openTab) {
  const ref = n.radiology_reference, guide = ref.reporting;
  const root = el('section', { class: 'rad-reporting-start', 'aria-label': 'Practical reporting guide' },
    el('h3', {}, 'Report this examination'),
    el('div', { class: 'rad-checklist-actions' },
      btn({ class: 'btn small', onclick: () => openTab('steps') }, 'Work through findings'),
      btn({ class: 'btn ghost small', onclick: () => openTab('template') }, 'Open report editor'),
      ref.cancer_staging?.length ? btn({ class: 'btn ghost small', onclick: () => openTab('staging') }, 'Staging tables and illustrations') : null));
  if (ref.cancer_staging?.length) root.append(el('p', { class: 'rad-staging-summary' },
    el('strong', {}, 'Staging reference: '), ref.cancer_staging.map(system => system.title + ' (' + system.version + ')').join(' · ')));
  if (ref.annotated_anatomy_links?.length) root.append(renderAnnotatedAnatomy(ref));
  if (guide.escalation.length) root.append(el('section', { class: 'rad-escalation' },
    el('h4', {}, 'Communicate promptly'), el('ul', {}, ...guide.escalation.map(text => el('li', {}, text)))));
  if (ref.quick_reference) {
    root.append(renderRadiologyQuickReference(ref));
    return root;
  }
  if (ref.reporting_diagrams?.length) root.append(renderReportingDiagrams(ref));
  root.append(el('h3', {}, 'Reading sequence → reporting decisions'),
    el('ol', { class: 'rad-reporting-sequence' }, ...ref.walkthrough.steps.map(step =>
      el('li', {}, el('strong', {}, step.label), el('p', {}, step.detail),
        el('details', {}, el('summary', {}, 'What to inspect and how to phrase it'),
          step.look ? el('p', {}, step.look) : null,
          el('ul', {}, ...step.findings.map(phrase => el('li', {}, phrase))),
          step.tip ? el('p', { class: 'rad-quick-note' }, step.tip) : null)))));
  // Reuse the authored clinical content, including its exact scope and version.
  // Do not invent a classification when a module has no applicable one.
  const guideView = renderReportingGuide(guide, n.id + '-quick');
  for (const child of [...guideView.children]) {
    if (!['rad-desk-checklist', 'rad-desk-draft-note', 'rad-escalation'].some(name => child.classList.contains(name))) root.append(child);
  }
  root.append(el('details', {}, el('summary', {}, 'Reporting sources'),
    el('ul', {}, ...guide.sources.map(source => el('li', {}, radiologySourceLink(source.title, source.url))))));
  return root;
}

function renderRadiologyQuickReference(ref) {
  const quick = ref.quick_reference;
  const section = el('section', { class: 'rad-quick-reference', 'aria-label': quick.title },
    el('h3', {}, quick.title), el('p', { class: 'rad-quick-entry' }, quick.intro),
    el('div', { class: 'rad-quick-branches' }, ...quick.branches.map(branch =>
      el('section', { class: 'rad-quick-branch' }, el('h4', {}, branch.title),
        el('p', {}, branch.lead), el('dl', {}, ...branch.rows.flatMap(([finding, interpretation]) =>
          [el('dt', {}, finding), el('dd', {}, interpretation)])),
        el('p', { class: 'rad-quick-note' }, branch.note)))),
    el('p', { class: 'rad-quick-report' }, el('strong', {}, 'Impression → '), quick.report));
  const gallery = el('div', { class: 'rad-image-grid' });
  ref.key_images.filter(image => image.image_type === 'clinical').forEach(asset => {
    gallery.append(el('figure', { class: 'rad-image-example' },
      el('img', { src: asset.src, alt: asset.alt, loading: 'lazy', referrerpolicy: 'no-referrer',
        dataset: { fullSrc: asset.src, sourceFigure: 'true' } }),
      el('figcaption', {}, el('strong', {}, asset.label), el('p', {}, asset.caption),
        radiologySourceLink('Source and case details', asset.source_url))));
  });
  section.append(el('h3', {}, 'Compare the pattern'), gallery,
    el('details', {}, el('summary', {}, 'Sources for this quick reference'),
      el('ul', {}, ...quick.sources.map(source => el('li', {}, radiologySourceLink(source.title, source.url))))));
  attachPictureHandlers(section);
  return section;
}

function renderUterineSourceStudies(nodeId) {
  const studies = [
    { modules: ['ra.mri-endometrial-cancer'],
      title: 'Inspect an endometrial tumour on original MRI',
      href: '/app/anatomy/cptac-endometrial/index.html',
      context: 'One tumour case with post-contrast MRI, T2 MRI and original lesion contours. The two acquisitions are navigated independently.' },
    { modules: ['ra.mri-cervical-cancer'],
      title: 'Inspect original cervical cancer MRI contours',
      href: '/app/anatomy/ccth-a01/index.html',
      context: 'One cervical cancer case with 30 acquired T2 sections and the original contour stack.' },
    { modules: ['ra.mri-cervical-cancer'],
      title: 'Compare cervical cancer staging images across modalities',
      href: '/app/reference-studies/cervical-staging-2024/index.html',
      context: 'Selected publication figures for cervical stroma, parametria, vagina, adjacent organs and lymph nodes.' },
    { modules: ['ra.mri-cervical-cancer'],
      title: 'Explore the cervical canal and stroma on pregnancy MRI',
      href: '/app/anatomy/kcl-cervix/055t/index.html',
      context: 'Two pregnancy population atlases with three cervical layers. These references describe pregnancy anatomy.' },
    { modules: [],
      title: 'Study a uterine myoma MRI case with wall and cavity annotations',
      href: '/app/anatomy/umd-141/index.html',
      context: 'One myoma case with the original MRI and sampled wall, cavity, myoma and cyst labels.' },
    { modules: ['ra.mri-endometriosis'],
      title: 'Inspect published endometriosis cases and acquired pelvic MRI',
      href: '/app/anatomy/endometriosis-mri-evidence/index.html?from=' + encodeURIComponent(nodeId),
      context: 'Author-labelled MRI figures and a separate acquired sagittal stack for anatomy.' },
    { modules: ['ra.mullerian-anomalies'],
      title: 'Compare uterine cavity and external contour on source images',
      href: '/app/reference-studies/mullerian-2025/index.html',
      context: 'Published anomaly examples and a separate 3D pelvic reference.' },
  ];
  const shown = studies.filter(study => nodeId === 'rad.5.uterine-mr' || study.modules.includes(nodeId));
  if (!shown.length) return null;
  return el('section', { class: 'card', 'aria-label': 'Original MRI and anatomy studies' },
    el('h2', {}, 'Original MRI and anatomy studies'),
    el('ul', {}, ...shown.map(study => el('li', {},
      el('a', { href: study.href }, study.title),
      el('p', { class: 'muted' }, study.context)))));
}

function renderBiliaryAtlasStudy(nodeId) {
  if (!['rad.5.biliary', 'ra.biliary-duct-pathology', 'ra.ultrasound-gallbladder', 'ra.liver-masses', 'ra.liver-lirads'].includes(nodeId)) return null;
  return el('section', {class:'card', 'aria-label':'Biliary source atlas'},
    el('h2', {}, 'Biliary ducts and gallbladder in 3D'),
    el('p', {}, 'Inspect original BodyParts3D objects for the gallbladder, the hepatic, common hepatic and common bile ducts and selected tributaries.'),
    el('a', {href:'/app/anatomy/bp3d-biliary-4.3/index.html?from=' + encodeURIComponent(nodeId)}, 'Explore the biliary source atlas'));
}

function renderDuralVenousAtlas(nodeId) {
  const references = ['rad.5.venous-csf', 'ra.venous-sinus-thrombosis',
    'rad.5.intracranial-haemorrhage', 'ra.intracranial-haemorrhage'];
  if (!references.includes(nodeId)) return null;
  return el('section', {class: 'card', 'aria-label': 'Dural venous anatomy'},
    el('h2', {}, 'Dural sinuses and cerebral veins'),
    el('p', {}, 'Compare 21 named source objects, including right-sided cortical and basal veins. The lateral sinuses represented here are right-sided.'),
    el('a', {href: '/app/anatomy/bp3d-dural-4.3/index.html?from=' + encodeURIComponent(nodeId)},
      'Explore named venous structures in 3D'),
    el('p', {}, el('a', {href:'/app/anatomy/hyperpic-venous/index.html?from=' + encodeURIComponent(nodeId)},
      'Compare left and right sinus boundaries in two MRI-derived models')));
}

const haemorrhageStudies = {
  compartment: {
    title: 'Inspect the expert haemorrhage mask on non-contrast CT and in 3D',
    slug: 'rhuh-sah-001',
    scope: 'One binary mask on preprocessed CT. The source groups labelled blood together without distinguishing cisterns, sulci or ventricles.',
  },
  sac: {
    title: 'Inspect a left middle cerebral artery aneurysm on CTA and in 3D',
    slug: 'aneurysm-cta-018',
    scope: 'Case 018 shows the contrast-filled sac. The surface has no parent-artery or haemorrhage labels.',
  },
  branches: {
    title: 'Compare the aneurysm sac, parent artery and branches on CTA and in 3D',
    slug: 'cmha-mca-005',
    scope: 'A separate M1–M2 case with a sac-only model and a combined arterial model. The source supplies no individual branch labels.',
  },
};

function reportingStudyLink(study, nodeId, attributes = {}) {
  return el('a', {href: '/app/anatomy/' + study.slug + '/index.html?from=' + encodeURIComponent(nodeId), ...attributes}, study.title);
}

const liverReportingStudies = {
  tumour: {
    title: 'Inspect a tumour across two liver regions on MRI and in 3D',
    slug: 'phlf-center2-24',
    scope: 'The source mask shows the tumour crossing regions 6 and 7 on one preoperative MRI volume. Enhancement and lesion category need separate evidence.',
  },
  veins: {
    title: 'Compare portal and hepatic veins on labelled CT and in 3D',
    slug: 'hva-ct-318',
    scope: 'A separate CT case shows the two venous systems. The source labels describe venous anatomy. Tumour in vein needs its own imaging evidence.',
  },
};

function renderReportingStepEvidence(nodeId, sections) {
  if (nodeId === 'ra.acute-abdomen') {
    const groups = [
      ['BOWEL AND APPENDIX', [
        ['appendix.lumen', 'Compare normal and inflamed appendix source panels'],
        ['bowel_observations.wall_thickening_site', 'Locate the source bowel-wall findings'],
        ['bowel_observations.local_fat_change', 'Inspect local fat-change examples'],
        ['bowel_observations.each_source_visible_transition', 'Inspect the source transition examples'],
        ['hernia_wall_if_relevant.contents_if_supported', 'Inspect the reported incisional-hernia contents'],
      ]],
      ['SOLID ORGANS', [
        ['gallbladder_detail.calculus_or_sludge_if_present', 'Inspect the source gallbladder sludge and wall example'],
        ['organ_common_bile_duct_if_resolved.lumen_or_duct_if_resolved', 'Compare separate ultrasound, T2 MRI and MRCP duct examples'],
        ['organ_pancreatic_tail.covered_tissue', 'Locate the source pancreatic-tail observation'],
      ]],
      ['PERITONEUM AND VESSELS', [
        ['vessel_sma_and_actual_branches.lumen_if_resolved', 'Inspect a source-labelled SMA lumen on CT and in 3D'],
        ['vessel_smv_and_actual_tributaries.lumen_if_resolved', 'Inspect a source-labelled SMV lumen on CT and in 3D'],
      ]],
    ];
    const examples = groups.filter(([heading]) => sections.includes(heading)).flatMap(([, examples]) => examples);
    if (!examples.length) return null;
    return el('section', {class: 'card', 'aria-label': 'Source evidence for this step'},
      el('h4', {}, 'Source panels for this step'),
      el('ul', {}, ...examples.map(([target, title]) => el('li', {}, el('a', {
        href: '/app/radiology/acute-abdomen-panels/index.html?target=' + encodeURIComponent('acute_abdomen.' + target),
        target: '_blank', rel: 'noopener',
      }, title)))),
      el('p', {class: 'muted'}, 'These are selected partial examples from their own source cases. The vessel CT is a separate case. Links open in a new tab so this report stays open.'));
  }
  let studies = [];
  if (nodeId === 'ra.intracranial-haemorrhage') {
    if (sections.includes('UNDERLYING CAUSE')) studies = [haemorrhageStudies.sac, haemorrhageStudies.branches];
    else if (sections.some(section => ['HAEMORRHAGE COMPARTMENT', 'SUBARACHNOID AND VENTRICULAR EXTENSION'].includes(section))) {
      studies = [haemorrhageStudies.compartment];
    }
  }
  if (nodeId === 'ra.liver-masses' || nodeId === 'ra.liver-lirads') {
    if (sections.some(section => ['LESION MAP', 'OBSERVATION MAP'].includes(section))) studies = [liverReportingStudies.tumour];
    else if (sections.some(section => ['ASSOCIATED FINDINGS', 'VEINS AND CATEGORY'].includes(section))) {
      studies = [liverReportingStudies.veins];
    }
  }
  if (!studies.length) return null;
  return el('section', {class: 'card', 'aria-label': 'Source evidence for this step'},
    el('h4', {}, 'Source examples for this step'),
    el('ul', {}, ...studies.map(study => el('li', {},
      reportingStudyLink(study, nodeId, {target: '_blank', rel: 'noopener'}), el('p', {}, study.scope)))),
    el('p', {class: 'muted'}, 'Links open in a new tab so this report stays open. Record findings from the examination you are reporting.'));
}

function renderAneurysmCtaStudy(nodeId) {
  if (!['rad.5.intracranial-haemorrhage', 'ra.intracranial-haemorrhage'].includes(nodeId)) return null;
  return el('section', {class: 'card', 'aria-label': 'Source haemorrhage and aneurysm studies'},
    el('h2', {}, 'Source haemorrhage and aneurysm studies'),
    el('p', {}, reportingStudyLink(haemorrhageStudies.sac, nodeId)),
    el('p', {class: 'muted'}, 'Case 018 includes the CTA and the source surface of the contrast-filled sac.'),
    el('ul', {}, ...[haemorrhageStudies.branches, haemorrhageStudies.compartment].map(study =>
      el('li', {}, reportingStudyLink(study, nodeId)))),
    el('p', {class: 'muted'}, 'The CMHA and RHUH examples are separate patients. Each viewer describes its source and label scope.'));
}

function renderLiverRegionStudy(nodeId) {
  if (!['rad.4.liver', 'ra.liver-masses', 'ra.liver-lirads'].includes(nodeId)) return null;
  return el('section', {class:'card', 'aria-label':'Liver region source study'},
    el('h2', {}, 'Source MRI with liver-region labels'),
    el('p', {}, 'Study the eight author-defined regions on MRI and in 3D. Segment IV has one label. Lesion assessment and patient-specific vascular territories require separate evidence.'),
    el('a', {href:'/app/anatomy/liver-regions-mri/index.html?from=' + encodeURIComponent(nodeId)}, 'Inspect liver regions on source MRI'),
    el('p', {}, reportingStudyLink(liverReportingStudies.tumour, nodeId)),
    el('p', {}, reportingStudyLink(liverReportingStudies.veins, nodeId)),
    el('h3', {}, 'Vascular references from a separate CT case'),
    el('p', {}, 'These author-labelled vessels come from a different person. They are not registered to the MRI above. The portal vein is one source label; individual portal branches, hepatic veins and bile ducts are not separately labelled in this study.'),
    el('ul', {}, ...[
  {
    "title": "Common hepatic artery on source CT",
    "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=1:4"
  },
  {
    "title": "Right hepatic arterial branch on source CT",
    "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=1:1"
  },
  {
    "title": "Left hepatic arterial branch on source CT",
    "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=3:2"
  },
  {
    "title": "Portal vein on source CT",
    "href": "/app/anatomy/colonvessels-pat012/venous/index.html?segment=2:7"
  }
].map(row => el('li', {}, el('a', {href:row.href + '&from=' + encodeURIComponent(nodeId)}, row.title)))));
}

function renderAbdominalVesselStudies(nodeId) {
  const groups = {
  "renal": [
    {
      "title": "Left renal artery",
      "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=1:7"
    },
    {
      "title": "Right renal arteries",
      "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=1:8"
    },
    {
      "title": "Left renal vein",
      "href": "/app/anatomy/colonvessels-pat012/venous/index.html?segment=1:3"
    },
    {
      "title": "Right renal vein",
      "href": "/app/anatomy/colonvessels-pat012/venous/index.html?segment=1:4"
    }
  ],
  "pancreatic": [
    {
      "title": "Coeliac trunk",
      "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=3:4"
    },
    {
      "title": "Common hepatic artery",
      "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=1:4"
    },
    {
      "title": "Superior mesenteric artery",
      "href": "/app/anatomy/colonvessels-pat012/arterial/index.html?segment=3:1"
    },
    {
      "title": "Portal vein",
      "href": "/app/anatomy/colonvessels-pat012/venous/index.html?segment=2:7"
    },
    {
      "title": "Superior mesenteric vein",
      "href": "/app/anatomy/colonvessels-pat012/venous/index.html?segment=1:11"
    }
  ]
};
  let shown;
  if (['ra.solid-renal-masses', 'rad.4.kidney'].includes(nodeId)) shown = groups.renal;
  else if (['ra.ct-pancreatic-cancer', 'rad.5.pancreas-tumour'].includes(nodeId)) shown = groups.pancreatic;
  else if (['ra.ct-abdominal-trauma', 'ra.ct-bowel-ischaemia'].includes(nodeId)) shown = [
    {title:'Inspect arterial CT and vessel models',href:'/app/anatomy/colonvessels-pat012/arterial/index.html'},
    {title:'Inspect venous CT and vessel models',href:'/app/anatomy/colonvessels-pat012/venous/index.html'},
  ];
  if (!shown) return null;
  return el('section', {class:'card', 'aria-label':'Original vascular anatomy reference'},
    el('h2', {}, 'Original vascular anatomy reference'),
    el('p', {}, 'Study source-labelled vessels from one ColonVessels case. Arterial and venous acquisitions are independent. Lesion extent, vessel-wall invasion and injury assessment require separate case-specific evidence.'),
    el('ul', {}, ...shown.map(row => el('li', {}, el('a', {href:row.href + (row.href.includes('?') ? '&' : '?') + 'from=' + encodeURIComponent(nodeId)}, row.title)))));
}

async function renderRadiologyDesk(page, nodeId) {
  if (!nodeId) {
    const catalog = await reportingGuard(page, () => api.get('/api/radiology/modules'));
    if (!catalog) return;
    page.append(pagehead('Radiology', 'Reporting reference',
      'Practical reporting guides: reading sequence, measurements, classifications, impression wording and clinical image examples.'));
    const search = el('input', { type: 'search', placeholder: 'Find an exam, finding or classification…',
      'aria-label': 'Search reporting references', class: 'rad-desk-search' });
    const specialty = el('select', { 'aria-label': 'Filter reporting specialty' },
      el('option', { value: '' }, 'All specialties'),
      ...Array.from(new Set(catalog.modules.map(n => n.section))).map(name => el('option', { value: name }, name)));
    const status = el('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    S.radiologyFilter = S.radiologyFilter || { query: '', section: '' };
    search.value = S.radiologyFilter.query;
    specialty.value = S.radiologyFilter.section;
    if (!specialty.value) S.radiologyFilter.section = '';
    page.append(el('div', { class: 'rad-desk-find' },
      el('label', { class: 'rad-filter-field' }, el('span', {}, 'Find an investigation'), search),
      el('label', { class: 'rad-filter-field' }, el('span', {}, 'Specialty'), specialty)),
      el('div', { class: 'rad-desk-results-bar' }, status,
        btn({ class: 'btn ghost small', onclick: () => { search.value = ''; specialty.value = ''; filter(); search.focus(); } }, 'Clear filters')));
    const list = el('div', { class: 'rad-desk-catalog' });
    const rows = catalog.modules.map(n => {
      const card = btn({ class: 'rad-desk-card', onclick: () => go('radiology', n.id) },
        el('span', { class: 'rad-desk-specialty' }, n.section + ' · ' + n.topic), el('strong', {}, n.title),
        el('span', { class: 'rad-desk-card-summary' }, n.summary),
        el('span', { class: 'rad-desk-source-titles' }, n.source_titles.join(' · ')),
        el('span', { class: 'rad-desk-card-meta' },
          (n.step_count ? plural(n.step_count, 'step') + ' · ' : '') +
          (n.classification ? n.classification + ' · ' : '') +
          (n.image_count ? 'Reference images' : 'Source cases') + ' · Diagrams' +
          (window.PrimerDetailedAnatomy?.supported(n.model_family) ? ' · Anatomical 3D' : '')));
      list.append(card);
      return { card, section: n.section, text: [n.title, n.summary, n.section, n.classification, ...n.topics].join(' ').toLowerCase() };
    });
    const empty = el('p', { class: 'rad-desk-empty', hidden: '' }, 'No matching reference. Try an anatomical region, examination or shorter term.');
    page.append(list, empty);
    function filter() {
      S.radiologyFilter = { query: search.value, section: specialty.value };
      const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let count = 0;
      rows.forEach(row => {
        const show = (!specialty.value || specialty.value === row.section) && terms.every(term => row.text.includes(term));
        row.card.hidden = !show;
        if (show) count++;
      });
      empty.hidden = count > 0;
      status.textContent = count + ' of ' + rows.length + ' investigations' + (specialty.value ? ' · ' + specialty.value : '');
    }
    search.addEventListener('input', filter);
    specialty.addEventListener('change', filter);
    filter();
    return;
  }
  const n = await reportingGuard(page, () => api.get('/api/radiology/modules/' + encodeURIComponent(nodeId)));
  if (!n) return;
  const ref = n.radiology_reference, guide = ref.reporting;
  if (ref.descriptor_only && window.PrimerStructuredReporting) {
    page.append(btn({class:'btn ghost small',onclick:()=>go('radiology')},backward('Back to references')),
      pagehead(n.modality + ' · ' + n.topic,n.title,n.goal),
      ...(ref.quick_report ? [el('div', { class: 'rad-report-templates' }, ...renderQuickReport(ref.quick_report, n.id))] : []),
      window.PrimerStructuredReporting.render(ref.structured_form,{investigationId:n.id}),
      ...(ref.source_native_inspectors || []).map(sourceNativeInspector),
      el('details',{class:'rad-protocol'},el('summary',{},'References'),
        el('ul',{},...(guide.sources||[]).map(source=>el('li',{},radiologySourceLink(source.title,source.url))))));
    return;
  }
  const motionReferences = ref.source_motion_references || [];
  const cardiacContext = (ref.source_native_inspectors || []).filter(asset => ['totalseg-v1-s0028-cardiac-native', 'bp3d-cardiac-original-context', 'baskaran-2020-cardiac-comparisons'].includes(asset.id));
  const hippocampalContext = (ref.source_native_inspectors || []).filter(asset => asset.id === 'hippunfold-hcp101006-registered-reference');
  const limbicContext = (ref.source_native_inspectors || []).filter(asset => ['mosteiro-cavernous-dissection-reference', 'pandit-pituitary-case1-processed-reference', 'spl-sellar-source-interfaces-reference', 'spl-additional-native-source-reference', 'spl-nac-limbic-native-reference', 'spl-nac-reporting-native-reference', 'spl-epilepsy-temporal-ventricular-source-context', 'holiatlas-source-template-reference'].includes(asset.id));
  const atlasModelContext = (ref.source_native_inspectors || []).filter(asset => asset.model_context === true);
  const curatedModels = (ref.source_native_inspectors || []).filter(asset => asset.modality === 'Curated 3D anatomy' && asset.id !== 'bp3d-cardiac-original-context' || ['totalseg-s0028-lung-native', 'totalseg-s0028-basal-context'].includes(asset.id));
  const studyReferences = ref.source_study_references || [];
  const atlasImages = (ref.structure_atlas || []).filter(item => item.kind === 'clinical-image');
  const atlasSchematics = (ref.structure_atlas || []).filter(item => item.kind === 'schematic' || item.contains_schematic_panels);
  const referenceImages = (ref.source_anatomy_references || []).map(source => source.source_image).filter(Boolean);
  function sourceReferenceFigure(asset) {
    const figure = el('figure', { class: 'rad-anatomy-illustration rad-source-anatomy-image' },
      el('h3', {}, asset.title),
      el('img', { src: asset.src, alt: asset.alt, width: asset.width, height: asset.height,
        loading: 'lazy', dataset: { fullSrc: asset.src, sourceFigure: 'true' } }),
      el('figcaption', {}, el('p', {}, asset.caption), el('p', { class: 'rad-image-credit' }, asset.attribution),
        radiologySourceLink('Source dataset', asset.source_url), ' · ', radiologySourceLink(asset.license || 'Source licence', asset.license_url)));
    attachPictureHandlers(figure);
    return el('section', { class: 'rad-structure-atlas', 'aria-label': 'Source image correspondence' }, figure);
  }

  if (!S.radiologyFilter) S.radiologyFilter = { query: '', section: n.section };
  const detailedAnatomy = window.PrimerDetailedAnatomy?.supported(ref.spatial_model.family);
  page.append(el('nav', { class: 'rad-desk-backbar', 'aria-label': 'Reference navigation' },
      btn({ class: 'btn ghost small rad-desk-back', onclick: () => go('radiology') }, backward('Back to references')),
      el('span', { class: 'rad-desk-location' }, n.section + ' / ' + n.topic)),
    pagehead(n.modality + ' · ' + n.topic, n.title, n.goal),
    el('div', { class: 'rad-source-heading-list' }, el('span', {}, n.source_label || 'Radiology Assistant topics'),
      el('ul', {}, ...n.source_titles.map(title => el('li', {}, title)))),
    el('p', { class: 'rad-desk-revision' }, 'Reference revision ' + guide.reviewed_at + ' · ' +
      plural(ref.walkthrough.steps.length, 'reporting step') + ' · ' +
      (ref.key_images.length + (ref.structure_atlas || []).length + referenceImages.length) + ' source figures · ' + (detailedAnatomy || ref.source_anatomy_references?.length ? 'Source-mesh 3D anatomy' : 'Illustrated reference')));
  const sourceStudies = renderUterineSourceStudies(n.id);
  if (sourceStudies) page.append(sourceStudies);
  const vascularStudies = renderAbdominalVesselStudies(n.id);
  if (vascularStudies) page.append(vascularStudies);
  const biliaryAtlas = renderBiliaryAtlasStudy(n.id);
  if (biliaryAtlas) page.append(biliaryAtlas);
  const liverStudy = renderLiverRegionStudy(n.id);
  if (liverStudy) page.append(liverStudy);
  const aneurysmCta = renderAneurysmCtaStudy(n.id);
  if (aneurysmCta) page.append(aneurysmCta);
  const duralAtlas = renderDuralVenousAtlas(n.id);
  if (duralAtlas) page.append(duralAtlas);
  if (['rad.5.intracranial-haemorrhage', 'ra.intracranial-haemorrhage'].includes(n.id)) {
    page.append(el('a', {class: 'btn ghost', href: '/app/anatomy/venat/index.html?from=' + encodeURIComponent(n.id)},
      'Explore population venous anatomy in 3D'));
  }
  const desk = el('section', { class: 'rad-reporting-desk', 'aria-label': 'Reporting reference workspace' });
  const tabs = el('div', { class: 'rad-desk-tabs', role: 'tablist', 'aria-label': 'Reference sections' });
  const legacy = renderRadiologyReference(n);
  const panels = [];
  const templates = legacy.querySelector('.rad-report-templates');
  let workingEditor;
  templates?.addEventListener('focusin', event => {
    const draft = event.target.closest?.('.rad-template');
    const editor = draft?.querySelector('.rad-report-editor');
    if (editor) workingEditor = editor;
  });
  const currentReportEditor = () => workingEditor && templates.contains(workingEditor)
    ? workingEditor : templates?.querySelector('.rad-report-editor');
  const choices = [
    ['quick', 'Quick reference', panel => panel.append(renderReportingStart(n,
      key => activate(choices.findIndex(([id]) => id === key), true)))],
    ...(ref.spine_neurology_map ? [['neurology', 'Dermatomes & myotomes', panel => panel.append(renderSpineNeurologyMap(ref))]] : []),
    ...(ref.cancer_staging?.length ? [['staging', 'Staging', panel => panel.append(renderCancerStaging(n, {
      openTab: key => activate(choices.findIndex(([id]) => id === key), true),
      usePrompts: system => {
        const editor = currentReportEditor();
        if (!editor) return;
        const title = 'STAGING REVIEW — ' + system.title + ' (' + system.version + ')';
        const text = [title, ...system.report_fields.map(field => field + ': [].'),
          'Imaging category / descriptor and confidence: [].',
          'Unassessed extent / required clinical or pathological inputs: [].'].join('\n');
        const staging = document.createDocumentFragment();
        const formatter = window.PrimerStructuredReporting;
        if (formatter?.renderReportPreview) formatter.renderReportPreview(staging, text, title);
        else staging.append(document.createTextNode(text));
        editor.append(document.createElement('br'), document.createElement('br'), staging);
        editor.closest('.rad-template').open = true;
        editor.dispatchEvent(new Event('input'));
        activate(choices.findIndex(([id]) => id === 'template'), true);
        editor.focus();
      },
    }))]] : []),
    ['steps', 'Step by step', panel => panel.append(renderReportWalkthrough(n, { openTemplate: (text, title, headings) => {
      // Hand the assembled draft to the free-text editor; its own reset still
      // restores the blank template.
      const editor = templates.querySelector('.rad-report-editor');
      const details = templates.querySelector('.rad-template');
      if (!editor) return;
      if (details) details.open = true;
      const formatter = window.PrimerStructuredReporting;
      if (formatter?.renderReportPreview) formatter.renderReportPreview(editor, text, title, headings);
      else editor.textContent = text;
      editor.dispatchEvent(new Event('input'));
      activate(choices.findIndex(([key]) => key === 'template'), true);
      editor.focus();
    } }))],
    ['guide', 'Checklist', panel => panel.append(renderReportingGuide(guide, n.id))],
    ...(ref.annotated_anatomy_links?.length ? [['anatomy', 'Annotated anatomy', panel => panel.append(renderAnnotatedAnatomy(ref))]] : []),
    ['template', 'Report template', panel => panel.append(templates)],
    ['images', limbicContext.length ? 'Images and MRI sources' : hippocampalContext.length ? 'Images and registered MRI' : ref.source_native_inspectors?.length ? 'Images and native source' : studyReferences.length ? 'Images and studies' : (motionReferences.length ? 'Images and motion (' : 'Images (') + (ref.key_images.length + atlasImages.length + referenceImages.length + motionReferences.length) + ')', panel => {
      if (n.id === 'ra.mri-brain-tumours') panel.append(glioblastomaCaseViewer());
      (ref.source_native_inspectors || []).forEach(asset => panel.append(sourceNativeInspector(asset)));
      if (ref.source_context_documents?.length) panel.append(sourceContextDocuments(ref.source_context_documents));
      studyReferences.forEach(asset => panel.append(sourceStudyReference(asset)));
      motionReferences.forEach(asset => panel.append(sourceMotionReference(asset)));
      referenceImages.forEach(asset => panel.append(sourceReferenceFigure(asset)));
      if (atlasImages.length) panel.append(renderMskAtlasFigures(atlasImages));
      const images = legacy.querySelector('.rad-key-images');
      if (images) { panel.append(images); attachPictureHandlers(images); }
    }],
    ['diagram', 'Diagram', panel => {
      if (ref.reporting_diagrams?.length) panel.append(renderReportingDiagrams(ref));
      if (ref.quick_reference) panel.append(renderRadiologyQuickReference(ref));
      if (atlasSchematics.length) panel.append(renderMskAtlasFigures(atlasSchematics, { onExploreSource: exploreSourceKnee }));
      const detailedDiagrams = ref.key_images.filter(image => image.image_type === 'diagram');
      if (detailedDiagrams.length) {
        const sourceDiagrams = el('div', { class: 'rad-source-diagrams' }, el('h3', {}, 'Detailed source diagrams'));
        detailedDiagrams.forEach(asset => sourceDiagrams.append(el('figure', { class: 'rad-anatomy-illustration' },
          el('img', { src: asset.src, alt: asset.alt, loading: 'lazy', referrerpolicy: 'no-referrer', dataset: { fullSrc: asset.src, sourceFigure: 'true' } }),
          el('figcaption', {}, el('p', {}, asset.caption), radiologySourceLink(asset.attribution, asset.source_url)))));
        panel.append(sourceDiagrams); attachPictureHandlers(sourceDiagrams);
      }
      const illustrations = ref.walkthrough?.start?.module_illustrations === false ? null
        : renderLessonMedia(n.lesson_media.filter(item => item.kind === 'illustration'));
      if (illustrations) panel.append(el('details', { class: 'rad-protocol' },
        el('summary', {}, 'Reporting checklist overview'), illustrations));
    }],
    ['model', ref.source_native_only ? 'Native source models' : curatedModels.length ? 'Original source models' : cardiacContext.length || hippocampalContext.length || limbicContext.length || atlasModelContext.length ? '3D anatomy and original source context' : detailedAnatomy || ref.source_anatomy_references?.length ? '3D anatomy' : 'Spatial guide', panel => {
      if (ref.source_native_only || curatedModels.length) {
        (ref.source_native_only ? ref.source_native_inspectors || [] : [...curatedModels, ...cardiacContext, ...atlasModelContext]).forEach(asset => panel.append(sourceNativeInspector(asset)));
        return;
      }
      [...cardiacContext, ...hippocampalContext, ...limbicContext, ...atlasModelContext].forEach(asset => panel.append(sourceNativeInspector(asset)));
      if (ref.source_anatomy_references?.length) {
        const host = el('div', { class: 'rad-anatomy-model-host' });
        const reference = el('select', { 'aria-label': 'Anatomy reference' });
        ref.source_anatomy_references.forEach((source, i) => reference.append(el('option', { value: String(i) }, source.label)));
        reference.append(el('option', { value: 'guide' }, 'Reporting orientation guide'));
        function showReference() {
          host.querySelector('.detailed-anatomy')?.dispose();
          const source = ref.source_anatomy_references[Number(reference.value)];
          const model = source ? window.PrimerDetailedAnatomy?.render({
            family: source.family, atlas: source.atlas, initialLayer: source.initial_layer,
            initialCropped: source.initial_cropped, populationNote: source.population_note,
          }) : window.PrimerRadiologyReferenceModels?.render(ref.spatial_model);
          host.replaceChildren(model || el('p', { role: 'status' }, 'The anatomy reference could not load.'));
          if (source?.source_image) host.append(sourceReferenceFigure(source.source_image));
          for (const inspector of ref.source_native_inspectors || []) {
            if (source && inspector.bound_source_ids.includes(source.id)) host.append(sourceNativeInspector(inspector));
          }
          if (source?.source_volume) {
            const volume = source.source_volume;
            const sourceLink = el('a', { href: volume.src, target: '_blank', rel: 'noopener noreferrer' }, volume.title);
            model?.addEventListener('anatomy-selection', event => {
              const ids = event.detail.partIds;
              const level = ids.length === 1 ? volume.level_by_part?.[ids[0]] : null;
              sourceLink.href = volume.src + (level ? '?level=' + encodeURIComponent(level) : '');
              sourceLink.textContent = level ? 'Inspect matching source CT planes · ' + level : volume.title;
            });
            host.append(el('section', { class: 'rad-protocol' },
              el('h3', {}, sourceLink),
              el('p', {}, volume.caption), radiologySourceLink(volume.attribution, volume.source_url)));
          }
        }
        reference.addEventListener('change', showReference);
        panel.append(el('label', {}, 'Anatomy reference ', reference), host);
        showReference();
        return;
      }
      if (ref.spatial_model_options?.length) {
        const host = el('div', { class: 'rad-anatomy-model-host' });
        const region = el('select', { 'aria-label': 'Regional anatomy reference' });
        ref.spatial_model_options.forEach((model, index) => region.append(el('option', { value: String(index) }, model.label)));
        function showRegion() {
          host.querySelector('.detailed-anatomy')?.dispose();
          const selected = ref.spatial_model_options[Number(region.value)];
          const model = window.PrimerDetailedAnatomy?.render({ family: selected.family,
            atlas: selected.source_atlas || 'z-anatomy', view: selected.source_view,
            initialLayer: selected.initial_layer, initialCropped: selected.initial_cropped,
            populationNote: selected.population_note });
          host.replaceChildren(model || el('p', { role: 'status' }, 'This regional anatomy reference could not load.'));
        }
        region.addEventListener('change', showRegion);
        panel.append(el('label', {}, 'Regional anatomy reference ', region),
          el('p', { class: 'rad-image-credit' }, ref.regional_reference_note), host);
        showRegion();
        return;
      }
      const modelHost = el('div', { class: 'rad-anatomy-model-host' });
      const mskAtlas = n.section === 'Musculoskeletal' &&
        ['shoulder', 'elbow', 'wrist', 'hand', 'hip', 'pelvis', 'knee', 'ankle', 'foot'].includes(ref.spatial_model.family);
      function showAtlas(atlas) {
        modelHost.querySelector('.detailed-anatomy')?.dispose();
        const model = detailedAnatomy ? window.PrimerDetailedAnatomy.render({ family: ref.spatial_model.family,
          atlas, view: ref.spatial_model.source_view, populationNote: ref.spatial_model.population_note }) :
          window.PrimerRadiologyReferenceModels && window.PrimerRadiologyReferenceModels.render(ref.spatial_model);
        modelHost.replaceChildren(model || el('p', { role: 'status' },
          'The 3D companion could not load. The diagram and reporting guide remain available.'));
      }
      const canonicalFamily = ({ hand: 'wrist', foot: 'ankle', pelvis: 'hip' })[ref.spatial_model.family] || ref.spatial_model.family;
      if (['whole-foot', 'hamstrings'].includes(ref.spatial_model.source_view)) {
        showAtlas(ref.spatial_model.source_atlas);
      } else if (mskAtlas && ['knee', 'ankle'].includes(canonicalFamily)) {
        const isKnee = canonicalFamily === 'knee';
        const source = el('select', { 'aria-label': (isKnee ? 'Knee' : 'Ankle') + ' anatomy source', onchange: () => showAtlas(source.value) });
        const choices = isKnee ? [['malaya-mri', 'MRI-derived knee'],
          ['openknee-oks003', 'Open Knee(s) · left specimen'], ['z-anatomy', 'Broader reference atlas']]
          : [['z-anatomy', 'Broader reference atlas'], ['malaya-ankle', 'MRI-derived bones and Achilles']];
        choices.forEach(([value, label]) => source.append(el('option', { value }, label)));
        panel.append(el('label', {}, 'Anatomy source ', source),
          el('p', { class: 'rad-image-credit' }, 'These are separate source anatomies. Switching preserves each dataset’s own geometry; it does not overlay or register them.'));
        showAtlas(choices[0][0]);
      } else showAtlas(mskAtlas ? 'z-anatomy' : 'bodyparts3d');
      panel.append(modelHost);
      const additional = n.lesson_media.filter(item => item.kind === 'model' && item.renderer !== 'radiology-anatomy');
      if (additional.length) panel.append(el('h3', {}, 'Additional measurement and spatial exercises'), renderLessonMedia(additional));
    }],
    ['sources', 'Sources', panel => {
      if (ref.annotated_anatomy_links?.length) panel.append(renderAnnotatedAnatomy(ref));
      panel.append(el('h3', {}, 'Reporting references'), el('ul', { class: 'rad-desk-source-list' },
        ...guide.sources.map(source => el('li', {}, radiologySourceLink(source.title, source.url)))));
      const foundation = legacy.querySelector('.rad-reading');
      if (foundation) panel.append(foundation);
      panel.append(el('p', { class: 'muted' }, 'Clinical images are credited with each figure. Anatomical meshes include their dataset attribution. Simplified spatial guides are labelled separately.'));
    }],
  ];
  let selected = 0;
  function activate(index, moveFocus) {
    selected = index;
    panels.forEach((entry, i) => {
      const active = i === index;
      entry.tab.setAttribute('aria-selected', active ? 'true' : 'false');
      entry.tab.tabIndex = active ? 0 : -1;
      entry.panel.hidden = !active;
      if (active && !entry.built) { entry.build(entry.panel); entry.built = true; }
    });
    if (moveFocus) panels[index].tab.focus();
  }
  function exploreSourceKnee(asset) {
    if (asset.derivation?.source_manifest !== '/app/anatomy/openknee-oks003/manifest.json') return;
    const index = choices.findIndex(([key]) => key === 'model');
    activate(index, true);
    const source = panels[index].panel.querySelector('select[aria-label="Knee anatomy source"]');
    if (!source) return;
    if (source.value !== 'openknee-oks003') {
      source.value = 'openknee-oks003';
      source.dispatchEvent(new Event('change'));
    }
    source.focus();
  }
  choices.forEach(([key, label, build], index) => {
    const tabId = 'rad-desk-tab-' + key, panelId = 'rad-desk-panel-' + key;
    const button = btn({ id: tabId, class: 'rad-desk-tab', role: 'tab', 'aria-controls': panelId,
      'aria-selected': index === 0 ? 'true' : 'false', tabindex: index === 0 ? '0' : '-1', onclick: () => activate(index, false) }, label);
    const panel = el('div', { id: panelId, class: 'rad-desk-panel', role: 'tabpanel',
      'aria-labelledby': tabId, tabindex: '0', hidden: index === 0 ? null : '' });
    panels.push({ tab: button, panel, build, built: false });
    tabs.append(button);
  });
  tabs.addEventListener('keydown', event => {
    let index = selected;
    if (event.key === 'ArrowRight') index = (selected + 1) % panels.length;
    else if (event.key === 'ArrowLeft') index = (selected + panels.length - 1) % panels.length;
    else if (event.key === 'Home') index = 0;
    else if (event.key === 'End') index = panels.length - 1;
    else return;
    event.preventDefault(); activate(index, true);
  });
  desk.append(tabs, ...panels.map(entry => entry.panel));
  page.append(desk);
  activate(ref.structured_form?.descriptor_form && window.PrimerStructuredReporting
    ? choices.findIndex(([key]) => key === 'template') : 0, false);
}

function renderReportingGuide(guide, nodeId) {
  const root = el('div', { class: 'rad-reporting-guide' });
  const protocol = el('details', { class: 'rad-protocol' }, el('summary', {}, 'Protocol and image quality'),
    el('ul', {}, ...guide.protocol.map(text => el('li', {}, text))));
  root.append(protocol);
  const checklist = el('section', { class: 'rad-desk-checklist' }, el('h3', {}, 'Systematic reporting checklist'));
  const status = el('span', { class: 'rad-checklist-status', role: 'status', 'aria-live': 'polite' });
  const inputs = [];
  function progress() { status.textContent = inputs.filter(input => input.checked).length + ' of ' + inputs.length + ' reviewed'; }
  guide.checklist.forEach((item, index) => {
    const input = el('input', { type: 'checkbox', id: 'report-check-' + nodeId + '-' + index });
    inputs.push(input); input.addEventListener('change', progress);
    checklist.append(el('label', { class: 'rad-check-item', for: input.id }, input,
      el('span', {}, el('strong', {}, item.label), el('span', {}, item.detail))));
  });
  checklist.append(el('div', { class: 'rad-checklist-actions' }, status,
    btn({ class: 'btn ghost small', onclick: () => { inputs.forEach(input => { input.checked = false; }); progress(); } }, 'Clear checklist')));
  progress(); root.append(checklist);
  if (guide.measurements.length) {
    const table = el('table', { class: 'rad-measurement-table' },
      el('caption', {}, 'Measurements and how to report them'),
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Measurement'), el('th', { scope: 'col' }, 'Method / reporting'), el('th', { scope: 'col' }, 'Pitfall'))),
      el('tbody', {}, ...guide.measurements.map(item => el('tr', {},
        el('th', { scope: 'row' }, item.name), el('td', {}, item.method), el('td', {}, item.pitfall)))));
    root.append(el('div', { class: 'rad-table-scroll', tabindex: '0', 'aria-label': 'Reporting measurements' }, table));
  }
  if (guide.classification) {
    const c = guide.classification;
    root.append(el('section', { class: 'rad-classification' },
      el('h3', {}, c.name), el('p', { class: 'rad-classification-version' }, c.version),
      el('p', {}, el('strong', {}, 'Applies to: '), c.applicability), el('p', {}, c.summary)));
  }
  if (guide.criteria_table) {
    const c = guide.criteria_table;
    root.append(el('section', { class: 'rad-criteria' }, el('h3', {}, c.title), el('p', {}, c.scope),
      el('div', { class: 'rad-table-scroll', tabindex: '0', 'aria-label': c.title },
        el('table', { class: 'rad-measurement-table' },
          el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Category / rule'),
            el('th', { scope: 'col' }, 'Criteria'), el('th', { scope: 'col' }, 'Reporting note'))),
          el('tbody', {}, ...c.rows.map(row => el('tr', {},
            el('th', { scope: 'row' }, row.category), el('td', {}, row.criteria), el('td', {}, row.report_note)))))),
      el('p', { class: 'rad-desk-revision' }, ...c.sources.flatMap((source, index) =>
        [index ? ' · ' : '', radiologySourceLink(source.title, source.url)]))));
  }
  root.append(el('div', { class: 'rad-guide-columns' },
    el('section', {}, el('h3', {}, 'Build the impression'), el('ol', {}, ...guide.impression_prompts.map(text => el('li', {}, text)))),
    el('section', {}, el('h3', {}, 'Avoid these reporting pitfalls'), el('ul', {}, ...guide.pitfalls.map(text => el('li', {}, text))))));
  if (guide.escalation.length) root.append(el('section', { class: 'rad-escalation' },
    el('h3', {}, 'Findings requiring direct communication'), el('ul', {}, ...guide.escalation.map(text => el('li', {}, text)))));
  root.append(el('p', { class: 'rad-desk-draft-note' }, 'Checklist marks and report edits stay in this open module. Copy or download your report before leaving or reloading.'));
  return root;
}

/* ---------------- step-by-step reporting ----------------
   One ordered pass through the examination. Each step edits named sections of
   the investigation's own template and the report is reassembled in template
   order. Like the template editor, drafts stay in memory: no storage, uploads,
   background requests or generated conclusions. Phrases carry blanks for the
   reader's own findings. */
const WALK_PROMPT = '_{2,}|\\[[^\\]\\n]*\\]';

function walkthroughPrompts(text) {
  return (String(text || '').match(new RegExp(WALK_PROMPT, 'g')) || []).length;
}

function walkthroughFirstPrompt(text, from = 0) {
  const pattern = new RegExp(WALK_PROMPT, 'g');
  pattern.lastIndex = from;
  const match = pattern.exec(String(text || ''));
  return match ? [match.index, match.index + match[0].length] : null;
}

// An untouched prompt or a normal statement is replaced; a written finding is kept
// and the phrase is added on its own line.
function walkthroughInsert(current, phrase, pristine = []) {
  const text = String(current || '');
  if (!text.trim() || pristine.some(value => String(value).trim() === text.trim())) return { text: phrase, start: 0 };
  const joined = text.replace(/\s+$/, '') + '\n' + phrase;
  return { text: joined, start: joined.length - phrase.length };
}

function authoredWalkthroughBody(section) {
  return authoredDictationBlanks(Array.isArray(section.body) ? section.body.join('\n') : (section.body || ''));
}

function walkthroughReport(title, sections, values) {
  return [title, ...sections.map(section => {
    const body = values && values.has(section.heading) ? values.get(section.heading) : authoredWalkthroughBody(section);
    return [section.heading, String(body).trim()].filter(Boolean).join('\n');
  })].filter(Boolean).join('\n\n');
}

function walkthroughFigure(item, { sourceRenderer = sourceAtlasFigure } = {}) {
  if (item.kind === 'clinical-image' || item.kind === 'schematic') {
    const figure = sourceRenderer(item);
    figure.classList.add('rad-walk-figure');
    return figure;
  }
  const kind = item.asset_role === 'video-cover' ? 'Video lecture cover'
    : { clinical: 'Clinical example', diagram: 'Teaching diagram', table: 'Reference table' }[item.image_type] || 'Teaching example';
  return el('figure', { class: 'rad-image-example rad-walk-figure' },
    el('div', { class: 'rad-image-frame' }, el('img', { src: item.src, alt: item.alt || item.label,
      loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer',
      width: item.width || null, height: item.height || null, dataset: { fullSrc: item.src } })),
    el('figcaption', {}, el('strong', {}, item.label), el('span', { class: 'rad-image-type' }, kind),
      el('p', {}, item.caption || item.description || ''),
      item.attribution ? el('p', { class: 'rad-image-credit' }, item.attribution) : null,
      item.source_url ? radiologySourceLink('Source and case details', item.source_url,
        { 'aria-label': 'Source and case details for ' + item.label }) : null));
}

function renderReportWalkthrough(n, { openTemplate } = {}) {
  const ref = n.radiology_reference, guide = ref.reporting, walk = ref.walkthrough;
  const assessmentPresets = walk.preset_mode === 'assessment-prompts';
  const template = ref.report_templates[0];
  const uid = 'rad-walk-' + String(n.id).replace(/[^a-z0-9-]/gi, '-');
  const values = new Map(template.sections.map(section => [section.heading, authoredWalkthroughBody(section)]));
  const originals = new Map(values);
  const normals = new Map();
  walk.steps.forEach(step => Object.entries(step.normal || {}).forEach(([heading, text]) =>
    normals.set(heading, authoredDictationBlanks(text))));
  const figures = new Map([...ref.key_images, ...(ref.structure_atlas || [])].filter(image => image.src).map(image => [image.id, image]));
  const measures = new Map(guide.measurements.map(row => [row.name, row]));
  const landmarks = (window.PrimerRadiologyReferenceModels && window.PrimerRadiologyReferenceModels.landmarks(walk.spatial_model.family)) || {};
  const meshFamily = window.PrimerDetailedAnatomy?.supported(walk.spatial_model.family) ? walk.spatial_model.family : null;
  const overview = walk.spatial_model.focus[0];
  const sourceOnly = ref.source_native_only === true;
  const hippocampalContext = (ref.source_native_inspectors || []).some(asset => asset.id === 'hippunfold-hcp101006-registered-reference');
  const epilepsyContext = (ref.source_native_inspectors || []).some(asset => asset.id === 'spl-epilepsy-temporal-ventricular-source-context');
  const reportingContext = (ref.source_native_inspectors || []).some(asset => asset.id === 'spl-nac-reporting-native-reference' || asset.id === 'spl-epilepsy-temporal-ventricular-source-context');
  const templateContext = (ref.source_native_inspectors || []).some(asset => asset.id === 'holiatlas-source-template-reference');
  const limbicContext = (ref.source_native_inspectors || []).some(asset => asset.id === 'spl-nac-limbic-native-reference');
  const sourceModels = (ref.source_native_inspectors || []).filter(asset => ['pandit-pituitary-case1-processed-reference', 'spl-sellar-source-interfaces-reference', 'spl-additional-native-source-reference', 'holiatlas-source-template-reference', 'spl-nac-reporting-native-reference', 'spl-epilepsy-temporal-ventricular-source-context', 'spl-nac-limbic-native-reference', 'hippunfold-hcp101006-registered-reference', 'totalseg-s0028-lung-native', 'totalseg-s0028-basal-context', 'totalseg-v1-s0028-cardiac-native', 'bp3d-cardiac-original-context', 'baskaran-2020-cardiac-comparisons'].includes(asset.id) || asset.id === 'bp3d-thoracic-original-surfaces' && asset.modality === 'Curated 3D anatomy');
  const curatedSurface = sourceModels.some(asset => !['pandit-pituitary-case1-processed-reference', 'spl-sellar-source-interfaces-reference', 'spl-additional-native-source-reference', 'holiatlas-source-template-reference', 'spl-nac-reporting-native-reference', 'spl-epilepsy-temporal-ventricular-source-context', 'spl-nac-limbic-native-reference', 'hippunfold-hcp101006-registered-reference', 'totalseg-v1-s0028-cardiac-native', 'bp3d-cardiac-original-context', 'baskaran-2020-cardiac-comparisons'].includes(asset.id));
  const pages = [
    { kind: 'start', label: 'Before you start', sections: walk.start.sections, images: walk.start.images, landmark: overview, parts: [] },
    ...walk.steps.map(step => ({ kind: 'step', label: step.label, sections: step.sections, images: step.images,
      landmark: step.landmark, parts: step.parts, step })),
    { kind: 'finish', label: 'Impression', sections: walk.finish.sections, images: [], landmark: overview, parts: [] },
    { kind: 'review', label: 'Review report', sections: [], images: [], landmark: overview, parts: [] },
  ];
  const reviewed = new Set(), lastField = new Map(), fields = new Map();
  let current = 0, chosenMode = null, landmarkModel = null, anatomyModel = null;

  const root = el('section', { class: 'rad-walk', 'aria-label': 'Step-by-step reporting guide' });
  // Mounted empty, then filled: a region inserted with text is announced unreliably.
  const live = el('p', { class: 'rad-walk-live', role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' });
  const say = text => { live.textContent = ''; setTimeout(() => { if (root.isConnected) live.textContent = text; }, 30); };
  const intro = el('div', { class: 'rad-walk-intro' },
    el('p', {}, sourceOnly
      ? 'Work through the actual examination fields in this order. Keep patient observations and unassessed limits in the report. The complete independent source CT and separate original annotations remain available throughout for inspection; they do not fill or highlight the current patient’s structures.'
      : 'Work through the examination in this order. Each step says where to look and what to describe, links the figures and 3D anatomy for that step, and offers phrases with blanks for your findings. Your text builds the report as you go.'),
    el('div', { class: 'rad-walk-intro-actions' },
      btn({ class: 'btn small', onclick: startNormal }, assessmentPresets ? 'Insert assessment prompts' : 'Start from normal statements'),
      btn({ class: 'btn ghost small', onclick: clearAll }, 'Restore all prompts')));
  const stepper = el('ol', { class: 'rad-walk-steps' });
  const stepButtons = pages.map((page, index) => {
    const button = btn({ class: 'rad-walk-step', 'aria-describedby': uid + '-progress',
      onclick: () => show(index, true) },
      el('span', { class: 'rad-walk-step-num', 'aria-hidden': 'true' }, String(index + 1)),
      el('span', { class: 'rad-walk-step-label' }, page.label));
    stepper.append(el('li', {}, button));
    return button;
  });
  const progress = el('p', { id: uid + '-progress', class: 'rad-walk-progress' });
  const main = el('div', { class: 'rad-walk-main' });
  const visual = el('aside', { class: 'rad-walk-visual', 'aria-labelledby': uid + '-visual-title' });
  const visualTitle = el('h4', { id: uid + '-visual-title' }, 'Visual aids');
  const modes = sourceOnly ? [['native', 'Native source']] : curatedSurface ? [['figures', 'Figures'], ['source-surfaces', 'Original 3D sources']] : [['figures', 'Figures'], ['landmark', '3D landmarks'], ...(meshFamily ? [['anatomy', '3D anatomy']] : []), ...(sourceModels.length ? [['source-surfaces', 'Original source context']] : [])];
  const modeButtons = new Map();
  const modeBar = el('div', { class: 'rad-walk-modes', role: 'group', 'aria-label': 'Choose a visual aid' },
    ...modes.map(([key, label]) => {
      const button = btn({ class: 'rad-walk-mode', 'aria-pressed': 'false', onclick: () => { chosenMode = key; showVisual(true); } }, label);
      modeButtons.set(key, button);
      return button;
    }));
  const visualNote = el('p', { class: 'rad-walk-visual-note' });
  const figureBox = el('div', { class: 'rad-walk-figures' });
  const landmarkBox = el('div', { class: 'rad-walk-model', hidden: '' });
  const anatomyBox = el('div', { class: 'rad-walk-model', hidden: '' });
  visual.append(visualTitle, modeBar, visualNote, figureBox, landmarkBox, anatomyBox);
  const previous = btn({ class: 'btn ghost', onclick: () => show(current - 1, true) }, backward('Previous'));
  const next = btn({ class: 'btn', onclick: () => show(current + 1, true) }, onward('Next'));
  const nav = el('div', { class: 'rad-walk-nav' }, previous, progress, next);
  root.append(intro, el('nav', { class: 'rad-walk-stepper', 'aria-label': 'Reporting steps' }, stepper),
    el('div', { class: 'rad-walk-body' }, main, visual), nav, live);

  function field(heading) {
    if (fields.has(heading)) return fields.get(heading);
    const id = uid + '-field-' + fields.size;
    const editor = el('textarea', { id, class: 'rad-walk-editor', rows: 4, spellcheck: 'false', autocomplete: 'off' });
    editor.value = values.get(heading);
    const fit = () => { editor.rows = Math.min(14, Math.max(3, editor.value.split('\n').length + 1)); };
    fit();
    const useNormal = normals.has(heading) ? btn({ class: 'btn small', onclick: () => {
      set(heading, normals.get(heading));
      say((assessmentPresets ? 'Assessment prompts' : 'Normal statement') + ' placed in ' + heading.toLowerCase() + '.');
    } }, assessmentPresets ? 'Use assessment prompts' : 'Use normal statement') : null;
    const restore = btn({ class: 'btn ghost small', onclick: () => {
      set(heading, originals.get(heading));
      say('Original prompts restored in ' + heading.toLowerCase() + '.');
    } }, 'Restore prompts');
    editor.addEventListener('input', () => { values.set(heading, editor.value); fit(); refreshMarks(); });
    editor.addEventListener('focus', () => lastField.set(current, heading));
    const node = el('div', { class: 'rad-walk-field' }, el('label', { for: id }, heading), editor,
      el('div', { class: 'rad-walk-field-actions' }, useNormal, restore));
    const entry = { node, editor, fit };
    fields.set(heading, entry);
    return entry;
  }
  function set(heading, text) {
    values.set(heading, text);
    const entry = fields.get(heading);
    if (entry) { entry.editor.value = text; entry.fit(); }
    refreshMarks();
  }
  function startNormal() {
    let placed = 0, kept = 0;
    normals.forEach((text, heading) => {
      if (values.get(heading) === originals.get(heading)) { set(heading, text); placed++; } else if (values.get(heading) !== text) kept++;
    });
    say(plural(placed, assessmentPresets ? 'assessment prompt' : 'normal statement') + ' placed' + (kept ? '; ' + plural(kept, 'edited field') + ' left unchanged.' : '.') +
      (assessmentPresets ? ' Fill observations from the actual source; retain unassessed or unresolved fields.' : ' Replace any statement that does not match the examination.'));
    if (pages[current].kind === 'review') show(current, false);
  }
  function clearAll() {
    originals.forEach((text, heading) => set(heading, text));
    reviewed.clear();
    say('All report fields restored to their original prompts.');
    show(current, false);
  }
  function refreshMarks() {
    stepButtons.forEach((button, index) => {
      button.setAttribute('aria-current', index === current ? 'step' : 'false');
      button.dataset.done = reviewed.has(index) ? 'true' : 'false';
      button.setAttribute('aria-label', (index + 1) + '. ' + pages[index].label + (reviewed.has(index) ? ', reviewed' : ''));
    });
    progress.textContent = 'Step ' + (current + 1) + ' of ' + pages.length + ' · ' + reviewed.size + ' reviewed';
  }
  function insertPhrase(page, phrase) {
    // The field last edited, else the first field that takes a finding statement.
    const heading = page.sections.includes(lastField.get(current)) ? lastField.get(current)
      : page.sections.find(section => normals.has(section)) || page.sections[0];
    const result = walkthroughInsert(values.get(heading), phrase, [originals.get(heading), normals.get(heading)].filter(Boolean));
    set(heading, result.text);
    const editor = fields.get(heading).editor;
    editor.focus();
    const blank = walkthroughFirstPrompt(result.text, result.start);
    if (blank) editor.setSelectionRange(blank[0], blank[1]);
    else editor.setSelectionRange(result.text.length, result.text.length);
    say('Phrase added to ' + heading.toLowerCase() + (blank ? '. The first blank is selected; type to replace it.' : '.'));
  }
  function reviewToggle(index) {
    const box = el('input', { type: 'checkbox', id: uid + '-reviewed-' + index });
    box.checked = reviewed.has(index);
    box.addEventListener('change', () => { if (box.checked) reviewed.add(index); else reviewed.delete(index); refreshMarks(); });
    return el('label', { class: 'rad-walk-reviewed', for: box.id }, box, 'Step reviewed');
  }
  function guidance(rows) {
    const shown = rows.filter(([, text]) => text);
    return shown.length ? el('dl', { class: 'rad-walk-guidance' },
      ...shown.map(([title, text]) => el('div', {}, el('dt', {}, title), el('dd', {}, text)))) : null;
  }
  function reportFields(page, title) {
    if (!page.sections.length) return null;
    return el('section', { class: 'rad-walk-report', 'aria-label': title },
      el('h4', {}, title), ...page.sections.map(heading => field(heading).node));
  }
  function stepPage(page, index) {
    const step = page.step;
    const parts = [el('p', { class: 'rad-walk-assess' }, step.detail),
      guidance([['Where to look', step.look], ['Watch for', step.tip]]),
      renderReportingStepEvidence(n.id, page.sections)];
    if (n.id === 'ra.venous-sinus-thrombosis') {
      const focus = page.sections.includes('DURAL SINUSES') ? 'sinuses'
        : page.sections.includes('DEEP AND CORTICAL VEINS') ? 'deep' : '';
      if (focus) parts.push(el('section', {class: 'card', 'aria-label': 'Source venous anatomy for this step'},
        el('a', {target: '_blank', rel: 'noopener',
          href: '/app/anatomy/bp3d-dural-4.3/index.html?from=ra.venous-sinus-thrombosis&focus=' + focus},
          focus === 'deep' ? 'Inspect the available deep venous models' : 'Inspect the named dural sinuses'),
        el('p', {}, focus === 'deep'
          ? 'This view shows the right internal cerebral and basal veins, the source great cerebral vein object and the straight sinus.'
          : 'This view shows the source dural sinuses and confluence. The lateral sinuses are right-sided.'),
        focus === 'deep' ? el('p', {}, el('a', {target: '_blank', rel: 'noopener',
          href: '/app/anatomy/bp3d-dural-4.3/index.html?from=ra.venous-sinus-thrombosis&focus=cortical'},
          'Inspect the available right cortical venous models')) : null,
        el('p', {class: 'muted'}, 'The anatomical reference opens in a new tab. Assess patency and thrombus on the examination you are reporting.')));
      if (focus === 'sinuses') parts.push(el('p', {},
        el('a', {target: '_blank', rel: 'noopener',
          href: '/app/anatomy/bp3d-dural-4.3/index.html?from=ra.venous-sinus-thrombosis&focus=jugular'},
          'Inspect the right jugular bulb model'),
        ' · ',
        el('a', {target: '_blank', rel: 'noopener',
          href: '/app/anatomy/bp3d-dural-4.3/figures.html?from=ra.venous-sinus-thrombosis&figure=jugular-3'},
          'Compare jugular bulb variants on CBCT')));
      const examples = {
        'DURAL SINUSES': ['sadik-17', 'Compare superior sagittal sinus thrombosis on CT'],
        'DEEP AND CORTICAL VEINS': ['oliveira-7', 'Inspect deep venous thrombosis and associated haemorrhagic infarction'],
        'PARENCHYMAL EFFECTS': ['oliveira-7', 'Inspect the published haemorrhagic venous infarction example'],
        'MASS EFFECT': ['zuurbier-2', 'Compare temporal horn enlargement on MRI and CT'],
        'MIMICS AND COMPARISON': ['liu-1', 'Compare a slender left transverse sinus with thrombosis'],
      };
      const example = page.sections.map(section => examples[section]).find(Boolean);
      if (example) parts.push(el('section', {class: 'card', 'aria-label': 'Published clinical example for this step'},
        el('a', {target: '_blank', rel: 'noopener',
          href: '/app/anatomy/bp3d-dural-4.3/figures.html?from=ra.venous-sinus-thrombosis&figure=' + example[0]}, example[1]),
        el('p', {class: 'muted'}, 'Open the complete published figure and its source-specific panel descriptions.')));
    }
    if (n.id === 'ra.mri-endometriosis') {
      const examples = {
        'Adnexa': ['6', 'Compare endometriomas and hydrosalpinx'],
        'Anterior central compartment': ['5', 'Inspect bladder and left ureter involvement'],
        'Medial central compartment': ['8', 'Inspect a cystic lesion at the torus uterinum'],
        'Posterior central compartment and bowel': ['12', 'Compare the bowel wall on MRI and pathology'],
        'Lateral compartments, ureters and nerves': ['11', 'Inspect the right uterosacral ligament in two planes'],
        'Uterus and superficial disease': ['8', 'Inspect the torus and separate ovarian findings'],
        'Extra-pelvic sites and examination limits': ['13', 'Inspect abdominal wall endometriosis'],
      };
      const example = examples[step.label];
      if (example) parts.push(el('p', {}, el('a', {target: '_blank', rel: 'noopener',
        href: '/app/anatomy/endometriosis-mri-evidence/index.html?figure=' + example[0]}, example[1])));
    }
    const rows = step.measurements.map(name => measures.get(name)).filter(Boolean);
    if (rows.length) parts.push(el('div', { class: 'rad-table-scroll', tabindex: '0', 'aria-label': 'Measurements for this step' },
      el('table', { class: 'rad-measurement-table' }, el('caption', {}, 'Measure and report'),
        el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Measurement'), el('th', { scope: 'col' }, 'Method / reporting'), el('th', { scope: 'col' }, 'Pitfall'))),
        el('tbody', {}, ...rows.map(row => el('tr', {}, el('th', { scope: 'row' }, row.name), el('td', {}, row.method), el('td', {}, row.pitfall)))))));
    parts.push(reportFields(page, 'Report this step'));
    if (step.findings.length) parts.push(el('div', { class: 'rad-walk-phrases' },
      el('h5', {}, 'Finding phrases'),
      el('p', { class: 'rad-walk-hint' }, 'Adds the phrase to the field you last edited and selects its first blank.'),
      el('div', { class: 'rad-walk-phrase-list' }, ...step.findings.map(authoredDictationBlanks).map(phrase =>
        btn({ class: 'rad-walk-phrase', onclick: () => insertPhrase(page, phrase) }, phrase)))));
    parts.push(reviewToggle(index));
    return parts;
  }
  function startPage(page, index) {
    return [el('p', { class: 'rad-walk-assess' }, 'Confirm the clinical question, comparison, technique and image quality before reading the images.'),
      el('div', { class: 'rad-walk-protocol' }, el('h4', {}, 'Protocol and quality'),
        el('ul', {}, ...guide.protocol.map(text => el('li', {}, text)))),
      el('div', { class: 'rad-walk-route' }, el('h4', {}, 'Search pattern'),
        el('ol', {}, ...walk.steps.map((step, i) => el('li', {},
          btn({ class: 'rad-walk-route-link', onclick: () => show(i + 1, true) }, step.label), ' — ', step.detail)))),
      reportFields(page, 'Introductory report fields'), reviewToggle(index)];
  }
  function finishPage(page, index) {
    const communication = page.sections.find(heading => /COMMUNICATION/.test(heading)) || page.sections[page.sections.length - 1];
    const parts = [el('p', { class: 'rad-walk-assess' }, 'Answer the clinical question first, then give extent, relevant negatives, limitations and any next step.'),
      el('div', { class: 'rad-walk-protocol' }, el('h4', {}, 'Build the impression'),
        el('ol', {}, ...guide.impression_prompts.map(text => el('li', {}, text))))];
    if (guide.classification || guide.criteria_table) {
      const c = guide.classification;
      const details = el('details', { class: 'rad-protocol' }, el('summary', {}, (c ? c.name + ' · ' + c.version : guide.criteria_table.title)));
      if (c) details.append(el('p', {}, el('strong', {}, 'Applies to: '), c.applicability), el('p', {}, c.summary));
      if (guide.criteria_table) details.append(el('div', { class: 'rad-table-scroll', tabindex: '0', 'aria-label': guide.criteria_table.title },
        el('table', { class: 'rad-measurement-table' },
          el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Category / rule'), el('th', { scope: 'col' }, 'Criteria'), el('th', { scope: 'col' }, 'Reporting note'))),
          el('tbody', {}, ...guide.criteria_table.rows.map(row => el('tr', {},
            el('th', { scope: 'row' }, row.category), el('td', {}, row.criteria), el('td', {}, row.report_note)))))));
      details.append(el('p', { class: 'rad-walk-hint' }, 'A reference table for your own categorisation; nothing here is scored automatically.'));
      parts.push(details);
    }
    if (guide.escalation.length) parts.push(el('div', { class: 'rad-escalation' },
      el('h4', {}, 'Findings requiring direct communication'),
      el('ul', {}, ...guide.escalation.map(text => el('li', {}, text))),
      btn({ class: 'btn small', onclick: () => insertPhrase({ sections: [communication] },
        'Direct communication: [finding] discussed with [recipient] on [date and time] by [method].') }, 'Add a communication line')));
    parts.push(el('div', { class: 'rad-walk-protocol' }, el('h4', {}, 'Before you sign'),
      el('ul', {}, ...guide.pitfalls.map(text => el('li', {}, text)))));
    parts.push(reportFields(page, 'Impression fields'), reviewToggle(index));
    return parts;
  }
  function reviewPage() {
    const text = walkthroughReport(template.title, template.sections, values);
    const headings = template.sections.map(section => section.heading);
    const formatter = window.PrimerStructuredReporting;
    const output = el('pre', { id: uid + '-report', class: 'rad-report-editor rad-report-text rad-walk-preview',
      role: 'region', tabindex: '0', 'aria-labelledby': uid + '-report-label' });
    if (formatter?.renderReportPreview) formatter.renderReportPreview(output, text, template.title, headings);
    else output.textContent = text;
    const pending = template.sections.filter(section => walkthroughPrompts(values.get(section.heading)) > 0);
    const status = el('p', { class: 'rad-report-status', role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' });
    const copy = btn({ class: 'btn small', onclick: async () => {
      let copied = false;
      try {
        if (navigator.clipboard) {
          if (formatter?.copyReport) await formatter.copyReport(text, template.title, headings);
          else await navigator.clipboard.writeText(text);
          copied = true;
        }
      } catch (e) { /* Select the formatted draft when clipboard access is unavailable. */ }
      if (!copied) {
        output.focus();
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(output);
        selection.removeAllRanges();
        selection.addRange(range);
        try { copied = !!document.execCommand && document.execCommand('copy'); } catch (e) { /* Manual copy remains available. */ }
      }
      status.textContent = copied ? 'Report copied.' : 'Text selected. Use your device’s Copy command, or download the text file.';
    } }, 'Copy report');
    const download = btn({ class: 'btn small', onclick: () => {
      const base = String(template.id || 'radiology-report').toLowerCase().replace(/[^a-z0-9_-]+/g, '-').slice(0, 100) || 'radiology-report';
      let url, link;
      try {
        url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
        link = el('a', { href: url, download: base + '.txt', hidden: '' });
        document.body.append(link); link.click();
        status.textContent = 'Download requested: ' + base + '.txt.';
      } catch (e) { status.textContent = 'The download could not start. Use Copy report to keep your draft.'; }
      finally { if (link) link.remove(); if (url) setTimeout(() => URL.revokeObjectURL(url), 30000); }
    } }, 'Download .txt');
    const send = openTemplate ? btn({ class: 'btn ghost small', onclick: () => openTemplate(text, template.title, headings) }, 'Edit freely in Report template') : null;
    return [el('p', { class: 'rad-walk-assess' }, 'The report below is assembled from every step in template order. Edit it in the steps, or move it to the Report template tab for free editing.'),
      el('div', { class: 'rad-walk-check' + (pending.length ? ' pending' : '') },
        el('strong', {}, pending.length ? plural(pending.length, 'section') + ' still contain bracketed prompts or blanks' : 'No bracketed prompts or blanks remain'),
        pending.length ? el('ul', {}, ...pending.map(section => {
          const owner = pages.findIndex(page => page.sections.includes(section.heading));
          return el('li', {}, owner >= 0 ? btn({ class: 'rad-walk-route-link', onclick: () => show(owner, true) }, section.heading) : section.heading);
        })) : el('p', {}, 'Review the wording against the images before use.')),
      el('p', { class: 'rad-walk-hint' }, reviewed.size + ' of ' + (pages.length - 1) + ' steps marked reviewed. Keep patient identifiers out of this page.'),
      el('p', { id: uid + '-report-label', class: 'rad-report-label' }, 'Assembled report — ' + template.title), output,
      el('div', { class: 'rad-report-actions' }, copy, download, send), status];
  }
  function showVisual(announce) {
    const page = pages[current];
    if (sourceOnly) {
      figureBox.hidden = false; landmarkBox.hidden = true; anatomyBox.hidden = true;
      modeButtons.get('native')?.setAttribute('aria-pressed', 'true');
      if (!figureBox.querySelector('.source-native-inspector')) {
        figureBox.replaceChildren(...(ref.source_native_inspectors || []).map(asset => sourceNativeInspector(asset)));
      }
      visualNote.textContent = page.step?.anatomy_note || 'One complete source CT and separate original reader annotations. No generic lobe or part highlight is assigned, and no current-patient observation is filled from this source case.';
      if (announce) say('Showing native source for ' + page.label + '.');
      return;
    }
    const list = page.images.map(id => figures.get(id)).filter(Boolean);
    // Orientation: figures no step claims and the module's original reporting diagram.
    const extras = page.kind === 'start' && walk.start.module_illustrations !== false ? [
      ...(n.lesson_media || []).filter(item => item.kind === 'illustration' && item.src).map(item => ({
        src: item.src, alt: item.alt, label: 'Reporting overview diagram', image_type: 'diagram', caption: item.caption,
        attribution: 'Original Primer diagram.', width: item.width, height: item.height }))] : [];
    const shown = [...list, ...extras];
    const mode = chosenMode && modeButtons.has(chosenMode) ? chosenMode : (shown.length ? 'figures' : curatedSurface ? 'source-surfaces' : 'landmark');
    modeButtons.forEach((button, key) => button.setAttribute('aria-pressed', String(key === mode)));
    modeButtons.get('figures').textContent = 'Figures (' + shown.length + ')';
    figureBox.hidden = mode !== 'figures';
    landmarkBox.hidden = mode !== 'landmark';
    anatomyBox.hidden = !['anatomy', 'source-surfaces'].includes(mode);
    const landmarkName = landmarks[page.landmark] || page.landmark;
    if (mode === 'figures') {
      figureBox.replaceChildren(...(shown.length ? shown.map(item => walkthroughFigure(item))
        : [el('p', { class: 'rad-walk-hint' }, 'No figure is linked to this step. Use the 3D views, or the Images tab for the full gallery.')]));
      attachPictureHandlers(figureBox);
      visualNote.textContent = shown.length ? 'Published teaching examples, not one patient study. Open a figure to inspect it at full size.' : '';
    } else if (mode === 'source-surfaces') {
      if (!anatomyBox.querySelector('.source-native-inspector')) anatomyBox.replaceChildren(...sourceModels.map(sourceNativeInspector));
      visualNote.textContent = epilepsyContext ? 'The focused SPL view starts with paired ventricular spaces and temporal horns, whole source white matter and selected temporal parcels. Original native MRI and exact categorical-cell boundaries share this one source case. Ependymal layers, complete sulcal and grey–white anatomy, hippocampal subdivisions and migration/dysplastic lesions remain unverified or absent. Other source references retain their own cases and label limits; no current-patient registration or complete epilepsy reporting anatomy is supplied.' : templateContext ? 'These source references stay separate. The holiAtlas population template supplies 332 present categorical regions, with 18 named regions absent; its sulcal labels are assigned CSF territories and its WMn-like contrast is synthesized. The SPL source supplies different single-subject anatomy. Neither is registered to the current patient or establishes complete reporting anatomy.' : reportingContext ? 'The grouped SPL reference links 217 source-defined classes to native T1/T2 and exact label-cell boundaries. Source components, partial labels and naming conflicts remain explicit. Capsule subdivisions, cisterns, vascular territories and other source gaps remain unfilled; diagnostic accuracy and complete reporting anatomy are unproven.' : limbicContext ? 'The SPL atlas provides original MRI, twelve label classes and exact label-cell boundaries, with differing publisher surfaces shown separately. The HippUnfold reference, where present, is a distinct registered training source. Their grids and anatomical meanings are not interchangeable; complete reporting anatomy and clinical validation remain unproven.' : hippocampalContext ? 'Published registered T2 crops and eight research classes show hippocampal source context. The upsampled grids do not establish native volume, pathology, patient laterality or complete reporting anatomy.' : curatedSurface ? 'Original curated surfaces and separate CT sources in their own coordinates. Shared case identifiers do not establish identical source images. Reporting anatomy remains incomplete; no ultrasound or current-patient registration is supplied.' : 'Independent cardiac source contexts: original CT labels, curated wall/cusp/papillary objects, and published manual-annotation/prediction PNGs. No current-patient registration or clinical completeness is supplied. Ventricular source defects and missing coronary arteries, masses, annuli, chordae, pericardium, MRI signal and function remain explicit. Source image predictions are not manual ground truth.';
    } else if (mode === 'landmark') {
      if (!landmarkModel && window.PrimerRadiologyReferenceModels) {
        landmarkModel = window.PrimerRadiologyReferenceModels.render(walk.spatial_model, { state: { focus: page.landmark, labels: 'focus' } });
        landmarkBox.replaceChildren(landmarkModel || el('p', { role: 'status' }, 'The 3D landmark model could not load.'));
      } else if (landmarkModel && landmarkModel.setModelState) landmarkModel.setModelState({ focus: page.landmark });
      visualNote.textContent = 'Highlighted: ' + landmarkName + '. A schematic orientation guide, not patient anatomy.';
    } else {
      if (!anatomyModel) {
        anatomyModel = window.PrimerDetailedAnatomy.render({ family: meshFamily });
        anatomyBox.replaceChildren(anatomyModel || el('p', { role: 'status' }, 'The anatomical model could not load.'));
      }
      if (anatomyModel && anatomyModel.highlight) anatomyModel.highlight(page.parts);
      visualNote.textContent = page.step?.anatomy_note || (page.parts.length ? 'Structures for this step are highlighted in the registered source anatomy.'
        : 'Registered source anatomy for orientation. Select a structure to highlight it.');
    }
    if (announce) say('Showing ' + ({ figures: 'figures', landmark: '3D landmarks', anatomy: '3D anatomy', 'source-surfaces': 'original source surfaces' })[mode] + ' for ' + page.label + '.');
  }
  function show(index, moveFocus) {
    current = Math.max(0, Math.min(pages.length - 1, index));
    const page = pages[current];
    const heading = el('h3', { class: 'rad-walk-title', tabindex: '-1' }, page.label);
    const body = page.kind === 'step' ? stepPage(page, current) : page.kind === 'start' ? startPage(page, current)
      : page.kind === 'finish' ? finishPage(page, current) : reviewPage();
    main.replaceChildren(el('p', { class: 'kicker' }, 'Step ' + (current + 1) + ' of ' + pages.length), heading, ...body.filter(Boolean));
    previous.disabled = current === 0;
    next.disabled = current === pages.length - 1;
    next.replaceChildren(onward(current === pages.length - 2 ? 'Review report' : 'Next'));
    refreshMarks();
    showVisual(false);
    root.dataset.step = String(current);
    // Keep the current chip visible in the horizontally scrolling stepper,
    // without scrolling the page itself.
    const strip = stepper.parentElement, chip = stepButtons[current].getBoundingClientRect(), bounds = strip.getBoundingClientRect();
    if (chip.left < bounds.left || chip.right > bounds.right) strip.scrollLeft += chip.left - bounds.left - 8;
    if (moveFocus) {
      heading.focus({ preventScroll: true });
      if (root.getBoundingClientRect().top < 0) root.scrollIntoView({ block: 'start' });
      say('Step ' + (current + 1) + ' of ' + pages.length + ': ' + page.label + '.');
    }
  }
  show(0, false);
  return root;
}

function renderTeachingLesson(n) {
  const lesson = n.lesson || {};
  const parts = [
    ['overview', 'The idea'], ['worked_example', 'See an example'],
    ['activity', 'Try it yourself'], ['reflection', 'Think it through'],
  ].filter(([key]) => typeof lesson[key] === 'string' && lesson[key].trim());
  const outcomes = (Array.isArray(n.learning_outcomes) ? n.learning_outcomes : [])
    .filter(value => typeof value === 'string' && value.trim());
  if (!parts.length && !outcomes.length) return null;
  const root = el('section', { class: 'card teaching-lesson', 'aria-labelledby': 'teaching-lesson-title' });
  const heading = el('div', { class: 'teaching-lesson-heading' },
    el('h3', { id: 'teaching-lesson-title' }, 'Learn the idea'));
  if (n.stage <= 1 || S.stage <= 1) {
    heading.append(el('div', { class: 'speak-row' },
      speakBtn(() => parts.map(([key, title]) => title + '. ' + lesson[key]).join('\n\n'), 'Read this lesson aloud'),
      el('span', {}, 'Listen together')));
  }
  root.append(heading);
  if (outcomes.length) root.append(el('div', { class: 'lesson-outcomes' },
    el('h4', {}, 'What you will learn'),
    el('ul', {}, ...outcomes.map(text => el('li', {}, text)))));
  parts.forEach(([key, title]) => {
    const section = el('section', { class: 'teaching-step', 'aria-labelledby': 'teaching-' + key },
      el('h4', { id: 'teaching-' + key }, title));
    // Authored paragraphs are plain text: markup in curriculum data must not
    // become executable HTML. Preserve paragraph breaks for longer lessons.
    lesson[key].split(/\n\s*\n/).filter(Boolean).forEach(text => section.append(el('p', {}, text)));
    root.append(section);
  });
  if (n.stage <= 1) root.append(el('p', { class: 'lesson-together-note' },
    'For young learners: explore with a grown-up. Point, talk, move or draw to share what you notice.'));
  return root;
}

async function renderNode(page, nodeId) {
  const n = await reportingGuard(page, () => api.get('/api/curriculum/node/' + nodeId));
  if (!n) return;
  const d = domainById(n.domain);
  // pagehead's kicker is also its spoken text, so it stays a string — and the
  // field's drawn mark is set into it afterwards, where it is seen but never
  // read out as a character to mispronounce.
  const nodeHead = pagehead(d.name + ' · ' + stageLabel(n.stage), n.title, n.goal || '');
  const nodeKicker = nodeHead.querySelector('.kicker');
  if (nodeKicker) nodeKicker.prepend(el('span', { class: 'kicker-mark', 'aria-hidden': 'true' }, domainMark(d, 14)), ' ');
  page.append(nodeHead);
  page.append(el('nav', { class: 'lesson-pathway-links', 'aria-label': 'Explore this learning pathway' },
    el('a', { class: 'btn ghost small', href: hashFor('maps', ['module', n.id]) },
      glyph('atlas', 16), ' Module map'),
    el('a', { class: 'btn ghost small', href: hashFor('atlas', { domain: n.domain, stage: n.stage }) },
      glyph('path', 16), ' ', d.name, ' pathway'),
    el('a', { class: 'btn ghost small', href: hashFor('math-images', { domain: n.domain, stage: n.stage }) },
      glyph('gallery', 16), ' Visuals at this stage')));
  if (n.radiology_reference && n.reference_count > 0) page.append(btn({ class: 'btn gold rad-open-desk',
    onclick: () => go('radiology', n.id) }, 'Open reporting reference'));
  if ((n.domain === 'radiology' || n.strand === 'music') && (n.lesson_media || []).length) {
    page.append(el('button', { class: 'btn ghost small', type: 'button', onclick: () => {
      const visuals = page.querySelector('.lesson-media');
      if (visuals) {
        visuals.scrollIntoView({ block: 'start' });
        if (!document.documentElement.dataset.handheld && window.matchMedia('(max-width: 900px)').matches) {
          const header = document.getElementById('sidebar');
          window.scrollBy(0, -(header ? header.getBoundingClientRect().height + 12 : 0));
        }
        visuals.focus({ preventScroll: true });
      }
    } }, n.strand === 'music' ? 'View notation and listening' : 'View diagrams and models'));
  }

  if (n.access_basis === "assumed_prerequisites") {
    page.append(el("p", { class: "muted" }, "Open on assumed foundations. Your placement or field choice opened this lesson; its foundations have not all been proved."));
  }
  if (n.proven) {
    page.append(el('div', { class: 'card', style: 'border-color:var(--green);background:var(--tint-green)' },
      el('b', { style: 'color:var(--green-ink)' }, glyph('known', 15), ' ', n.music_grade ? 'Written-knowledge checks proved. Continue the practical, listening and composition work with musical feedback.' : 'You have proved this one. Revisit it any time, or push further in the Atlas.')));
  } else if (n.mastered) {
    // Placement credit — honest about the difference.
    const d = n.mastery_detail || {};
    const need = (n.opens_chapter && n.passes_needed) || d.passes_needed || 2;
    let line = 'The book assumed you already know this, so it opened the lessons beyond it.';
    line += need === 1
      ? ' Pass it once to prove it' + (d.passes ? ' — ' + Math.min(d.passes, 1) + ' of 1 so far.' : '.')
      : ' Pass it ' + need + ' times, with a gap between passes, to prove it' +
        (d.passes ? ' — ' + d.passes + ' of ' + need + ' passes so far.' : '.');
    page.append(el('div', { class: 'card', style: 'border-color:var(--gold)' },
      el('b', {}, glyph('half', 15), ' Assumed, not yet proved'), el('p', { class: 'muted', style: 'margin:6px 0 0' }, line)));
  }
  else if (!n.unlocked && n.unlock_requirements && n.unlock_requirements.length) {
    const box = el('div', { class: 'card' }, el('b', {}, glyph('lock', 16), ' Not yet open'), el('p', { class: 'muted', style: 'margin:4px 0 6px' }, 'To unlock this lesson:'));
    const reqs = el('div', {}); n.unlock_requirements.forEach(r => reqs.append(el('span', { class: 'req-chip' }, r))); box.append(reqs);
    page.append(box);
  }
  // A lesson with one earned pass has mastered_at still NULL, so none of the
  // three branches above are true and this page used to say nothing whatever
  // about the most time-sensitive fact the book holds: that this lesson has an
  // appointment. `faded`/`ever_proven` are excluded deliberately — a lapsed
  // node's lifetime pass count is stale evidence, and reading it back as
  // progress toward a seal would promise a gate that has re-shut.
  else if (n.mastery_detail && !n.faded && !n.ever_proven
           && (n.mastery_detail.passes | 0) >= 1
           && (n.mastery_detail.passes | 0) < ((n.opens_chapter && n.passes_needed) || n.mastery_detail.passes_needed || 2)) {
    const md = n.mastery_detail;
    const need = (n.opens_chapter && n.passes_needed) || md.passes_needed || 2;
    // mastery_detail nulls ready_at once it has elapsed, which means ready NOW.
    const ready = readyNow(md.ready_at);
    page.append(el('div', { class: 'card', style: 'border-color:var(--gold)' },
      el('b', {}, glyph('half', 15), ' You started this one — ' + md.passes + ' of ' + need + ' passes'),
      el('p', { class: 'muted', style: 'margin:6px 0 0' }, ready
        ? 'The waiting is over: ' + (need - md.passes) + ' more spaced passes will seal it.'
        : 'The passes sit a little apart, so the book can tell it stuck. The next can count after ' + whenReady(md.ready_at) + '.')));
  }

  // The reader who has sat this one more than once and not yet landed it. None
  // of the four cards above match them — proven, assumed, locked, one-pass-in
  // all fail when passes is 0 — so the page they met was byte for byte the page
  // of a lesson they had never opened. The book knew they had been here three
  // times; it simply never said so, and the only across-sitting response it had
  // was the refusal that eventually closes the door. Say it, and point at the
  // two things that are not another identical paper: the drill, which is
  // unlimited and unburnt, and the article the lesson is built on.
  else if (n.mastery_detail && !n.mastered && !n.proven
           && (n.mastery_detail.passes | 0) === 0
           && (n.mastery_detail.attempts | 0) >= 2) {
    const tries = n.mastery_detail.attempts | 0;
    const card = el('div', { class: 'card', style: 'border-color:var(--accent-2)' },
      el('b', {}, glyph('halfAlt', 15), ' You have sat this one ' + tries + ' times'),
      el('p', { class: 'muted', style: 'margin:6px 0 10px' },
        'That is not a verdict on you — it is the book telling you this one wants a '
        + 'different approach before the next paper. Papers you have seen the answers '
        + 'to cannot prove anything, so try it from another side first.'));
    const acts = el('div', { style: 'display:flex;gap:8px;flex-wrap:wrap' });
    // startPractice(nodeId, gen, stage) — node first, generator second.
    if (n.practice) acts.append(btn({ class: 'btn gold small',
      onclick: () => startPractice(n.id, n.practice, n.stage) },
      glyph('spark', 15), ' Practise it instead'));
    if ((n.articles || []).length) acts.append(btn({ class: 'btn ghost small',
      onclick: () => go('reader', { title: n.articles[0], node: n.id }) },
      glyph('shelf', 15), ' Read it again'));
    if (acts.children.length) card.append(acts);
    page.append(card);
  }

  // A specialist module is opened mid-dictation, so its framework comes
  // first — before the reading list, before the plate. Everything below this
  // is for the reader who has time; this is for the one who does not.
  const musicStudy = renderMusicStudy(n);
  if (musicStudy) page.append(musicStudy);
  const reference = renderReference(n.reference, n.title);
  if (reference) page.append(reference);

  // Child-voiced mini-lesson for the youngest readers.
  if (n.kid_text && S.stage <= 1 && !(n.lesson && n.lesson.overview)) {
    const kt = el('div', { class: 'card', style: 'font-size:19px;line-height:1.7' },
      el('div', { class: 'speak-row' }, speakBtn(() => n.kid_text, 'Read the lesson aloud'), el('b', { style: 'font-family:var(--sans);font-size:13px;color:var(--gold-ink)' }, 'THE BOOK SAYS')),
      el('div', {}, n.kid_text));
    page.append(kt);
    maybeSpeak(n.kid_text);
  }

  const teaching = renderTeachingLesson(n);
  if (teaching) page.append(teaching);

  const radiologyReference = renderRadiologyReference(n);
  if (radiologyReference) page.append(radiologyReference);

  const sourceStudies = renderUterineSourceStudies(n.id);
  if (sourceStudies) page.append(sourceStudies);
  const vascularStudies = renderAbdominalVesselStudies(n.id);
  if (vascularStudies) page.append(vascularStudies);
  // Stand-alone activities are listed in /app/activities/registry.json, so adding one needs no change here.
  if (typeof fetch === 'function') {
    const activityRow = el('div', { class: 'model-button-row', style: 'margin:1rem 0', hidden: '' });
    page.append(activityRow);
    window.PrimerActivityRegistry = window.PrimerActivityRegistry
      || fetch('/app/activities/registry.json').then(response => response.ok ? response.json() : {}).catch(() => ({}));
    window.PrimerActivityRegistry.then(registry => {
      for (const activity of registry[n.id] || []) {
        if (String(activity.href).startsWith('/app/')) activityRow.append(el('a', { class: 'btn ghost', href: activity.href }, activity.label));
      }
      activityRow.hidden = !activityRow.childNodes.length;
    });
  }
  if (n.id === 'math.3.euclid') page.append(el('a', { class: 'btn ghost', href: '/app/math/intersecting-chords/index.html' },
    'Prove the intersecting-chords theorem'));
  if (n.id === 'math.4.int-calc') page.append(el('a', { class: 'btn ghost', href: '/app/math/volume-by-slices/index.html' },
    'Build volume from horizontal cross-sections'));
  if (n.id === 'math.3.precalc') page.append(el('a', { class: 'btn ghost', href: '/app/math/limits-approach/index.html' },
    'Compare limits from the left and right'));
  if (n.id === 'math.4.diff-calc') page.append(el('a', { class: 'btn ghost', href: '/app/math/derivative-signs/index.html' },
    'Explore derivative signs and optimization'));
  if (n.id === 'math.3.probability') page.append(el('a', { class: 'btn ghost', href: '/app/math/marble-draws/index.html' },
    'Explore replacement and conditional probability'));
  if (n.id === 'math.3.statistics') page.append(el('div', { class: 'model-button-row', style: 'margin:1rem 0' },
    el('a', { class: 'btn ghost', href: '/app/math/sampling-mean/index.html' },
      'Compare population spread and sampling uncertainty'),
    el('a', { class: 'btn ghost', href: '/app/math/grouped-rates/index.html' },
      'Compare grouped and overall success rates')));
  if (n.id === 'phys.5.condensed') page.append(el('a', { class: 'btn ghost', href: '/app/physics/ising/index.html' },
    'Explore spin order and temperature'));
  if (n.id === 'phys.5.frontier') page.append(el('a', { class: 'btn ghost', href: '/app/physics/sparc/index.html' },
    'Explore observed galaxy rotation curves'));
  if (n.id === 'phys.4.classical') page.append(el('a', { class: 'btn ghost', href: '/app/physics/driven-oscillator/index.html' },
    'Compare resonance and phase in a driven oscillator'));
  if (n.id === 'phys.3.optics-waves') page.append(el('a', { class: 'btn ghost', href: '/app/physics/polariser-bench/index.html' },
    'Compare two and three polarisers'));
  if (n.id === 'phys.3.nuclear') page.append(el('a', { class: 'btn ghost', href: '/app/physics/nuclear-balance/index.html' },
    'Balance nucleons and charge in nuclear reactions'));
  if (n.id === 'phys.2.waves') page.append(el('a', { class: 'btn ghost', href: '/app/physics/wave-reflection/index.html' },
    'Compare reflection at fixed and free ends'));
  if (n.id === 'phys.2.gravity') page.append(el('a', { class: 'btn ghost', href: '/app/physics/gravity-orbit/index.html' },
    'Compare gravity at different orbital distances'));
  if (n.id === 'phys.1.sound') page.append(el('a', { class: 'btn ghost', href: '/app/physics/longitudinal-sound/index.html' },
    'Explore a longitudinal sound wave'));
  if (n.id === 'lang.1.spelling') page.append(el('a', { class: 'btn ghost', href: '/app/language/spelling-endings/index.html' },
    'Practise adding -ing and -ed'));
  if (n.id === 'lang.3.linguistics-intro') page.append(el('div', { class: 'model-button-row', style: 'margin:1rem 0' },
    el('a', { class: 'btn ghost', href: '/app/language/plural-sounds/index.html' },
      'Predict English plural sounds'),
    el('a', { class: 'btn ghost', href: '/app/language/phrase-attachment/index.html' },
      'Compare two meanings of the same sentence')));
  if (n.id === 'lang.4.linguistics') page.append(el('a', { class: 'btn ghost', href: '/app/language/quantifier-scope/index.html' },
    'Explore every child and a tree: two scope orders'));
  if (n.id === 'lang.3.rhetoric') page.append(el('a', { class: 'btn ghost', href: '/app/language/argument-repair/index.html' },
    'Inspect evidence and repair an argument'));
  if (n.id === 'lang.5.philology') page.append(el('a', { class: 'btn ghost', href: '/app/language/stemma/index.html' },
    'Compare manuscript families'));
  if (n.id === 'lang.5.narratology') page.append(el('a', { class: 'btn ghost', href: '/app/language/narrative-order/index.html' },
    'Retell the archive story in a different order'));
  if (n.id === 'lang.3.second-language') page.append(el('a', { class: 'btn ghost', href: '/app/language/french-phrase-practice/index.html' },
    'Practise French phrases in conversation'));
  if (n.id === 'lang.4.creative') page.append(el('a', { class: 'btn ghost', href: '/app/language/scene-revision/index.html' },
    'Revise a scene against a writing brief'));
  if (n.id === 'lang.3.media') page.append(el('a', { class: 'btn ghost', href: '/app/language/headline-editor/index.html' },
    'Edit a headline using counts and rates'));
  if (n.id === 'rad.5.adrenal') page.append(el('a', { class: 'btn ghost', href: '/app/anatomy/kidney-adrenal-s0028/index.html' },
    'Inspect kidneys and adrenal glands on CT and in 3D'));
  if (n.id === 'rad.4.kidney') page.append(el('a', { class: 'btn ghost', href: '/app/anatomy/cptac-renal-contours/index.html' },
    'Inspect renal lesion CT and original contours'));
  if (n.id === 'rad.5.pancreas-tumour') page.append(el('a', { class: 'btn ghost', href: '/app/anatomy/msd-pancreas/index.html' },
    'Inspect a pancreatic mass on CT and in 3D'));
  const biliaryAtlas = renderBiliaryAtlasStudy(n.id);
  if (biliaryAtlas) page.append(biliaryAtlas);
  const liverStudy = renderLiverRegionStudy(n.id);
  if (liverStudy) page.append(liverStudy);
  const aneurysmCta = renderAneurysmCtaStudy(n.id);
  if (aneurysmCta) page.append(aneurysmCta);
  const duralAtlas = renderDuralVenousAtlas(n.id);
  if (duralAtlas) page.append(duralAtlas);
  if (['rad.5.intracranial-haemorrhage', 'ra.intracranial-haemorrhage'].includes(n.id)) {
    page.append(el('a', {class: 'btn ghost', href: '/app/anatomy/venat/index.html?from=' + encodeURIComponent(n.id)},
      'Explore population venous anatomy in 3D'));
  }
  if (n.id === 'rad.4.liver') page.append(el('a', { class: 'btn ghost', href: '/app/anatomy/liver-s0028/index.html' },
    'Inspect liver CT in three planes'));
  if (n.id === 'math.2.data') page.append(el('a', { class: 'btn ghost', href: '/app/math/bar-scales/index.html' },
    'Compare the same scores on two scales'));
  if (n.id === 'lang.1.dictionary') page.append(el('a', { class: 'btn ghost', href: '/app/language/dictionary/index.html' },
    'Play the guide-word hunt'));
  if (n.id === 'phys.4.experiment') page.append(el('a', { class: 'btn ghost', href: '/app/physics/lab-comparison/index.html' },
    'Compare two laboratory measurements'));
  if (n.id === 'rad.5.brain-tumour') page.append(glioblastomaCaseViewer());
  const lessonMedia = renderLessonMedia(n.lesson_media);
  if (lessonMedia) {
    if (n.domain === 'radiology' || n.strand === 'music') lessonMedia.setAttribute('tabindex', '-1');
    page.append(sectionLabel(n.domain === 'radiology' ? 'Visual reference' : (S.stage <= 1 ? 'Try it' : 'Explore the idea')), lessonMedia);
  }

  const young = S.stage <= 1;
  page.append(sectionLabel(radiologyReference ? 'Supplementary Wikipedia reading' : (young ? 'Look and see' : 'Read')));
  const cards = el('div', { class: 'grid auto' });
  n.article_cards.forEach(a => {
    const c = el('div', { class: 'card lesson-card' });
    const openA = btn({ class: 'unstyled card-open', onclick: () => go('reader', { title: a.title, node: nodeId }) });
    if (a.thumb) c.append(el('img', { src: '/api/image?url=' + encodeURIComponent(a.thumb), alt: a.title,
      style: 'width:100%;height:' + (young ? '160px' : '120px') + ';object-fit:cover;border-radius:6px;margin-bottom:8px',
      loading: 'lazy', onerror: function () { this.style.display = 'none'; } }));
    c.append(el('h3', { style: 'font-size:' + (young ? '19px' : '17px') + ';margin:0 0 6px' }, openA));
    openA.append(a.title);
    // Young readers get a short, spoken invitation rather than a dense blurb.
    if (young) c.append(el('p', { class: 'muted' }, 'Tap to see the pictures and hear about it.'));
    else c.append(el('p', { class: 'muted' }, (a.summary || 'Open to read.').slice(0, 150) + '…'));
    cards.append(c);
  });
  page.append(cards);

  if (n.opens_chapter) {
    page.append(el('p', { class: 'muted', style: 'margin-top:14px;color:var(--gold-ink)' },
      glyph('story', 15), ' Proving this opens “' + n.opens_chapter.title + '” — chapter ' + n.opens_chapter.number + ' of your story.'));
  }
  const canAssess = n.unlocked || n.mastered;
  // Why the quiz is dead used to live in a native `title=` on a *disabled*
  // button — which most browsers refuse to show at all, and no touch device
  // has ever shown. The only explanation the reader could get was one they
  // could not get. It is a sentence on the page now, in the book's hand.
  const actions = el('div', { style: 'display:flex;gap:12px;flex-wrap:wrap;margin-top:26px' },
    btn({ class: 'btn gold', disabled: canAssess ? null : '',
      onclick: canAssess ? () => startQuiz(nodeId) : null }, glyph('quill', 16), ' Take the quiz'),
    n.practice ? btn({ class: 'btn', disabled: canAssess ? null : '',
      onclick: canAssess ? () => startPractice(nodeId, n.practice, n.stage) : null }, glyph('target', 16), ' Practice') : null,
    n.articles && n.articles.length ? btn({ class: 'btn ghost', onclick: () => go('reader', { title: n.articles[0], node: nodeId }) }, glyph('story', 16), ' Start reading') : null);
  page.append(actions);
  if (!canAssess) page.append(el('p', { class: 'muted locked-why', style: 'margin-top:10px' },
    glyph('lock', 14), ' Questions wait until this lesson is open to you. You are welcome to read it meanwhile — the book will not set questions on what it has not yet taught you.'));
}

/* ---------------- Reader + tutor ---------------- */
function readerContextStillCurrent(seq, title, nodeId) {
  const route = parseHash();
  return seq === _readerContextSeq && route.view === 'reader'
    && route.arg && route.arg.title === title && route.arg.node === nodeId;
}

function openIndependentReaderNavigator(articleTitle) {
  openModal({ label: 'Reading: ' + articleTitle, dismissable: true, build: (modal, close) => {
    modal.classList.add('lesson-nav-panel');
    modal.append(el('div', { class: 'lesson-nav-heading' },
      el('div', { class: 'lesson-nav-kicker' }, glyph('story', 18), ' Independent reading'),
      el('h2', {}, articleTitle),
      el('p', {}, 'This article was opened outside a curriculum lesson, so it has no attached module or lesson.')));
    modal.append(el('div', { class: 'lesson-nav-current' },
      btn({ class: 'btn gold', onclick: () => { close(); go('atlas'); } },
        glyph('atlas', 16), ' Open the Atlas'),
      btn({ class: 'btn ghost', onclick: () => { close(); go('library-search'); } },
        glyph('lookup', 16), ' Look up another topic')));
  } });
}

function showIndependentReaderContext(articleTitle) {
  const slot = $('#reader-context-slot');
  if (!slot) return;
  slot.hidden = false;
  slot.removeAttribute('aria-busy');
  slot.replaceChildren(btn({ class: 'reader-context-toggle', 'aria-haspopup': 'dialog',
    'aria-label': 'Open reading navigation. Independent reading: ' + articleTitle,
    onclick: () => openIndependentReaderNavigator(articleTitle) },
    el('span', { class: 'reader-context-icon', 'aria-hidden': 'true' }, glyph('story', 18)),
    el('span', { class: 'reader-context-copy' },
      el('span', { class: 'reader-context-meta' }, 'Independent reading'),
      el('strong', {}, articleTitle),
      el('span', { class: 'reader-context-reading' }, 'No lesson attached')),
    el('span', { class: 'reader-context-open', 'aria-hidden': 'true' }, 'Open')));
}

// How long an article was actually open, sent when the reader leaves it.
//
// `reading_log.seconds` has been in the schema from the start and nothing ever
// filled it, so the roadmap's "measured instructional rate" was reading a
// column of zeroes and reporting the model back as though it were the reader's
// own number. This is the one end of that wire that was missing.
//
// Sent on leaving the article, on tab-hide, and on unload — a reader who
// closes the laptop mid-article should still have the time counted. The server
// takes the longest sitting rather than a sum, so re-sends are harmless.
let readingClock = null;

function startReadingClock(title) {
  stopReadingClock();
  readingClock = { title: title, at: Date.now(), sent: 0, paused: 0 };
}

// Pause without forgetting the title, so returning to the tab resumes the
// count. The first version nulled the clock on tab-hide and called
// undercounting "the safe direction" — it is the opposite: fewer minutes read
// as a faster reader, and a faster reader is handed a shorter plan.
// `why` says who paused it. A paper's pause is only undone by the paper
// closing; tab-hide's pause is only undone by the tab returning. The first
// version had one flag, so switching tabs during a quiz un-paused it and the
// paper was billed as reading — and nothing at all resumed it after a paper
// closed, so every minute read after a quiz went uncounted until the next
// tab switch.
function pauseReadingClock(why = 'hidden') {
  const clock = readingClock;
  if (!clock) return;
  if (!clock.paused) { flushReadingClock(clock); clock.paused = Date.now(); }
  clock.holds = clock.holds || {};
  clock.holds[why] = true;
}

function resumeReadingClock(why = 'hidden') {
  const clock = readingClock;
  if (!clock || !clock.paused) return;
  if (clock.holds) delete clock.holds[why];
  if (clock.holds && Object.keys(clock.holds).length) return;   // still held
  // Paused time is not reading time: shift the start forward by the pause.
  clock.at += Date.now() - clock.paused;
  clock.paused = 0;
}

function flushReadingClock(clock) {
  const end = clock.paused || Date.now();
  const seconds = Math.round((end - clock.at) / 1000);
  // Below the server's own floor there is nothing to report; re-sending a
  // figure no bigger than the last is just noise on the wire.
  if (seconds >= 20 && seconds > clock.sent) {
    clock.sent = seconds;
    const body = JSON.stringify({ title: clock.title, seconds: seconds });
    // `keepalive` so the send on tab-close is allowed to outlive the page; a
    // plain fetch from pagehide is cancelled with the document.
    fetch('/api/reading/time', { method: 'POST', keepalive: true,
      headers: { 'Content-Type': 'application/json' }, body: body })
      .catch(() => {});   // a lost duration must never interrupt reading
  }
}

function stopReadingClock() {
  const clock = readingClock;
  if (!clock) return;
  flushReadingClock(clock);
  readingClock = null;
}

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') pauseReadingClock();
  else resumeReadingClock();
});
window.addEventListener('pagehide', stopReadingClock);
// A page restored from the back/forward cache comes back with its clock
// already stopped; if an article is showing, start it again.
window.addEventListener('pageshow', e => {
  if (e.persisted && S.view === 'reader' && S.title) startReadingClock(S.title);
});

function prepareReaderContext(title, nodeId) {
  const slot = $('#reader-context-slot');
  if (!slot) return;
  if (!nodeId) {
    showIndependentReaderContext(title);
    return;
  }
  slot.hidden = false;
  slot.setAttribute('aria-busy', 'true');
  slot.replaceChildren(btn({ class: 'reader-context-toggle is-loading', disabled: '',
    'aria-label': 'Finding the lesson for ' + title },
    el('span', { class: 'reader-context-icon', 'aria-hidden': 'true' }, glyph('path', 18)),
    el('span', { class: 'reader-context-copy' },
      el('span', { class: 'reader-context-meta' }, 'Finding lesson…'),
      el('strong', {}, title),
      el('span', { class: 'reader-context-reading' }, 'Reading: ' + title))));
}

function lessonNavigationState(lesson) {
  if (lesson.mastered) return 'Mastered';
  if (lesson.unlocked) return 'Open';
  return 'Locked · reading available';
}

function openLessonNavigator(data, articleTitle) {
  const current = data.current;
  const domain = data.domain;
  const lessons = data.lessons || [];
  openModal({ label: 'Lesson navigation: ' + domain.name + ', ' + stageLabel(current.stage, current.stage_name) + ', ' + current.title,
    dismissable: true, build: (modal, close) => {
      modal.classList.add('wide', 'lesson-nav-panel');
      modal.append(el('div', { class: 'lesson-nav-heading' },
        el('div', { class: 'lesson-nav-kicker' }, domainMark(domain, 18), ' ', domain.name + ' · ' + (current.section || stageLabel(current.stage, current.stage_name))),
        el('h2', {}, current.title),
        current.goal ? el('p', {}, current.goal) : null));

      const currentActions = el('div', { class: 'lesson-nav-current' },
        btn({ class: 'btn gold', onclick: () => { close(); go('node', current.id); } },
          glyph('story', 16), ' Open lesson overview'));
      const here = lessons.findIndex(lesson => lesson.id === current.id);
      const previous = here > 0 ? lessons[here - 1] : null;
      const next = here >= 0 && here + 1 < lessons.length ? lessons[here + 1] : null;
      if (previous) currentActions.append(btn({ class: 'btn ghost small',
        'aria-label': 'Previous lesson: ' + previous.title + ' — ' + lessonNavigationState(previous),
        onclick: () => { close(); go('node', previous.id); } }, backward(previous.title)));
      if (next) currentActions.append(btn({ class: 'btn ghost small',
        'aria-label': 'Next lesson: ' + next.title + ' — ' + lessonNavigationState(next),
        onclick: () => { close(); go('node', next.id); } }, onward(next.title)));
      modal.append(currentActions);

      const reading = el('section', { class: 'lesson-nav-readings', 'aria-labelledby': 'lesson-readings-title' },
        el('h3', { id: 'lesson-readings-title' }, 'Readings in ' + current.title));
      const readingLinks = el('div', { class: 'lesson-nav-reading-links' });
      (current.articles || []).forEach(title => {
        const active = title === articleTitle;
        readingLinks.append(el('a', { class: 'lesson-nav-reading' + (active ? ' is-current' : ''),
          href: hashFor('reader', { title, node: current.id }),
          'aria-current': active ? 'page' : null,
          onclick: e => { e.preventDefault(); close(); if (!active) go('reader', { title, node: current.id }); } },
          el('span', {}, title), active ? el('small', {}, 'Now reading') : null));
      });
      if (!(current.articles || []).includes(articleTitle)) {
        readingLinks.prepend(el('div', { class: 'lesson-nav-detour' },
          el('span', {}, articleTitle), el('small', {}, 'Linked reading · still in ' + current.title)));
      }
      reading.append(readingLinks);
      modal.append(reading);

      const lessonNav = el('nav', { class: 'lesson-nav-groups',
        'aria-label': 'Lessons in ' + domain.name });
      const groups = new Map();
      lessons.forEach(lesson => {
        const key = lesson.section || stageLabel(lesson.stage, lesson.stage_name);
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(lesson);
      });
      groups.forEach((items, label) => {
        const group = el('section', { class: 'lesson-nav-group' }, el('h3', {}, label));
        const list = el('div', { class: 'lesson-nav-list' });
        items.forEach(lesson => {
          const active = lesson.id === current.id;
          const state = lessonNavigationState(lesson);
          const locked = !lesson.unlocked && !lesson.mastered;
          list.append(el('a', { class: 'lesson-nav-item' + (active ? ' is-current' : '') + (locked ? ' is-locked' : ''),
            href: hashFor('node', lesson.id), 'aria-current': active ? 'location' : null,
            'aria-label': lesson.title + ' — ' + state,
            onclick: e => { e.preventDefault(); close(); go('node', lesson.id); } },
            el('span', {}, lesson.title), el('small', {}, state)));
        });
        group.append(list); lessonNav.append(group);
      });
      modal.append(lessonNav);
    } });
}

function showReaderContext(data, articleTitle) {
  const slot = $('#reader-context-slot');
  if (!slot) return;
  const current = data.current;
  const domain = data.domain;
  const scope = domain.name + ' · ' + (current.section || stageLabel(current.stage, current.stage_name));
  slot.hidden = false;
  slot.removeAttribute('aria-busy');
  slot.replaceChildren(btn({ class: 'reader-context-toggle', 'aria-haspopup': 'dialog',
    'aria-label': 'Open lesson navigation: ' + scope + ', ' + current.title + '. Reading ' + articleTitle,
    onclick: () => openLessonNavigator(data, articleTitle) },
    el('span', { class: 'reader-context-icon', 'aria-hidden': 'true' }, glyph('path', 18)),
    el('span', { class: 'reader-context-copy' },
      el('span', { class: 'reader-context-meta' }, scope),
      el('strong', {}, current.title),
      el('span', { class: 'reader-context-reading' }, 'Reading: ' + articleTitle)),
    el('span', { class: 'reader-context-open', 'aria-hidden': 'true' }, 'Open')));
}

async function renderReader(page, arg) {
  const title = typeof arg === 'string' ? arg : arg.title;
  const nodeId = typeof arg === 'object' ? arg.node : null;
  const contextSeq = _readerContextSeq;
  // Claim the scroll memory for this article before the first scroll event can
  // fire, or the outgoing article's remembered place is overwritten with this
  // one's — which is precisely the case the memory exists to serve.
  S.readerTitle = title;
  // And READ the remembered place in the same breath, because claiming the
  // title is only half the job. renderRoute has just emptied #page, so the
  // document has collapsed to a toolbar, a skeleton and the tutor panel; the
  // browser clamps the scroll offset to whatever that short page allows and
  // fires a scroll event for it — after this function has returned to its
  // first await, and therefore against THIS article's slot. Reading the value
  // after the fetch read that clamp back: a never-visited article opened 533px
  // down its own page, and returning to one genuinely remembered at 1212 landed
  // at 533 and overwrote the 1212 with it. Measured in the browser, both.
  // Captured here, nothing between the claim and the read can fire.
  const wantScroll = readerScroll.get(title) || 0;
  // "Check yourself" stood here for articles with no curriculum node. It was
  // machine-made cloze over raw article prose, hand-audited at 55% defective,
  // and is withdrawn: the book does not ask questions no person wrote. Read
  // aloud and the tutor already cover "check what I just read".
  const bar = el('div', { class: 'reader-toolbar' },
    btn({ class: 'btn ghost small', onclick: () => history.length > 1 ? history.back() : go(nodeId ? 'node' : 'today', nodeId) }, backward('Back')),
    nodeId ? btn({ class: 'btn gold small', onclick: () => startQuiz(nodeId) }, glyph('quill', 14), ' Quiz me on this') : null,
    readAloudControls());
  page.append(bar);
  const layout = el('div', { id: 'reader-layout' });
  const art = el('article', { id: 'article', tabindex: '-1' }); art.append(skeleton(7, title));
  layout.append(art, buildTutor(title));
  page.append(layout);
  prepareReaderContext(title, nodeId);
  startReadingClock(title);
  const articlePromise = api.get('/api/article?title=' + encodeURIComponent(title));
  if (nodeId) {
    api.get('/api/curriculum/node/' + encodeURIComponent(nodeId) + '/navigation')
      .then(context => {
        if (readerContextStillCurrent(contextSeq, title, nodeId)) showReaderContext(context, title);
      })
      .catch(error => {
        // The article remains a complete reading surface if orientation fails;
        // keep its title visible in the spine and make the degraded state
        // explicit instead of silently removing the control.
        if (!readerContextStillCurrent(contextSeq, title, nodeId)) return;
        console.warn('[primer] lesson navigation unavailable:', error);
        const slot = $('#reader-context-slot');
        if (!slot) return;
        slot.removeAttribute('aria-busy');
        slot.replaceChildren(el('div', { class: 'reader-context-unavailable' },
          el('span', {}, 'Lesson navigation unavailable'), el('strong', {}, 'Reading: ' + title)));
      });
  }
  try {
    const a = await articlePromise;
    art.innerHTML = '<h1>' + esc(a.title) + '</h1>' + a.rendered;
    art.querySelectorAll('a.primer-wikilink').forEach(link => {
      const t0 = link.getAttribute('data-primer-title');
      if (t0) link.setAttribute('href', hashFor('reader', { title: t0, node: nodeId }));
      const goLink = e => { e.preventDefault(); const t = link.getAttribute('data-primer-title'); if (t) go('reader', { title: t, node: nodeId }); };
      link.addEventListener('click', goLink);
      // No keydown handler, deliberately. `link` is a real <a href> (set just
      // above), so Enter already fires a native click and lands in goLink. The
      // handler that used to live here also caught Space and called
      // preventDefault, which is the one key an anchor must NOT swallow: Space
      // scrolls the page. A keyboard reader who tabbed to any link in an
      // article — and a long article has hundreds — lost the ability to page
      // down, and instead navigated away to that link's subject. The picture
      // handler below already documents exactly this rule for its own anchors.
    });
    // Doors out of the book, marked and asked about. render.py used to give
    // these target="_blank", so a long article carried several hundred silent
    // exits: one tap and the reader was in a raw browser tab, outside the
    // book's typography, outside its offline guarantee, with nothing saying
    // where they had gone or how to come back. The link still works — these
    // are sources, and they are worth reaching — but the book says where it
    // leads and waits to be told to go.
    wireOutsideLinks(art);
    attachPictureHandlers(art);
    // Where the page came from, said as a book says it. "(live)" is a word
    // about wires; "copied in from Wikipedia as you turned to it" is the same
    // fact, keeps the attribution Wikipedia is owed, and is a sentence.
    const badge = a.source === 'zim' ? 'from your shelf' : a.source === 'cache' ? 'from your library' : 'copied in from Wikipedia as you turned to it';
    // .reader-source: the book's own footnote about where the page came from,
    // not a sentence of the article. articleBlocks skips it, so read-aloud does
    // not end a twenty-minute reading with "from your shelf".
    art.append(el('p', { class: 'muted reader-source', style: 'margin-top:30px;border-top:1px solid var(--rule);padding-top:10px' }, glyph('spark', 12), ' ' + badge + (a.simple ? ' · Simple English' : '')));
    // Back to where the eye was, once the article has been laid out. This is
    // safe to do in a single frame because fix_img stamps an intrinsic width
    // and height on every image (render.py), so nothing reflows underneath the
    // reader afterwards. `wantScroll` was read at the top of this function, not
    // here — see the note there; by now the slot holds a layout artefact rather
    // than a place anybody read to. A first visit wants 0, which is the right
    // answer: the top of an article nobody has opened before.
    const want = wantScroll;
    requestAnimationFrame(() => {
      const max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
      window.scrollTo(0, Math.min(want, max));
    });
  } catch (e) { art.innerHTML = ''; art.append(errCard(e, () => renderRoute())); }
}
/* ---------------- articleBlocks(): what the article actually says ----------------
   SHARED HELPER. Written here for read-aloud; its second caller is the tutor's
   section-grounding, which has to agree with read-aloud about what "the
   article" is or the panel answers about text the reader was never shown.

   CONTRACT
     articleBlocks(root)  ->  [{ el: Element, text: string }, ...]

       root    optional Element to read. Defaults to #article; if that is not
               on the page the result is [] — never null, never a throw.
       order   document order.
       el      the live element, so a caller may mark it (read-aloud toggles
               .reading-now on it), measure it against the viewport, or scroll
               to it.
       text    its innerText: whitespace collapsed, citation markers removed,
               trimmed. Never the empty string — empty blocks are dropped, so
               `.length` is a true count of how much there is to read.

   WHAT COUNTS AS A BLOCK — h1, h2, h3, p, li: the tags render.py's allowlist
   leaves running prose in. h1 is the article's own title, which is the right
   first thing to say aloud.

   WHAT IS DROPPED, and why each one earns its place:
     - innerText, never textContent. textContent ignores CSS, which is why the
       old read-aloud spoke everything the rules at styles.css:490 hide.
     - offsetParent === null: anything not rendered at all, the inside of a
       folded navbox included.
     - Navigation dressed as prose — the infobox, the topic sidebar, the footer
       navboxes, the contents list. This is the ninety seconds of the Classical
       mechanics sidebar that used to come before the first sentence.
     - Banners addressed to editors rather than readers: "History of art" opened
       by announcing "This article may be too long to read and navigate
       comfortably".
     - Citation apparatus: the reference list, and the [17] markers inside a
       sentence, which are read out as bare numbers mid-clause.
     - Tables. _wrap_tables puts every one inside .table-scroll, and a table
       read as a flat stream of cells is noise to both callers.
     - A block containing another block (li > p, nested lists) is kept whole and
       its descendants dropped, so no sentence is delivered twice. */
const ARTICLE_BLOCK_TAGS = 'h1, h2, h3, p, li';
const ARTICLE_SKIP = [
  '.navbar', '.mw-editsection', '.mw-empty-elt', '.mw-jump-link',
  '.infobox', '.sidebar', '.vertical-navbox', '.navbox', '.toc', '#toc', '.gallery',
  '.ambox', '.mbox', '.ombox', '.tmbox', '.metadata', '.noprint', '.hatnote',
  '.reflist', '.refbegin', '.mw-references-columns', '.citation-comment', 'ol.references',
  'table', '.table-scroll', 'details.primer-navbox',
  '.reader-source',   // the book's own "from your shelf" footer, not the article
].join(',');
const CITATION_MARK = /\[\s*(?:\d+|[a-z]|note \d+|citation needed|edit|clarify|who\?|when\?)\s*\]/gi;
function articleBlocks(root) {
  const host = root || $('#article');
  if (!host) return [];
  const out = [];
  let kept = null;   // candidates arrive in document order, so an ancestor is
                     // always the most recently kept element
  host.querySelectorAll(ARTICLE_BLOCK_TAGS).forEach(e => {
    if (kept && kept.contains(e)) return;
    if (e.closest(ARTICLE_SKIP)) return;
    if (e.offsetParent === null) return;
    const text = String(e.innerText || '').replace(CITATION_MARK, '').replace(/\s+/g, ' ').trim();
    if (!text) return;
    kept = e;
    out.push({ el: e, text: text });
  });
  return out;
}

/* Blocks in, utterances out: about SPEAK_CHUNK characters each, never cut
   mid-sentence, each carrying the elements it is reading so the page can mark
   them. Short blocks merge so a bulleted list is not forty separate utterances
   with a pause between each. */
function speechChunks(blocks) {
  const out = [];
  let cur = null;
  const flush = () => { if (cur) out.push(cur); cur = null; };
  for (const b of blocks) {
    const pieces = splitForSpeech(b.text);
    if (!pieces.length) continue;
    if (pieces.length > 1) {   // one block longer than a chunk, split on its own
      flush();
      pieces.forEach(t => out.push({ text: t, els: [b.el] }));
      continue;
    }
    const t = pieces[0];
    if (cur && cur.text.length + 2 + t.length <= SPEAK_CHUNK) {
      // A heading runs straight into the paragraph beneath it unless the join
      // closes the clause: "Early life. In 1879…", not "Early life In 1879…".
      cur.text += (/[.!?…:;,]$/.test(cur.text) ? ' ' : '. ') + t;
      cur.els.push(b.el);
    } else { flush(); cur = { text: t, els: [b.el] }; }
  }
  flush();
  return out;
}

/* ---------------- read-aloud that reads the article ----------------
   What this was: speakText($('#article').textContent.slice(0, 3500)) —
   truncated once here and again inside the utterance. textContent ignores CSS,
   so the book read every maintenance banner, every navbox and the whole topic
   sidebar before reaching the first sentence, then stopped mid-clause at
   character 3,500 (about 5% of a real article) with no way to resume.

   For a reader at stage 0-1 this control is not a convenience, it is the only
   route into the page, so it is now a transport rather than a fire-and-forget
   button: articleBlocks decides what the article says, the queue in `speech`
   chains it to the end, the block being read is marked so a finger can follow
   it down the page, and the row carries Pause/Resume and Stop (WCAG 1.4.2 — a
   twenty-minute read must be stoppable without leaving the page). */
function inViewport(e) {
  const r = e.getBoundingClientRect();
  return r.bottom > 0 && r.top < (window.innerHeight || document.documentElement.clientHeight);
}
function readAloudControls() {
  const reduce = reducedMotion;
  // Mounted empty and written into later: a live region that arrives with its
  // text already inside it is announced unreliably, or not at all.
  const status = el('span', { class: 'read-status', role: 'status', 'aria-live': 'polite' });
  const play = btn({ class: 'btn small' });
  const stop = btn({ class: 'btn ghost small hidden', onclick: () => { stopSpeaking(); status.textContent = 'Stopped.'; } }, 'Stop');
  let reading = false, paused = false;
  let follow = true, autoScrollUntil = 0, onScroll = null, here = null;

  function label(...kids) { play.replaceChildren(...kids.filter(k => k != null)); }
  function setIdle(msg) {
    reading = false; paused = false;
    label(glyph('speak', 16), ' Read aloud');
    stop.classList.add('hidden');
    // Stop is about to vanish from under whoever pressed it; hiding a focused
    // element drops focus to <body>, which on this page is the top of an
    // eight-thousand-word article.
    if (document.activeElement === stop) play.focus();
    if (onScroll) { window.removeEventListener('scroll', onScroll); onScroll = null; }
    here = null;
    status.textContent = msg || '';
  }
  function unmark() { document.querySelectorAll('#article .reading-now').forEach(e => e.classList.remove('reading-now')); }

  function begin() {
    const blocks = articleBlocks();
    if (!blocks.length) { status.textContent = 'There is nothing to read on this page yet.'; return; }
    // Start where the reader is looking rather than at the title. They may have
    // scrolled to a section, or been put back at their remembered place by the
    // scroll memory — either way, jumping to the top of an eight-thousand-word
    // article to begin reading is not what the button was pressed for.
    let from = 0;
    if (docScrollTop() > 40) {
      const at = blocks.findIndex(b => b.el.getBoundingClientRect().bottom > 0);
      if (at > 0) from = at;
    }
    const parts = speechChunks(blocks.slice(from));
    follow = true; here = null;
    speakParts(parts.map(c => c.text), {
      onChunk: k => {
        unmark();
        parts[k].els.forEach(e => e.classList.add('reading-now'));
        here = parts[k].els[0];
        if (follow && here) {
          // Our own smooth scroll fires scroll events for the better part of a
          // second; without this window every read would decide on its first
          // chunk that the reader had taken the page.
          autoScrollUntil = Date.now() + (reduce() ? 150 : 900);
          try { here.scrollIntoView({ behavior: reduce() ? 'auto' : 'smooth', block: 'center' }); }
          catch (e) { here.scrollIntoView(); }
        }
      },
      onEnd: () => { unmark(); setIdle('Finished reading.'); },
    });
    // Registered after speakParts, which cleared the previous read's marks and
    // with them any restorer left over from it.
    _voiceRestore = () => { unmark(); setIdle(''); };
    reading = true; paused = false;
    label('Pause');
    stop.classList.remove('hidden');
    status.textContent = 'Reading aloud.';
    onScroll = () => {
      if (Date.now() < autoScrollUntil) return;
      // The reader has taken the page: stop dragging it out from under them.
      // And if they scroll back to where the voice is, they have asked to be
      // followed again.
      follow = !!(here && inViewport(here));
    };
    window.addEventListener('scroll', onScroll, { passive: true });
  }
  play.addEventListener('click', () => {
    if (!reading) { begin(); return; }
    try {
      if (paused) { speechSynthesis.resume(); paused = false; label('Pause'); status.textContent = 'Reading aloud.'; }
      else { speechSynthesis.pause(); paused = true; label('Resume'); status.textContent = 'Paused.'; }
    } catch (e) { stopSpeaking(); }
  });
  setIdle('');
  return el('span', { class: 'read-aloud' }, play, stop, status);
}

/* ---------------- the picture is not a trap ----------------
   render.py rewrites every link it cannot resolve to an article — File:,
   Category:, Special:, citation anchors, and the wrapper around very nearly
   every image — into a live `<a href="#">` with no handler at all (see its
   _SanitizedTagPass). Touching one emptied the hash, which parseHash resolves
   to `today`, which wipes the page. So the most instinctive gesture on the
   reading page deleted the page: `History of art` alone carries 470 such
   anchors, 316 of them wrapped around its pictures.

   For a pre-reader the images ARE the article, so the gesture is not a misfire
   to be swallowed — it is the reader asking for the picture. One delegated
   listener catches it and answers with the picture at full size and its
   caption read aloud. The a.primer-wikilink handlers are left exactly as they
   are; this runs behind them. */
function pictureCaptionElement(img) {
  const owner = img.closest('figure, .thumb, .thumbinner, .gallerybox');
  // A gallery or compound figure can contain unrelated pictures. A shared
  // caption must not become the individual description of each one.
  return owner && owner.querySelectorAll('img').length === 1
    ? owner.querySelector('figcaption, .thumbcaption') : null;
}

function pictureCaptionText(caption) {
  if (!caption) return '';
  if (caption.closest('.rad-image-example, .rad-structure-atlas')) {
    return Array.from(caption.children).map(part => part.textContent.trim())
      .filter(Boolean).join('\n');
  }
  // Figure labels, type badges and credits are separate visual blocks.
  // innerText preserves their spacing when the same copy is read aloud.
  return (caption.innerText || caption.textContent || '').trim();
}

const pictureHandlerHosts = new WeakSet();

function attachPictureHandlers(art, {
  openPicture = openLightbox, createElement = el, baseURL = location.href,
} = {}) {
  // A "dead" anchor is one that goes nowhere: no href, or a bare fragment.
  // Real external links (render.py keeps those, with target=_blank) are none
  // of our business and must keep working.
  const dead = a => {
    if (a.classList.contains('primer-wikilink')) return false;
    const href = a.getAttribute('href') || '';
    return !href || href.startsWith('#');
  };
  const pictureIn = (target, a) =>
    (target && target.tagName === 'IMG') ? target : (a ? a.querySelector('img') : null);
  // Dynamic reporting steps replace figures repeatedly. Bind host delegation
  // once, and let the closest picture host own the event instead of opening
  // another dialog through an outer gallery or reader host.
  if (!pictureHandlerHosts.has(art)) {
    pictureHandlerHosts.add(art);
    art.addEventListener('click', e => {
      const a = e.target.closest ? e.target.closest('a') : null;
      if (a && !dead(a)) return;
      const img = pictureIn(e.target, a);
      if (a) e.preventDefault();          // the ejection, stopped
      if (img) { e.stopPropagation(); openPicture(img, a || img); }
    });
    art.addEventListener('keydown', e => {
      if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
      const a = e.target.closest ? e.target.closest('a') : null;
      if (a && !dead(a)) return;
      // Enter on an anchor already fires a click, so answering it here as well
      // would open the picture twice. Space on an anchor scrolls instead of
      // activating, and a bare <img> answers to neither key on its own, so both
      // are needed everywhere except that one case.
      if (a && a.hasAttribute('href') && e.key === 'Enter') return;
      const img = pictureIn(e.target, a);
      if (!img) return;
      e.preventDefault();
      e.stopPropagation();
      openPicture(img, a || img);
    });
  }
  // A picture with no anchor around it is not a trap, but a five-year-old will
  // touch it just the same — and an <img> is not focusable, so without this it
  // would be reachable by finger and by nothing else.
  art.querySelectorAll('img').forEach(im => {
    if (im.dataset.pictureHandled) return;
    im.dataset.pictureHandled = '1';
    const originalSource = im.getAttribute('src') || '';
    const sourceKey = source => { try { return new URL(source, baseURL).href; } catch (_) { return source; } };
    const alternatives = [im.dataset.fullSrc,
      ...(im.getAttribute('srcset') || '').split(',').map(part => part.trim().split(/\s+/)[0]), originalSource]
      .filter(Boolean);
    const attempted = new Set();
    let note = null, hiddenWrapper = null;
    const loaded = () => {
      if (!im.naturalWidth) return;
      delete im.dataset.failureHandled;
      if (hiddenWrapper) { hiddenWrapper.hidden = false; hiddenWrapper.style.display = ''; }
      const frame = im.closest('.rad-image-frame');
      if (frame) frame.classList.remove('has-image-error');
      if (note) { note.remove(); note = null; }
    };
    const failed = () => {
      if (im.dataset.failureHandled) return;
      // A responsive asset can recover from its other authored resolution.
      // Try each existing source once, without inventing an image or looping.
      attempted.add(sourceKey(im.currentSrc || im.getAttribute('src') || ''));
      const next = alternatives.find(source => !attempted.has(sourceKey(source)));
      if (next) {
        attempted.add(sourceKey(next));
        im.removeAttribute('srcset');
        im.setAttribute('src', next);
        return;
      }
      im.dataset.failureHandled = '1';
      const caption = pictureCaptionElement(im);
      const captionText = pictureCaptionText(caption);
      const altText = (im.getAttribute('alt') || '').trim();
      const words = captionText || altText;
      const anchor = im.closest('a');
      const wrapper = anchor && anchor.querySelectorAll('img').length === 1
        && !anchor.textContent.trim() ? anchor : im;
      hiddenWrapper = wrapper;
      wrapper.hidden = true;
      // Author CSS gives figure images display:block, which overrides the
      // browser's default [hidden] rule. Remove a failed image's visual box
      // as well as its accessibility-tree entry, without hiding sibling media.
      wrapper.style.display = 'none';
      const frame = im.closest('.rad-image-frame');
      if (frame) frame.classList.add('has-image-error');
      // Keep the caption and a genuine recovery action, not an image-shaped
      // placeholder pretending to be content. Decorative failures leave no box.
      if (words) {
        note = createElement('span', { class: 'image-load-note' },
          createElement('span', {}, 'This image did not load. ', !captionText ? altText : ''),
          createElement('button', { type: 'button', class: 'btn ghost small', onclick: () => {
            note.remove(); note = null;
            delete im.dataset.failureHandled;
            attempted.clear();
            im.removeAttribute('srcset');
            im.setAttribute('loading', 'eager');
            im.setAttribute('src', originalSource);
          } }, 'Retry image'));
        wrapper.insertAdjacentElement('afterend', note);
      }
    };
    im.addEventListener('error', failed);
    im.addEventListener('load', loaded);
    // Detached/lazy images have not necessarily attempted a fetch yet.
    if (im.isConnected && im.currentSrc && im.complete && !im.naturalWidth) failed();
    const anchor = im.closest('a');
    if (anchor && !dead(anchor)) return;
    const opener = anchor || im;
    const caption = pictureCaptionElement(im);
    const description = (pictureCaptionText(caption) || im.getAttribute('alt') || '').trim();
    opener.setAttribute('tabindex', '0');
    opener.setAttribute('role', 'button');
    opener.setAttribute('aria-label', description ? 'Open picture: ' + description : 'Picture — open it larger');
    if (!anchor) im.classList.add('tappable');
  });
}
function openLightbox(img, opener) {
  // The caption a sighted reader can see belongs to the figure, not to the
  // <img>; alt text is the fallback, and a decorative image may carry neither.
  const capEl = pictureCaptionElement(img);
  const caption = (pictureCaptionText(capEl) || img.getAttribute('alt') || '').trim();
  // openModal restores focus to whatever held it when the dialog opened, and a
  // tap leaves that on <body> — which would strand a keyboard reader at the top
  // of an eight-thousand-word article on Escape. Give the picture focus first
  // and Escape puts them back on the picture they opened.
  if (opener && opener.focus) {
    try { opener.focus({ preventScroll: true }); } catch (e) { opener.focus(); }
  }
  openModal({
    label: caption ? 'Picture — ' + caption : 'Picture',
    onClose: () => resumeReadingClock('picture'),
    dismissable: true, dismissLabel: 'Close picture',
    build: (modal, close) => {
      pauseReadingClock('picture');
      modal.classList.add('wide');
      const box = el('div', { class: 'lightbox' });
      // Wikipedia ships most of its diagrams as black line-work marked
      // `skin-invert` and leaves the inversion to the skin. Both filter rules
      // are scoped to #article, so a diagram lifted out of the article and into
      // the overlay would go back to being black ink on the night page —
      // present, and invisible. The class travels with the picture.
      const fullSource = img.dataset.fullSrc || img.currentSrc || img.getAttribute('src') || '';
      const big = el('img', { src: fullSource,
        alt: img.getAttribute('alt') || caption || '' });
      if (img.dataset.sourceFigure === 'true') big.dataset.sourceFigure = 'true';
      if (img.dataset.paperBackground === 'white') big.dataset.paperBackground = 'white';
      const inversionSource = img.closest('.skin-invert, .skin-invert-image');
      for (const marker of ['skin-invert', 'skin-invert-image']) {
        if (inversionSource && inversionSource.classList.contains(marker)) big.classList.add(marker);
      }
      const imageScroll = el('div', { class: 'lightbox-image-scroll' }, big);
      let usedPreview = false;
      big.addEventListener('error', () => {
        const preview = img.currentSrc || img.getAttribute('src');
        if (!usedPreview && img.naturalWidth > 0 && preview && preview !== big.getAttribute('src')) {
          usedPreview = true;
          big.setAttribute('src', preview);
          box.append(el('p', { class: 'muted' }, 'Showing the loaded image; its larger version could not be loaded.'));
          return;
        }
        imageScroll.replaceChildren(el('p', {}, 'This image could not be loaded. Close this view and retry the image.'));
      });
      function syncNativeImageSize() {
        const width = big.naturalWidth ||
          (fullSource === (img.currentSrc || img.src) ? img.naturalWidth : 0) ||
          Number(img.getAttribute('width'));
        if (width > 0) {
          imageScroll.style.setProperty('--zoom-width', width + 'px');
          big.style.setProperty('--image-native-width', width + 'px');
        }
      }
      big.addEventListener('load', syncNativeImageSize);
      syncNativeImageSize();
      const canReadFullSize = Boolean(img.dataset.fullSrc);
      if (canReadFullSize) {
        const fullSizeLabel = 'Read labels at full size';
        const zoom = btn({ class: 'btn ghost small lightbox-zoom',
          'aria-pressed': 'false', onclick: () => {
            const expanded = imageScroll.classList.toggle('is-zoomed');
            zoom.setAttribute('aria-pressed', expanded ? 'true' : 'false');
            zoom.textContent = expanded ? 'Fit the whole image' : fullSizeLabel;
            if (expanded) {
              imageScroll.setAttribute('tabindex', '0');
              imageScroll.setAttribute('aria-label',
                'Full-resolution image. Scroll horizontally and vertically to explore the details.');
              requestAnimationFrame(() => {
                imageScroll.scrollLeft = Math.max(0,
                  (imageScroll.scrollWidth - imageScroll.clientWidth) / 2);
                imageScroll.focus({ preventScroll: true });
              });
            } else {
              imageScroll.removeAttribute('tabindex');
              imageScroll.removeAttribute('aria-label');
            }
          } }, fullSizeLabel);
        box.append(zoom);
      }
      box.append(imageScroll);
      if (caption) {
        box.append(el('div', { class: 'cap' },
          speakBtn(() => caption, 'Read the caption aloud'),
          el('p', {}, caption)));
      }
      box.append(btn({ class: 'btn gold', style: 'margin-top:18px', onclick: close }, 'Close the picture'));
      modal.append(box);
      // The pre-reader hears what the picture is without having to find the
      // speaker first. maybeSpeak, not speakText: a reader who turned the
      // voice off is not spoken to.
      if (caption) maybeSpeak(caption);
    }
  });
}

function buildTutor(title) {
  const log = el('div', { id: 'tutor-log', 'aria-live': 'polite', 'aria-label': 'Conversation with the book' });
  const messages = [];
  let tutorFails = 0;  // consecutive-failure count drives the escalating reassurance below
  const panel = el('section', { id: 'tutor', 'aria-label': 'Ask the Book' },
    el('div', { class: 'th' }, el('span', { class: 'mark', 'aria-hidden': 'true' }, glyph('spark', 18)), el('b', {}, 'Ask the Book'),
      el('small', {}, S.state.tutor_engine === 'claude' ? 'Your patient tutor is listening' : 'Your Socratic guide'),
      // Honest about the wire: when the Claude engine answers, questions leave
      // the device. Said once, quietly, where the reader asks them — and said
      // ITEM BY ITEM, because "nothing else leaves the book" was already not
      // quite true (the reading level travels, as the tutor's register) and
      // would become plainly false the moment the reader's name did. A
      // disclosure is a promise about a wire; it has to name what is on it, or
      // every later thing put on that wire is a promise quietly broken.
      S.state.tutor_engine === 'claude'
        ? el('div', { class: 'tutor-disclosure' }, 'Your question travels to Claude (Anthropic) to be answered, and takes with it this conversation, the title and a passage of what you are reading, your first name, and your reading level. Nothing else leaves the book — not your lessons, not your streak, not anything else it has written down about you. ',
            btn({ class: 'unstyled tutor-optout', onclick: async function () {
              // One tap keeps every question local: flips the reader setting
              // the server honors in tutor.ask(allow_remote=False).
              try {
                await api.post('/api/profile/settings', { tutor_remote_ok: false });
                S.state = await api.get('/api/state');
                toast('Done — the book will answer with its own voice from here on.');
                renderRoute();
              } catch (e) { toast('The setting could not be saved. Please try again.'); }
            } }, 'Keep answers in the book'))
        : null),
    log);
  function push(role, text, cls) {
    const wrap = el('div', { class: 'msg ' + (cls || role) }, text);
    if (role === 'book' && cls !== 'think' && S.stage <= 2) { const s = speakBtn(() => text, 'Read aloud'); s.style.cssText = 'width:28px;height:28px;font-size:13px;margin-top:6px'; wrap.append(el('div', {}, s)); }
    log.append(wrap); log.scrollTop = log.scrollHeight; return wrap;
  }
  const intro = "I'm here as you read “" + title + "”. Ask me anything — why, how, what if — and I'll help you think it through.";
  push('book', intro);
  const input = el('input', { type: 'text', 'aria-label': 'Ask the book a question', placeholder: 'Ask the book…', onkeydown: e => { if (e.key === 'Enter') send(); } });
  async function send() {
    const q = input.value.trim(); if (!q) return; input.value = '';
    push('me', q); messages.push({ role: 'user', content: q });
    const thinking = push('book', el('span', { class: 'think-dots', 'aria-label': 'The book is thinking' }, el('i', {}), el('i', {}), el('i', {})), 'book think');
    // The tutor's grounding, taken the way the book reads the page to itself.
    // This was `#article.textContent` — every string in the subtree, in DOM
    // order, with no filtering at all: navbox link lists, infobox rows, the
    // reference list, citation markers, and the book's own "from your shelf"
    // footer, all of it before the prose. `articleBlocks()` was written for
    // exactly this — its docblock names the tutor as its second caller — and it
    // drops all of that and reads rendered text rather than raw nodes. The
    // book's own voice, the default engine, was being grounded on furniture.
    //
    // And it starts where the READER is, as read-aloud does: grounding the
    // answer in the top of an eight-thousand-word article the reader scrolled
    // past ten minutes ago answers a question they did not ask.
    const _blocks = articleBlocks();
    let _from = 0;
    if (docScrollTop() > 40) {
      const at = _blocks.findIndex(b => b.el.getBoundingClientRect().bottom > 0);
      if (at > 0) _from = at;
    }
    const excerpt = _blocks.slice(_from).map(b => b.text).join(' ').slice(0, 2400);
    try {
      const r = await api.post('/api/tutor', { messages, title, excerpt });
      thinking.remove(); tutorFails = 0; push('book', r.reply); messages.push({ role: 'assistant', content: r.reply });
      maybeSpeak(r.reply);
    } catch (e) {
      thinking.remove();
      // State what failed without guessing at a network fault or promising
      // that unrelated progress was saved.
      tutorFails++;
      push('book', tutorFails < 2
        ? 'The answer could not be loaded. Please ask again.'
        : 'The tutor is still unavailable. You can continue reading and try your question again later.');
    }
  }
  panel.addEventListener('focusin', () => pauseReadingClock('tutor'));
  panel.addEventListener('focusout', e => {
    if (!panel.contains(e.relatedTarget)) resumeReadingClock('tutor');
  });
  panel.addEventListener('pointerenter', () => pauseReadingClock('tutor-pointer'));
  panel.addEventListener('pointerleave', () => resumeReadingClock('tutor-pointer'));
  panel.append(el('div', { class: 'composer' }, input, btn({ onclick: send }, 'Ask')));
  return panel;
}

/* ---------------- Practice & Quiz ---------------- */
async function startPractice(nodeId, gen, stage) {
  try {
    const cap = stage <= 1 ? 5 : 6;
    const data = await api.get(`/api/practice/${gen}?n=${cap}&level=${stage || 1}&node_id=${encodeURIComponent(nodeId || '')}`);
    runQuestions({ title: 'Practice', questions: data.questions, nodeId, kind: 'practice', stage, token: data.token || '' });
  } catch (e) { toast('The practice page would not open just now — try once more. Nothing is lost.'); }
}
async function startQuiz(nodeId) {
  const ov = spinnerOverlay('Composing your quiz…');
  try {
    // Five graded questions, plus the unmarked one to write at the end — the
    // same six on screen as before. Asking for six graded from a bank of ten
    // meant two spaced sittings shared 60% of their paper by arithmetic alone.
    const cap = 5;
    const data = await api.get('/api/quiz/' + nodeId + '?n=' + cap);
    ov.remove();
    if (!data.questions.length) {
      // Never dead-end: fall back to the node's practice generator.
      try {
        const node = await api.get('/api/curriculum/node/' + nodeId);
        if (node.practice) return startPractice(nodeId, node.practice, node.stage);
      } catch (e) {}
      toast('Nothing to quiz here yet — try reading first.');
      return;
    }
    runQuestions({ title: data.title, questions: data.questions, nodeId, kind: 'quiz', stage: data.stage, token: data.token });
  } catch (e) { ov.remove(); toast('This quiz lives beyond your shelf — the book will fetch it when you are back online.'); }
}
// Mounted empty, filled once it is in the document: a live region that arrives
// with its text already inside it is announced unreliably or not at all — the
// same fix every other status node in this file already carries.
function spinnerOverlay(msg) {
  const box = el('div', { class: 'modal', role: 'status', style: 'text-align:center' });
  const ov = el('div', { id: 'overlay' }, box);
  document.body.append(ov);
  setTimeout(() => { box.append(el('div', { class: 'spinner' }), el('p', { class: 'muted' }, msg)); }, 30);
  return ov;
}

function runQuestions({ title, questions, nodeId, kind, stage, isRetry = false, token = '' }) {
  // Time spent in a paper is not time spent reading the article beneath it.
  pauseReadingClock('paper');
  // Set by the submit handler, read by the splash and the voice: this
  // sitting was practised, not marked.
  let unscoredSitting = false;
  let sittingSubmitted = false;
  const young = (stage != null ? stage : S.stage) <= 1;
  // The paper's own clock, started when it is handed over. See the note on
  // the deck's: untrusted, non-load-bearing, and the only reason the book can
  // ever say "about four minutes" and mean this reader's four minutes.
  const startedAt = Date.now();
  let i = 0, correct = 0; const answers = [], confidences = [], oks = []; let confidence = null;
  // Items the book declines to mark — the closing reflection every paper from
  // Sapling up carries. They are answered and worth answering, but they are not
  // evidence, so they must not sit in the denominator, must not be told they are
  // wrong, and must not join the "you missed these" retry.
  const unmarkedIdx = new Set();
  // Ceremonies queue rather than collide. A stage ascension used to be fired on
  // a bare 900ms timer; with a page turn now also on offer in the same splash,
  // that timer could drop a second dialog on top of the chapter the reader had
  // just opened — and three overlapping animations is the one shape the
  // reduced-motion path cannot express either. So the ascension is HELD while
  // the reader takes the page turn, and released when they are done with it —
  // or when they close the splash having chosen not to.
  let heldAscension = null, turningPage = false, splashClosed = false;
  function releaseAscension(delay) {
    if (!heldAscension) return;
    const a = heldAscension; heldAscension = null;
    setTimeout(() => stageAscension(a), delay);
  }
  openModal({
    label: (String(title).toLowerCase().includes(String(kind).toLowerCase())
            ? title : title + ' ' + kind), dismissable: true, dismissLabel: 'Close quiz',
    build: (modal, close) => { drawQuestion(modal, close); },
    // Closing the splash without turning the page must not cost the reader the
    // promotion ceremony altogether — it is a real change to their book.
    onClose: () => { splashClosed = true; resumeReadingClock('paper');
      if (sittingSubmitted && (S.view === 'node' || S.view === 'today')) renderRoute();
      if (!turningPage) releaseAscension(300); },
  });

  function normalize(s) { return String(s).trim().toLowerCase().replace(/\s+/g, ''); }
  function nudge(card, msg, field) {
    const region = card.querySelector('.q-live');
    if (!region) return;
    region.className = 'q-live q-nudge';
    // Re-announce even when the text is identical: writing the same string is
    // no DOM change at all, so pressing Check twice was guaranteed silence.
    region.textContent = '';
    setTimeout(() => { region.textContent = msg; }, 30);
    if (field) {
      if (!region.id) region.id = 'nudge-' + Math.random().toString(36).slice(2, 8);
      field.setAttribute('aria-describedby', region.id);
      field.setAttribute('aria-invalid', 'true');
    }
  }
  // The paper ships without its answer key, so the book marks each answer.
  async function mark(q, given) {
    // A retry batch carries no server token (its paper was already redeemed
    // by the first pass's submit) — grade it locally against the answer the
    // first pass already revealed to this reader for exactly these items.
    if (!token) {
      // Exact string equality is the real rule for a choice or an ordering —
      // the reader picked one of the offered strings, so comparing strings is
      // comparing what they did. It is NOT the rule for anything they wrote.
      // The server compares numerics by value ('0.5', '.50' and '1/2' all
      // match) and marks short answers on keyword coverage at 0.6, so grading
      // a retry in the browser marked corrected answers wrong: '2' against a
      // key of '2.0', '1,000' against '1000', a good sentence against a model
      // one. The reader was told they had failed the very item they had just
      // got right, on the screen offered to them as a second chance.
      // So the retry marks what it can mark honestly, and for produced
      // answers shows the model answer with no verdict at all.
      const producible = q.kind === 'short' || q.kind === 'numeric';
      if (producible) return { ungraded: true, correct: null,
                               answer: q.answer || '', explain: q.explain || '' };
      return { correct: normalize(given) === normalize(q.answer || ''),
               answer: q.answer || '', explain: q.explain || '' };
    }
    try {
      return await api.post('/api/quiz/check', { token, id: q.id, answer: String(given) });
    } catch (e) {
      return { correct: false, answer: '', explain: q.explain || '', offline: true };
    }
  }
  function drawQuestion(modal, close) {
    const q = questions[i]; confidence = null;
    modal.innerHTML = '';
    modal.append(closeBtn(close));
    // The heading is the question's identity; sending focus here announces the
    // new question and starts the tab order at the top of it. Emptying the modal
    // while "Next →" had focus used to drop focus to <body>, so every question
    // of the commonest type cost a full re-tab from the document start.
    const progress = el('div', { class: 'q-progress', tabindex: '-1',
      role: 'heading', 'aria-level': '2' },
      (String(title).toLowerCase() === String(kind).toLowerCase()
        ? kind.toUpperCase() : kind.toUpperCase() + ' · ' + title) +
      ' — ' + (i + 1) + ' of ' + questions.length);
    modal.append(progress);
    // Only claim focus here when nothing else in the card will: the produced
    // response branches focus their own field, and two moves 20ms apart cut the
    // heading announcement in half.
    const selfFocusing = q.kind === 'short' || q.kind === 'numeric';
    if (i > 0 && !selfFocusing) setTimeout(() => progress.focus(), 20);
    const card = el('div', { class: 'q-card' });
    // Feedback goes *into* this, which is on the page before there is anything
    // to say. A live region inserted with its text already inside it is
    // announced unreliably or not at all — which made every verdict, every
    // explanation and every nudge silent to a screen reader.
    const say = el('div', { class: 'q-live', role: 'status', 'aria-live': 'polite' });
    const speakSource = () => (q.say || (q.prompt + '. ' + (q.choices ? q.choices.join(', ') : '')));
    if (S.stage <= 2 || q.say) card.append(el('div', { class: 'speak-row' }, speakBtn(speakSource, 'Read the question aloud')));
    card.append(el('div', { class: 'q-prompt' }, q.prompt));
    if (young || q.say) maybeSpeak(speakSource());

    // Optional confidence (metacognition) for older learners on quizzes.
    let confidenceRow = null;
    if (kind === 'quiz') {
      // Mutually exclusive options are a radiogroup, not a row of toggles:
      // aria-pressed buttons read as independent switches. Roving tabindex +
      // arrow keys, mirroring the onboarding breadth chooser.
      confidenceRow = el('div', { class: 'confidence', role: 'radiogroup', 'aria-label': 'How sure are you?' });
      (young ? [[[glyph('unsure', 18), ' Not sure'], 1], [[glyph('known', 18), ' I know it'], 3]]
             : [['Guess', 1], ['Unsure', 2], ['Sure', 3]]).forEach(([lab, v], k) =>
        confidenceRow.append(btn({ class: 'btn ghost small conf-opt', role: 'radio',
          'aria-checked': 'false', tabindex: k === 0 ? '0' : '-1',
          // Arrows plus Home/End, the full ARIA radiogroup pattern.
          onkeydown: e => {
            if (!['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
            e.preventDefault();
            const all = [...confidenceRow.querySelectorAll('[role=radio]')];
            const cur = all.indexOf(e.currentTarget);
            const dir = (e.key === 'ArrowDown' || e.key === 'ArrowRight') ? 1 : -1;
            const nxt = e.key === 'Home' ? all[0]
                      : e.key === 'End' ? all[all.length - 1]
                      : all[(cur + dir + all.length) % all.length];
            nxt.focus(); nxt.click();
          },
          onclick: (e) => {
            confidence = v;
            confidenceRow.querySelectorAll('[role=radio]').forEach(b => {
              b.classList.remove('picked'); b.setAttribute('aria-checked', 'false'); b.setAttribute('tabindex', '-1'); });
            // The wash alone was a colour-only cue; the class carries a written
            // mark with it so the choice reads without seeing the fill.
            e.currentTarget.classList.add('picked');
            e.currentTarget.setAttribute('aria-checked', 'true');
            e.currentTarget.setAttribute('tabindex', '0');
          } }, ...[].concat(lab), el('span', { class: 'conf-mark' }, glyph('known', 13), ' Chosen'))));
    }

    if (q.kind === 'choice') {
      const boxEl = el('div', { class: 'q-choices', role: 'group', 'aria-label': 'Answers' });
      /* Committing an answer is irreversible and expensive: pick() posts to
         /api/quiz/check, commit_answer locks the item, and a wrong one calls
         burn_item, which removes it from this node's mastery evidence for
         seven days. On a 58px chip under a five-year-old's thumb that was one
         unconfirmed touch. Below stage 2 the first tap now only *chooses* — it
         echoes the choice aloud and lights a large Check button — and the
         reader commits when they mean to. Stage 2 and up keep one-tap, which
         is the rhythm an older reader already expects. Nothing about scoring,
         the sitting token, or when the answer is graded changes: only when the
         POST happens. */
      const twoBeat = S.stage <= 1;
      let picked = null, pickedVal = null;
      const checkIt = twoBeat ? btn({ class: 'btn gold check-it', disabled: '',
        style: 'width:100%;margin-top:14px',
        onclick: () => {
          if (!picked) return;
          checkIt.disabled = true;
          // Drop the chosen mark before the verdict marks land, or the button
          // ends up wearing both "✓ Chosen" and "✗".
          picked.classList.remove('selected');
          pick(picked, pickedVal, q, boxEl, card, modal, close);
        } }, glyph('known', 18), ' Check it') : null;
      q.choices.forEach(ch => {
        const b = btn({ class: 'choice', onclick: () => {
          if (!twoBeat) { pick(b, ch, q, boxEl, card, modal, close); return; }
          // Choosing another before Check simply moves the selection.
          boxEl.querySelectorAll('.choice').forEach(x => x.classList.remove('selected'));
          b.classList.add('selected');
          picked = b; pickedVal = ch;
          checkIt.disabled = false;
          // Deliberately not aria-pressed: mutually exclusive options announce
          // as independent switches that way. The "✓ Chosen" mark rides inside
          // the button, so it travels in the accessible name, and the live
          // region says the same thing out loud for a reader who is listening.
          maybeSpeak(ch);
          tell(card, 'You chose ' + ch + '. Press “Check it” when you are ready.');
        } }, ch, el('span', { class: 'sel-mark' }, glyph('known', 13), ' Chosen'));
        b._value = ch;   // never re-read textContent
        if (q.speak_choices) {
          // The speaker sits beside the choice, not inside it: a button may not
          // contain another button, and it would garble the accessible name.
          const row = el('div', { class: 'choice-row' }, b, speakInline(ch));
          boxEl.append(row);
        } else {
          boxEl.append(b);
        }
      });
      if (confidenceRow) card.append(el('p', { class: 'muted', style: 'margin:2px 0 6px' }, 'How sure are you?'), confidenceRow);
      card.append(boxEl);
      if (checkIt) card.append(checkIt);
    } else if (q.kind === 'order') {
      /* Tap the items into sequence — a produced answer, not a recognised one.
         Dropping the last chip used to submit the whole arrangement on the
         spot: posted, locked by commit_answer, and a wrong order burned out of
         this node's mastery evidence for seven days, all without the reader
         ever saying they were done. It also left "↺ Start over" dead from the
         exact moment it could first have been useful. Arranging and committing
         are two beats now — and this restores a control the card was already
         drawing rather than inventing one. Universal, every stage: nobody
         benefits from having their last tap read as a final answer. */
      const chosen = [];
      const tray = el('div', { class: 'order-tray', role: 'group', 'aria-label': 'Tap in order' });
      const slot = el('div', { class: 'order-slot', 'aria-live': 'polite',
        'aria-label': 'Your order so far' });
      const check = btn({ class: 'btn gold', disabled: '',
        onclick: () => submitOrder(chosen, q, card, modal, close) }, 'Check');
      const startOver = btn({ class: 'btn ghost small', onclick: () => {
        chosen.length = 0; tray.querySelectorAll('button').forEach(b => b.disabled = false); redraw();
        const first = tray.querySelector('.order-chip:not(:disabled)');
        if (first) first.focus();
      } }, glyph('restart', 15), ' Start over');
      const redraw = () => {
        slot.innerHTML = '';
        chosen.forEach(v => slot.append(el('span', { class: 'order-chip placed' }, v)));
        if (!chosen.length) slot.append(el('span', { class: 'muted' }, 'Tap them in order…'));
        check.disabled = chosen.length !== q.items.length;
      };
      q.items.forEach(v => {
        const b = btn({ class: 'order-chip', onclick: () => {
          if (b.disabled) return;
          b.disabled = true; chosen.push(v); redraw();
          // Disabling the chip we just used must not dump focus to <body> —
          // and when it was the last one there is no next chip, so the place
          // to land is the control that finishes the job.
          const nxt = tray.querySelector('.order-chip:not(:disabled)');
          (nxt || check).focus();
        } }, v);
        // The one shape that asks a pre-reader to PRODUCE handed them four
        // unspoken text chips; `speak_choices` was set on every item and
        // read by nothing on this branch. Every chip gets its own speaker.
        if (q.speak_choices) {
          tray.append(el('span', { class: 'order-chip-wrap' }, b, speakBtn(() => v, 'Read this one aloud')));
        } else {
          tray.append(b);
        }
      });
      // Mount the live region first, then fill it. Calling redraw() before the
      // append meant the slot arrived in the document already containing its
      // instruction — announced once on insert, and unreliably thereafter.
      card.append(slot, tray, el('div', { class: 'order-actions' }, check, startOver));
      redraw();
    } else if (q.kind === 'short') {
      // Constructed response: the reader must produce the idea, not spot it.
      const ta = el('textarea', { rows: '4', 'aria-label': 'Your answer',
        placeholder: 'Explain it in your own words…',
        style: 'width:100%;padding:12px;font-size:17px;font-family:var(--serif);border:1px solid var(--rule);border-radius:8px;background:var(--field);color:var(--ink)' });
      if (confidenceRow) card.append(el('p', { class: 'muted', style: 'margin:2px 0 6px' }, 'How sure are you?'), confidenceRow);
      card.append(ta, btn({ class: 'btn gold', style: 'margin-top:10px', onclick: () => submitShort(ta, q, card, modal, close) }, 'Check my answer'));
      setTimeout(() => ta.focus(), 40);
    } else if (q.kind === 'tally') {
      /* Count by touching — the fourth answering gesture, and the first new
         thing the reader's hands have learned to do in the whole assessment
         path. Every object is a real <button>, so finger and keyboard reach it
         by the same route and neither needs a special case. Pressing one
         catches it; the running total goes to a live region of its own — never
         the buttons re-announcing themselves — and is said aloud for a reader
         who cannot yet read it. One large button commits the count.

         The committed answer is a number string, so _numeric_equal grades it
         with no scoring change at all. Until this branch existed a tally item
         fell through to the numeric text input below: a five-year-old asked to
         type the numeral she is being tested on recognising. `answer` is
         String(items.length) — there is no separate count field, and the
         length must never reach the accessible name of a token or the paper
         gives itself away. */
      const items = Array.isArray(q.items) ? q.items : [];
      const counter = el('div', { class: 'tally-count', role: 'status', 'aria-live': 'polite' });
      const tray = el('div', { class: 'tally-tray', role: 'group', 'aria-label': 'Touch each one to count it' });
      const tokens = [];
      const tallied = () => tokens.filter(t => t.classList.contains('caught')).length;
      const refresh = spoken => {
        const n = tallied();
        counter.textContent = n === 0 ? 'None counted yet' : n + ' counted';
        // maybeSpeak, not speakText: the book is talking without being asked
        // to, and a reader who turned the voice off is not spoken to.
        if (spoken) maybeSpeak(String(n));
      };
      items.forEach(it => {
        const t = btn({ class: 'tally-token', 'aria-pressed': 'false',
          // Every token carries the same name on purpose. A positional one
          // ("item 7 of 9") would read the answer out to the reader who most
          // needs the count to be their own work; aria-pressed is what tells
          // the caught ones from the rest.
          'aria-label': 'One to count',
          onclick: () => {
            // Pressing a caught one again lets it go. A miscount has to be
            // undoable, or the only way back is to abandon the question.
            const on = !t.classList.contains('caught');
            t.classList.toggle('caught', on);
            t.setAttribute('aria-pressed', on ? 'true' : 'false');
            refresh(true);
          } },
          el('span', { class: 'tk-face', 'aria-hidden': 'true' }, String(it)),
          el('span', { class: 'tk-mark', 'aria-hidden': 'true' }, glyph('known', 14)));
        tokens.push(t); tray.append(t);
      });
      if (confidenceRow) card.append(el('p', { class: 'muted', style: 'margin:2px 0 6px' }, 'How sure are you?'), confidenceRow);
      // Mount the live region, then fill it: one that arrives with its text
      // already inside is announced unreliably, or not at all.
      card.append(counter, tray,
        btn({ class: 'btn gold tally-commit', onclick: () => submitTally(tokens, q, card, modal, close) },
            'That is how many'));
      refresh(false);
    } else {
      const inp = el('input', { type: 'text', inputmode: 'decimal', 'aria-label': 'Your answer', placeholder: 'Your answer', style: 'padding:12px;font-size:20px;text-align:center;width:60%', onkeydown: e => { if (e.key === 'Enter') submitNum(inp, q, card, modal, close); } });
      if (confidenceRow) card.append(el('p', { class: 'muted', style: 'margin:2px 0 6px' }, 'How sure are you?'), confidenceRow);
      card.append(el('div', { class: 'q-numeric' }, inp, btn({ class: 'btn gold', onclick: () => submitNum(inp, q, card, modal, close) }, 'Check')));
      setTimeout(() => inp.focus(), 40);
    }
    card.append(say);
    modal.append(card);
  }
  function speakInline(text) { const b = btn({ class: 'speak-btn', style: 'width:30px;height:30px;font-size:14px', 'aria-label': 'Say ' + text, onclick: e => { e.stopPropagation(); speakText(text); } }, glyph('speak', 16)); return b; }
  async function pick(b, ch, q, boxEl, card, modal, close) {
    boxEl.querySelectorAll('.choice').forEach(x => x.disabled = true);
    holdFocus(card, 'Checking…');
    const m = await mark(q, ch);
    // The verdict must never be colour-only: mark the buttons with ✓/✗ as
    // well as tint, and always say the verdict in words in the live region —
    // even when the question ships no explanation.
    b.classList.add(m.correct ? 'correct' : 'wrong');
    b.prepend(verdictMark(m.correct));
    if (!m.correct && m.answer) boxEl.querySelectorAll('.choice').forEach(x => {
      if (normalize(x._value) === normalize(m.answer)) { x.classList.add('correct'); x.prepend(verdictMark(true)); } });
    const key = m.answer || q.answer || '';
    tell(card, m.correct ? '✓ Correct.'
                         : ('Not quite' + (key ? ' — the answer is ' + key + '.' : '.')));
    reveal(m.correct, { ...q, answer: m.answer, explain: m.explain || q.explain }, ch, card, modal, close);
  }
  async function submitOrder(chosen, q, card, modal, close) {
    // Check and Start over go down with the chips: once the answer is on its
    // way to be graded, neither of them has anything left to do.
    card.querySelectorAll('.order-chip, .order-actions button').forEach(c => c.disabled = true);
    holdFocus(card, 'Checking…');
    const m = await mark(q, chosen.join(' '));
    card.querySelector('.order-slot').classList.add(m.correct ? 'correct' : 'wrong');
    // Never colour-only: always state the verdict in words as well.
    tell(card, m.correct ? '✓ That is the right order.'
                         : 'Not quite — the right order is: ' + m.answer);
    // The ordering's explanation never reached the screen: the reveal was
    // handed the answer and nothing else, so the spoken failure line was a
    // bare "Not quite. The answer is spring summer autumn winter".
    reveal(m.correct, { ...q, answer: m.answer, explain: m.explain || q.explain || '' },
           chosen.join(' '), card, modal, close);
  }

  async function submitTally(tokens, q, card, modal, close) {
    const n = tokens.filter(t => t.classList.contains('caught')).length;
    // Committing zero is a wrong answer that burns the item out of this node's
    // mastery evidence for seven days. The other produced-answer types nudge
    // rather than post an empty one; so does this.
    if (!n) {
      nudge(card, 'Touch each one first — then press the button.');
      if (tokens.length) tokens[0].focus();
      return;
    }
    tokens.forEach(t => t.disabled = true);
    card.querySelectorAll('.tally-commit').forEach(b => b.disabled = true);
    holdFocus(card, 'Checking…');
    const m = await mark(q, String(n));
    const tray = card.querySelector('.tally-tray');
    if (tray) tray.classList.add(m.correct ? 'correct' : 'wrong');
    // Never colour-only: the verdict is always stated in words as well.
    tell(card, m.correct ? '✓ Correct — there are ' + n + '.'
                         : (m.answer ? 'Not quite — there are ' + m.answer + '.' : 'Not quite.'));
    reveal(m.correct, { ...q, answer: m.answer, explain: m.explain || q.explain }, String(n), card, modal, close);
  }

  async function submitShort(ta, q, card, modal, close) {
    const given = ta.value.trim();
    // The book answers back only once the reader has committed to something.
    if (!given) { nudge(card, 'Write what you think first — then the book will answer.', ta); ta.focus(); return; }
    ta.removeAttribute('aria-invalid');
    ta.disabled = true;
    holdFocus(card, 'Checking…');
    const m = await mark(q, given);
    // `ungraded` items get no verdict and no red border: the server has told us
    // it did not mark this one, and painting it as a failure is how every
    // reflection answer came back wrong however good it was.
    const unmarked = !!(m.ungraded || q.ungraded);
    ta.style.borderColor = unmarked ? 'var(--rule)' : (m.correct ? 'var(--green)' : 'var(--accent)');
    tell(card, unmarked ? 'Not marked — this one is yours. Compare it with the model answer below.'
                        : (m.correct ? '✓ You covered the main ideas.'
                                     : 'Compare your answer with the model answer below.'));
    reveal(unmarked ? null : m.correct,
           { ...q, answer: m.answer, explain: m.explain || q.explain }, given, card, modal, close);
  }

  async function submitNum(inp, q, card, modal, close) {
    const given = String(inp.value).trim();
    if (!given) { nudge(card, 'Put down your best answer first.', inp); inp.focus(); return; }
    inp.removeAttribute('aria-invalid');
    inp.disabled = true;
    holdFocus(card, 'Checking…');
    const m = await mark(q, given);
    // A retry has no token, and a number typed in the browser cannot be marked
    // the way the server marks it (which compares by VALUE, so '2' and '2.0'
    // and '1/2' and '0.5' all pass). Rather than mark it wrongly, show the
    // answer beside what they wrote and let them judge.
    const unmarked = !!m.ungraded;
    inp.style.borderColor = unmarked ? 'var(--rule)'
      : (m.correct ? 'var(--green)' : 'var(--accent)');
    // A green border was the whole verdict here (SC 1.4.1), and with no
    // explain to reveal the live region stayed on 'Checking…' forever
    // (SC 4.1.3). The other three answer types all say it in words; so does
    // this one now.
    tell(card, unmarked
      ? (m.answer ? 'Not marked here — the answer is ' + m.answer + '. Compare it with yours.'
                  : 'Not marked here — compare your answer with the model answer.')
      : (m.correct ? '✓ Correct.'
                   : (m.answer ? 'Not quite — the answer is ' + m.answer + '.' : 'Not quite.')));
    if (!unmarked && !m.correct && m.answer) inp.value = given + '  →  ' + m.answer;
    reveal(unmarked ? null : m.correct,
           { ...q, answer: m.answer, explain: m.explain || q.explain }, given, card, modal, close);
  }
  function holdFocus(card, msg) {
    const region = card.querySelector('.q-live');
    if (!region) return;
    // Disabling the control that has focus drops it to <body> — and the round
    // trip to mark the answer is a whole network hop long, so on any real
    // connection the dialog spends every question with focus outside itself.
    // The trap cannot help: with activeElement on body it matches neither the
    // first nor the last focusable, so Tab walks straight out of the dialog.
    region.className = 'q-live q-checking';
    region.textContent = msg;
    region.setAttribute('tabindex', '-1');
    region.focus();
  }
  function tell(card, msg, append) {
    const region = card.querySelector('.q-live');
    if (!region) return;
    region.className = 'q-live q-explain';
    region.textContent = append && region.textContent
      ? region.textContent + ' ' + msg : msg;
  }
  function reveal(ok, q, given, card, modal, close) {
    // `ok === null` means the book declined to mark this one. It is neither a
    // pass nor a miss: no haptic verdict, no place in the score, no retry.
    const unmarked = ok === null;
    if (!unmarked) haptic(ok ? 'ok' : 'no');
    if (ok) correct++;
    if (unmarked) unmarkedIdx.add(i);
    oks.push(unmarked ? null : !!ok);
    // Always submit the learner's real response. Echoing the canonical key on a
    // correct answer would reduce the server's scoring to rubber-stamping the
    // client's own verdict.
    answers.push(given || '');
    confidences.push(confidence || 0);
    // The key never ships with the paper, but once it's revealed for *this*
    // item — right now, to this reader — remember it on the shared question
    // object so a later retry of just the missed ones can be graded without
    // a server token (the original paper's token is spent by then).
    if (q.answer) questions[i].answer = q.answer;
    if (confidence && !unmarked) {
      const mis = (confidence === 3 && !ok) || (confidence === 1 && ok);
      tell(card, mis ? (ok ? 'You knew more than you thought!'
                           : 'Confident but wrong — worth another look.')
                     : 'Well calibrated.', true);
    }
    // The unmarked item's own explain already opens "A good answer covers: …",
    // so it is shown as written rather than prefixed with a verdict word.
    if (q.explain) tell(card, unmarked ? q.explain
                                       : (ok ? '✓ ' : 'The answer: ') + q.explain, true);
    const nextBtn = btn({ class: 'btn gold', style: 'width:100%;margin-top:16px', onclick: () => next(modal, close) },
      i + 1 < questions.length ? onward('Next') : 'See results');
    card.append(nextBtn);
    setTimeout(() => nextBtn.focus(), 20);   // disabling the choices must not blank focus
    if (ok && !young) toast(praise());
    if (ok && young) tell(card, pickYoungPraise(), true);
    if (young) maybeSpeak(ok ? pickYoungPraise() : 'Not quite. The answer is ' + q.answer);
  }
  function next(modal, close) { i++; if (i < questions.length) drawQuestion(modal, close); else finish(modal, close); }
  async function finish(modal, close) {
    // Score over what was actually marked. The reflection item is answered but
    // never graded, so counting it in the denominator capped every paper from
    // Sapling up at five out of six however well the reader did.
    const graded = Math.max(1, questions.length - unmarkedIdx.size);
    const score = correct / graded;
    modal.innerHTML = ''; modal.append(closeBtn(close));
    // Emptying the modal while "See results" had focus left it on <body> —
    // inside a dialog still claiming aria-modal, so the trap could not even
    // wrap. The results screen was never announced. This is the fix already
    // made for the end of the review deck, in the path readers travel most.
    const splashHead = el('h2', { tabindex: '-1', class: 'result-heading' }, 'What the book made of it');
    modal.append(splashHead);
    setTimeout(() => splashHead.focus(), 30);
    // The book must show the score it actually grades. These three lines were
    // built from the client's own tally of booleans, and the server does not
    // mark that way: a short answer covering most of its keywords passes the
    // item at 0.6 and is shown '✓ Correct', but contributes 0.6 — not 1 — to
    // the score that PASS = 0.8 is measured against. So a paper of two picked
    // answers and four good-but-partial short ones displayed "6 of 6 · 100% ·
    // ★★★" while the server scored 0.73, recorded no pass, and left Today
    // saying "sat once — one pass and it counts". The reader was told they got
    // everything right and that nothing landed, in the same sitting.
    //
    // The splash is drawn before the submit returns, so it still opens on the
    // local tally — and is corrected the moment the server's own {right,total,
    // score} arrives, which it has always sent and nothing has ever read.
    // Three drawn stars, filled to the score; the score itself is said in
    // words beside them, so the row is decoration and hidden from the tree.
    const starsFor = v => { const n = v >= 0.9 ? 3 : v >= 0.7 ? 2 : v >= 0.4 ? 1 : 0;
      return frag(...[0, 1, 2].map(i => glyph(i < n ? 'starFill' : 'star', 34))); };
    const splash = el('div', { class: 'result-splash' });
    const starsEl = el('div', { class: 'stars', style: 'color:var(--gold)' }, starsFor(score));
    const scoreEl = young ? null : el('div', { class: 'score' }, Math.round(score * 100) + '%');
    const tallyEl = el('p', {}, correct + ' of ' + graded + ' correct.');
    splash.append(starsEl);
    if (scoreEl) splash.append(scoreEl);
    splash.append(tallyEl);
    const showServerScore = res => {
      if (!res || typeof res.score !== 'number') return;
      starsEl.replaceChildren(starsFor(res.score));
      if (scoreEl) scoreEl.textContent = Math.round(res.score * 100) + '%';
      const whole = Math.abs(res.right - Math.round(res.right)) < 0.01;
      tallyEl.textContent = whole
        ? Math.round(res.right) + ' of ' + res.total + ' correct.'
        : res.right.toFixed(1) + ' of ' + res.total + ' — partial credit counts.';
    };
    let msg = '', msgTone = 'neutral', ascension = null, xp = 0, calibration = null, storyUnlocked = null;
    if (nodeId && !isRetry) {
      // A retry of only the missed items must not be scored as a fresh
      // attempt — otherwise failing then re-answering 5 of 6 posts 100%.
      try {
        if (kind === 'quiz') {
          const r = await api.post('/api/quiz/submit', { node_id: nodeId, answers, make_cards: true, confidence: confidences, token, seconds: (Date.now() - startedAt) / 1000 });
          xp = r.mastery.xp_gained || 0; ascension = r.ascension; calibration = r.calibration;
          sittingSubmitted = true;
          showServerScore(r.result);   // the marks the book actually recorded
          // null unless THIS lesson is the one the open chapter was waiting for.
          storyUnlocked = r.story_unlocked || null;
          if (r.mastery.unscored) {
            unscoredSitting = true;
            msg = "Practised, not marked. These answers need a little time before they can count. What you missed will come back as cards.";
          }
          else if (r.mastery.newly_mastered) { msg = r.mastery.proven
            ? '✦ Mastered! You have proved this one — it is now truly yours.'
            : '✦ Mastered! This lesson is now complete.'; msgTone = 'good'; }
          else if (r.mastery.proven) msg = 'Reviewed — already proved.';
          else if (r.mastery.mastered) msg = 'The book assumed you knew this. Pass it once more, a day or two apart, to prove it.';
          // The only loss-framed sentence in the product, and it fires at the
          // moment a reader is least able to hear it. Slipping is what memory
          // does; the book knows that and built a whole deck around it.
          else if (r.mastery.lost_mastery) { msg = 'This one has drifted out of reach for now — which is what memory does, and why the book keeps a deck. One more good pass brings it back.'; msgTone = 'warn'; }
          else {
            // "Come back in a day or two" was a guess, and on a young reader's
            // six-hour proving window it was the wrong guess by a day and a
            // half of credit they had already earned. record_attempt now
            // returns the exact moment, and — unlike mastery_detail — it does
            // not null an elapsed one, so a past timestamp means ready NOW and
            // is never printed as a date that has gone by.
            // The splash above correctly hides its percentage from a young
            // reader (`if (!young)`) and this line, three branches later, printed
            // one anyway. (Only printed — a verification pass confirmed no speech
            // path ever carried this string.) A four-year-old still has no use
            // for eighty per cent on screen.
            // Deliberately no terminal punctuation on either branch: the
            // appointment clause below joins onto this with an em dash, and
            // the first draft of the young wording ended in a full stop, so
            // the book said "You are getting there. — you have proved it
            // once." Caught in the browser, on the very first failed quiz.
            msg = young
              ? (r.mastery.level >= 0.67 ? 'Nearly there'
                 : r.mastery.level >= 0.34 ? 'You are getting there'
                 : 'A good start, and the book has written it down')
              : 'Progress: ' + Math.round(r.mastery.level * 100) + '% toward mastery';
            const ra = r.mastery.ready_at;
            if (ra == null) msg += '.';
            else if (readyNow(ra)) msg += ' — your next spaced pass can count now.';
            else msg += ' — another pass can count after ' + whenReady(ra) + '.';
          }
          if (r.cards_added) msg += ' ' + r.cards_added + ' review card' + (r.cards_added > 1 ? 's' : '') + ' added.';
          if (r.mastery.newly_mastered) celebrate();
        } else {
          const r = await api.post('/api/attempt', { node_id: nodeId, answers, token, seconds: (Date.now() - startedAt) / 1000 });
          xp = r.xp_gained || 0; ascension = r.ascension;
          sittingSubmitted = true;
          showServerScore(r.result);   // the marks the book actually recorded
          if (r.unscored) {
            // Practised, not marked. The server graded it, explained it and
            // minted cards for the misses, but recorded no mastery because
            // the book had already shown this reader most of these answers.
            // The old copy said "Set down in the Book" over a paper that set
            // nothing down, and the voice said "Wonderful work". Say what
            // happened, in the reader's register, and celebrate nothing.
            unscoredSitting = true;
            msg = young
              ? 'Good practising! This one was for practice, so the Book has not marked it yet.'
              : 'Practised, not marked: the book had already shown you most of these answers, so this sitting counts as practice. What you missed will come back as cards.';
            msgTone = 'neutral';
          } else {
            msg = r.newly_mastered ? '✦ Mastered! You have proved this one.'
              : r.passes ? r.passes + ' of ' + r.passes_needed + ' spaced passes set down in the Book.'
              : 'Practised and written down. A complete pass is still ahead.';
            if (r.newly_mastered) { msgTone = 'good'; celebrate(); }
          }
          if (r.cards_added) msg += ' ' + plural(r.cards_added, 'review card') + ' added.';
        }
      } catch (e) {
        // Not every refusal is the network. The book deliberately declines a
        // sitting whose bank it has already spent — a reader failing the same
        // lesson twice burns the items they were shown, and the third paper
        // has too few unseen questions left to mean anything. That is an
        // honest, considered "not today", and it was being delivered as
        // "held in the margin… nothing is lost", which reads as a glitch and
        // invites an immediate retry that will be refused in exactly the same
        // way. The server tags it; say what it says.
        msg = (e && e.reason === 'bank_spent')
          ? 'The book has already shown you the answers to most of these, so this sitting cannot prove anything yet. Come back to this one in a few days — the questions you have not seen will be waiting.'
          : 'Held in the margin for now — the book will copy it into the record the moment it can. Nothing is lost.';
        if (e && e.reason === 'bank_spent') msgTone = 'warn';
      }
    } else if (isRetry) {
      msg = 'Good — those are the ones that needed another look.';
    }
    if (xp) { splash.append(el('p', { style: 'color:var(--gold-ink);font-weight:700;font-size:18px' }, '+' + xp + ' growth')); flyXP(xp); }
    if (calibration && calibration.total) {
      let cal;
      if (calibration.overconfident > calibration.total / 3) cal = 'You were sure on ' + calibration.overconfident + ' you got wrong — worth a second look.';
      else if (calibration.underconfident > calibration.total / 3) cal = 'You knew ' + calibration.underconfident + ' better than you thought. Trust yourself a little more.';
      else cal = 'Your sense of what you know was well calibrated.';
      splash.append(el('p', { class: 'muted' }, glyph('target', 15), ' ' + cal));
    }
    splash.append(el('p', { class: 'result-msg result-msg-' + msgTone }, msg));
    // Productive failure: retry the ones you missed. Use the verdict each
    // item was actually graded with — re-deriving it here from a string
    // comparison would both miss items the server never sent an answer key
    // for and mis-flag short-answer items the server graded as "close enough"
    // (a fuzzy match, not an exact one) as if they'd been missed.
    // `ok === null` is an unmarked item, not a miss: `!ok` would have swept the
    // reflection into every retry list and every burn notice.
    const missedIdx = oks.map((ok, k) => ok === false ? k : -1).filter(k => k >= 0);
    const controls = el('div', { style: 'display:flex;gap:10px;justify-content:center;margin-top:18px;flex-wrap:wrap' });
    // The page turns where it was earned — but the READER turns it. Advancing
    // is a write, and a chapter that opens itself is a chapter nobody chose to
    // read; openStory already owns the POST, the ceremony and the XP fly-up.
    if (storyUnlocked) {
      splash.append(el('p', { class: 'page-turned' },
        '✦ “' + storyUnlocked.title + '” — chapter ' + storyUnlocked.number + ' of your story is open.'));
      controls.append(btn({ class: 'btn gold page-turn', onclick: () => {
        turningPage = true;
        close();
        openStory(storyUnlocked.chapter, true, null,
          () => { turningPage = false; releaseAscension(900); });
      } }, glyph('story', 16), ' The page has turned — read it'));
    }
    // The stakes were real and undisclosed: a missed question stops being
    // evidence for this node for seven days. Told plainly, at the only moment
    // it is true, and framed as what it actually is — the book declining to be
    // convinced by a question it has just answered for you.
    // Not for a pre-reader: it is a paragraph about evidence and proof, and
    // the five-year-old it would be read aloud to has no use for it.
    // Practice papers burn missed items exactly as quizzes do (the server
    // spends the item either way) — a disclosure gated on quizzes alone left
    // practice burning silently, which is the undisclosed-stakes bug again.
    if (missedIdx.length && !isRetry && (kind === 'quiz' || kind === 'practice') && !young) {
      // Both numbers written out rather than run through plural(): that helper
      // fixes the count and the noun, and this sentence carries the number
      // three more times after them — "The 1 question … that question … that
      // one" is the same machine-wrote-this tell in a longer coat.
      splash.append(el('p', { class: 'muted burn-note' }, missedIdx.length === 1
        ? 'The question you missed has stepped aside for a week — once the book has shown you an answer, that question cannot be its proof that you know it. Every other question still counts, and so will that one, later.'
        : 'The ' + missedIdx.length + ' questions you missed have stepped aside for a week — once the book has shown you an answer, a question cannot be its proof that you know it. Every other question still counts, and so will those, later.'));
    }
    if (missedIdx.length) controls.append(btn({ class: 'btn', onclick: () => { const retry = missedIdx.map(k => questions[k]); close(); runQuestions({ title, questions: retry, nodeId, kind, stage, isRetry: true }); } }, '↻ Retry the ' + missedIdx.length + ' you missed'));
    controls.append(btn({ class: 'btn ghost', onclick: close }, 'Close'));
    if (nodeId) controls.append(btn({ class: 'btn gold', onclick: () => { close(); go('node', nodeId); } }, 'Back to lesson'));
    splash.append(controls);
    modal.append(splash);
    if (young && !unscoredSitting) maybeSpeak('You got ' + correct + ' out of ' + graded + '. ' + (score >= 0.7 ? 'Wonderful work!' : 'Good try — let us practice a little more.'));
    else if (young) maybeSpeak('Good practising! The Book has not marked this one yet.');
    // Strictly sequenced: page turn first, stage ceremony behind it. With no
    // page turn on offer this is the same 900ms beat it always was.
    if (ascension) {
      heldAscension = ascension;
      // A reader who closed the splash while the submit was still in flight has
      // no page turn left to wait behind — release rather than swallow it.
      if (!storyUnlocked || splashClosed) releaseAscension(900);
    }
    refreshStats();
  }
  function praise() { return ['Well reasoned.', 'Yes!', 'Exactly.', 'Good thinking.', 'That is it.'][Math.floor(Math.random() * 5)]; }
  function pickYoungPraise() { return ['You did it!', 'Yes! Great job!', 'Wonderful!', 'You got it!', 'Brilliant!'][Math.floor(Math.random() * 5)]; }
}

/* ---------------- celebrations ---------------- */
function flyXP(xp) {
  // Centering lives inside the keyframes: an animated transform replaces the
  // inline one wholesale, so an inline translateX(-50%) silently vanished on
  // the first frame and the badge sat half its width right of centre.
  const p = el('div', { class: 'xp-pop' }, '+' + xp + ' growth');
  document.body.append(p); setTimeout(() => p.remove(), 1500);
}
function celebrate() {
  // Mastery is the one ceremony with no second channel. `streakCeremony` and
  // `stageAscension` each fire confetti and then open a modal, so they still
  // land when motion is suppressed; this was exactly `confetti()`, which
  // returns at its first line under reduced motion — before it reaches even
  // its own haptic. So the single beat the whole book builds toward happened
  // in complete silence for a reader who had asked for less motion. They
  // asked for less motion, not for less ceremony.
  if (reducedMotion()) { haptic('fanfare', true); return; }
  confetti();
}
function confetti() {
  if (reducedMotion()) return;
  // Two ceremonies can now land within a second of each other (mastery, then
  // the page it turned). One storm is a celebration; two overlaid is noise.
  if (document.querySelector('.confetti')) return;
  haptic('fanfare');  // behind both guards above: one storm, one shudder
  const box = el('div', { class: 'confetti', 'aria-hidden': 'true' });
  // Drawn from the live palette rather than a hardcoded list, so by day the
  // pieces are inked paper and by night they are phosphor sparks — the same
  // ceremony, in whichever light the book is currently being read.
  const cs = getComputedStyle(document.documentElement);
  const colors = ['--gold-bright', '--accent-2', '--link', '--green', '--gold']
    .map(v => cs.getPropertyValue(v).trim());
  for (let k = 0; k < 60; k++) box.append(el('i', { style: `left:${Math.random() * 100}%;background:${colors[k % 5]};animation-duration:${1.6 + Math.random() * 1.4}s;animation-delay:${Math.random() * 0.4}s` }));
  document.body.append(box); setTimeout(() => box.remove(), 3600);
}
function streakCeremony(days) {
  confetti();
  openModal({ label: 'Streak milestone', dismissable: true, build: (modal, close) => {
    modal.append(el('div', { class: 'ceremony' },
      el('div', { class: 'seal', 'aria-hidden': 'true' }, glyph('flame', 42)),
      el('div', { class: 'sub' }, 'A HABIT IS FORMING'),
      el('h2', {}, days + ' days in a row'),
      el('p', { class: 'muted' }, 'The book has been open every day. That steadiness, more than any single lesson, is what carries you to the frontier.'),
      btn({ class: 'btn gold', onclick: close }, 'Keep going ', glyph('spark', 15))));
    maybeSpeak('Wonderful! You have read for ' + days + ' days in a row.', 2);
  } });
}

function stageAscension(info) {
  confetti();
  openModal({
    label: 'You have advanced', dismissable: true,
    build: (modal, close) => {
      modal.append(el('div', { class: 'ceremony' },
        el('div', { class: 'seal', 'aria-hidden': 'true' }, glyph('spark', 42)),
        el('div', { class: 'sub' }, 'A NEW STAGE OPENS'),
        el('h2', {}, 'You are now a ' + info.name),
        el('p', { class: 'muted' }, info.title + ' — new lessons across your fields have unlocked. The book has grown with you.'),
        btn({ class: 'btn gold', onclick: close }, 'Onward ', glyph('spark', 15))));
      maybeSpeak('Congratulations! You are now a ' + info.name + '. New lessons have opened.', 2);
    }
  });
  // refresh sidebar rank label
  api.get('/api/state').then(st => {
    S.state = st;
    if (st.profile) {
      S.stage = Number.isFinite(st.profile.stage) ? st.profile.stage : 2;
      document.body.dataset.stage = st.profile.stage;
      // Repainting the page behind an open ceremony used to pull focus onto
      // #page, so Tab walked the whole background while the dialog still
      // claimed aria-modal. On a fast localhost the race was invisible; at
      // 250ms it happened every time. Skipping renderRoute() entirely while
      // a modal was open "fixed" that by leaving #page permanently blank —
      // renderShell() wipes and rebuilds an empty <main id="page">, and
      // nothing ever filled it back in once the modal(s) closed on a route
      // that hadn't changed. renderRoute() already refuses to steal focus
      // from an open dialog on its own (see its own guard below), so it is
      // safe — and necessary — to always call it here.
      renderShell();
      renderRoute();
    }
  }).catch(() => {});
}

/* ---------------- Curriculum visual gallery ---------------- */
function largestSrcFromSet(srcset, fallback) {
  let best = { src: fallback || '', width: 0 };
  String(srcset || '').split(',').forEach(candidate => {
    const match = candidate.trim().match(/^(\S+)\s+(\d+)w$/);
    if (match && Number(match[2]) > best.width) {
      best = { src: match[1], width: Number(match[2]) };
    }
  });
  return best.src;
}

async function renderVisualGallery(page, selection = {}) {
  selection = selection || {};
  const data = await guard(page, () => S.visualGallery
    ? Promise.resolve(S.visualGallery)
    : api.get('/api/curriculum/visuals'));
  if (!data) return;
  S.visualGallery = data;
  const items = Array.isArray(data.items) ? data.items : [];
  const domains = Array.isArray(data.domains) ? data.domains : [];
  const counts = data.counts || {};
  const isSpatialModel = item => item.renderer === 'spatial-3d' || item.renderer === 'radiology-anatomy';
  const spatialCount = items.filter(isSpatialModel).length;
  const stageCounts = STAGE_NAMES.map((_, stage) =>
    items.filter(item => item.stage === stage).length);
  // A child's book holds Seedling to Sapling only.
  const shownStages = learningStages().filter(stage => stageCounts[stage.i]);

  page.append(pagehead('Whole curriculum · ' + items.length + ' visuals',
    'Visual Gallery',
    'Lesson diagrams and interactive models ' + (shownStages.length === STAGE_NAMES.length || !shownStages.length ? 'from age 3 to master’s level'
      : 'from ' + shownStages[0].name + ' to ' + shownStages[shownStages.length - 1].name) + '. Choose a field and learning stage, then open a picture or its lesson to explore.'));

  const overview = el('section', { class: 'card math-gallery-overview',
    'aria-label': 'Visual explanation coverage' },
    el('div', { class: 'math-gallery-promise' },
      el('div', { class: 'math-gallery-mark', 'aria-hidden': 'true' }, glyph('gallery', 32)),
      el('div', {}, el('h3', {}, 'See the idea. Explore its shape.'),
        el('p', {}, 'Each lesson’s own diagram sits beside an interactive model. Open a model to explore its shape and relationships.'))),
    el('dl', { class: 'math-gallery-stats' },
      el('div', {}, el('dt', {}, String(counts.illustrations || 0)), el('dd', {}, 'lesson plates')),
      el('div', {}, el('dt', {}, String(counts.models || 0)), el('dd', {}, 'interactive models')),
      el('div', {}, el('dt', {}, String(domains.length)), el('dd', {}, 'fields')),
      el('div', {}, el('dt', {}, String(shownStages.length)), el('dd', {}, 'learning stages'))));

  const search = el('input', { id: 'visual-search', type: 'search',
    placeholder: 'Try “fractions”, “genes” or “climate”…', autocomplete: 'off',
    'aria-describedby': 'visual-search-hint',
    oninput: () => paint(),
    onkeydown: event => {
      if (event.key !== 'Escape' || !search.value) return;
      event.preventDefault(); search.value = ''; paint();
    } });
  const domainFilter = el('select', { id: 'visual-domain-filter', onchange: () => paint() },
    el('option', { value: 'all' }, 'All fields · ' + items.length));
  domains.forEach(domain => domainFilter.append(
    el('option', { value: domain.id }, domain.name + ' · ' + domain.items)));
  const stageFilter = el('select', { id: 'visual-stage-filter', onchange: () => paint() },
    el('option', { value: 'all' }, 'All stages · ' + items.length));
  shownStages.forEach(stage => stageFilter.append(
    el('option', { value: String(stage.i) }, stageLabel(stage.i) + ' · ' + stageCounts[stage.i])));
  if (domains.some(domain => domain.id === selection.domain)) domainFilter.value = selection.domain;
  if (Number.isInteger(selection.stage) && learningStages().some(stage => stage.i === selection.stage)) {
    stageFilter.value = String(selection.stage);
  }
  const kindFilter = el('select', { id: 'visual-kind-filter', onchange: () => paint() },
    el('option', { value: 'all' }, 'All visuals · ' + items.length),
    el('option', { value: 'illustration' }, 'Illustrations · ' + (counts.illustrations || 0)),
    el('option', { value: 'model' }, 'Interactive models · ' + (counts.models || 0)),
    el('option', { value: 'spatial-3d' }, 'Interactive 3D · ' + spatialCount));
  const clear = btn({ class: 'btn ghost small math-search-clear', onclick: () => {
    search.value = ''; paint(); search.focus();
  } }, 'Clear');
  clear.hidden = true;
  const tools = el('section', { class: 'math-gallery-tools', 'aria-label': 'Find a visual explanation' },
    el('div', { class: 'math-search-copy' },
      el('label', { for: 'visual-search' }, glyph('lookup', 18), ' Search the explanations'),
      el('p', { id: 'visual-search-hint' }, 'Matches fields, lessons, aims, captions and model instructions.')),
    el('div', { class: 'math-search-row', role: 'search' }, search, clear),
    el('div', { class: 'visual-filter-grid' },
      el('label', { class: 'visual-filter-control', for: 'visual-domain-filter' },
        el('span', {}, 'Field'), domainFilter),
      el('label', { class: 'visual-filter-control', for: 'visual-stage-filter' },
        el('span', {}, 'Learning stage'), stageFilter),
      el('label', { class: 'visual-filter-control', for: 'visual-kind-filter' },
        el('span', {}, 'Kind'), kindFilter)),
    btn({ class: 'btn ghost small gallery-pathway-link', onclick: () => go('atlas', {
      domain: domainFilter.value, stage: stageFilter.value === 'all' ? null : Number(stageFilter.value),
    }) }, glyph('path', 16), ' Browse this learning pathway'));

  const live = el('div', { class: 'math-gallery-live', role: 'status', 'aria-live': 'polite' });
  const board = el('div', { class: 'math-gallery-board' });
  const groups = new Map();
  let illustrationNumber = 0;
  let modelNumber = 0;
  domains.forEach(domain => {
    const domainItems = items.filter(item => item.domain === domain.id);
    if (!domainItems.length) return;
    const visibleCount = el('span', { class: 'math-stage-visible' });
    const heading = el('div', { class: 'math-gallery-stage-head' },
      sectionLabel(domain.name), visibleCount);
    const grid = el('div', { class: 'math-image-grid' });
    const cards = [];
    domainItems.forEach((item, itemIndex) => {
      const isImage = item.kind === 'illustration';
      const serial = isImage ? ++illustrationNumber : ++modelNumber;
      const titleId = 'visual-title-' + domain.id + '-' + itemIndex;
      let visual;
      if (isImage) {
        const image = el('img', {
          src: item.src, srcset: item.srcset,
          sizes: '(max-width: 520px) calc(100vw - 34px), (max-width: 700px) calc(100vw - 48px), (max-width: 1200px) 42vw, 390px',
          alt: item.alt, width: item.width, height: item.height,
          loading: 'lazy', decoding: 'async', title: 'Open this image larger',
          dataset: { fullSrc: largestSrcFromSet(item.srcset, item.src) },
        });
        visual = el('figure', { class: 'math-image-figure' }, image, el('figcaption', {}, item.caption));
        const longDescription = lessonLongDescription({
          id: item.media_id, long_description: item.long_description,
        });
        if (longDescription) {
          image.setAttribute('aria-describedby', longDescription.id);
          visual.append(longDescription.node);
        }
      } else {
        // What kind of model it is (sliders to work, or a solid to turn) in
        // the field's colour, with the field's own mark set into the ring.
        visual = el('div', { class: 'visual-model-preview' },
          el('div', { class: 'visual-model-mark', 'aria-hidden': 'true',
            // The gallery's own field list carries no colour; the curriculum's does.
            style: `--dc:color-mix(in srgb, ${(domainById(domain.id) || domain).color || 'var(--gold)'}, white var(--domain-lift, 0%))` },
            glyph(isSpatialModel(item) ? 'cube' : 'interact', 34),
            el('span', { class: 'visual-model-field' }, domainMark(domain, 14))),
          el('div', {}, el('h5', {}, item.title), el('p', {}, item.instructions)));
      }
      const card = el('article', { class: 'card math-image-card',
        'aria-labelledby': titleId,
        dataset: { domain: item.domain, stage: item.stage, kind: item.kind } },
        el('header', { class: 'math-image-card-head' },
          el('span', { class: 'math-image-sequence' },
            (isImage ? 'Illustration ' : isSpatialModel(item) ? 'Interactive 3D ' : 'Interactive model ') + String(serial).padStart(2, '0')
              + ' · ' + stageLabel(item.stage)),
          el('h4', { id: titleId }, item.lesson_title)),
        visual,
        el('div', { class: 'math-image-card-body' },
          el('p', { class: 'math-image-goal' },
            el('span', {}, 'Lesson aim'), item.goal),
          btn({ class: 'btn ghost small math-image-lesson',
            onclick: () => go('node', item.lesson_id) }, onward(isImage ? 'Open lesson' : 'Open model'))));
      card._visual = { domain: item.domain, stage: item.stage, kind: item.kind, renderer: item.renderer };
      card._visualSearch = [item.domain_name, item.lesson_title, item.goal, stageLabel(item.stage),
        item.alt, item.caption, item.title, item.instructions]
        .filter(Boolean)
        .join(' ').toLocaleLowerCase();
      cards.push(card); grid.append(card);
    });
    const section = el('section', { class: 'math-gallery-stage',
      'aria-label': domain.name + ' visual explanations' }, heading, grid);
    groups.set(domain.id, { section, cards, visibleCount, total: domainItems.length });
    board.append(section);
  });
  const noResults = emptyLeaf('gallery', 'No visual matches that view',
    'Try another word, field, stage or kind to bring more explanations back.');
  noResults.classList.add('math-gallery-empty');
  noResults.hidden = true;
  board.append(noResults);
  page.append(overview, tools, live, board);

  // The app's existing picture handler supplies click and keyboard activation,
  // an accessible trapped dialog, Escape-to-close, spoken captions and focus
  // restoration.  The high-resolution source above makes its enlarged view a
  // genuine enlargement rather than a stretched thumbnail.
  attachPictureHandlers(board);
  paint();

  function paint() {
    const query = search.value.trim().toLocaleLowerCase();
    const queryTerms = query.split(/\s+/).filter(Boolean);
    const selectedDomain = domainFilter.value;
    const selectedStage = stageFilter.value;
    const selectedKind = kindFilter.value;
    let shown = 0;
    groups.forEach((group, domainId) => {
      let inGroup = 0;
      group.cards.forEach(card => {
        const meta = card._visual;
        const matchesDomain = selectedDomain === 'all' || selectedDomain === meta.domain;
        const matchesStage = selectedStage === 'all' || selectedStage === String(meta.stage);
        const matchesKind = selectedKind === 'all' || selectedKind === meta.kind ||
          (selectedKind === 'spatial-3d' && isSpatialModel(meta));
        const matchesQuery = queryTerms.every(term => card._visualSearch.includes(term));
        const visible = matchesDomain && matchesStage && matchesKind && matchesQuery;
        card.hidden = !visible;
        if (visible) { shown += 1; inGroup += 1; }
      });
      group.section.hidden = inGroup === 0;
      group.visibleCount.textContent = inGroup + ' of ' + group.total + ' explanations';
    });
    noResults.hidden = shown !== 0;
    clear.hidden = !query;
    const fieldName = selectedDomain === 'all' ? 'all fields'
      : ((domains.find(domain => domain.id === selectedDomain) || {}).name || selectedDomain);
    const stageName = selectedStage === 'all' ? 'all stages' : stageLabel(Number(selectedStage));
    const kindName = selectedKind === 'all' ? 'visuals'
      : selectedKind === 'spatial-3d' ? 'interactive 3D models'
      : selectedKind === 'model' ? 'interactive models' : 'illustrations';
    const kindTotal = selectedKind === 'all' ? items.length
      : selectedKind === 'spatial-3d' ? spatialCount
      : selectedKind === 'model' ? counts.models || 0 : counts.illustrations || 0;
    const said = 'Showing ' + shown + ' of ' + kindTotal + ' ' + kindName
      + ' in ' + fieldName + ', ' + stageName
      + (query ? ' matching “' + search.value.trim() + '”.' : '.');
    clearTimeout(live._timer);
    live.textContent = '';
    live._timer = setTimeout(() => { live.textContent = said; }, 30);
  }
}

/* ---------------- Atlas ---------------- */
async function renderAtlas(page, selection = {}) {
  selection = selection || {};
  const g = await guard(page, () => api.get('/api/curriculum'));
  if (!g) return;
  S.curriculum = g;
  // A child's book holds Seedling to Sapling only; stages with nothing in
  // them are not offered.
  const stages = learningStages().filter(stage => g.nodes.some(node => node.stage === stage.i));
  const reach = stages.length === STAGE_NAMES.length || !stages.length ? 'from age 3 to master’s level'
    : 'from ' + stages[0].name + ' to ' + stages[stages.length - 1].name;
  page.append(pagehead('The whole journey', 'The Atlas',
    'Explore learning pathways ' + reach + '. Choose a field and a stage to find your next idea. Golden tiles are open now; locked tiles explain the groundwork to learn first.'));

  let selectedStage = stages.some(stage => stage.i === selection.stage) ? selection.stage : null;
  let activeFilter = 0;
  const fieldFilter = el('select', { id: 'atlas-field-filter', onchange: () => paint() },
    el('option', { value: 'all' }, 'All ' + g.domains.length + ' fields'));
  g.domains.forEach(domain => fieldFilter.append(el('option', { value: domain.id }, domain.name)));
  if (g.domains.some(domain => domain.id === selection.domain)) fieldFilter.value = selection.domain;
  const search = el('input', { id: 'atlas-lesson-search', type: 'search', autocomplete: 'off',
    placeholder: 'Find a lesson or idea…', oninput: () => paint(), onkeydown: event => {
      if (event.key === 'Escape' && search.value) { event.preventDefault(); search.value = ''; paint(); }
    } });
  const clearPathway = btn({ class: 'btn ghost small', onclick: () => {
    fieldFilter.value = 'all'; selectedStage = null; search.value = ''; paint();
  } }, 'Clear field, stage & search');
  const stageChoices = el('div', { class: 'pathway-stages', role: 'group', 'aria-label': 'Choose a learning stage' });
  const stageButtons = new Map();
  stages.forEach(stage => {
    const count = el('span', { class: 'pathway-stage-count' });
    const button = btn({ class: 'pathway-stage', 'aria-pressed': 'false', onclick: () => {
      selectedStage = selectedStage === stage.i ? null : stage.i; paint();
    } }, el('strong', {}, stage.name), el('span', {}, stage.span), count);
    stageButtons.set(stage.i, { button, count }); stageChoices.append(button);
  });
  const completeFields = g.domains.filter(domain => stages.every(stage =>
    g.nodes.some(node => node.domain === domain.id && node.stage === stage.i))).length;
  const overview = el('section', { class: 'card pathway-overview', 'aria-labelledby': 'pathway-overview-title' },
    el('div', { class: 'pathway-overview-head' },
      el('h3', { id: 'pathway-overview-title' }, 'Find your place in the journey'),
      el('p', {}, g.domains.length + ' fields · ' + plural(g.nodes.length, 'lesson') + ' · '
        + completeFields + ' fields span all ' + stages.length + ' stages')),
    el('div', { class: 'pathway-find' },
      el('label', { for: 'atlas-field-filter' }, 'Choose a field', fieldFilter),
      el('label', { for: 'atlas-lesson-search' }, 'Search lessons', search)),
    stageChoices,
    el('div', { class: 'pathway-actions' },
      el('a', { class: 'btn gold small', href: hashFor('maps') }, glyph('atlas', 16), ' Explore knowledge maps'),
      btn({ class: 'btn ghost small', onclick: () => { selectedStage = null; paint(); } }, 'Show all stages'),
      btn({ class: 'btn ghost small', onclick: () => go('math-images', { domain: fieldFilter.value, stage: selectedStage }) },
        glyph('gallery', 16), ' Explore these visuals'), clearPathway),
    el('p', { class: 'pathway-note' }, 'Choose by readiness, at any age. These are learning pathways, not accredited qualifications.'));
  page.append(overview);

  /* The 250KB the page already fetches carries eight distinct states per node
     — mastery, proven, ever_proven, faded, assumed, assumed_stale, unlocked,
     mastered — and this view used to collapse all of them into three tile
     classes and throw the rest away. So a topic sitting at 0.79 rendered
     identically to one never opened, and on day one 315 of 353 tiles were an
     undifferentiated grey wall. Nothing below needs a single server change:
     it reads what is already on the wire, and gives the reader a way to cut
     the map down to the handful of tiles that are theirs to work on today. */
  const mine = new Set((S.state && S.state.profile && S.state.profile.domains) || []);
  const FILTERS = [
    ['All fields', () => true],
    // An empty domains list means "every field" to the server, so this option
    // is only offered when the reader actually chose a shelf.
    mine.size ? ['My fields', n => mine.has(n.domain)] : null,
    ['Open now', n => n.unlocked && !n.mastered],
    ['Nearly there', n => (n.mastery || 0) >= 0.5 && (n.mastery || 0) < 0.8],
    ['Faded', n => !!n.faded],
  ].filter(Boolean);

  // Exactly one filter applies at a time, which makes this a radiogroup with a
  // roving tabindex — not a row of aria-pressed toggles, which announce as
  // independent switches. Same pattern, and the same reasoning, as the
  // confidence row in the quiz.
  const bar = el('div', { class: 'atlas-filters', role: 'radiogroup', 'aria-label': 'Which tiles to show' });
  FILTERS.forEach(([label, test], k) => {
    const b = btn({ class: 'btn ghost small filter-opt' + (k === 0 ? ' picked' : ''),
      role: 'radio', 'aria-checked': k === 0 ? 'true' : 'false',
      tabindex: k === 0 ? '0' : '-1',
      onkeydown: e => {
        if (!['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
        e.preventDefault();
        const all = [...bar.querySelectorAll('[role=radio]')];
        const cur = all.indexOf(e.currentTarget);
        const dir = (e.key === 'ArrowDown' || e.key === 'ArrowRight') ? 1 : -1;
        const nxt = e.key === 'Home' ? all[0]
                  : e.key === 'End' ? all[all.length - 1]
                  : all[(cur + dir + all.length) % all.length];
        nxt.focus(); nxt.click();
      },
      onclick: () => {
        bar.querySelectorAll('[role=radio]').forEach(x => {
          x.classList.remove('picked'); x.setAttribute('aria-checked', 'false'); x.setAttribute('tabindex', '-1'); });
        b.classList.add('picked'); b.setAttribute('aria-checked', 'true'); b.setAttribute('tabindex', '0');
        activeFilter = k; paint();
      } }, label, el('span', { class: 'filter-mark' }, glyph('known', 12), ' Showing'));
    bar.append(b);
  });
  // Mounted empty, filled after it has landed in the document: a live region
  // that arrives with its text already inside it is announced unreliably or
  // not at all.
  const live = el('div', { class: 'atlas-live', role: 'status', 'aria-live': 'polite' });
  const board = el('div', { class: 'atlas-board' });
  page.append(bar, live, board);

  function paint() {
    const [label, test] = FILTERS[activeFilter];
    const selectedDomain = fieldFilter.value;
    const terms = search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    clearPathway.hidden = selectedDomain === 'all' && selectedStage === null && !terms.length;
    stageButtons.forEach(({ button, count }, stage) => {
      button.setAttribute('aria-pressed', String(selectedStage === stage));
      const lessons = g.nodes.filter(node => node.stage === stage && (selectedDomain === 'all' || node.domain === selectedDomain));
      count.textContent = plural(lessons.length, 'lesson');
    });
    board.innerHTML = '';
    let shown = 0;
    // The stagger wants the block's rendered position, and `shown` is not
    // that: it counts topics, so the first field already stood past the cap
    // and every block arrived on the same late beat — caught by a live probe
    // reading eleven identical --i values.
    let blockIndex = 0;
    g.domains.forEach(d => {
      // Filtering only ever reduces the render — a domain with nothing left in
      // it drops out rather than standing as an empty heading.
      if (selectedDomain !== 'all' && selectedDomain !== d.id) return;
      const dnodes = g.nodes.filter(n => n.domain === d.id && test(n)
        && (selectedStage === null || selectedStage === n.stage)
        && terms.every(term => [d.name, n.title, n.goal, n.section, stageLabel(n.stage)]
          .filter(Boolean).join(' ').toLocaleLowerCase().includes(term)));
      if (!dnodes.length) return;
      shown += dnodes.length;
      board.append(domainBlock(d, dnodes, blockIndex++));
    });
    if (!shown) board.append(emptyLeaf('atlas', 'No lessons match this view',
      'Try another field, stage or search. Choose “All fields” in the progress filters to include locked and completed lessons.'));
    live.textContent = '';
    const fieldName = selectedDomain === 'all' ? 'all fields' : domainById(selectedDomain).name;
    clearTimeout(live._timer);
    live._timer = setTimeout(() => { live.textContent = 'Showing ' + shown + ' of ' + g.nodes.length
      + ' lessons · ' + fieldName + ' · ' + (selectedStage === null ? 'all stages' : stageLabel(selectedStage))
      + (activeFilter ? ' · ' + label : '') + '.'; }, 30);
  }

  // Six cells, one per stage, from counts the payload already computes and
  // this page used to reduce to a single total. Progress by stage is the fact
  // a reader actually wants: which band they are in, and which gate is shut.
  function stageStrip(d) {
    const said = d.stages.map(s => stageLabel(s.stage) + ' ' + s.mastered + ' of ' + s.total
      + (s.open ? ', open' : ', gate not open yet'));
    const strip = el('div', { class: 'stage-strip', role: 'img',
      'aria-label': 'By stage — ' + said.join('; ') });
    d.stages.forEach(s => {
      const pct = s.total ? Math.round(100 * s.mastered / s.total) : 0;
      strip.append(el('span', { class: 'ss-cell' + (s.open ? '' : ' shut'),
        title: stageLabel(s.stage) + ' — ' + s.mastered + ' of ' + s.total + ' mastered'
             + (s.open ? '' : ' · gate not open yet') },
        el('i', { style: 'width:' + pct + '%' }),
        el('b', {}, STAGE_NAMES[s.stage].slice(0, 2))));
    });
    return strip;
  }

  function nodeTile(n) {
    const pct = Math.round((n.mastery || 0) * 100);
    const cls = n.mastered ? 'mastered' : (n.unlocked ? 'available' : 'locked');
    // The last node of a field is where the field itself stops knowing —
    // the one tile on this page that nobody has finished. It should not
    // look like one more padlock among forty.
    const frontier = /\.5\.frontier$/.test(n.id);
    // State is never carried by colour alone: each tile takes a drawn mark and
    // says the same thing in words in its accessible name.
    const marks = [];
    const said = [n.title];
    said.push(n.mastered ? 'mastered'
            : !n.unlocked ? 'locked'
            : pct > 0 ? pct + '% mastered'
            : 'open, not started');
    if (n.faded) { marks.push('half'); said.push('faded — proved once, and it has slipped since'); }
    if (n.assumed) {
      marks.push('assumed');
      said.push(n.assumed_stale ? 'assumed from your placement, and that credit has expired'
                                : 'assumed from your placement, not yet proved');
    }
    if (n.access_basis === 'assumed_prerequisites') {
      marks.push('assumed'); said.push('open on assumed foundations');
    }
    if (frontier) said.push('the frontier of this field');
    if (cls === 'locked') said.push('open it to see what unlocks it');
    return btn({
      class: 'node-dot ' + cls + (frontier ? ' frontier' : '') + (n.faded ? ' faded' : '')
             + (n.assumed ? ' assumed' : '') + (n.assumed_stale ? ' assumed-stale' : ''),
      // Per-element geometry, not a themed token: --m is how far this one tile
      // has come, and the gold fills to exactly that point.
      style: '--m:' + pct + '%',
      title: frontier ? 'The edge of what is known — where learning becomes research.'
                      : (n.unlock_requirements ? n.unlock_requirements.join('; ') : (n.goal || '')),
      'aria-label': said.join(' — '),
      onclick: () => { if (n.unlocked || n.mastered) go('node', n.id); else lockedPeek(n); } },
      n.title,
      marks.length ? el('span', { class: 'dot-mark', 'aria-hidden': 'true' }, ...marks.map(m => glyph(m, 12))) : null);
  }

  function domainBlock(d, dnodes, i) {
    // Capped: eleven fields at 40ms is fine, but the cap is what keeps a
    // future twentieth field from making the reader wait for the wall.
    const block = el('section', { class: 'domain-block', 'aria-label': d.name, style: '--i:' + Math.min(i || 0, 8) });
    const total = d.stages.reduce((s, x) => s + x.total, 0);
    // Across 353 tiles the one that matters is the first open, unmastered tile
    // in the field, and finding it used to be a scan by eye. Focus travels with
    // the scroll so a keyboard reader arrives on the tile, not merely near it.
    let frontierTile = null;
    const jump = btn({ class: 'btn ghost small frontier-jump',
      'aria-label': 'Jump to your frontier in ' + d.name,
      onclick: () => {
        if (!frontierTile) return;
        frontierTile.focus({ preventScroll: true });
        frontierTile.scrollIntoView({ block: 'center',
          behavior: reducedMotion() ? 'auto' : 'smooth' });
      } }, glyph('onward', 16), ' My frontier');
    block.append(el('div', { class: 'domain-head' },
      // Same daylight-hex lift as the lesson-card domain tag: themed via
      // --domain-lift so the ten curriculum colours survive the night palette.
      el('div', { class: 'ic', style: `background:color-mix(in srgb, ${d.color}, white var(--domain-lift, 0%))`, 'aria-hidden': 'true' }, domainMark(d, 20)),
      el('div', { class: 'dh-text' }, el('h3', {}, d.name),
        el('div', { class: 'tag' }, d.mastered + ' / ' + total + ' mastered — ' + (d.tagline || '')),
        stageStrip(d)),
      el('a', { class: 'btn ghost small', href: hashFor('maps', ['subject', d.id]) }, 'Subject map'),
      jump));
    for (const stage of stages) {
      const s = stage.i;
      const nodes = dnodes.filter(n => n.stage === s);
      if (!nodes.length) continue;
      const row = el('div', { class: 'stage-row' });
      row.append(el('div', { class: 'stage-label' }, el('strong', {}, stage.name), el('span', {}, stage.span)));
      const nr = el('div', { class: 'node-row' });
      nodes.forEach(n => {
        const tile = nodeTile(n);
        if (!frontierTile && n.unlocked && !n.mastered) frontierTile = tile;
        nr.append(tile);
      });
      row.append(nr); block.append(row);
    }
    // A field with nothing open in it gets no button rather than a dead one.
    if (!frontierTile) jump.remove();
    return block;
  }

  paint();
  const specialistIndex = el('details', { class: 'atlas-specialist-index' },
    el('summary', {}, 'Radiology reference index'));
  quickAccess(specialistIndex, g);
  if (specialistIndex.querySelector('.quick-access')) page.append(specialistIndex);
}
// Quick access — the specialist field as an index rather than a ladder.
//
// Radiology includes a specialist reference library alongside its foundations.
// This panel is the reference route — lesson, quiz and each source
// article, one click from the top of the page, whatever the gates say.
//
// It began as a flat list of five modules. At eighty-odd it would be a wall, so
// it is now what a reference work of this size actually needs: an index, filed
// by section, searchable, with the sections closed until asked for. The lock
// state stays visible on every row, because a shortcut that looks like progress
// is a lie about what the reader has done.
function quickAccess(page, g) {
  const d = g.domains.find(x => x.id === 'radiology');
  if (!d) return;
  const referenceStage = Number.isInteger(d.reference_stage) ? d.reference_stage : 5;
  const nodes = g.nodes.filter(n => n.domain === 'radiology' && n.stage >= referenceStage);
  if (!nodes.length) return;
  const sections = [];
  nodes.forEach(n => {
    const name = n.section || 'Other';
    let sec = sections.find(x => x.name === name);
    if (!sec) sections.push(sec = { name: name, nodes: [] });
    sec.nodes.push(n);
  });
  const locked = nodes.filter(n => !n.unlocked && !n.mastered).length;

  const box = el('section', { class: 'quick-access', 'aria-label': 'Quick access — ' + d.name });
  box.append(el('div', { class: 'qa-head' },
    el('div', { class: 'ic', style: `background:color-mix(in srgb, ${d.color}, white var(--domain-lift, 0%))`, 'aria-hidden': 'true' }, domainMark(d, 18)),
    el('div', {}, el('h3', {}, 'Quick access · ' + d.name),
      el('div', { class: 'tag' }, plural(nodes.length, 'module') + ' across '
        + plural(sections.length, 'section') + ' — open any lesson, quiz or article directly, locked or not.'))));

  // The honest door out of the lock, offered only while there is something
  // locked to open. See POST /api/domain/open: it credits the general-spine
  // groundwork as ASSUMED, never as proved.
  if (locked) box.append(el('div', { class: 'qa-open' },
    btn({ class: 'btn gold small', onclick: () => openField(d, locked) },
      glyph('spark', 15), ' Open this field — I already have the grounding'),
    el('span', { class: 'muted' }, plural(locked, 'module') + ' still gated on the general spine.')));

  const search = el('input', { type: 'search', class: 'qa-search',
    placeholder: 'Filter modules — “stroke”, “LI-RADS”, “paediatric”…',
    'aria-label': 'Filter radiology modules' });
  // The reader at the workstation wants the modules that answer a reporting
  // question, not the whole shelf. One tick narrows eighty-four to those.
  const fwOnly = el('input', { type: 'checkbox', id: 'qa-fw-only' });
  const fwLabel = el('label', { class: 'qa-fw-only', for: 'qa-fw-only' },
    fwOnly, el('span', {}, 'Only modules with a reporting framework'));
  const count = el('div', { class: 'qa-count', role: 'status', 'aria-live': 'polite' });
  box.append(search, fwLabel, count);

  const groups = [];
  sections.forEach(sec => {
    const wrap = el('details', { class: 'qa-section' });
    const sum = el('summary', {}, el('b', {}, sec.name),
      el('span', { class: 'qa-n' }, String(sec.nodes.length)));
    wrap.append(sum);
    const rows = sec.nodes.map(n => {
      const state = n.mastered ? ['mastered', frag(glyph('known', 12), ' mastered')] : (n.unlocked ? ['available', 'open'] : ['locked', 'locked']);
      const row = el('div', { class: 'qa-row' });
      const referenceMeta = [];
      if (n.reference_count) referenceMeta.push(plural(n.reference_count, 'foundation article'));
      if (n.template_count) referenceMeta.push(plural(n.template_count, 'report template'));
      const fw = n.framework;
      row.append(el('div', { class: 'qa-title' },
        el('b', {}, n.title), el('span', { class: 'qa-state ' + state[0] }, state[1]),
        fw ? el('span', { class: 'qa-fw', title: 'Reporting framework — from ' + fw.source },
          fw.name + (fw.template ? ' · template' : '')) : null,
        n.goal ? el('p', { class: 'muted' }, n.goal) : null,
        referenceMeta.length ? el('p', { class: 'qa-reference-meta' }, referenceMeta.join(' · ')) : null));
      row.append(el('div', { class: 'qa-acts' },
        n.reference_count > 0 ? btn({ class: 'btn gold small', 'aria-label': 'Reporting reference — ' + n.title, onclick: () => go('radiology', n.id) }, 'Reporting reference') : null,
        // Eighty identical "Lesson" buttons read as eighty identical buttons to
        // anyone listening; the module name has to travel with each.
        btn({ class: 'btn small', 'aria-label': 'Lesson — ' + n.title, onclick: () => go('node', n.id) }, 'Lesson'),
        btn({ class: 'btn ghost small', 'aria-label': 'Quiz — ' + n.title, onclick: () => startQuiz(n.id) }, glyph('quill', 14), ' Quiz')));
      const arts = el('div', { class: 'qa-arts' });
      (n.articles || []).forEach(a => arts.append(btn({ class: 'node-dot',
        'aria-label': 'Read “' + a + '” — ' + n.title,
        onclick: () => go('reader', { title: a, node: n.id }) }, a)));
      if (arts.children.length) row.append(arts);
      wrap.append(row);
      return { row: row, framework: !!fw,
        hay: [n.title, sec.name, n.goal || '', ...(n.reference_topics || []), ...(n.articles || []),
          fw ? fw.terms || (fw.name + ' ' + fw.source) : ''].join(' ').toLowerCase() };
    });
    groups.push({ wrap: wrap, rows: rows });
    box.append(wrap);
  });

  function filter() {
    const q = search.value.trim().toLowerCase();
    const only = fwOnly.checked;
    let shown = 0;
    groups.forEach(gr => {
      let here = 0;
      gr.rows.forEach(r => {
        const hit = (!q || r.hay.includes(q)) && (!only || r.framework);
        r.row.hidden = !hit;
        if (hit) here++;
      });
      gr.wrap.hidden = here === 0;
      // A search that leaves a section closed has hidden its own results.
      if (q) gr.wrap.open = here > 0;
      shown += here;
    });
    count.textContent = q
      ? shown + (shown === 1 ? ' module matches “' : ' modules match “') + search.value.trim() + '”.'
      : (only ? shown + ' modules carry a reporting framework.' : '');
  }
  search.addEventListener('input', filter);
  fwOnly.addEventListener('change', filter);
  page.append(box);
}

// Opening a specialist field. The confirmation is not a formality: the reader
// is about to be credited with work they have not done here, and the book says
// so plainly before it does it, in the same words the tiles will then use.
function openField(d, locked) {
  openModal({ label: 'Open ' + d.name, dismissable: true, build: (modal, close) => {
    modal.append(el('h2', { style: 'margin-top:0' }, glyph('spark', 20), ' Open ' + d.name + '?'));
    modal.append(el('p', {}, 'This field has '
      + plural(locked, 'module') + ' waiting on earlier lessons in anatomy, physiology and physics — '
      + 'grounding you may well already have.'));
    modal.append(el('p', { class: 'muted' },
      'Say so and the book will take you at your word: it marks that groundwork '
      + '“assumed, not yet proved”, exactly as a placement check would, and opens '
      + 'the field. Nothing is recorded as mastered, no growth is paid, and you can '
      + 'prove any of it later — at which point the assumption gives way to the real thing.'));
    // An assumption the book has never seen proved lapses at six months
    // (ASSUMED_CREDIT_LIFE). Saying so now costs one sentence; finding the
    // field quietly shut half a year later, having been told nothing, is the
    // kind of small betrayal this book does not do.
    modal.append(el('p', { class: 'muted' },
      'In six months the book will ask again, as it does with any assumption it '
      + 'has not seen proved. One click reopens it.'));
    const row = el('div', { style: 'display:flex;gap:10px;margin-top:18px' });
    const go_ = btn({ class: 'btn gold', onclick: async () => {
      go_.disabled = true;
      try {
        const r = await api.post('/api/domain/open', { domain: d.id });
        close();
        toast(d.name + ' is open — ' + plural(r.opened, 'module') + ' of ' + r.total + ' ready.');
        S.state = await api.get('/api/state');
        renderShell(); renderRoute();
      } catch (e) {
        go_.disabled = false;
        toast('The book could not open that field just now — nothing is lost, and you can ask again.');
      }
    } }, 'Open the field');
    row.append(go_, btn({ class: 'btn ghost', onclick: close }, 'Not yet'));
    modal.append(row);
  } });
}
function lockedPeek(n) {
  openModal({ label: n.title + ' locked', dismissable: true, build: (modal, close) => {
    modal.append(el('h2', { style: 'margin-top:0' }, glyph('lock', 20), ' ' + n.title));
    modal.append(el('p', { class: 'muted' }, n.goal || ''));
    modal.append(el('p', { style: 'font-family:var(--sans);font-weight:600;margin-bottom:6px' }, 'To unlock this:'));
    const box = el('div', {});
    // Every requirement here used to be an inert chip: the reader was told the
    // name of a lesson and then left to hunt for it by eye across 353 tiles.
    // The node carries the real prerequisite ids all along (annotated_graph
    // copies the whole node), so the ones that name a lesson become buttons
    // that go to it — the pattern the "Worth refreshing" row already uses.
    const byId = new Map();
    ((S.curriculum && S.curriculum.nodes) || []).forEach(x => byId.set(x.id, x));
    const jumps = (n.prereqs || []).filter(p => {
      const pn = byId.get(p);
      // A prerequisite already mastered is not what is standing in the way.
      return pn && !pn.mastered;
    });
    jumps.forEach(p => box.append(btn({ class: 'req-chip req-jump',
      onclick: () => { close(); go('node', p); } },
      'Master “' + byId.get(p).title + '”',
      el('span', { class: 'go-mark', 'aria-hidden': 'true' }, glyph('onward', 14)))));
    // Prose requirements with no lesson behind them — "Master 4 more Seedling
    // topics" is a statement about the stage gate, not a tile — stay inert.
    // The "Master “X”" strings the server writes are exactly the prereqs
    // rendered as buttons above, so they are dropped rather than said twice.
    (n.unlock_requirements || ['Keep progressing in this field.']).forEach(r => {
      if (jumps.length && /^Master\s+“/.test(r)) return;
      box.append(el('span', { class: 'req-chip' }, r));
    });
    modal.append(box, btn({ class: 'btn gold', style: 'margin-top:16px', onclick: close }, 'Got it'));
  } });
}

/* ---------------- how the book studies you ----------------
   Benchmark 12 asks that the learner be taught HOW to learn, not only what.
   The product had exactly one sentence of that, at the top of this page, and
   a reader could use the deck for a year without ever being told why the book
   insists on a gap, why the cards are shuffled between subjects, why it asks
   how sure they are, or what happens to a question they miss. All four are
   real, all four are already implemented, and a reader who understands them
   grades themselves more honestly — so the explanation is not decoration, it
   is part of the instrument.

   A <details> rather than a permanent wall of text: the reader who wants it
   opens it, and it is closed for the reader who has read it once. Native
   disclosure semantics, so keyboard and screen reader get it for free. */
function studyNote() {
  const d = el('details', { class: 'study-note' });
  d.append(el('summary', {}, glyph('spark', 14), ' How the book studies you'));
  [
    ['Remembering beats re-reading.', 'Reading a page again feels like learning and mostly is not. Being asked, and having to dig the answer out yourself, is what moves it. That is why the book asks before it tells — and why writing your answer down before you turn a card is worth the four seconds.'],
    ['The gap is the point.', 'The book waits a day or two before it will seal a lesson, and it brings a card back just as you are about to lose it. Practising something you already have fresh in mind is comfortable and teaches almost nothing. A little forgetting, then a little effort, is the whole trick.'],
    ['The deck shuffles on purpose.', 'Cards from different subjects are mixed together rather than blocked into neat runs. Blocked practice feels smoother and holds worse: mixing forces you to work out which kind of thing this is, which is what you will have to do when it matters.'],
    ['Knowing what you know.', 'The book asks how sure you are, and afterwards tells you how well you judged it. Being confidently wrong is the most expensive state to be in, and it is invisible until somebody measures it.'],
    ['A question you miss steps aside.', 'When you get one wrong the book shows you the answer straight away — and then that particular question cannot count as proof you know the thing for the next week. Not a penalty: it is simply no longer evidence once you have been told. Other questions still count, and so does that one, a week from now.'],
  ].forEach(([h, body]) => d.append(el('p', {}, el('b', {}, h), ' ' + body)));
  return d;
}

/* ---------------- Review ---------------- */
async function renderMemoryGame(page) {
  const version = _readerContextSeq;
  if (!window.PrimerReviewGame) {
    page.append(errCard({ error: 'The review game could not load. Please reload this page.' }, () => location.reload()));
    return;
  }
  return window.PrimerReviewGame.render(page, {
    el, btn, api, glyph, speakBtn, speakText, stopSpeaking, go,
    refreshStats, flyXP, whenDay, reducedMotion, stage: S.stage,
    isCurrent: () => version === _readerContextSeq && S.view === 'review-game',
  });
}

async function renderReview(page, arg) {
  const short = arg === 'short';
  const data = await guard(page, () => api.get('/api/review/due?limit=30' + (short ? '&dose=short' : '')));
  if (!data) return;
  // A day with a bottom. `goal` is the day's ask, priced by the same server
  // function the quest tile is priced by — a deck that stopped at a different
  // number from the one the tile promised would be worse than one that never
  // stopped. Zero means the deck is excused, not that the day is done.
  const goal = data.goal | 0;
  let bottom = goal > 0 ? Math.min(goal, data.cards.length) : data.cards.length;
  page.append(pagehead('Spaced repetition', 'Strengthen What You Know',
    'The book brings back what you are about to forget, exactly when you are about to forget it. ' + data.stats.due + ' of ' + data.stats.total + ' cards are due.'
    + (bottom < data.cards.length
       ? (short ? ' You asked for a short sitting, so the book asks for ' + bottom + ' of them — the rest keep.'
                : ' Today the book asks for ' + bottom + ' of them.')
       : '')));
  // A short sitting is a smaller door into the same room, and the reader
  // should be able to see the room from it.
  if (short && data.stats.due > bottom) {
    page.append(el('p', { class: 'muted', style: 'margin-top:-6px' },
      btn({ class: 'btn ghost small', onclick: () => go('review') },
        'I have longer after all — show me the whole day')));
  }
  page.append(el('section', { class: 'card review-game-invitation', 'aria-label': 'Play a spaced repetition game' },
    el('div', {}, el('h3', {}, 'Grow your Memory Garden'),
      el('p', { class: 'muted' }, 'Play a short round with your due cards. Recall, reveal, and watch your garden grow as the book schedules your next visit.')),
    btn({ class: 'btn gold', onclick: () => go('review-game') }, glyph('spark', 18), ' Play Memory Garden')));
  page.append(studyNote());
  // An empty deck is good news, and the page should sound like it knows that
  // — one Guide-flavored wink, then the honest reason to come back.
  if (!data.cards.length) {
    page.append(emptyLeaf('review', 'The deck rests ✦',
      'Every card is exactly where it should be — filed, remembered, mostly harmless. '
      + (data.stats.next_due != null
        ? 'The next one comes back ' + whenDay(data.stats.next_due) + '.'
        : 'Learn something new today and the book will have more to bring back tomorrow.')));
    return;
  }
  // The deck is a physical thing: the card you are on sits on top of the ones
  // still to come, and the stack visibly thins as you work through it. "Card
  // 3 of 24" tells you the same fact, but you have to read it.
  const deck = el('div', { class: 'deck' });
  page.append(deck);
  let idx = 0;
  let _cardShownAt = 0;
  let stage = null;
  function draw() {
    _cardShownAt = Date.now();
    const c = data.cards[idx];
    // A fresh .deck-card per card, never innerHTML into the old node: the
    // settle animation lives on the element, and CSS only plays it when the
    // element enters the DOM — mutating children restarts nothing, so the
    // deck's signature settle used to fire once per session and then go dead
    // for cards 2..N. Replacing the node makes every card actually land.
    const fresh = el('div', { class: 'card deck-card' });
    if (stage) stage.replaceWith(fresh); else deck.append(fresh);
    stage = fresh;
    const left = data.cards.length - idx - 1;
    // Two drawn layers sit behind the card, so there are exactly three states
    // to say: none left, one left, more than one. Emitting a 3 as well made
    // depths 2 and 3 render identically — a level the CSS could not show.
    deck.dataset.depth = String(Math.max(0, Math.min(2, left)));
    const progress = el('div', { class: 'q-progress', tabindex: '-1',
      role: 'heading', 'aria-level': '2' },
      'Card ' + (idx + 1) + ' of '
        + (bottom < data.cards.length ? bottom + ' for today' : String(data.cards.length))
        + (c.article ? ' · ' + c.article : ''));
    stage.append(progress);
    // The count above says where the bottom is; the bar shows it coming.
    stage.append(el('div', { class: 'bar deck-bar', role: 'img',
      'aria-label': idx + ' of ' + bottom + ' turned' },
      el('span', { style: `width:${Math.round(100 * idx / Math.max(bottom, 1))}%` })));
    // Every card announces its own count — including the first, which used
    // to leave the reader parked on #page hearing only the generic page
    // label while every later card said "Card N of M". The 20ms delay lands
    // after renderRoute's own page.focus(), so the specific label wins.
    setTimeout(() => progress.focus(), 20);
    // Where the answer and the grading buttons will go. Mounted empty and
    // filled later, so assistive tech has a region to announce into.
    var answerRegion = el('div', { class: 'reveal-region', role: 'status', 'aria-live': 'polite' });
    /* Hear the question, hear the answers, touch one. Flip-and-rate-yourself is
       the weakest retrieval act there is even for an adult, and for a reader at
       stage 0-1 it is not an act at all: nothing on the card could be read, the
       back was written and never spoken, and the four grades were English words
       asking a five-year-old to appraise her own memory. Below stage 2 the card
       asks her to produce the answer first — every part of it out loud, because
       this is the surface her whole streak is built on and she has never been
       able to work it. Stage 2 and up are untouched: SM-2 self-grading is the
       rhythm an older reader already has.

       The distractor is drawn from the deck in hand, preferring a sibling from
       the same node or article (due_cards interleaves them, learner.py:1097) —
       a card from a wildly different topic makes the choice free. */
    const distractor = S.stage <= 1 ? distractorFor(c) : null;
    const key = backAnswer(c.back);
    const opts = distractor ? (Math.random() < 0.5 ? [key, distractor] : [distractor, key]) : null;
    const askAloud = () => opts ? c.front + '. Is it ' + opts[0] + ', or ' + opts[1] + '?' : c.front;
    const promptRow = el('div', { class: 'speak-row' }, S.stage <= 2 ? speakBtn(askAloud, 'Read the card aloud') : null, el('div', { class: 'q-prompt', style: 'min-height:60px;flex:1' }, c.front));
    stage.append(promptRow);
    answerRegion.className = 'q-explain reveal-region';
    answerRegion.style.fontSize = '16px';
    // With two answers on offer the reader's job is to choose one, so the way
    // out becomes the quiet control and the answers become the loud ones.
    const showBtn = btn({ class: 'btn js-show-answer ' + (opts ? 'ghost small' : 'gold'), style: opts ? null : 'width:100%',
      onclick: () => { showBtn.disabled = true; revealBack(c, answerRegion, null, writeIn && writeIn.value.trim()); } },
      'Show answer ', el('kbd', { class: 'key-hint', 'aria-hidden': 'true' }, 'space'));
    if (opts) {
      const recallRow = el('div', { class: 'recall-row', role: 'group', 'aria-label': 'Which one is it?' });
      opts.forEach((text, k) => {
        const b = btn({ class: 'recall-opt',
          onclick: () => answerRecall(c, b, recallRow, answerRegion, sameText(text, backAnswer(c.back))) },
          el('span', { class: 'ro-key', 'aria-hidden': 'true' }, String(k + 1)),
          el('span', { class: 'ro-text' }, text));
        recallRow.append(b);
      });
      stage.append(el('p', { class: 'muted recall-ask' }, 'Which one is it?'), recallRow);
    }
    /* Flip-and-rate-yourself is, in the words of the comment above this one,
       the weakest retrieval act there is — and until now stage 2 and up got
       nothing else. The fix below stage 2 was a forced choice; a forced choice
       for an adult would be *worse*, because recognising one of two answers is
       easier than recalling one. So the older reader is asked to produce
       instead: say it, or write it, before the card turns. Writing is optional
       on purpose — saying it out loud is real retrieval and the book cannot
       hear it — but the field is there, and what the reader put in it is shown
       beside the answer, so the self-grade that follows is a comparison rather
       than a memory of having felt confident. */
    let writeIn = null;
    if (!opts && S.stage >= 2) {
      writeIn = el('input', { type: 'text', class: 'recall-write', 'aria-label': 'Your answer, before you turn the card',
        placeholder: 'Say it out loud, or write it here…',
        onkeydown: e => { if (e.key === 'Enter' && !showBtn.disabled) { e.preventDefault(); showBtn.click(); } } });
      stage.append(writeIn);
    }
    stage.append(showBtn);
    stage.append(answerRegion);
    // One utterance, not two: the question and the two answers travel together
    // so the queue is never cancelled halfway by the second call.
    if (S.stage <= 1) maybeSpeak(askAloud());
  }
  /* A session that ends because it is FINISHED is the strongest single
     predictor of the book being opened again tomorrow, and an infinite queue
     can never end that way — a two-hundred-card backlog just becomes a wall to
     fail against. So the day has a floor and a ceiling: when the ask is met and
     cards remain, the deck says so and offers the way out first. */
  function stopPanel() {
    // A fresh node, never an innerHTML mutation: the settle animation only
    // plays for an element ENTERING the DOM, so mutating the card in place
    // would leave "Keep going" resuming into an animation that never fires.
    const panel = el('div', { class: 'card deck-card deck-stop' });
    if (stage) stage.replaceWith(panel); else deck.append(panel);
    stage = panel;
    // The stack behind the card still has to show what is genuinely left.
    deck.dataset.depth = String(Math.max(0, Math.min(2, data.cards.length - idx)));
    const left = Math.max(0, (data.stats.due || data.cards.length) - idx);
    const head = el('h3', { class: 'stop-head', tabindex: '-1' }, 'A good place to stop ✦');
    panel.append(el('div', { class: 'el-mark', 'aria-hidden': 'true' }, glyph('crown', 30)), head,
      el('p', { class: 'muted stop-body' },
        'That is ' + idx + (idx === 1 ? ' card' : ' cards') + ' turned — every one of them a little harder to forget.'
        + (left ? ' ' + left + ' more are waiting, and they will still be here tomorrow.' : '')));
    const out = btn({ class: 'btn gold', onclick: () => go('today') }, 'Close the deck');
    // The way out takes focus. Defaulting to "Keep going" would quietly turn a
    // stopping point into an upsell, which is the opposite of the point.
    panel.append(el('div', { class: 'stop-row' }, out,
      btn({ class: 'btn ghost', onclick: () => { bottom = data.cards.length; draw(); } }, 'Keep going')));
    setTimeout(() => out.focus(), 20);
  }
  const sameText = (a, b) => String(a == null ? '' : a).trim().toLowerCase() === String(b == null ? '' : b).trim().toLowerCase();
  function writeInFor(st) { return st ? st.querySelector('.recall-write') : null; }
  // The answer alone, never "answer — explanation": on a two-option review
  // the explanation echoed the front, and "tap the option that says the word
  // in the question" won 78% on fact cards.
  function backAnswer(back) { return String(back || '').split(' — ')[0].trim(); }
  function distractorFor(c) {
    const key = backAnswer(c.back);
    // An ordering card's back IS the front's members, so a sibling card's
    // back could be told apart by its words alone (89%). The distractor for
    // an ordering is the same members in a different order.
    const listed = String(c.front || '').split(': ').slice(-1)[0];
    const parts = listed.split(', ').filter(Boolean);
    if (parts.length >= 3 && parts.every(part => key.includes(part))) {
      for (let tries = 0; tries < 8; tries++) {
        const shuffled = parts.slice().sort(() => Math.random() - 0.5);
        if (!sameText(shuffled.join(' '), key)) return shuffled.join(' ');
      }
      // Deterministic fallback: rotating distinct whole members changes order.
      for (let offset = 1; offset < parts.length; offset++) {
        const rotated = parts.slice(offset).concat(parts.slice(0, offset)).join(' ');
        if (!sameText(rotated, key)) return rotated;
      }
    }
    const others = data.cards.filter(x => x.id !== c.id && !sameText(backAnswer(x.back), key));
    if (!others.length) return null;
    const kin = others.filter(x => (c.node_id && x.node_id === c.node_id) || (c.article && x.article === c.article));
    const pool = kin.length ? kin : others;
    return backAnswer(pool[Math.floor(Math.random() * pool.length)].back);
  }
  function answerRecall(c, chosen, row, region, ok) {
    // Never colour-only: the chosen button takes a ✓ or ✗, and when it is wrong
    // the right one is marked too, so the card teaches rather than only scores.
    row.querySelectorAll('.recall-opt').forEach(b => {
      b.disabled = true;
      const isKey = sameText(b.querySelector('.ro-text').textContent, backAnswer(c.back));
      if (b === chosen) { b.classList.add(ok ? 'correct' : 'wrong'); b.prepend(verdictMark(ok)); }
      else if (!ok && isKey) { b.classList.add('correct'); b.prepend(verdictMark(true)); }
    });
    const show = stage.querySelector('.js-show-answer');
    if (show) show.disabled = true;
    haptic(ok ? 'ok' : 'no');
    revealBack(c, region, ok ? 4 : 2);
  }
  function revealBack(c, region, decided, wrote) {
    // Write into the region that is already on the page rather than inserting a
    // pre-filled one: a live region that arrives with its text already in it is
    // announced unreliably, or not at all.
    region.textContent = c.back;
    // What the reader actually produced, set beside the key. Appended AFTER
    // the region's own text so the live announcement leads with the answer.
    if (wrote) {
      const mine = el('p', { class: 'muted wrote-line' }, 'You said: ' + wrote);
      region.append(mine);
    }
    if (writeInFor(stage)) writeInFor(stage).disabled = true;
    // Whichever route turned the card — a produced answer or "Show answer" —
    // the choice is over, so the row goes down here rather than at each caller.
    if (stage) stage.querySelectorAll('.recall-opt').forEach(b => { b.disabled = true; });
    // The front is spoken when the card is drawn; the back was written and
    // never said, which left the flip — the whole point of the deck — silent
    // for the reader who cannot read it. maybeSpeak, not speakText: this is the
    // book talking unprompted, and the voice toggle governs it.
    if (S.stage <= 1) maybeSpeak(decided == null ? c.back
      : (decided >= 4 ? 'Yes. ' + c.back : 'Not yet. It is ' + c.back));
    let row;
    if (decided != null) {
      // She produced the answer, so the grade is already settled. What is left
      // is the beat that lets her see and hear it before the deck moves on.
      row = el('div', { class: 'grade-row', role: 'group', 'aria-label': 'When you are ready' },
        btn({ class: 'btn gold js-next-card', style: 'width:100%', onclick: () => grade(c, decided) },
          'Next card ✦ ', el('kbd', { class: 'key-hint', 'aria-hidden': 'true' }, 'space')));
    } else if (S.stage <= 1) {
      // The two-glyph pair already written for the quiz confidence row. Four
      // words rating your own memory is not a judgement a five-year-old can
      // make, let alone read.
      row = el('div', { class: 'grade-row', role: 'group', 'aria-label': 'Did you know it?' },
        btn({ class: 'btn small grade-btn grade-hard', onclick: () => grade(c, 2) },
          glyph('unsure', 18), ' Not yet ', el('kbd', { class: 'key-hint', 'aria-hidden': 'true' }, '1')),
        btn({ class: 'btn small grade-btn grade-good', onclick: () => grade(c, 4) },
          glyph('known', 18), ' I knew it ', el('kbd', { class: 'key-hint', 'aria-hidden': 'true' }, '2')));
    } else {
      const grades = [[0, 'Blank', 'grade-blank'], [3, 'Hard', 'grade-hard'], [4, 'Good', 'grade-good'], [5, 'Easy', 'grade-easy']];
      row = el('div', { class: 'grade-row', role: 'group', 'aria-label': 'How well did you recall?' });
      grades.forEach(([q, label, cls], k) => row.append(btn({ class: 'btn small grade-btn ' + cls, onclick: () => grade(c, q) },
        label + ' ', el('kbd', { class: 'key-hint', 'aria-hidden': 'true' }, String(k + 1)))));
    }
    stage.append(row);
    setTimeout(() => row.querySelector('button').focus(), 20);
  }
  // The deck at the speed of thought: space turns the card, 1-4 grade it —
  // the convention every serious deck tool has taught reviewers' hands.
  // Buttons stay the visible truth; the keys are a faster route to them, so
  // focus, announcement and disabled-state all keep working unchanged.
  function onKey(e) {
    // Belt-and-braces: renderRoute removes this deterministically on any
    // navigation; this guard covers re-renders that bypass the router.
    if (!stage || !document.contains(stage)) { document.removeEventListener('keydown', onKey); if (_reviewKeyHandler === onKey) _reviewKeyHandler = null; return; }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    if (e.key === ' ') {
      const show = stage.querySelector('.js-show-answer:not([disabled])');
      if (show) { e.preventDefault(); show.click(); return; }
      // Once the card is turned, the same key is the way on to the next one.
      const nxt = stage.querySelector('.js-next-card:not([disabled])');
      if (nxt) { e.preventDefault(); nxt.click(); }
    } else if (/^[1-4]$/.test(e.key)) {
      // There are three layouts now, not one: four self-grades at stage 2 and
      // up, two glyphed ones below it, and — before the card is turned — the
      // two produced answers. Indexing the four grade class names positionally
      // did nothing at all on either of the other two, silently.
      const graded = stage.querySelectorAll('.grade-btn');
      const opts = graded.length ? graded : stage.querySelectorAll('.recall-opt');
      const b = opts[+e.key - 1];
      if (b && !b.disabled) { e.preventDefault(); b.click(); }
    }
  }
  // One live handler at a time: the end-of-deck path re-enters renderReview
  // without passing through renderRoute, so clear any predecessor here.
  if (_reviewKeyHandler) document.removeEventListener('keydown', _reviewKeyHandler);
  _reviewKeyHandler = onKey;
  document.addEventListener('keydown', onKey);
  async function grade(c, q) {
    haptic('tap');
    let r;
    // How long this card took, so the book can eventually tell this reader
    // how long five of them will take *them*. Clamped and discarded server
    // side if it is not a plausible reading; nothing about the schedule, the
    // grade or the XP depends on it.
    const took = _cardShownAt ? (Date.now() - _cardShownAt) / 1000 : null;
    try {
      r = await api.post('/api/review', { card_id: c.id, quality: q, seconds: took });
    } catch (e) {
      toast('The book could not file that one — the card stays right where it is. Nothing is lost.');
      return;  // never silently drop the card
    }
    if (r.xp_gained) flyXP(r.xp_gained);
    if (r.next_days >= 1) toast('Back in ' + Math.round(r.next_days) + (r.next_days < 2 ? ' day' : ' days'));
    else toast('Back again in a few minutes — this one is still settling.');
    idx++;
    if (idx >= bottom && idx < data.cards.length) { stopPanel(); refreshStats(); return; }
    if (idx < data.cards.length) draw();
    else {
      page.innerHTML = '';
      renderReview(page);
      // The end of the deck is still a re-render, and it was the one that
      // dropped focus to <body> — it never goes through renderRoute.
      setTimeout(() => {
        const h = page.querySelector('h2, .pagehead h2');
        if (h) { h.setAttribute('tabindex', '-1'); h.focus(); }
        else { page.setAttribute('tabindex', '-1'); page.focus(); }
      }, 30);
      // The empty-deck state gets a whole Guide-flavoured line; the moment
      // the reader actually earns it was two flat words. It is the end of a
      // sitting, and the book should sound like it noticed.
      toast('The deck is closed for now ✦ Every card you turned is a little harder to forget.');
      refreshStats();
    }
  }
  draw();
}

/* ---------------- Search / Look up ---------------- */
async function renderSearch(page) {
  page.append(pagehead('The whole encyclopedia, inside this book', 'Look Up Anything',
    'Millions of articles. Search a person, a place, an idea — and follow the links wherever they lead.'));
  page.append(el('p', { class: 'epigraph' }, 'Start with a question. Follow what makes you curious.'));
  const input = el('input', { type: 'search', 'aria-label': 'Search', placeholder: 'Search for anything…', autofocus: true });
  const box = el('div', { id: 'searchbox' }, el('span', { class: 'mag', 'aria-hidden': 'true' }, glyph('lookup', 18)), input);
  const results = el('div', { class: 'card', role: 'region', 'aria-label': 'Results', style: 'padding:0;overflow:hidden' });
  // Results arrive asynchronously into a plain landmark, so a screen reader
  // heard nothing at all on a top-level nav destination — not the count, not
  // "No matches", not the failure notice (WCAG 4.1.3). Mounted empty and
  // filled later, the same way every other live region in this file is: one
  // that arrives already containing its text is announced unreliably or not
  // at all.
  const say = el('div', { class: 'search-live', role: 'status', 'aria-live': 'polite' });
  page.append(box, say, results, btn({ class: 'btn ghost small', style: 'margin-top:14px', onclick: surprise }, glyph('dice', 16), ' Surprise me'));
  let timer;
  // Typing searches the shelf only (instant); Enter also asks Wikipedia.
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => runSearch(input.value, results, false, say), 200); });
  input.addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const t = input.value.trim();
    if (t) runSearch(t, results, true, say);
  });
  setTimeout(() => input.focus(), 30);
}
// Typing fires one request per 200ms pause, and the shelf answers faster than
// Wikipedia does — so an earlier, slower query could land after a later one and
// overwrite fresher results with staler ones. Only the most recent request is
// allowed to write; the rest are read and dropped.
let _searchSeq = 0;
async function runSearch(q, results, live = false, say = null) {
  const tell = msg => { if (say) say.textContent = msg; };
  const seq = ++_searchSeq;
  q = q.trim(); if (q.length < 2) { results.innerHTML = ''; tell(''); return; }
  try {
    const data = await api.get('/api/search?q=' + encodeURIComponent(q) + (live ? '&live=true' : ''));
    if (seq !== _searchSeq) return;
    results.innerHTML = '';
    if (!data.results.length) {
      tell('No matches on your shelf.');
      results.append(el('div', { class: 'search-result' }, el('span', { class: 'muted' }, 'No matches on your shelf.')));
      if (!live) results.append(btn({ class: 'search-result', style: 'display:block;width:100%;text-align:left', onclick: () => runSearch(q, results, true, say) }, el('b', {}, glyph('globe', 16), ' Search all of Wikipedia for “' + q + '”')));
      return;
    }
    // The count is the thing a screen-reader user cannot get any other way:
    // sighted readers see the list length at a glance.
    tell(data.results.length + (data.results.length === 1 ? ' result for ' : ' results for ') + q);
    data.results.forEach(r => {
      const src = r.source === 'live' ? 'Wikipedia' : (String(r.source).includes('simple') ? 'Simple English' : 'Your shelf');
      results.append(btn({ class: 'search-result', style: 'display:block;width:100%;text-align:left', onclick: () => go('reader', r.title) },
        el('b', {}, r.title), ' ', el('span', { class: 'src' }, src)));
    });
  } catch (e) {
    if (seq !== _searchSeq) return;
    results.innerHTML = '';
    tell('The index has wandered off — likely the network, never you. Ask again in a moment.');
    results.append(el('div', { class: 'search-result' }, el('span', { class: 'muted' }, 'The index has wandered off — likely the network, never you. Ask again in a moment.')));
  }
}
async function surprise() { try { const r = await api.get('/api/random'); if (r.title) go('reader', r.title); } catch (e) { toast('The dice need a shelf to land on — the book is not carrying a volume yet.'); } }

/* ---------------- Roadmap ---------------- */
async function renderRoadmap(page) {
  const r = await guard(page, () => api.get('/api/roadmap'));
  if (!r) return;
  page.append(pagehead(r.breadth_label, 'Your Path', r.note));
  // The Plan, spoken plainly: a whole education is a civilizational span of
  // time, and the page should carry that weight without ever making it feel
  // like a debt. One quiet epigraph does the work.
  page.append(el('p', { class: 'epigraph' },
    'The Plan is long, and the Plan holds — one reading at a time.'));
  const head = el('div', { class: 'grid three' });
  head.append(
    statCard(r.estimated_years, 'years, as the Plan foresees', r.within_promise ? 'var(--green-ink)' : 'var(--accent)'),
    statCard(r.nodes_mastered + ' / ' + r.nodes_total, 'topics mastered', 'var(--gold-ink)'),
    statCard(r.hours_per_week + 'h', 'per week', 'var(--accent-2)'),
    statCard(r.total_hours ? r.total_hours.toLocaleString() : '—', 'hours in the whole plan', 'var(--ink-soft)'));
  page.append(head);
  page.append(el('div', { style: 'margin:18px 0' },
    btn({ class: 'btn ghost small', onclick: () => offerPlacement(S.state.profile.domains) },
      glyph('target', 16), ' Check my level again')));
  // How the number above was arrived at. The server publishes its workings —
  // the reader's measured reading rate, the maintenance cost per topic, how
  // much of the mastered count is assumed rather than proven — and for a long
  // time published them to nobody: computed, returned, and rendered nowhere.
  // An estimate the reader cannot inspect is an estimate they have to take on
  // trust, which is the one thing a book pricing ten years of their life must
  // not ask.
  page.append(pricingNote(r));
  page.append(sectionLabel('The Plan, year by year'));
  const tl = el('div', { class: 'timeline' });
  r.timeline.forEach(y => tl.append(el('div', { class: 'tl-year' }, el('div', { class: 'yr' }, 'Year ' + y.year), el('div', { class: 'ms' }, y.milestones.join(' · ')))));
  // The Plan ends where plans must: at the edge of the known. A terminus
  // marker, hollow where the year-dots are solid.
  tl.append(el('div', { class: 'tl-year tl-end' }, el('div', { class: 'yr' }, 'The Frontier'),
    el('div', { class: 'ms muted' }, 'Where the known ends, and your own work begins.')));
  page.append(tl);
  if (r.stages.length) {
    page.append(sectionLabel('What remains, epoch by epoch'));
    const g = el('div', { class: 'grid two' });
    r.stages.forEach(s => g.append(el('div', { class: 'card' }, el('b', {}, s.name + ' — ' + s.span), el('p', { class: 'muted', style: 'margin:4px 0 0' }, s.nodes_remaining + ' topics · ~' + s.hours_remaining + ' hours'))));
    page.append(g);
  }
}
function pricingNote(r) {
  const rate = r.instructional_rate || {};
  const lines = [];
  if (rate.measured) {
    const pct = Math.round((rate.factor - 1) * 100);
    const pace = pct === 0 ? 'at the pace the book expects'
      : pct > 0 ? Math.abs(pct) + '% slower than the book expects'
      : Math.abs(pct) + '% faster than the book expects';
    lines.push('Your longest reading visits were ' + pace + ' — about ' + rate.per_article + ' minutes per title across '
      + rate.articles + ' articles' + (rate.clamped ? ', held at the limit the plan allows' : '')
      + ' — only assigned-article reading is adjusted. Visits do not establish article completion; returning to finish a piece can make this estimate too short.'
      + (rate.clamped && rate.factor > 1
         ? ' The reading allowance is capped; your reading may take longer.'
         : ''));
  } else {
    const need = rate.min_articles || 20;
    const mins = rate.min_minutes || 100;
    lines.push('Your reading pace is not measured yet, so the hours above are priced at the '
      + 'book\'s own figure. After about ' + need + ' articles and ' + Math.round(mins / 60)
      + ' hours of reading its article allowance will use your pace.');
  }
  lines.push('An article starts at six minutes. Each topic also includes instruction, practice and assessment; those hours do not change with reading speed.');
  if (typeof r.srs_minutes_per_node === 'number') {
    lines.push('Each topic also carries about ' + Math.round(r.srs_minutes_per_node)
      + ' minutes of later review, so that what is learned stays learned.');
  }
  if (typeof r.nodes_assumed === 'number' && r.nodes_assumed > 0) {
    lines.push(r.nodes_assumed + ' of the topics counted as covered are assumed from your placement '
      + 'rather than proved at the page. They can be checked at any time.');
  }
  return el('details', { class: 'card pricing-note' },
    el('summary', {}, 'How these hours were arrived at'),
    ...lines.map(t => el('p', { class: 'muted', style: 'margin:6px 0 0' }, t)));
}
function statCard(big, label, color) { return el('div', { class: 'card', style: 'text-align:center' }, el('div', { style: `font-size:40px;color:${color};font-weight:600` }, big), el('div', { class: 'muted' }, label)); }

/* ---------------- Journey (journal) ---------------- */
async function renderJourney(page) {
  const j = await guard(page, () => api.get('/api/journal'));
  if (!j) return;
  page.append(pagehead('The story of your learning', 'Your Journey',
    'Every topic you have truly mastered and every stage you have climbed — the record of who you are becoming.'));
  // The chronicle register: this page is the reader's own historical record,
  // and it should sound like one — set down, not displayed.
  page.append(el('p', { class: 'epigraph' }, 'Set down in the Book, in the order it happened.'));
  if (j.best_streak > 0) {
    page.append(el('p', { class: 'muted', style: 'margin-top:-8px' },
      glyph('flame', 15), ' Best streak: ' + j.best_streak + ' day' + (j.best_streak === 1 ? '' : 's') +
      ' — kept even after a streak breaks, so it never disappears.'));
  }
  if (!j.items.length) { page.append(emptyLeaf('journey', 'Your journey begins ✦', 'Nothing is written here yet — which is how every chronicle starts. Master your first lesson and the book will set it down.')); return; }
  const tl = el('div', { class: 'timeline' });
  j.items.forEach(it => {
    if (it.kind === 'ascension') {
      // An ascension is an epoch boundary in the chronicle, not one more
      // entry — inscribed larger, ringed in gold, the timeline's punctuation.
      tl.append(el('div', { class: 'tl-year tl-epoch' }, el('div', { class: 'yr' }, glyph('spark', 14), ' A New Epoch'), el('div', { class: 'ms' }, el('span', { class: 'jbadge' }, glyph('crown', 15)), 'You became a ' + it.name + ' — ' + (it.title || ''))));
    } else if (it.kind === 'chapter') {
      tl.append(el('div', { class: 'tl-year' }, el('div', { class: 'yr' }, 'Chapter ' + (it.number || '')), el('div', { class: 'ms' }, el('span', { class: 'jbadge' }, glyph('story', 15)), it.title || 'A chapter of your story')));
    } else {
      const d = it.domain ? domainById(it.domain) : { icon: '✓', name: '' };
      tl.append(el('div', { class: 'tl-year' }, el('div', { class: 'yr' }, d.name || 'Mastered'), el('div', { class: 'ms' }, el('span', { class: 'jbadge' }, glyph('known', 15)), it.title || it.node_id)));
    }
  });
  page.append(tl);
}

/* ---------------- account ----------------
   Who is reading. Every reader is a family profile, a name with a PIN; a
   parent also reaches the Family page, where the household is managed. A
   local book nobody has made profiles for yet offers to set them up. */
async function renderAccount(page) {
  const acct = await guard(page, () => api.get('/api/account'));
  if (!acct) return;
  page.append(pagehead('Whose book this is', 'Account',
    'Each reader has a profile of their own: a name and a four-digit PIN. ' +
    'Parents look after the family\u2019s profiles and the settings children cannot change.'));

  const idCard = el('div', { class: 'card' });
  if (acct.profiles_enabled) {
    idCard.append(
      el('p', {}, 'Reading as ', el('b', {}, acct.name), ' (' + (acct.is_parent ? 'parent' : 'child') + ')'),
      el('div', { style: 'display:flex;gap:10px;flex-wrap:wrap' },
        acct.is_parent ? btn({ class: 'btn gold', onclick: () => location.assign('/family') }, 'Family') : null,
        btn({ class: 'btn ghost', onclick: async () => {
          try { await api.post('/api/profiles/sign-out'); } catch (e) { /* leaving either way */ }
          location.assign('/sign-in');
        } }, 'Switch profile')));
  } else {
    idCard.append(
      el('p', { class: 'muted' },
        'This book has no family profiles yet. Make one to give each reader a name and a PIN.'),
      btn({ class: 'btn gold', onclick: () => location.assign('/sign-in') }, 'Set up profiles'));
  }
  page.append(idCard);

  page.append(sectionLabel('Level, by subject'));
  page.append(el('p', { class: 'epigraph' },
    'The book places you by age at the start, and by what you go on to prove. ' +
    'Slide a subject ahead or behind that on its own — the rest keep the ' +
    'level everything else uses.'));

  const prof = S.state.profile;
  const chosen = new Set(prof.domains || []);
  const domains = chosen.size ? S.domains.filter(d => chosen.has(d.id)) : S.domains;
  if (!domains.length) {
    page.append(emptyLeaf('path', 'No subjects chosen yet',
      'Choose a field from your profile and its slider will appear here.'));
    return;
  }
  if (!acct.is_parent) {
    page.append(el('p', { class: 'muted' }, 'A parent can change these from the Family page.'));
  }
  const domainStage = Object.assign({}, (prof.settings || {}).domain_stage || {});
  async function save(domainId, stage) {
    domainStage[domainId] = stage;
    try {
      await api.post('/api/profile/settings', { domain_stage: domainStage });
      S.state = await api.get('/api/state');
    } catch (e) { toast('That level did not save just now — try nudging it again.'); }
  }
  const slidersCard = el('div', { class: 'card' });
  domains.forEach(d => {
    const current = Number.isFinite(domainStage[d.id]) ? domainStage[d.id] : (prof.stage || 0);
    const out = el('b', {}, STAGE_NAMES[current]);
    const input = el('input', {
      type: 'range', min: 0, max: 5, step: 1, value: current, disabled: acct.is_parent ? null : 'disabled',
      'aria-label': d.name + ' level', 'aria-valuetext': STAGE_NAMES[current],
      oninput: e => {
        syncRangeFill(e.target);
        const v = +e.target.value;
        out.textContent = STAGE_NAMES[v];
        e.target.setAttribute('aria-valuetext', STAGE_NAMES[v]);
      },
      onchange: e => save(d.id, +e.target.value),
    });
    slidersCard.append(el('label', { class: 'field', style: 'margin-bottom:16px;display:block' },
      el('span', { style: 'display:flex;justify-content:space-between;align-items:center' },
        el('span', {}, domainMark(d, 15), ' ' + d.name), out),
      input));
  });
  slidersCard.querySelectorAll('input[type=range]').forEach(syncRangeFill);
  page.append(slidersCard);
}

/* ---------------- Your Story ---------------- */
async function renderStory(page) {
  const st = await guard(page, () => api.get('/api/story'));
  if (!st) return;
  page.append(pagehead('The book that is being written about you', st.title, st.about));
  const earned = st.chapters.filter(c => c.read && !c.set_aside).length;
  const total = st.chapters.filter(c => !c.set_aside).length;
  page.append(el('p', { class: 'muted', style: 'margin-top:-8px' },
    earned + ' of ' + total + ' chapters earned.'));
  st.chapters.forEach((c, i) => {
    // The reader's own chapter number, counted by the server over the reader's
    // own story. Numbering from the raw array index let the page head a card
    // "Chapter 19" while the line above it said the story was 15 chapters long.
    const no = Number.isFinite(c.number) ? c.number : (i + 1);
    if (c.set_aside) {
      page.append(el('div', { class: 'card card-quiet' },
        // No number: a chapter belonging to a field this reader never chose is
        // not their chapter seven, it is outside their story altogether.
        el('div', { class: 'kicker' }, 'Set aside'),
        btn({ class: 'unstyled card-open', onclick: () => openStory(c, false, null) },
          el('h3', { style: 'font-size:18px;margin:0' }, glyph('moon', 16), ' ' + c.title)),
        el('p', { class: 'muted' }, 'This one belongs to a field you did not choose — open it any time.')));
    } else if (c.read) {
      const card = el('div', { class: 'card lesson-card' });
      card.append(el('div', { class: 'kicker' }, 'Chapter ' + no + ' · read'),
        btn({ class: 'unstyled card-open', onclick: () => openStory(c, false, null) },
          el('h3', { style: 'font-size:19px' }, glyph('story', 17), ' ' + c.title)),
        el('p', { class: 'muted' }, (c.text[0] || '').slice(0, 120) + '…'));
      page.append(card);
    } else if (c.current) {
      // The chapter you are on is the one always-dark surface in the page
      // flow, so it uses the same chrome vars as the spine and the tutor
      // panel. It was hardcoded brown, which left it the one muddy tile on
      // an otherwise phosphor page once the night palette turned.
      const card = el('div', { class: 'card story-current' });
      card.append(el('div', { class: 'kicker' }, 'Chapter ' + no + ' · you are here'),
        el('h3', {}, c.title),
        el('p', {}, (c.text[0] || '').slice(0, 160) + '…'),
        btn({ class: 'btn gold', style: 'margin-top:8px', onclick: () => openStory(c, st.can_advance, st.needs) }, glyph('story', 16), ' Read this chapter'));
      if (st.needs && !st.can_advance) card.append(el('p', { class: 'story-needs' },
        st.needs.faded ? storyWaitingText(st.needs) : 'Opens when you prove ' + storyWaitingText(st.needs) + '.'));
      page.append(card);
    } else {
      page.append(el('div', { class: 'card card-quiet' },
        el('div', { class: 'kicker' }, 'Chapter ' + no),
        el('h3', { style: 'font-size:18px' }, glyph('lock', 17), ' Not yet written'),
        el('p', { class: 'muted' }, 'Keep learning — this page is waiting for you.')));
    }
  });
}

/* ---------------- Library ---------------- */
// Shelf room, said the way a person says it. 0.94 GB is a number off a
// manifest; "about a gigabyte" is what you tell someone deciding.
function shelfRoom(gb) {
  const n = Number(gb) || 0;
  // "About a gigabyte" for a 0.4 GB volume is a small lie, and the book does
  // not tell those; below a gigabyte the honest, decision-shaped answer is
  // that it is under one.
  if (n < 1) return 'under a gigabyte';
  if (n < 10) return 'about ' + (Math.round(n * 10) / 10) + ' GB';
  return 'about ' + Math.round(n) + ' GB';
}
async function renderLibrary(page) {
  const data = await guard(page, () => api.get('/api/library'));
  if (!data) return;
  page.append(pagehead('The book contains other books', 'The Shelf',
    'Whole libraries can be bound into this one and kept — every page of them yours, with no wire and no one\u2019s permission. Choose what you would like the book to carry.'));
  page.append(el('p', { class: 'epigraph' }, 'A vault does not ask permission to remember. Once shelved, always at hand — no wire required.'));
  const st = data.status;
  page.append(el('div', { class: 'card' },
    el('b', {}, glyph('shelf', 16), ' On your shelf: ' + (st.archives.length || 'no') + ' volume' + (st.archives.length === 1 ? '' : 's')),
    // Room and page-count stay: a reader deciding whether to give up sixty
    // gigabytes of their machine is owed the number. It is the register
    // around the number that had to change — "Installed", "archive", "MB".
    el('p', { class: 'muted', style: 'margin:4px 0 0' }, st.archives.map(a => a.title + ' — ' + a.articles.toLocaleString() + ' entries, ' + shelfRoom(a.size_mb / 1024) + ' of room').join(' · ') || 'Nothing bound in yet.'),
    el('p', { class: 'muted', style: 'margin:6px 0 0' }, st.cached_articles === 1
      ? 'One further page has been copied down from your reading and kept.'
      : st.cached_articles.toLocaleString() + ' further pages have been copied down from your reading and kept.')));
  // A download can run for minutes to hours, polled by wiping and rebuilding
  // this whole page every 3s — the same shape of update Look Up's results
  // and the tutor's replies already learned to announce, just never carried
  // here: a screen-reader user watching a download had no way to know it was
  // moving, or had finished, until they happened to re-visit the page.
  const say = el('div', { class: 'lib-live', role: 'status', 'aria-live': 'polite' });
  page.append(say);
  data.catalog.forEach(item => {
    const c = el('div', { class: 'card lib-item' });
    // The catalogue blurb ends in its own "~110 GB."; the button beside it now
    // says the same thing in the book's words, and saying it twice in two
    // registers is exactly the seam this round is closing.
    const meta = el('div', { class: 'meta' }, el('b', {}, item.title),
      el('p', {}, String(item.blurb).replace(/\s*~[\d.]+\s*GB\.?\s*$/, '')));
    const right = el('div', {});
    if (item.installed) right.append(el('span', { class: 'badge installed' }, glyph('known', 12), ' On your shelf'));
    else if (item.download && item.download.status === 'downloading') {
      const pct = item.download.total ? Math.round(100 * item.download.bytes / item.download.total) : 0;
      right.append(el('span', { class: 'badge big' }, 'Copying in — ' + pct + '%'), el('div', { class: 'bar', style: 'width:120px;margin-top:6px' }, el('span', { style: `width:${pct}%` })));
    } else right.append(btn({ class: 'btn small', onclick: () => downloadArchive(item.key) }, 'Copy it in · ' + shelfRoom(item.approx_gb)));
    c.append(meta, right); page.append(c);
  });
  // A colophon, which is what a book calls the note about where its pages came
  // from. The names stay — Wikipedia and Kiwix are owed attribution, and the
  // book is not in the business of pretending it wrote the encyclopedia — but
  // they are set as a credit rather than as a system requirements panel.
  page.append(el('p', { class: 'muted colophon', style: 'margin-top:14px' },
    'These volumes are copied in from Wikipedia and its sister works, carried by the Kiwix project, which keeps them free for anyone to hold. The complete English edition with pictures asks for about 110 GB of room; without pictures, about 60; the Simple English edition, one to three.'));
  const downloading = data.downloads.filter(d => d.status === 'downloading');
  if (downloading.length) {
    const named = downloading.map(d => {
      const entry = data.catalog.find(c => c.key === d.key);
      const pct = d.total ? Math.round(100 * d.bytes / d.total) : 0;
      return (entry ? entry.title : d.key) + ' ' + pct + '%';
    });
    // A live region inserted with its text already inside it is announced
    // unreliably or not at all — mount empty (above), fill after the node
    // has actually landed in the document.
    setTimeout(() => { say.textContent = 'Copying in: ' + named.join(', '); }, 30);
    setTimeout(() => { if (S.view === 'library') renderRoute(); }, 3000);
  }
}
async function downloadArchive(key) {
  try {
    const r = await api.post('/api/library/download', { key });
    // The refusal reason ("unknown catalog key", "could not resolve download
    // URL (offline?)") is a note between the book and its own machinery. The
    // reader gets the book's sentence; the diagnosis goes to the console,
    // where whoever is debugging can still read it.
    if (r.error) { console.warn('[primer] shelf refused:', r.error); toast('The book could not begin that volume just now — nothing is lost, and you can ask again.'); return; }
    toast('The book has begun copying it in. Go on reading — it copies while you read.'); renderRoute();
  }
  catch (e) { toast('The shelf is out of reach — likely the network, never you. The book will fetch it when you are back online.'); }
}

/* ---------------- accessible modal ---------------- */
let _modalStack = [];
function closeBtn(close) { return btn({ class: 'modal-close', 'aria-label': 'Close', title: 'Close (Esc)', onclick: close }, '×'); }
function openModal({ label, build, dismissable = false, dismissLabel = 'Close', dark = false, onClose = null }) {
  const prevFocus = document.activeElement;
  const ov = el('div', { id: 'overlay' });
  const modal = el('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': label || 'Dialog', tabindex: '-1' });
  // Same story as the chapter card: the dark modal is a chrome surface, and
  // hardcoding its brown left it behind when the night palette turned.
  if (dark) modal.classList.add('on-dark');
  // Fires once, however the dialog was dismissed — button, Escape, or the
  // scrim. Ceremonies queue on this: a stage ascension that arrives while the
  // reader is mid-chapter has to wait for the chapter, not land on top of it.
  let closed = false;
  function close() {
    ov.remove(); _modalStack = _modalStack.filter(m => m !== entry);
    document.removeEventListener('keydown', onKey);
    if (prevFocus && prevFocus.focus) prevFocus.focus();
    if (!closed) { closed = true; if (onClose) onClose(); }
  }
  const entry = { ov, close };
  _modalStack.push(entry);
  if (dismissable) modal.append(closeBtn(close));
  build(modal, close);
  ov.append(modal); document.body.append(ov);
  if (dismissable) ov.addEventListener('click', e => { if (e.target === ov) close(); });
  function onKey(e) {
    if (_modalStack[_modalStack.length - 1] !== entry) return;
    if (e.key === 'Escape' && dismissable) { e.preventDefault(); close(); }
    if (e.key === 'Tab') {
      // Disabled and hidden controls cannot take focus; including them made
      // `first`/`last` unfocusable, so preventDefault() would strand Tab.
      const f = [...modal.querySelectorAll(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
        // closest(), not the element's own attribute: a control inside an
        // aria-hidden wrapper is just as invisible to AT as one marked itself,
        // and counting it as tabbable puts a phantom at either end of the trap.
        .filter(x => !x.disabled && !x.closest('[aria-hidden="true"]')
                  // Not offsetParent: that is null for any position:fixed
                  // control inside the dialog, which would silently fall out
                  // of the trap and break the first/last wrap. A box on the
                  // page is the actual question being asked.
                  && x.getClientRects().length > 0);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  }
  document.addEventListener('keydown', onKey);
  setTimeout(() => { const f = modal.querySelector('button:not(.modal-close), input, [href]'); (f || modal).focus(); }, 30);
  return entry;
}

// Node QA imports the same functions without starting a reader session. Browser
// scripts have no CommonJS module object and retain the normal bootstrap path.
if (typeof module !== 'undefined' && module.exports) {
  module.exports = Object.freeze({ histologyFigure, radiologyPresentation, attachPictureHandlers, pictureCaptionElement, reportingGuard, renderRadiologyReference,
    walkthroughPrompts, walkthroughFirstPrompt, walkthroughInsert, walkthroughReport, walkthroughFigure, sourceAtlasFigure, sourceMotionFrameAtTime, lessonSourceGallery, sourceStudyReference, referenceFrameIndex });
} else boot().catch(e => {
  // A boot that fails only because there is no reader yet is not an error at
  // all — send them to the first page instead of the error card. This needs
  // the domain list to draw its picker, so it only applies once we have one.
  if (isNoProfile(e) && S.domains.length) return toOnboarding();
  // Boot failures use the same factual, retryable error as other pages.
  const root = $('#root');
  root.innerHTML = '';
  root.append(el('div', { style: 'max-width:560px;margin:12vh auto 0;padding:0 20px' },
    errCard({ error: String((e && (e.error || e.message)) || e) }, () => location.reload())));
});
