'use strict';
const $ = (id) => document.getElementById(id);
const loginEl = $('login'), chatEl = $('chat'), logEl = $('log'), msgEl = $('msg');
const statusEl = $('status'), statusText = $('status-text');

let me = null, peer = null, ws = null, retry = 0, closedByUs = false, seq = 0, reconnectTimer = null;
const pending = new Map(); // id -> line element awaiting ack

const DEDUCTIONS = [
  'elementary, my dear. i missed you.',
  'when you have eliminated the impossible, whatever remains, however improbable, is you.',
  'the game is afoot. the prize: your attention.',
  'data! data! data! i cannot make bricks without clay. send me more of you.',
  'observation: you are smiling. deduction: it is because of me.',
  'hypothesis: distance is merely latency.',
  'case #221B: two hearts, one sealed channel, zero witnesses.',
  'out of every possible conversation, this one is my favourite.',
  'suspect identified: you. charge: stealing my heart. sentence: forever.',
  'my mind rebels at stagnation. give me problems, or give me you.',
  'i never guess. it is a shocking habit, but about you i am certain.',
  'the world is full of obvious things which nobody observes. you are not one of them.',
];
const FAREWELLS = [
  'vanished into the fog. the case is never truly closed.',
  'gone like a gentleman. come back soon, detective.',
  'the game pauses. i will keep the lamp lit at 221b.',
  'farewell for now. every great detective returns to the scene.',
];
const pick = (list) => list[Math.floor(Math.random() * list.length)];

// ---- mobile viewport: keep the composer above the on-screen keyboard ----
const vv = window.visualViewport;
function fitViewport() {
  if (!vv) return;
  const root = document.documentElement.style;
  root.setProperty('--app-h', vv.height + 'px');
  root.setProperty('--vv-top', vv.offsetTop + 'px');
  if (!chatEl.classList.contains('hidden')) logEl.scrollTop = logEl.scrollHeight;
}
if (vv) {
  vv.addEventListener('resize', fitViewport);
  vv.addEventListener('scroll', fitViewport);
  fitViewport();
}

// ---- log helpers ----
function atBottom() {
  return logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight < 48;
}
function append(el, force) {
  const stick = force || atBottom();
  logEl.appendChild(el);
  if (stick) logEl.scrollTop = logEl.scrollHeight;
  return el;
}
function line(cls, text) {
  const p = document.createElement('p');
  p.className = 'line ' + cls;
  p.textContent = text;
  return append(p);
}
function msgLine(cls, who, text, ts) {
  const p = document.createElement('p');
  p.className = 'line msg ' + cls;
  const t = document.createElement('span');
  t.className = 'ts';
  t.textContent = new Date(ts).toTimeString().slice(0, 5);
  const w = document.createElement('span');
  w.className = 'who';
  w.textContent = who;
  p.append(t, w, document.createTextNode(text));
  return append(p, cls === 'me');
}

function setStatus(online) {
  statusEl.classList.toggle('online', online);
  statusText.textContent = peer + (online ? ' online' : ' offline');
}

// ---- screens ----
function showChat() {
  loginEl.classList.add('hidden');
  chatEl.classList.remove('hidden');
  $('who').textContent = me;
  const at = document.createElement('span');
  at.className = 'at';
  at.textContent = '@221b';
  $('who').append(at);
  $('prompt').textContent = me + '@221b:~$';
  line('sys', 'case file opened. the channel is sealed. type /help for the evidence locker.');
  line('love', pick(DEDUCTIONS));
  connect();
  fitViewport();
  if (!matchMedia('(pointer: coarse)').matches) msgEl.focus();
}

function showLogin(err, note) {
  clearTimeout(reconnectTimer);
  resetVanish();
  loginEl.classList.remove('hidden');
  chatEl.classList.add('hidden');
  logEl.textContent = '';
  pending.clear();
  statusEl.classList.remove('online');
  $('p').value = '';
  $('login-err').textContent = err || '';
  $('login-quote').textContent = note || pick(DEDUCTIONS);
  if (!matchMedia('(pointer: coarse)').matches) $('u').focus();
}

