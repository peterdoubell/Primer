/* The parent's page: everyone who reads this copy. Names are set as text. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  let me = null, owner = null, iAmOwner = false;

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
    if (r.status === 401) { location.assign('/sign-in?next=/family'); return new Promise(() => {}); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || (Array.isArray(data.detail) ? 'Check what you typed and try again.' : 'That did not work. Try again.'));
    return data;
  }
  function ago(t) {
    if (!t) return 'not yet';
    const s = Date.now() / 1000 - t;
    if (s < 3600) return 'within the hour';
    if (s < 86400) return 'today';
    const d = Math.floor(s / 86400);
    return d === 1 ? 'yesterday' : d + ' days ago';
  }
  function stat(value, label) { return el('div', { class: 'stat' }, el('b', {}, String(value)), el('span', {}, label)); }

  function askPin(title) {
    const v = prompt(title + '\n\nType four digits.');
    if (v == null) return null;
    if (!/^\d{4}$/.test(v)) { error('A PIN is exactly four digits.'); return null; }
    return v;
  }

  function card(p) {
    const pr = p.progress;
    const isMe = p.id === me, isOwner = p.id === owner;
    // Only the owner changes the owner's profile, and nobody removes it.
    const locked = isOwner && !iAmOwner;
    const head = el('div', { class: 'card-head' },
      el('div', { class: 'avatar' + (p.role === 'child' ? ' child' : ''), 'aria-hidden': 'true' },
        (Array.from(p.name.trim())[0] || '?').toUpperCase()),
      el('div', {},
        el('h2', {}, p.name,
          el('span', { class: 'badge' }, p.role === 'child' ? 'Child' : 'Parent'),
          isOwner ? el('span', { class: 'badge' }, 'Owner') : null,
          isMe ? el('span', { class: 'badge' }, 'You') : null,
          p.locked ? el('span', { class: 'badge warn' }, 'Locked') : null),
        el('div', { class: 'muted' }, pr.onboarded
          ? pr.stage + (pr.age ? ' · age ' + Math.floor(pr.age) : '') + ' · last read ' + ago(pr.last_active)
          : 'Has not opened the book yet')));
    const body = [head];
    if (pr.onboarded) {
      body.push(el('div', { class: 'stats' },
        stat(pr.streak_days, 'day streak'), stat(pr.mastered, 'mastered'),
        stat(pr.xp, 'XP in all'), stat(pr.xp_today, 'XP today')));
      if (pr.recent.length) {
        body.push(el('h3', {}, 'Recently mastered'),
          el('ul', { class: 'recent' }, pr.recent.map(r => el('li', {}, r.title + ' · ' + ago(r.at)))));
      }
      if (p.role === 'child') body.push(settings(p));
    }
    const actions = el('div', { class: 'row' },
      locked ? null : el('button', { type: 'button', class: 'ghost', onclick: () => rename(p) }, 'Rename'),
      locked ? null : el('button', { type: 'button', class: 'ghost', onclick: () => resetPin(p) }, p.locked ? 'Reset PIN and unlock' : 'Reset PIN'),
      isMe || isOwner ? null : el('button', { type: 'button', class: 'ghost danger', onclick: () => remove(p) }, 'Remove'));
    body.push(actions);
    return el('section', { class: 'card' }, body);
  }

  function settings(p) {
    const s = p.progress.settings;
    async function save(patch) {
      try { await call('POST', '/api/family/' + p.id + '/settings', patch); error(''); }
      catch (e) { error(e.message); load(); }
    }
    const hours = el('input', { type: 'number', min: '0.5', max: '40', step: '0.5', value: p.progress.hours_per_week || 3,
      onchange: e => save({ hours_per_week: +e.target.value }) });
    const pron = el('select', { onchange: e => save({ pronouns: e.target.value }) },
      el('option', { value: 'she', selected: s.pronouns === 'she' }, 'she / her'),
      el('option', { value: 'he', selected: s.pronouns === 'he' }, 'he / him'));
    return el('div', {},
      el('h3', {}, 'Settings ' + p.name + ' cannot change'),
      el('div', { class: 'toggles' },
        el('label', {}, el('input', { type: 'checkbox', checked: s.speak, onchange: e => save({ speak: e.target.checked }) }), 'Read aloud'),
        el('label', {}, el('input', { type: 'checkbox', checked: s.tutor_remote_ok, onchange: e => save({ tutor_remote_ok: e.target.checked }) }), 'Online tutor (sends questions to Claude)'),
        el('label', { class: 'stack' }, el('span', {}, 'Hours a week'), hours),
        el('label', { class: 'stack' }, el('span', {}, 'The story calls them'), pron)));
  }

  async function rename(p) {
    const v = prompt('New name for ' + p.name, p.name);
    if (v == null || !v.trim() || v.trim() === p.name) return;
    try { await call('POST', '/api/family/' + p.id, { name: v.trim() }); error(''); load(); }
    catch (e) { error(e.message); }
  }
  async function resetPin(p) {
    const v = askPin('New PIN for ' + p.name);
    if (!v) return;
    try { await call('POST', '/api/family/' + p.id, { pin: v }); error(''); load(); alert('The PIN for ' + p.name + ' is changed.'); }
    catch (e) { error(e.message); }
  }
  async function remove(p) {
    if (!confirm('Remove ' + p.name + '?\n\nThis deletes their profile and everything they have learned in the book. It cannot be undone.')) return;
    try { await call('DELETE', '/api/family/' + p.id); error(''); load(); }
    catch (e) { error(e.message); }
  }

  async function load() {
    const data = await call('GET', '/api/family');
    me = data.me; owner = data.owner; iAmOwner = !!data.i_am_owner;
    const list = $('list');
    list.textContent = '';
    data.profiles.forEach(p => list.append(card(p)));
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('switch').addEventListener('click', async () => {
      await call('POST', '/api/profiles/sign-out', {}).catch(() => {});
      location.assign('/sign-in');
    });
    $('add-form').addEventListener('submit', async e => {
      e.preventDefault();
      const pin = $('add-pin').value;
      if (!/^\d{4}$/.test(pin)) return error('A PIN is exactly four digits.');
      try {
        await call('POST', '/api/family', { name: $('add-name').value.trim(), role: $('add-role').value, pin });
        $('add-form').reset();
        error('');
        load();
      } catch (err) { error(err.message); }
    });
    load().catch(e => error(e.message));
  });
})();
