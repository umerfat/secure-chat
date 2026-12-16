'use strict';
const $ = (id) => document.getElementById(id);
const loginEl = $('login'), chatEl = $('chat'), logEl = $('log'), msgEl = $('msg'), statusEl = $('status');

let me = null, peer = null, ws = null, retry = 0, closedByUs = false, seq = 0;
const pending = new Map(); // id -> line element awaiting ack

function line(cls, text) {
  const p = document.createElement('p');
  p.className = 'line ' + cls;
  p.textContent = text;
  logEl.appendChild(p);
  logEl.scrollTop = logEl.scrollHeight;
  return p;
}

function msgLine(cls, who, text, ts) {
  const p = document.createElement('p');
  p.className = 'line';
  const t = document.createElement('span');
  t.className = 'ts';
  t.textContent = '[' + new Date(ts).toTimeString().slice(0, 8) + '] ';
  const w = document.createElement('span');
  w.className = cls;
  w.textContent = '<' + who + '> ' + text;
  p.append(t, w);
  logEl.appendChild(p);
  logEl.scrollTop = logEl.scrollHeight;
  return p;
}

function setStatus(online) {
  statusEl.textContent = online ? peer + ' [online]' : peer + ' [offline]';
}

function showChat() {
  loginEl.classList.add('hidden');
  chatEl.classList.remove('hidden');
  $('who').textContent = me + '@secure-chat';
  $('prompt').textContent = me + '@chat:~$';
  line('sys', 'session established. type /help for commands.');
  connect();
  msgEl.focus();
}

function showLogin(err) {
  loginEl.classList.remove('hidden');
  chatEl.classList.add('hidden');
  logEl.textContent = '';
  $('p').value = '';
  $('login-err').textContent = err || '';
  $('u').focus();
}

function connect() {
  closedByUs = false;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(proto + '://' + location.host + '/ws');
  ws.onopen = () => { retry = 0; };
  ws.onmessage = (e) => {
    let m;
    try { m = JSON.parse(e.data); } catch { return; }
    if (m.type === 'hello') {
      peer = m.peer;
      setStatus(m.peerOnline);
      line('sys', 'connected. ' + peer + ' is ' + (m.peerOnline ? 'online' : 'offline') + '.');
    } else if (m.type === 'presence') {
      setStatus(m.online);
      line('sys', m.user + (m.online ? ' joined' : ' left') + '.');
    } else if (m.type === 'msg') {
      msgLine('peer', m.from, m.text, m.ts);
    } else if (m.type === 'ack') {
      const el = pending.get(m.id);
      pending.delete(m.id);
      if (el && !m.delivered) {
        el.classList.add('fail');
        el.append(' [not delivered: peer offline]');
      }
    } else if (m.type === 'error') {
      line('fail', 'error: ' + m.text);
    }
  };
  ws.onclose = async (e) => {
    statusEl.textContent = 'disconnected';
    if (closedByUs || e.code === 4001) return showLogin(e.code === 4001 ? 'session ended.' : '');
    if (e.code === 4000) return line('fail', 'this account logged in elsewhere. connection closed.');
    // 1006 / 1008 etc: check whether the session is still valid before retrying.
    const r = await fetch('/api/me').catch(() => null);
    if (r && r.status === 401) return showLogin('session expired.');
    const delay = Math.min(15000, 500 * 2 ** retry++);
    line('sys', 'connection lost. retrying in ' + Math.round(delay / 1000) + 's…');
    setTimeout(connect, delay);
  };
}

async function logout() {
  closedByUs = true;
  if (ws) ws.close();
  await fetch('/api/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
  showLogin();
}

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
    if (!r.ok) return ($('login-err').textContent = j.error || 'access denied');
    me = j.user;
    showChat();
  } catch {
    $('login-err').textContent = 'network error';
  }
});

$('send-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const text = msgEl.value;
  msgEl.value = '';
  if (!text.trim()) return;
  if (text.startsWith('/')) {
    const cmd = text.trim().toLowerCase();
    if (cmd === '/clear') logEl.textContent = '';
    else if (cmd === '/logout' || cmd === '/exit') logout();
    else if (cmd === '/help') line('sys', 'commands: /clear  /logout  /help');
    else line('fail', 'unknown command: ' + text.split(' ')[0]);
    return;
  }
  if (!ws || ws.readyState !== WebSocket.OPEN) return line('fail', 'not connected.');
  const id = ++seq;
  pending.set(id, msgLine('me', me, text, Date.now()));
  ws.send(JSON.stringify({ type: 'msg', id, text }));
});

(async () => {
  const r = await fetch('/api/me').catch(() => null);
  if (r && r.ok) { me = (await r.json()).user; showChat(); } else showLogin();
})();
