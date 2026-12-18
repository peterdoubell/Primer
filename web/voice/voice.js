'use strict';
// Talk with the book. The server signs a session (the key never reaches this
// page) and supplies the page's context; the conversation itself runs between
// this page and ElevenLabs over one WebSocket.
(function () {
  const params = new URLSearchParams(location.search);
  const node = params.get('node') || '';
  const title = params.get('title') || '';
  const $ = id => document.getElementById(id);
  const status = $('voice-status'), orb = $('voice-orb');
  const start = $('voice-start'), stop = $('voice-stop'), lines = $('voice-lines');
  const VENDOR = '/source-media/voice/vendor/';
  let conversation = null;

  if (title) $('voice-page-name').textContent = 'About: ' + title;
  const back = document.querySelector('.voice-back');
  if (node) back.href = '/#/node/' + encodeURIComponent(node);
  else if (title) back.href = '/#/read/' + encodeURIComponent(title);

  function say(text, state) {
    status.textContent = text;
    if (state) orb.dataset.state = state;
  }

  function addLine(who, text) {
    if (!text) return;
    const li = document.createElement('li');
    li.className = 'voice-line ' + who;
    const label = document.createElement('span');
    label.className = 'voice-who';
    label.textContent = who === 'agent' ? 'Primer' : 'You';
    const body = document.createElement('span');
    body.textContent = text;  // text only: transcripts are untrusted
    li.append(label, body);
    lines.append(li);
    li.scrollIntoView({ block: 'nearest' });
  }

  function running(on) {
    start.hidden = on;
    stop.hidden = !on;
    start.disabled = false;
  }

  async function begin() {
    start.disabled = true;
    say('Getting ready…', 'connecting');
    let session;
    try {
      const response = await fetch('/api/voice/session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ node, title }),
      });
      session = await response.json().catch(() => ({}));
      if (!response.ok) {
        const reason = response.status === 403
          ? 'Talking with the book is off. A grown-up can switch on remote help in the book’s settings.'
          : (session.error || 'The book could not start a conversation.');
        throw new Error(reason);
      }
    } catch (err) {
      say(err.message || 'The book could not start a conversation.', 'idle');
      start.disabled = false;
      return;
    }
    const vars = session.dynamic_variables || {};
    if (vars.lesson_title && vars.lesson_title !== 'this page') {
      $('voice-page-name').textContent = 'About: ' + vars.lesson_title;
    }

    try {
      conversation = await window.ElevenLabsClient.Conversation.startSession({
        signedUrl: session.signed_url,
        connectionType: 'websocket',
        dynamicVariables: vars,
        // Served from this origin so the page's CSP can stay script-src 'self'.
        workletPaths: {
          rawAudioProcessor: VENDOR + 'worklets/rawAudioProcessor.js',
          audioConcatProcessor: VENDOR + 'worklets/audioConcatProcessor.js',
        },
        libsampleratePath: VENDOR + 'libsamplerate.worklet.js',
        onConnect: () => { running(true); say('Listening. Say hello!', 'listening'); },
        onDisconnect: () => { conversation = null; running(false); say('Conversation ended.', 'idle'); },
        onError: (message) => { say('Something went wrong: ' + message, 'idle'); },
        onModeChange: ({ mode }) => {
          if (!conversation) return;
          say(mode === 'speaking' ? 'The Primer is speaking…' : 'Listening…', mode);
        },
        onMessage: ({ source, message }) => addLine(source === 'ai' ? 'agent' : 'reader', message),
      });
    } catch (err) {
      const denied = err && (err.name === 'NotAllowedError' || /permission/i.test(String(err.message)));
      say(denied ? 'The book needs your microphone to listen. Allow it in your browser and try again.'
        : 'Could not connect: ' + (err && err.message || err), 'idle');
      conversation = null;
      running(false);
    }
  }

  start.addEventListener('click', begin);
  stop.addEventListener('click', async () => {
    stop.disabled = true;
    try { if (conversation) await conversation.endSession(); } finally { stop.disabled = false; }
  });
  window.addEventListener('pagehide', () => { if (conversation) conversation.endSession(); });
})();