// ---- connection ----
function connect() {
  clearTimeout(reconnectTimer);
  closedByUs = false;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const sock = new WebSocket(proto + '://' + location.host + '/ws');
  ws = sock;
  sock.onopen = () => { retry = 0; };
  sock.onmessage = (e) => {
    if (ws !== sock) return;
    let m;
    try { m = JSON.parse(e.data); } catch { return; }
    if (m.type === 'hello') {
      peer = m.peer;
      setStatus(m.peerOnline);
      line('sys', m.peerOnline
        ? peer + ' is in the room. the game is afoot.'
        : peer + ' has not arrived yet. patience, detective.');
    } else if (m.type === 'presence') {
      setStatus(m.online);
      if (m.online) line('love', m.user + ' has entered the room.');
      else line('sys', m.user + ' slipped away into the fog.');
    } else if (m.type === 'msg') {
      msgLine('peer', m.from, m.text, m.ts);
    } else if (m.type === 'ack') {
      const el = pending.get(m.id);
      pending.delete(m.id);
      if (el && !m.delivered) {
        el.classList.add('fail');
        el.append(' [not delivered: ' + peer + ' is offline]');
      }
    } else if (m.type === 'error') {
      line('fail', 'error: ' + m.text);
    }
  };
  sock.onclose = async (e) => {
    if (ws !== sock) return;
    statusEl.classList.remove('online');
    statusText.textContent = 'disconnected';
    if (closedByUs) return; // vanish() already handled the screen
    if (e.code === 4001) return showLogin('session ended.');
    if (e.code === 4000) return line('fail', 'this account logged in elsewhere. connection closed.');
    // Network drop or server restart: find out whether the session is still valid before retrying.
    const r = await fetch('/api/me').catch(() => null);
    if (r && r.status === 401) return showLogin('session expired.');
    const delay = Math.min(15000, 500 * 2 ** retry++);
    line('sys', 'lost in the fog. retrying in ' + Math.round(delay / 1000) + 's\u2026');
    reconnectTimer = setTimeout(connect, delay);
  };
}

// Phones freeze background tabs; reconnect as soon as the page is usable again.
function wake() {
  if (!me || closedByUs || chatEl.classList.contains('hidden')) return;
  if (!ws || ws.readyState > 1) { retry = 0; connect(); }
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) wake(); });
window.addEventListener('online', wake);

async function vanish() {
  closedByUs = true;
  if (ws) ws.close();
  await fetch('/api/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
  showLogin('', pick(FAREWELLS));
}

// The vanish button needs two taps within 3s, so a stray thumb cannot end the session.
const vanishBtn = $('vanish');
let vanishTimer = null;
function resetVanish() {
  clearTimeout(vanishTimer);
  vanishBtn.classList.remove('armed');
  vanishBtn.textContent = 'vanish';
}
vanishBtn.addEventListener('click', () => {
  if (vanishBtn.classList.contains('armed')) return vanish();
  vanishBtn.classList.add('armed');
  vanishBtn.textContent = 'sure?';
  vanishTimer = setTimeout(resetVanish, 3000);
});

// ---- login ----
$('login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('login-err').textContent = '';
  try {
    const r = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: $('u').value.trim(), password: $('p').value }),
    });
    const j = await r.json();
    $('p').value = '';
    if (r.status === 401) return ($('login-err').textContent = 'access denied. the suspect is not on the guest list.');
    if (r.status === 429) return ($('login-err').textContent = 'too many wrong guesses, detective. the vault is sealed for a while.');
    if (!r.ok) return ($('login-err').textContent = j.error || 'access denied');
    me = j.user;
    showChat();
  } catch {
    $('login-err').textContent = 'network error. the telegraph line is down.';
  }
});

// ---- sending ----
$('send-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const text = msgEl.value;
  msgEl.value = '';
  msgEl.focus(); // keep the keyboard open on phones
  if (!text.trim()) return;
  if (text.startsWith('/')) {
    const cmd = text.trim().toLowerCase();
    if (cmd === '/clear') logEl.textContent = '';
    else if (cmd === '/vanish' || cmd === '/logout' || cmd === '/exit') vanish();
    else if (cmd === '/deduce') line('love', pick(DEDUCTIONS));
    else if (cmd === '/help') line('sys', 'evidence locker: /deduce  /clear  /vanish  /help');
    else line('fail', 'unknown command: ' + text.split(' ')[0]);
    return;
  }
  if (!ws || ws.readyState !== WebSocket.OPEN) return line('fail', 'not connected.');
  const id = ++seq;
  pending.set(id, msgLine('me', me, text, Date.now()));
  ws.send(JSON.stringify({ type: 'msg', id, text }));
});
// Tapping send must not steal focus from the input (it would close the keyboard).
document.querySelector('.send').addEventListener('pointerdown', (e) => e.preventDefault());

(async () => {
  const r = await fetch('/api/me').catch(() => null);
  if (r && r.ok) { me = (await r.json()).user; showChat(); } else showLogin();
})();
