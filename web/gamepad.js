// Standard Gamepad API mapping, shared by the book and the sign-in form.
// Input stays local. The existing controls still own grading, saves and navigation.
(() => {
  'use strict';
  if (!navigator.getGamepads) return;
  const root = document.documentElement;
  const pad = document.createElement('div');
  pad.setAttribute('data-instruction-rendered', '');
  const ui = pad.attachShadow({mode:'open'});
  // Construct the two static sheets without requiring inline styles in the
  // standalone voice tutor's content security policy.
  function styles(host, css) {
    if ('adoptedStyleSheets' in host) {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(css);
      host.adoptedStyleSheets = [...host.adoptedStyleSheets, sheet];
    } else {
      const style = document.createElement('style');
      style.textContent = css;
      (host.head || host).append(style);
    }
  }
  styles(ui, `
    :host { font:16px system-ui,sans-serif; }
    dialog, #tip { background:#182631; color:#fff6e6; border:1px solid #a68b60;
      box-shadow:0 8px 32px #0006; border-radius:14px; padding:14px; }
    dialog { width:min(720px,88%); max-height:80%; overflow:auto; }
    dialog::backdrop { background:#08111bcc; }
    #tip { position:fixed; bottom:10px; left:50%; transform:translateX(-50%);
      z-index:2147483646; pointer-events:none; text-align:center; }
    #cursor { position:fixed; inset:0 auto auto 0; width:16px; height:16px;
      border-radius:50%; background:#ffbf40; border:3px solid #fff;
      box-shadow:0 0 0 2px #172331; pointer-events:none; z-index:2147483647; }
    h2 { margin:0 0 8px; font:600 21px system-ui; }
    p { margin:8px 0; line-height:1.45; }
    output { display:block; overflow:auto; white-space:pre-wrap; overflow-wrap:anywhere;
      padding:8px; background:#08111b; border-radius:8px; max-height:4em; }
    section { display:grid; grid-template-columns:repeat(var(--cols),minmax(0,1fr)); gap:6px; margin-top:10px; }
    button { font:600 17px system-ui; color:inherit; border:1px solid #647988;
      background:#263e50; min-height:44px; border-radius:8px; overflow-wrap:anywhere; }
    button:focus { color:#172331; background:#ffd380; outline:2px solid white; }
    small { display:block; margin-top:10px; color:#cddbe6; }
  `);
  ui.innerHTML = `<div id="tip" hidden role="status"></div><div id="cursor" hidden></div><dialog></dialog>`;
  pad.style.display = 'contents';
  document.body.append(pad);
  styles(document, 'html.pad-active :focus:not(body,main,#page){outline:3px solid #ffbf40!important;outline-offset:2px;box-shadow:0 0 0 6px #17334b!important;scroll-margin:12px}');
  const dialog = ui.querySelector('dialog'), cursor = ui.querySelector('#cursor'), tip = ui.querySelector('#tip');
  let timer, panelKey, editing, held, pointer = false, x = innerWidth/2, y = innerHeight/2;
  const arrows = ['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'];
  const controls = 'button,iframe,input:not([type=hidden]),textarea,select,summary,a[href],[tabindex],[role=button],[role=radio],[contenteditable=true]';
  const visible = e => e && !e.matches(':disabled,[aria-disabled=true]') && !e.closest('[inert],[hidden]') &&
    e.getClientRects().length && getComputedStyle(e).visibility === 'visible';
  const menu = () => document.querySelector('#sidebar[data-nav-open=true]');
  const overlay = () => [...document.querySelectorAll('#overlay,[role=dialog],dialog[open]')].filter(visible).pop();
  const scope = () => overlay() || (visible(document.querySelector('#navigation-toggle')) && menu()) || document.body;
  function notice(message) {
    tip.textContent = message;
    tip.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => tip.hidden = true, 3200);
  }
  function focus(e) {
    if (!e) return;
    e.focus({preventScroll:true});
    e.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
  }
  function key(e, name) {
    return !e.dispatchEvent(new KeyboardEvent('keydown',{key:name,code:name,bubbles:true,cancelable:true}));
  }
  function navigate(direction, sequential = false) {
    const area = scope(), current = document.activeElement;
    if (!sequential && area.contains(current)) {
      if (current.matches('input[type=range]')) {
        if (direction === 2 || direction === 3) {
          direction === 3 ? current.stepUp() : current.stepDown();
          notify(current);
          return;
        }
      } else if (key(current, arrows[direction])) return;
    }
    const list = [...area.querySelectorAll(controls)].filter(e =>
      !e.matches('.skip-link,[tabindex="-1"]:not(button,input,select,textarea,[role=radio])') && visible(e));
    if (!list.length) return;
    const index = list.indexOf(current);
    const sign = direction % 2 ? 1 : -1;
    if (index < 0) {
      const start = area === document.body ? document.querySelector('#page') : area;
      return focus(list.find(e => start?.contains(e) && e.getBoundingClientRect().bottom > 0) || list[0]);
    }
    if (sequential) return focus(list[(index+sign+list.length)%list.length]);
    const horizontal = direction >= 2;
    const from = current.getBoundingClientRect();
    let best, score = Infinity;
    for (const e of list) {
      const r = e.getBoundingClientRect();
      const dx = r.x + r.width/2 - from.x - from.width/2;
      const dy = r.y + r.height/2 - from.y - from.height/2;
      const distance = (horizontal ? dx : dy)*sign;
      const offset = Math.abs(horizontal ? dy : dx);
      if (distance < 3) continue;
      const cost = distance + offset*2 + offset*offset/distance;
      if (cost < score) { best = e; score = cost; }
    }
    focus(best || list[index+sign]);
  }
  function notify(field) {
    for (const type of ['input','change']) field.dispatchEvent(new Event(type,{bubbles:true}));
  }
  function close() {
    dialog.close();
    dialog.replaceChildren();
    editing = panelKey = null;
  }
  function node(tag,text) {
    const e = document.createElement(tag);
    e.textContent = text;
    dialog.append(e);
    return e;
  }
  function panel(title, labels, columns, apply, initial = 0) {
    tip.hidden = true;
    dialog.replaceChildren();
    node('h2',title);
    const grid = node('section','');
    grid.style.setProperty('--cols',columns);
    const buttons = labels.map((label,i) => {
      const b = document.createElement('button');
      b.textContent = label;
      b.onclick = () => apply(i);
      grid.append(b);
      return b;
    });
    panelKey = n => {
      const i = Math.max(0,buttons.indexOf(ui.activeElement));
      if (n === 0) buttons[i].click();
      else if (n >= 12) focus(buttons[(i+[-columns,columns,-1,1][n-12]+buttons.length)%buttons.length]);
    };
    if (!dialog.open) dialog.showModal();
    focus(buttons[initial] || buttons[0]);
  }
  function help() {
    panel('Controller', ['Resume'],1,close);
    for (const line of [
      'D-pad moves focus or uses activity arrows. A selects. B closes or goes back.',
      'LB / RB reach the previous or next control. Menu opens navigation.',
      'Left stick aims the pointer. Hold A to drag. Right stick scrolls. Triggers page up and down.',
      'A on a field opens the keyboard or list. X types or erases. Y opens this guide or changes keyboard page.',
      'While typing, LB / RB move the caret. Menu saves. B cancels.'
    ]) node('p',line);
  }
  dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
  function choose(field) {
    const items = [...field.options].filter(o => !o.matches(':disabled,[hidden]'));
    if (!items.length) return;
    panel(field.getAttribute('aria-label') || 'Choose',items.map(o => o.label),1,i => {
      close();
      if (field.multiple) items[i].selected = !items[i].selected;
      else field.selectedIndex = items[i].index;
      notify(field);
    },items.findIndex(o => o.selected));
  }
  const pages = ['1234567890qwertyuiopasdfghjkl-zxcvbnm.,?', '1234567890QWERTYUIOPASDFGHJKL_ZXCVBNM!:@',
    "1234567890!@#$%^&*()[]{}<>/\\|~+-=_:;.,?'\`\"",
    'áàâäãåæçéèêëíìîïñóòôöõœúùûüýÿßø×÷°²³π√≤≥'];
  function keyboard(field) {
    let value = field.value, caret = value.length, page = 0;
    const secret = field.type === 'password';
    function save(send) {
      if (!field.isConnected) return close();
      if (field.type === 'number' && value && !Number.isFinite(Number(value))) return;
      field.value = value;
      close();
      notify(field);
      if (send && !key(field,'Enter') && field.form) field.form.requestSubmit();
    }
    function draw(at = 0) {
      const letters = [...pages[page]];
      panel('Type',letters,10,i => {
        if (field.maxLength >= 0 && value.length >= field.maxLength) return;
        const ch = letters[i];
        value = value.slice(0,caret)+ch+value.slice(caret);
        caret += ch.length;
        preview();
      },at);
      const out = node('output','');
      dialog.querySelector('section').before(out);
      function preview() {
        const shown = secret ? '•'.repeat(value.length) : value;
        out.textContent = shown.slice(0,caret)+'│'+shown.slice(caret);
        out.scrollTop = out.scrollHeight;
      }
      preview();
      const actions = node('section','');
      actions.style.setProperty('--cols',4);
      const buttons = [...dialog.querySelectorAll('button')];
      const extra = (label,fn) => {
        const b = document.createElement('button');
        b.textContent = label; b.onclick = fn; actions.append(b); buttons.push(b);
      };
      const erase = () => {
        if (!caret) return;
        value = value.slice(0,caret-1)+value.slice(caret);
        caret--; preview();
      };
      const insert = c => {
        if (field.maxLength >= 0 && value.length >= field.maxLength) return;
        value = value.slice(0,caret)+c+value.slice(caret); caret++; preview();
      };
      extra('Space',()=>insert(' '));
      extra('Clear',()=>{ value = ''; caret = 0; preview(); });
      if (field.tagName === 'TEXTAREA') extra('New line',()=>insert('\n'));
      else extra('Enter',()=>save(true));
      extra('Done',()=>save(false));
      node('small','X erase · Y symbols / case · LB RB move caret · Menu done · B cancel');
      editing = field;
      panelKey = n => {
        const i = Math.max(0,buttons.indexOf(ui.activeElement));
        if (n === 0) buttons[i].click();
        if (n === 2) erase();
        if (n === 3) { page = (page+1)%pages.length; draw(Math.min(i,pages[page].length-1)); }
        if (n === 4 || n === 5) { caret = Math.max(0,Math.min(value.length,caret+(n===4?-1:1))); preview(); }
        if (n === 9) save(false);
        if (n >= 12) focus(buttons[(i+[-10,10,-1,1][n-12]+buttons.length)%buttons.length]);
      };
    }
    draw();
  }
  function activate(e) {
    if (!visible(e)) return;
    if (e.matches('iframe')) return e.contentWindow.focus();
    if (e.matches('select')) return choose(e);
    if (e.matches('textarea,input:not([type=button],[type=submit],[type=reset],[type=checkbox],[type=radio],[type=range])') && !e.readOnly) return keyboard(e);
    if (e.matches('input[type=range]')) return notice('D-pad left / right adjusts · RB moves on');
    if (e.matches('canvas,svg[tabindex]')) return notice('Use the D-pad or aim with the left stick and hold A');
    if (e.click) e.click();
    else key(e,'Enter');
  }
  function point() {
    const e = document.elementFromPoint(x,y);
    const area = scope();
    return area.contains(e) ? e : null;
  }
  function mouse(name, e) {
    e?.dispatchEvent(new PointerEvent(name,{pointerType:'mouse',pointerId:1,isPrimary:true,
      clientX:x,clientY:y,button:0,buttons:held?1:0,bubbles:true,cancelable:true}));
  }
  function release(cancel = false) {
    if (!held) return;
    const target = held;
    held = null;
    mouse(cancel?'pointercancel':'pointerup',target);
    if (!cancel && point() === target) {
      const control = target.closest(controls);
      if (control) { control.focus({preventScroll:true}); activate(control); }
      else mouse('click',target);
    }
  }
  function hidePointer() { pointer = false; cursor.hidden = true; }
  function scroll(dx,dy) {
    const area = dialog.open ? dialog : scope();
    let e = dialog.open ? dialog : pointer ? point() : document.activeElement;
    while (e && e !== document.body && area.contains(e)) {
      const horizontal = Math.abs(dx) > Math.abs(dy);
      const range = horizontal ? e.scrollWidth-e.clientWidth : e.scrollHeight-e.clientHeight;
      const pos = horizontal ? e.scrollLeft : e.scrollTop;
      if (range > 1 && /(auto|scroll)/.test(getComputedStyle(e)[horizontal?'overflowX':'overflowY']) &&
          ((horizontal?dx:dy)>0 ? pos < range-1 : pos > 0)) {
        const zoom = e.getBoundingClientRect().width/e.offsetWidth || 1;
        e.scrollBy(dx/zoom,dy/zoom);
        return;
      }
      e = e.parentElement;
    }
    if (area === document.body) window.scrollBy(dx,dy);
  }
  function press(n) {
    if (n === 6 || n === 7) return scroll(0,(n===6?-1:1)*innerHeight*.65);
    if (dialog.open) return n===1 ? close() : panelKey?.(n);
    if (n === 0 && pointer) {
      held = point();
      mouse('pointerdown',held);
      return;
    }
    if (held) return;
    hidePointer();
    const e = document.activeElement;
    if (n >= 12) return navigate(n-12);
    if (n === 4 || n === 5) return navigate(n-4,true);
    if (n === 3 || n === 8) return help();
    if (n === 1) {
      const modal = overlay();
      if (modal) {
        if (!key(e,'Escape') && modal.isConnected) modal.querySelector('.modal-close')?.click();
      } else if (menu()) document.querySelector('#navigation-toggle').click();
      else if (window.frameElement) {
        window.frameElement.blur();
        window.parent.focus();
      } else if (window.location.pathname.endsWith('.html') && !document.querySelector('#root')) {
        if (history.length > 1) history.back();
        else location.assign('/');
      } else if (location.hash && location.hash !== '#/today') {
        if (history.length > 1 && navigated) history.back();
        else location.hash = '#/today';
      } else focus(document.querySelector('#root button.btn.ghost'));
      return;
    }
    if (n === 9 && !overlay()) {
      const toggle = document.querySelector('#navigation-toggle');
      if (visible(toggle)) {
        toggle.click();
        focus(menu()?.querySelector('.navbtn.active') || menu()?.querySelector('.navbtn') || toggle);
      } else focus(document.querySelector('#sidebar .navbtn.active, #sidebar .navbtn'));
      return;
    }
    if (n === 0 || n === 2) {
      if (!scope().contains(e) || !e.matches(controls) || e.matches('main,[tabindex="-1"]:not(button,input,textarea,select)')) return navigate(1,true);
      if (n===0 || e.matches('input,textarea,select')) activate(e);
    }
  }
  let navigated = false;
  window.addEventListener('hashchange',()=>{ navigated = true; release(true); hidePointer(); });
  let device = null, frame, last = 0, down = [], repeat = [];
  const axis = v => Math.abs(v) > .19 ? Math.sign(v)*((Math.abs(v)-.19)/.81)**1.6 : 0;
  function clear() {
    release(true);
    hidePointer();
    if (dialog.open) close();
    tip.hidden = true;
    root.classList.remove('pad-active');
    device = null;
    down = []; repeat = [];
  }
  function pads() {
    try { return [...navigator.getGamepads()].filter(p=>p?.connected && p.mapping==='standard'); }
    catch { return []; }
  }
  function tick(now) {
    frame = null;
    const available = pads();
    const dt = Math.min(40,now-last)/1000;
    last = now;
    if (device !== null && !available.some(p=>p.index===device)) clear();
    if (document.activeElement.tagName === 'IFRAME') { clear(); return; }
    if (!available.length || !document.hasFocus()) { clear(); return; }
    frame = requestAnimationFrame(tick);
    const gamepad = available.find(p=>p.index===device) ||
      available.find(p=>p.buttons.some(b=>b.pressed) || p.axes.some(v=>Math.abs(v)>.4));
    if (!gamepad) return;
    if (device === null) {
      device = gamepad.index;
      notice('Controller connected · Y for controls');
      if (!document.activeElement.matches(controls)) navigate(1,true);
    }
    const sticks = gamepad.axes.map(axis);
    const buttons = gamepad.buttons.slice(0,16).map(b=>b.pressed);
    if (buttons.some(Boolean) || sticks.some(Boolean)) root.classList.add('pad-active');
    if (editing && !editing.isConnected) close();
    if (!dialog.open && (sticks[0] || sticks[1])) {
      pointer = true;
      cursor.hidden = false;
      const zoom = parseFloat(getComputedStyle(document.body).zoom) || 1;
      x = Math.max(0,Math.min(innerWidth-1,x+sticks[0]*dt*innerWidth*.85));
      y = Math.max(0,Math.min(innerHeight-1,y+sticks[1]*dt*innerWidth*.85));
      cursor.style.transform = 'translate('+x/zoom+'px,'+y/zoom+'px) translate(-50%,-50%)';
      mouse('pointermove',held || point());
    }
    if (sticks[2] || sticks[3]) scroll(sticks[2]*dt*innerHeight*1.7,sticks[3]*dt*innerHeight*1.7);
    if (!buttons[0] && down[0]) release();
    buttons.forEach((pressed,i)=>{
      if (!pressed) return;
      const repeats = i>=12 || (i>=4 && i<=7) || (editing && i===2);
      if (!down[i] || (repeats && now>=repeat[i])) {
        repeat[i] = now+(down[i]?145:420);
        press(i);
      }
    });
    down = buttons;
  }
  function start() { if (!frame && document.hasFocus() && pads().length) frame = requestAnimationFrame(tick); }
  window.addEventListener('gamepadconnected',start);
  window.addEventListener('focus',start);
  document.addEventListener('focusin',start);
  window.addEventListener('blur',clear);
  for (const type of ['pointerdown','keydown']) document.addEventListener(type,event=>{
    if (event.isTrusted) { hidePointer(); root.classList.remove('pad-active'); }
  },true);
  start();
})();
