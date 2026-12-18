/* Suggested edits. An adult writes them and follows their status; the
   owner reads them all and answers each one. Text is set as text. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const STATUS = { new: 'New', accepted: 'Accepted', implemented: 'Implemented', declined: 'Declined' };
  let owner = false, items = [], show = 'open';
  const params = new URLSearchParams(location.search);
  let nodeId = params.get('node') || null;

  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (k === 'class') n.className = v;
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else if (v === true) n.setAttribute(k, '');
      else if (v !== false && v != null) n.setAttribute(k, v);
    });
    kids.flat().forEach(k => k != null && n.append(k));
    return n;
  }
  function error(msg) {
    $('err').textContent = msg || '';
    $('err').classList.toggle('hidden', !msg);
    if (msg) $('err').scrollIntoView({ block: 'center' });
  }
  async function call(method, path, body) {
    const r = await fetch(path, { method, credentials: 'same-origin',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined });
    if (r.status === 401) { location.assign('/sign-in?next=/feedback'); return new Promise(() => {}); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || 'That did not work. Try again.');
    return data;
  }
  function when(t) {
    return new Date(t * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
  }
  function lessonLink(item) {
    if (!item.node_id) return null;
    return el('a', { href: '/#/node/' + encodeURIComponent(item.node_id) }, item.node_title || item.node_id);
  }

  function card(item) {
    const meta = el('div', { class: 'muted' },
      owner ? item.author + ' · ' : '', when(item.created_at),
      item.node_id ? [' · about ', lessonLink(item)] : null);
    const head = el('div', { class: 'card-head' },
      el('div', {},
        el('h2', { style: 'font-size:17px' }, el('span', { class: 'badge' + (item.status === 'new' ? ' warn' : '') }, STATUS[item.status])),
        meta));
    const body = el('p', { class: 'feedback-body' }, item.body);
    const parts = [head, body];
    if (owner) {
      const note = el('textarea', { rows: '2', maxlength: '1000', 'aria-label': 'Note back to ' + item.author,
        placeholder: 'A note back (optional)' });
      note.value = item.note || '';
      const buttons = ['accepted', 'implemented', 'declined', 'new'].filter(s => s !== item.status).map(s =>
        el('button', { type: 'button', class: s === 'declined' ? 'ghost danger' : 'ghost',
          onclick: () => answer(item, { status: s, note: note.value }) },
          s === 'new' ? 'Mark new' : 'Mark ' + STATUS[s].toLowerCase()));
      parts.push(el('label', { class: 'stack' }, el('span', {}, 'Your note'), note),
        el('div', { class: 'row' }, buttons,
          el('button', { type: 'button', class: 'ghost', onclick: () => answer(item, { note: note.value }) }, 'Save note')));
    } else if (item.note) {
      parts.push(el('p', {}, el('b', {}, 'Reply: '), item.note));
    }
    return el('section', { class: 'card' }, parts);
  }

  async function answer(item, patch) {
    try { await call('POST', '/api/feedback/' + item.id, patch); error(''); load(); }
    catch (e) { error(e.message); }
  }

  function draw() {
    const list = $('list');
    list.textContent = '';
    const shown = owner && show === 'open'
      ? items.filter(i => i.status === 'new' || i.status === 'accepted') : items;
    if (!shown.length) {
      list.append(el('p', { class: 'muted' }, owner
        ? (show === 'open' ? 'Nothing waiting. Every suggestion has an answer.' : 'No suggestions yet.')
        : 'You have not sent any suggestions yet.'));
    }
    shown.forEach(i => list.append(card(i)));
    if (owner) {
      const filters = $('filters');
      filters.textContent = '';
      [['open', 'Waiting'], ['all', 'All']].forEach(([key, label]) => filters.append(
        el('button', { type: 'button', class: key === show ? 'ghost on' : 'ghost', 'aria-pressed': String(key === show),
          onclick: () => { show = key; draw(); } }, label)));
      filters.classList.remove('hidden');
    }
  }

  async function load() {
    const data = await call('GET', '/api/feedback');
    owner = !!data.owner;
    items = data.items;
    $('title').textContent = owner ? 'Suggestions' : 'Feedback';
    $('lede').textContent = owner
      ? 'Edits the other adults have suggested. Mark each one accepted, implemented or declined; they see the status and your note.'
      : 'Suggest an edit to the book: something wrong, unclear or missing. The book’s owner reads every suggestion and marks what happens to it.';
    $('list-title').textContent = owner ? 'Inbox' : 'Your suggestions';
    $('compose').classList.toggle('hidden', owner);
    draw();
  }

  async function describeLesson() {
    if (!nodeId) return;
    const about = $('about');
    try {
      const node = await call('GET', '/api/curriculum/node/' + encodeURIComponent(nodeId) + '/navigation');
      const title = (node.current && node.current.title) || nodeId;
      about.textContent = '';
      about.append('About the lesson ', el('b', {}, title), ' ',
        el('button', { type: 'button', class: 'ghost', onclick: () => { nodeId = null; about.classList.add('hidden'); } }, 'Not about this lesson'));
      about.classList.remove('hidden');
      $('back').setAttribute('href', '/#/node/' + encodeURIComponent(nodeId));
    } catch (e) { nodeId = null; }
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('add-form').addEventListener('submit', async e => {
      e.preventDefault();
      const body = $('add-body').value.trim();
      if (!body) return error('Write the suggestion first.');
      try {
        await call('POST', '/api/feedback', { body, node_id: nodeId });
        $('add-form').reset();
        error('');
        load();
      } catch (err) { error(err.message); }
    });
    load().then(describeLesson).catch(e => error(e.message));
  });
})();
