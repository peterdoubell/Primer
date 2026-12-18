/* The door: who is reading, then their PIN. Every name is set as text. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  let chosen = null;
  let pin = '';
  let busy = false;

  function nextPath() {
    // Only a path on this site: resolve against our own origin, refuse any
    // other origin, then rebuild the address from our origin.
    const raw = new URLSearchParams(location.search).get('next') || '/';
    if (!raw.startsWith('/') || raw.startsWith('//') || /[\\\r\n]/.test(raw)) return location.origin + '/';
    let u;
    try { u = new URL(raw, location.origin); } catch (e) { return location.origin + '/'; }
    if (u.origin !== location.origin) return location.origin + '/';
    return location.origin + u.pathname + u.search + u.hash;
  }
  function show(id) {
    ['pick', 'pin', 'setup'].forEach(s => $(s).classList.toggle('hidden', s !== id));
  }
  function error(msg) {
    $('err').textContent = msg || '';
    $('err').classList.toggle('hidden', !msg);
  }
  async function post(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body), credentials: 'same-origin' });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || (Array.isArray(data.detail) ? 'Check what you typed and try again.' : 'That did not work. Try again.'));
    return data;
  }
  function avatar(p, extra) {
    const a = document.createElement('div');
    a.className = 'avatar' + (p.role === 'child' ? ' child' : '') + (extra ? ' ' + extra : '');
    a.setAttribute('aria-hidden', 'true');
    a.textContent = (Array.from(p.name.trim())[0] || '?').toUpperCase();
    return a;
  }

  function renderPeople(people) {
    const grid = $('people');
    grid.textContent = '';
    people.forEach(p => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'person';
      b.setAttribute('aria-label', p.name + ', ' + p.role);
      const who = document.createElement('span'); who.className = 'who'; who.textContent = p.name;
      const role = document.createElement('span'); role.className = 'role'; role.textContent = p.role;
      b.append(avatar(p), who, role);
      b.addEventListener('click', () => choose(p));
      grid.append(b);
    });
    show('pick');
  }

  function choose(p) {
    chosen = p;
    error('');
    const av = $('pin-avatar');
    av.className = 'avatar big' + (p.role === 'child' ? ' child' : '');
    av.textContent = (Array.from(p.name.trim())[0] || '?').toUpperCase();
    $('pin-name').textContent = p.name;
    setPin('');
    show('pin');
    if (document.documentElement.classList.contains('pad-active')) $('pad').querySelector('button').focus();
    else $('pin-input').focus();
  }

  function setPin(v) {
    pin = v.replace(/\D/g, '').slice(0, 4);
    $('pin-input').value = pin;
    document.querySelectorAll('.dot').forEach((d, i) => d.classList.toggle('on', i < pin.length));
    if (pin.length === 4) submitPin();
  }

  async function submitPin() {
    if (busy || !chosen) return;
    busy = true;
    try {
      await post('/api/profiles/sign-in', { id: chosen.id, pin });
      location.replace(nextPath());
    } catch (e) {
      error(e.message);
      setTimeout(() => setPin(''), 0);
    } finally {
      busy = false;
    }
  }

  function buildPad() {
    const pad = $('pad');
    ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'back', '0', 'clear'].forEach(k => {
      const b = document.createElement('button');
      b.type = 'button';
      if (k === 'back') { b.textContent = '⌫'; b.setAttribute('aria-label', 'Delete last digit'); b.className = 'quiet'; }
      else if (k === 'clear') { b.textContent = 'Clear'; b.className = 'quiet'; }
      else b.textContent = k;
      b.addEventListener('click', () => {
        if (k === 'back') setPin(pin.slice(0, -1));
        else if (k === 'clear') setPin('');
        else setPin(pin + k);
        if (!document.documentElement.classList.contains('pad-active')) $('pin-input').focus();
      });
      pad.append(b);
    });
    $('pin-input').addEventListener('input', e => setPin(e.target.value));
    $('pin-form').addEventListener('submit', e => { e.preventDefault(); submitPin(); });
    $('pin-back').addEventListener('click', () => { chosen = null; error(''); show('pick'); });
  }

  function setupForm(door) {
    if (door.setup_code_required) {
      $('setup-code-wrap').classList.remove('hidden');
      $('setup-code-note').classList.remove('hidden');
      $('setup-code').required = true;
    }
    if (!door.setup_available) error('This copy has no setup code configured, so its first parent cannot be made yet.');
    $('setup-form').addEventListener('submit', async e => {
      e.preventDefault();
      const name = $('setup-name').value.trim();
      const a = $('setup-pin').value, b = $('setup-pin2').value;
      if (!/^\d{4}$/.test(a)) return error('A PIN is exactly four digits.');
      if (a !== b) return error('The two PINs are different. Type the same four digits twice.');
      try {
        await post('/api/profiles/setup', { name, pin: a, setup_code: $('setup-code').value });
        location.replace('/family');
      } catch (err) { error(err.message); }
    });
    show('setup');
    $('setup-name').focus();
  }

  async function start() {
    buildPad();
    try {
      const r = await fetch('/api/profiles/door', { credentials: 'same-origin' });
      const door = await r.json();
      if (door.setup_needed) setupForm(door);
      else renderPeople(door.profiles);
    } catch (e) {
      error('The book could not be reached. Check the connection and reload.');
    }
  }
  document.addEventListener('DOMContentLoaded', start);
})();
