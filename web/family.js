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

  // Keep family actions inside the page so a controller can operate them.
  // Cancellation is the default for a destructive action.
  function ask(title, action, field = null) {
    return new Promise(resolve => {
      const cancel = el('button', {type:'button', class:'ghost', onclick:()=>box.close()}, 'Cancel');
      const submit = el('button', {type:'submit'}, action);
      const form = el('form', {onsubmit:event=>{
        event.preventDefault();
        box.close('accepted');
      }}, el('p', {}, title), field, el('div', {class:'family-actions'}, cancel, submit));
      const box = el('dialog', {'aria-label':title, onclose:()=>{
        box.remove();
        resolve(box.returnValue === 'accepted' ? (field ? field.value : true) : null);
      }, onkeydown:event=>{
        if (event.key === 'Escape') { event.preventDefault(); box.close(); }
      }}, form);
      document.body.append(box);
      box.showModal();
      (field || cancel).focus();
    });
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
    const v = await ask('New name for ' + p.name, 'Save', el('input', {type:'text', value:p.name, maxlength:40, required:true, 'aria-label':'New name'}));
    if (v == null || !v.trim() || v.trim() === p.name) return;
    try { await call('POST', '/api/family/' + p.id, { name: v.trim() }); error(''); load(); }
    catch (e) { error(e.message); }
  }
  async function resetPin(p) {
    const v = await ask('New PIN for ' + p.name, 'Save', el('input', {type:'password', inputmode:'numeric', maxlength:4, required:true, pattern:'[0-9]{4}', 'aria-label':'Four-digit PIN'}));
    if (!v) return;
    try { await call('POST', '/api/family/' + p.id, { pin: v }); error(''); await load(); $('family-status').textContent = 'The PIN for ' + p.name + ' is changed.'; }
    catch (e) { error(e.message); }
  }
  async function remove(p) {
    if (!await ask('Remove ' + p.name + '?\n\nThis deletes their profile and everything they have learned in the book. It cannot be undone.', 'Remove profile')) return;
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
