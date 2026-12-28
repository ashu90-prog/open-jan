/* Jan's interface.
 *
 * Everything on screen comes from two places: /state, asked every few seconds,
 * and /events, a line-by-line stream over fetch that reconnects by itself.
 * Only the page being looked at is redrawn, so an idle window costs very little.
 *
 *     mood    idle | listening | thinking | working | speaking | error
 *
 * Model output is never inserted as HTML: md() builds elements from text.
 */
const TOKEN = new URLSearchParams(location.search).get('token') || '';
const H = { 'Content-Type': 'application/json', 'X-Token': TOKEN };
const $ = (s) => document.querySelector(s);
const el = (t, cls, txt) => { const e = document.createElement(t); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
const icon = (id) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), u = document.createElementNS('http://www.w3.org/2000/svg', 'use'); u.setAttribute('href', '#i-' + id); s.appendChild(u); return s; };
const button = (label, fn, cls) => { const b = el('button', cls || 'btn slim', label); b.type = 'button'; b.onclick = () => fn(b); return b; };
const trunc = (s, n) => { s = String(s || ''); return s.length > n ? s.slice(0, n) + '…' : s; };
const plain = (n) => String(n || '').replace(/_/g, ' ');
const keep = {
  get(k, d) { try { return JSON.parse(localStorage.getItem('jan-' + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('jan-' + k, JSON.stringify(v)); } catch { /* not vital */ } },
};

async function post(p, b) {
  try {
    const r = await fetch(p, { method: 'POST', headers: H, body: JSON.stringify(b || {}) });
    return await r.json();
  } catch { return { error: 'Jan did not answer. It may be restarting.' }; }
}
async function get(p) {
  try { return await (await fetch(p, { headers: H })).json(); } catch { return { error: 'Jan did not answer. It may be restarting.' }; }
}
function toast(text, bad, ms = 4200) {
  if (!text) return;
  const t = el('div', 'toast' + (bad ? ' bad' : ''), trunc(text, 260));
  const box = $('#toasts'); box.appendChild(t);
  while (box.children.length > 3) box.firstChild.remove();
  setTimeout(() => t.remove(), ms);
}

/* -------------------------------------------------------------- the dial
 * Resting, it is a clock: a tick per second, filled up to the current minute.
 * Busy, the same ticks move. It draws once a second at rest, and not at all
 * while the window is hidden. */
const TINT = { listening: '--listen', thinking: '--accent', working: '--work', speaking: '--speak', error: '--bad' };
const FEEL = { glad: '--glad', curious: '--curious', low: '--low', warm: '--warm' };
let mood = 'idle', moodHold = 0, part = 0, heart = { eyes: 'open', mouth: .25, tint: '', name: 'calm' };

/* The face. Two eyes and a mouth, drawn from how Jan feels and what it is doing.
 * The eyes follow the pointer and blink; nothing else moves at rest. */
let look2 = [0, 0], blink = 0, faceTimer = 0;
const BUSY = { listening: ['wide', .15], thinking: ['narrow', 0], working: ['narrow', .1], speaking: ['open', .5], error: ['down', -.5] };
function drawFace(g, w, css, ms) {
  const [eyes, mouth] = BUSY[mood] || [heart.eyes, heart.mouth], mid = w / 2, y = mid - w * .13, gap = w * .1, r = w * .032;
  let [dx, dy] = look2; if (mood === 'thinking') { dx = Math.sin(ms / 700) * w * .014; dy = -w * .012; }
  g.save(); g.fillStyle = g.strokeStyle = css.getPropertyValue('--text'); g.lineWidth = w * .017; g.lineCap = 'round';
  [-1, 1].forEach((s) => {
    const x = mid + s * gap + dx, yy = y + dy; g.beginPath();
    if (blink || eyes === 'happy') { if (blink && eyes !== 'happy') { g.moveTo(x - r, yy); g.lineTo(x + r, yy); } else g.arc(x, yy + r * .5, r, Math.PI * 1.1, Math.PI * 1.9); g.stroke(); return; }
    if (eyes === 'half') { g.arc(x, yy, r, 0, Math.PI); g.fill(); return; }
    g.ellipse(x, yy, r * (eyes === 'wide' ? 1.12 : 1), r * ({ wide: 1.35, narrow: .5, soft: .85 }[eyes] || 1.12), 0, 0, 6.2832); g.fill();
    if (eyes === 'down' || eyes === 'soft') { g.beginPath(); g.moveTo(x - r * 1.2, yy - r * (s < 0 ? 1.5 : 2.1)); g.lineTo(x + r * 1.2, yy - r * (s < 0 ? 2.1 : 1.5)); g.stroke(); }
  });
  const open = mood === 'speaking' ? Math.abs(Math.sin(ms / 110)) * w * .03 : 0, my = y + w * .085, mw = w * .05;
  g.beginPath(); g.moveTo(mid - mw + dx * .6, my); g.quadraticCurveTo(mid + dx * .6, my + mouth * w * .055 + open, mid + mw + dx * .6, my); g.stroke(); g.restore();
}
const repaint = () => { if (mood === 'idle' || mood === 'error') drawDial($('#dial'), 60, performance.now()); };
function blinkSoon() { clearTimeout(faceTimer); faceTimer = setTimeout(() => { if (!document.hidden && !still.matches) { blink = 1; repaint(); setTimeout(() => { blink = 0; repaint(); }, 130); } blinkSoon(); }, 3500 + Math.random() * 5000); }
let lookDue = 0;
document.addEventListener('pointermove', (e) => {
  if (lookDue || still.matches) return;
  lookDue = setTimeout(() => {
    lookDue = 0; const c = $('#dial'); if (!c || !c.offsetParent) return;
    const b = c.getBoundingClientRect(), x = e.clientX - b.x - b.width / 2, y = e.clientY - b.y - b.height / 2, d = Math.hypot(x, y) || 1, k = Math.min(1, d / 260) * c.width * .028;
    look2 = [x / d * k, y / d * k * .7]; repaint();
  }, 45);
});
function feel(h) {
  if (!h) return; const was = heart.name; heart = h;
  const f = $('#feel'); f.hidden = h.level === 'off'; f.textContent = h.word + (h.why && h.level === 'full' ? ' \u00b7 ' + h.why : '');
  $('#line').textContent = h.line || ''; $('#line').hidden = !h.line; if (was !== h.name) spin();
}
async function react(kind, about) { const r = await post('/react', { kind, about: trunc(about || '', 200) }); if (r.heart) feel(r.heart); return r.line || r.error || ''; }
function drawDial(c, n, ms) {
  if (!c || !c.offsetParent) return;
  const g = c.getContext('2d'), w = c.width, mid = w / 2, css = getComputedStyle(document.documentElement);
  const line = css.getPropertyValue('--line'), hot = css.getPropertyValue(TINT[mood] || (heart.tint && FEEL[heart.tint]) || '--accent'), big = n === 60, now = new Date();
  g.clearRect(0, 0, w, w); g.lineCap = 'round'; g.lineWidth = w / (big ? 88 : 15);
  const outer = mid - g.lineWidth, base = w * (big ? .055 : .13), t = ms / 1000;
  for (let i = 0; i < n; i++) {
    const f = i / n; let len = base, lit = false;
    if (mood === 'idle') {
      if (big) { lit = i <= now.getMinutes(); if (i % 5 === 0) len *= 1.45; if (i === now.getSeconds()) { len *= 2.1; lit = true; } }
      else lit = true;
    } else if (mood === 'thinking') {
      const d = (((t * .55) % 1) - f + 1) % 1; lit = d < .34; len *= 1 + (lit ? (1 - d / .34) * 1.3 : 0);
    } else if (mood === 'working') {
      lit = part > 0 ? f <= part : (Math.floor(f * 6 + t * 1.1) % 2 === 0); len *= lit ? 1.5 : 1;
    } else if (mood === 'error') lit = true;
    else { const k = mood === 'speaking' ? 9 : 5; lit = true; len *= 1.1 + .75 * Math.abs(Math.sin(f * 6.283 * k + t * 5) * Math.sin(t * 2.3 + f * 12.6)); }
    const a = f * 6.2832 - 1.5708, x = Math.cos(a), y = Math.sin(a);
    g.strokeStyle = lit ? hot : line; g.beginPath(); g.moveTo(mid + x * outer, mid + y * outer);
    g.lineTo(mid + x * (outer - len), mid + y * (outer - len)); g.stroke();
  }
  if (big) drawFace(g, w, css, ms);
  if (big) {
    g.fillStyle = css.getPropertyValue('--text'); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `600 ${w * .13}px Bahnschrift, "Segoe UI", sans-serif`;
    g.fillText(now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }), mid, mid + w * .13);
    g.fillStyle = css.getPropertyValue('--muted'); g.font = `400 ${w * .068}px "Segoe UI", sans-serif`;
    g.fillText(now.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' }), mid, mid + w * .235);
  }
}
const still = matchMedia('(prefers-reduced-motion: reduce)');
let dialTimer = 0;
function spin() {
  clearTimeout(dialTimer);
  if (document.hidden) return;
  const ms = still.matches ? 0 : performance.now();
  drawDial($('#dial'), 60, ms); drawDial($('#mark'), 16, ms); drawDial($('#dot'), 16, ms);
  const quiet = mood === 'idle' || mood === 'error' || still.matches;
  dialTimer = setTimeout(spin, quiet ? 1000 - Date.now() % 1000 : 50);
}
document.addEventListener('visibilitychange', () => { spin(); if (!document.hidden) refresh(); });

let since = 0;
function setMood(next, task, holdMs) {
  const now = Date.now();
  // A finished step or an error may claim the dial for a moment before idle.
  if (now < moodHold && next === 'idle') return;
  if (holdMs) moodHold = now + holdMs;
  if (next !== mood && next === 'idle') { part = 0; since = 0; }
  if (mood === 'idle' && next !== 'idle') since = now;
  const changed = next !== mood; mood = next;
  $('#now').hidden = next === 'idle';
  if (task != null) $('#task').textContent = task;
  if (changed) spin();
}
setInterval(() => { if (since && !document.hidden) { const s = Math.round((Date.now() - since) / 1000); $('#clock').textContent = s > 1 ? s + ' s' : ''; } }, 1000);

/* ---------------------------------------------------- text from the model */
function inline(node, text) {
  String(text).split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>()"']+[^\s<>()"'.,;:!?]|\*[^*\s][^*]*\*)/).forEach((k) => {
    let m;
    if (!k) return;
    if (/^`[^`]+`$/.test(k)) node.appendChild(el('code', null, k.slice(1, -1)));
    else if (/^\*\*[^*]+\*\*$/.test(k)) node.appendChild(el('b', null, k.slice(2, -2)));
    else if ((m = /^\[([^\]]+)\]\((https?:.+)\)$/.exec(k)) || (/^https?:\/\/\S+$/.test(k) && (m = [k, trunc(k.replace(/^https?:\/\/(www\.)?/, ''), 60), k]))) {
      const a = el('a', null, m[1]); a.href = m[2]; a.target = '_blank'; a.rel = 'noreferrer'; node.appendChild(a);
    } else if (/^\*[^*]+\*$/.test(k)) node.appendChild(el('i', null, k.slice(1, -1)));
    else node.appendChild(document.createTextNode(k));
  });
  return node;
}
function md(node, text) {
  node.classList.add('md');
  const L = String(text || '').replace(/\r/g, '').split('\n');
  const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
  for (let i = 0; i < L.length;) {
    const l = L[i]; let m;
    if (!l.trim()) { i++; continue; }
    if (/^\s*```/.test(l)) {
      const code = [], lang = l.trim().replace(/^`+\s*/, '').toLowerCase(); i++;
      while (i < L.length && !/^\s*```/.test(L[i])) code.push(L[i++]);
      i++; const box = el('div', 'codebox'), src = code.join('\n'); if (lang) box.dataset.lang = lang;
      box.append(el('pre', null, src), copyButton(() => src)); node.appendChild(box); continue;
    }
    if ((m = /^(#{1,5})\s+(.*)/.exec(l))) { node.appendChild(inline(el('h' + Math.min(5, m[1].length + 2)), m[2].replace(/\s#+$/, ''))); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { i++; continue; }
    if (l.includes('|') && /^\s*\|?\s*:?-{2,}/.test(L[i + 1] || '') && L[i + 1].includes('|')) {
      const t = el('table'), h = el('tr'); cells(l).forEach((c) => h.appendChild(inline(el('th'), c))); t.appendChild(h); i += 2;
      while (i < L.length && L[i].includes('|')) { const r = el('tr'); cells(L[i++]).forEach((c) => r.appendChild(inline(el('td'), c))); t.appendChild(r); }
      node.appendChild(t); continue;
    }
    if ((m = /^(\s*)([-*•]|\d+[.)])\s+/.exec(l))) {
      const num = /\d/.test(m[2]), list = el(num ? 'ol' : 'ul'), left = m[1].length; let li = null, sub = null;
      if (num) list.start = parseInt(m[2], 10);
      while (i < L.length && (m = /^(\s*)([-*•]|\d+[.)])\s+(.*)/.exec(L[i]) || (L[i].trim() && /^\s{2,}/.test(L[i]) && [0, null, null, L[i].trim()]))) {
        if (m[2] == null) { if (li) { li.appendChild(document.createTextNode(' ')); inline(li, m[3]); } i++; continue; }
        if (m[1].length <= left + 1 && /\d/.test(m[2]) !== num) break;
        if (m[1].length > left + 1 && li) { if (!sub) { sub = el('ul'); li.appendChild(sub); } sub.appendChild(inline(el('li'), m[3])); }
        else { sub = null; li = inline(el('li'), m[3]); list.appendChild(li); }
        i++;
      }
      node.appendChild(list); continue;
    }
    if (/^\s*>/.test(l)) { const q = []; while (i < L.length && /^\s*>/.test(L[i])) q.push(L[i++].replace(/^\s*>\s?/, '')); node.appendChild(inline(el('blockquote'), q.join('\n'))); continue; }
    const p = el('p'); let first = true;
    while (i < L.length && L[i].trim() && !/^\s*(```|#{1,5}\s|[-*•]\s|\d+[.)]\s|>)/.test(L[i]) || first) { if (!first) p.appendChild(el('br')); inline(p, L[i++]); first = false; }
    node.appendChild(p);
  }
  return node;
}
function copyButton(what) {
  const b = el('button', 'copy', 'Copy'); b.type = 'button';
  b.onclick = async () => {
    try { await navigator.clipboard.writeText(what()); b.textContent = 'Copied'; } catch { b.textContent = 'Could not copy'; }
    setTimeout(() => { b.textContent = 'Copy'; }, 1400);
  };
  return b;
}

/* -------------------------------------------------------------- the chat */
const flow = () => $('#flow');
const atEnd = () => { const f = flow(); return f.scrollHeight - f.scrollTop - f.clientHeight < 90; };
const toEnd = () => { const f = flow(); f.scrollTop = f.scrollHeight; };
function addMsg(kind, text, opts = {}) {
  const w = el('div', 'msg ' + kind), body = el('div', 'body'), c = $('#convo');
  const seen = kind === 'you' ? null : V.media(text); if (seen) md(body, seen.text); else body.textContent = text;
  const shaped = kind !== 'you' && text && V.dress(body);
  if (seen && seen.items.length) body.append(V.gallery(seen.items));
  w.appendChild(body);
  if (kind === 'jan' && text) {
    const bar = el('div', 'bar'); bar.append(copyButton(() => text));
    if (shaped) { let on = true; bar.append(button('Plain view', (b) => { on = !on; body.replaceChildren(); md(body, seen.text); if (on) V.dress(body); if (seen.items.length) body.append(V.gallery(seen.items)); b.textContent = on ? 'Plain view' : 'Designed view'; }, 'copy')); }
    if (opts.asked) bar.append(button('Try again', () => send(opts.asked), 'copy'));
    const rate = (kind, b) => react(kind, text).then((l) => { const s = el('span', 'said', l); b.closest('.rate').replaceWith(s); });
    const box = el('span', 'rate'); box.append(button('Good', (b) => rate('good', b), 'copy'), button('Not right', () => {
      box.replaceChildren(...['wrong', 'too long', 'too short', 'not what I meant'].map((k) => button(k[0].toUpperCase() + k.slice(1), (b) => rate(k, b), 'copy')));
    }, 'copy'));
    if (opts.asked) bar.append(box);
    bar.append(button('Save to notes', async (b) => { const r = await post('/feature/run', { name: 'quick_capture', args: { text } }); b.textContent = r.ok ? 'Saved' : 'Could not save'; }, 'copy'));
    w.appendChild(bar);
  }
  $('#p-home').classList.add('talking'); c.appendChild(w);
  while (c.children.length > 160) c.firstChild.remove();      // a long day must not fill the memory
  if (!opts.quiet) toEnd();
  return w;
}

/* One turn: what Jan did, step by step, then the answer being written. */
let turn = null, sending = false;
function openTurn() {
  if (turn) return turn;
  const w = addMsg('jan', ''); w.classList.add('live');
  turn = { w, body: w.querySelector('.body'), raw: '', n: 0, box: null, list: null, last: null, due: 0 };
  return turn;
}
function step(name, detail) {
  const t = openTurn(), end = atEnd();
  if (!t.box) { t.box = el('details', 'steps'); t.box.open = true; t.sum = el('summary'); t.list = el('ol'); t.box.append(t.sum, t.list); t.w.insertBefore(t.box, t.body); }
  t.n++; t.last = el('li', 'run'); t.last.append(el('b', null, plain(name)), document.createTextNode(detail ? '  ' + detail : ''));
  t.last.name = name; t.list.appendChild(t.last); t.sum.textContent = `${t.n} step${t.n > 1 ? 's' : ''}`;
  if (end) toEnd();
}
function stepDone(name, ok, text) {
  if (!turn || !turn.list) return;
  const li = [...turn.list.children].find((x) => x.name === name && x.classList.contains('run')); if (!li) return;
  li.className = ok ? 'ok' : 'no'; if (!ok) li.appendChild(document.createTextNode('  ' + trunc(text, 110)));
}
function liveText(piece) {
  if (!sending) return;
  const t = openTurn(); t.raw += piece;
  if (t.due) return;                         // redraw at most every 70 ms, however fast it writes
  t.due = setTimeout(() => { t.due = 0; if (t !== turn) return; const end = atEnd(); t.body.textContent = ''; md(t.body, t.raw); if (end) toEnd(); }, 70);
}
/* "Should I ...?" under the answer it belongs to. The buttons say what a person would type. */
function offer(text) {
  document.querySelectorAll('.offer').forEach((x) => x.remove());
  const o = el('div', 'offer'), yes = button('Yes, do it', () => { o.remove(); send('Yes, do it'); }, 'btn slim'), no = button('No', () => { o.remove(); send('No'); }, 'btn slim');
  o.append(el('span', null, text), yes, no); const c = $('#convo'), last = c.lastElementChild;
  if (last && last.classList.contains('jan')) last.insertBefore(o, last.querySelector('.bar')); else { const w = addMsg('jan', ''); w.append(o); }
  toEnd();
}
function closeTurn(answer, asked) {
  const t = turn; turn = null;
  if (!t) return addMsg('jan', answer, { asked });
  clearTimeout(t.due); const w = addMsg('jan', answer, { asked });
  if (t.box) { t.box.open = false; w.insertBefore(t.box, w.firstChild); }
  t.w.remove(); return w;
}

/* Files dropped on the window or pasted into it: each becomes a card with what can be done. */
let held = [];
async function take(file) {
  const card = el('div', 'held'); card.append(el('b', null, trunc(file.name || 'pasted picture', 46)), el('span', null, 'Reading it')); $('#held').append(card); go('home');
  let r;
  try { r = await (await fetch('/drop?name=' + encodeURIComponent(file.name || 'pasted.png'), { method: 'POST', headers: { 'X-Token': TOKEN }, body: file })).json(); }
  catch { r = { error: 'It could not be read. Give me its path instead.' }; }
  if (r.error) { card.replaceChildren(el('b', null, trunc(file.name, 46)), el('span', null, r.error)); setTimeout(() => card.remove(), 6000); return; }
  const it = { path: r.path, name: r.name, picture: r.kind === 'picture' }; held.push(it);
  const drop = () => { held = held.filter((x) => x !== it); card.remove(); };
  const acts = el('div', 'acts'); r.does.forEach(([t, q]) => acts.append(button(t, () => { drop(); send(q.replaceAll('{f}', r.path), it.picture && !q.includes('{f}') ? [r.path] : []); }, 'idea')));
  const x = button('\u00d7', drop, 'x'); x.setAttribute('aria-label', 'Remove ' + r.name);
  card.replaceChildren(el('b', null, trunc(r.name, 46)), el('span', null, `${r.kind}, ${r.size > 1e6 ? (r.size / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(r.size / 1e3)) + ' KB'}`), x, acts); $('#input').focus();
}
function wireFiles() {
  let depth = 0; const cover = $('#cover'), has = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
  addEventListener('dragenter', (e) => { if (has(e)) { depth++; cover.hidden = false; } });
  addEventListener('dragleave', (e) => { if (has(e) && --depth <= 0) { depth = 0; cover.hidden = true; } });
  addEventListener('dragover', (e) => { if (has(e)) e.preventDefault(); });
  addEventListener('drop', (e) => { if (!has(e)) return; e.preventDefault(); depth = 0; cover.hidden = true; [...e.dataTransfer.files].slice(0, 6).forEach(take); });
  addEventListener('paste', (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); f.slice(0, 6).forEach(take); } });
}

async function send(text, pictures) {
  text = String(text || '').trim();
  if (!text || sending) return;
  const shown = text; pictures = pictures || [];
  if (held.length) {                                   // a typed question about what is held
    pictures = held.filter((x) => x.picture).map((x) => x.path); const files = held.map((x) => x.path);
    text += '\n\n[files given with this message: ' + files.join('; ') + ']'; held = []; $('#held').replaceChildren();
  }
  document.querySelectorAll('.offer .btn').forEach((x) => x.remove()); sending = true; remember(shown); hidePalette(); go('home');
  const b = $('#send'); b.classList.add('stop'); b.setAttribute('aria-label', 'Stop'); b.replaceChildren(icon('stop'));
  addMsg('you', shown); setMood('thinking', 'Thinking');
  const r = await post('/ask', { text, pictures });
  sending = false;
  b.classList.remove('stop'); b.disabled = false; b.setAttribute('aria-label', 'Send'); b.replaceChildren(icon('send'));
  if (r.error) { if (turn) { turn.w.remove(); turn = null; } addMsg('sys', r.error); setMood('error', 'Something went wrong', 3000); }
  else { closeTurn(r.answer || '(no reply)', text); moodHold = 0; setMood('idle'); }
  refresh();
}
async function stopTurn() { $('#send').disabled = true; setMood('thinking', 'Stopping'); await post('/stop', {}); }

/* What was typed before: up and down arrows, kept on this PC only. */
let past = keep.get('past', []), pastAt = -1;
function remember(t) {
  pastAt = -1;
  if (/pass(word|phrase)|secret|api.?key|token|otp/i.test(t)) return;
  past = [t, ...past.filter((x) => x !== t)].slice(0, 60); keep.set('past', past);
}
function recall(by) {
  const n = Math.max(-1, Math.min(pastAt + by, past.length - 1)); if (n === pastAt) return;
  pastAt = n; const i = $('#input'); i.value = n < 0 ? '' : past[n]; i.setSelectionRange(i.value.length, i.value.length); autosize();
}
function autosize() { const i = $('#input'); i.style.height = 'auto'; i.style.height = Math.min(i.scrollHeight, 190) + 'px'; }
function ask(start) { go('home'); const i = $('#input'); i.value = start; autosize(); i.focus(); i.setSelectionRange(start.length, start.length); }

/* ------------------------------------------------------- the first screen */
function greet() {
  const h = new Date().getHours(), who = heart.call_me || state.owner ? ', ' + (heart.call_me || String(state.owner).split(' ')[0]) : '';
  $('#greet').textContent = (h < 5 ? 'Still up' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening') + who;
}
const dayName = (n, due) => n == null ? 'any time' : n < 0 ? (n === -1 ? 'yesterday' : `${-n} days late`) : n === 0 ? 'today' : n === 1 ? 'tomorrow'
  : n < 7 ? new Date(due + 'T12:00').toLocaleDateString([], { weekday: 'long' }) : new Date(due + 'T12:00').toLocaleDateString([], { day: 'numeric', month: 'short' });
async function loadToday() {
  const r = await get('/today'); if (r.error) return;
  const box = $('#today'); box.innerHTML = '';
  r.rows.forEach((t) => {
    const d = el('div', 'due' + (t.days === 0 ? ' is-now' : t.days < 0 && t.days != null ? ' is-late' : ''));
    d.append(el('time', null, dayName(t.days, t.due)), el('span', null, t.text + (t.at ? ' at ' + t.at : '')));
    d.append(t.kind === 'to-do' ? button('Done', async () => { const x = await post('/feature/run', { name: 'todo_done', args: { match: t.text } }); toast(x.text || x.error, !x.ok); loadToday(); }, 'x')
      : button('Help me', () => send(`Help me with ${t.text}${t.due ? ', on ' + t.due : ''}`), 'x'));
    box.appendChild(d);
  });
  if (r.more) box.appendChild(el('div', 'end', `${r.more} more. Ask "what's on my list".`));
  drawIdeas();
}
let ideasShown = '';
function drawIdeas() {
  const pins = keep.get('pins', []).slice(0, 4), tips = (state.suggestions || []).filter((s) => /free on|You said/.test(s.text)).slice(0, 1);
  const usual = (heart.usual || []).map((t) => [trunc(t, 60), () => send(t)]), fromHeart = (heart.asks || []).map(([t, q]) => [t, () => send(q)]);
  const list = [...fromHeart, ...usual, ...tips.map((s) => [trunc(s.text, 60), () => send(s.ask)]), ...pins.map((n) => [plain(n), () => openByName(n)])];
  if (!pins.length) list.push(['Plan my day', () => send('Plan my day')], ['What needs my attention?', () => send('What needs my attention?')], ['What can you do?', () => go('features')]);
  const key = list.map((x) => x[0]).join('|'); if (key === ideasShown) return; ideasShown = key;
  $('#ideas').replaceChildren(...list.map(([t, f]) => button(t, f, 'idea')));
}
async function loadRecent() {
  const r = await get('/recent'); const turns = (r.turns || []).slice(-6);
  if (!turns.length || $('#p-home').classList.contains('talking')) return;
  const b = button('Show the last conversation', () => { turns.forEach((t) => addMsg(t.role === 'user' ? 'you' : 'jan', t.text, { quiet: true }).classList.add('old')); toEnd(); }, 'idea');
  $('#ideas').after(b); b.style.marginTop = '8px';
}

/* ------------------------------------------------------ what is happening */
const about = (o) => !o || typeof o !== 'object' ? '' : trunc(Object.values(o).filter((v) => v !== '' && v != null).map((v) => trunc(typeof v === 'object' ? JSON.stringify(v) : String(v), 44)).join(', '), 90);
function onEvent(e) {
  const d = e.data || {};
  switch (e.type) {
    case 'assistant_delta': if (!d.bg) liveText(d.text || ''); break;
    case 'tool_call':
      if (sending && !d.bg) { if (turn && turn.raw) { turn.raw = ''; turn.body.textContent = ''; } step(d.name, about(d.arguments)); }
      setMood('working', plain(d.name)); break;
    case 'tool_result': if (d.bg) break; stepDone(d.name, d.ok, d.text); if (sending) setMood('thinking', 'Thinking'); break;
    case 'action': part = d.of ? Math.min(1, d.step / d.of) : 0; setMood('working', d.describe || 'Using the screen'); break;
    case 'plan': setMood('thinking', d.tasks ? `Planned ${d.tasks} steps` : 'Planning'); break;
    case 'step': setMood('working', plain(d.tool || d.describe || 'Working')); break;
    case 'job_started': if (d.origin === 'plan') { refresh(); break; } setMood('working', `${d.agent} is working`); refresh(); break;
    case 'job_finished': {
      if (d.origin === 'plan') { refresh(); break; }        // the schedule tells about its own films
      const what = d.mission ? 'Background goal' : 'Agent job', good = d.status === 'done';
      part = 0; setMood(good ? 'idle' : 'error', `${what} ${d.status}`, good ? 0 : 5000);
      if (!d.mission) addMsg('told', `**${what} ${good ? 'finished' : d.status}** after ${d.seconds}s\n\n${d.result || ''}`); refresh(); break;
    }
    case 'voice_state': onVoice(d.state, d); break;
    case 'transcript': $('#talk-you').textContent = d.text; $('#talk-jan').replaceChildren(); addMsg('you', d.text); setMood('thinking', 'Thinking'); break;
    case 'speak': setMood('speaking', trunc(d.text, 90), 2500); break;
    case 'error': toast(d.text, true); setMood('error', trunc(d.text, 90), 3000); break;
    case 'status':
      if (sending && /^using skill: /.test(d.text || '')) { step('following a skill', d.text.slice(13)); stepDone('following a skill', true); }
      else if (sending) $('#task').textContent = trunc(d.text, 90);
      break;
    case 'assistant_text': if (!$('#talk').hidden && (!d.bg || d.later)) { const t = $('#talk-jan'), m = V.media(d.text); t.replaceChildren(); md(t, m.text); V.dress(t); if (m.items.length) t.append(V.gallery(m.items)); } if (d.offer) { offer(d.text); break; } if (d.later) { addMsg('jan', d.text); refresh(); break; } if (d.reminder || d.ambient) { addMsg('told', d.text); toast(d.text, false, 12000); } break;
    case 'approval_request': showModal(d); setMood('thinking', 'Waiting for you to allow it'); break;
    case 'approval_result': hideModal(); break;
    case 'done': if (!sending) setMood('idle'); break;
  }
}

/* ------------------------------------------------------------ the talk screen
 * The dial again, but its ticks are your voice: the newest moment is at the top
 * and runs down both sides, so silence, a word and a sentence look different. */
const WAVE = 31; let wave = new Array(WAVE).fill(0), live = { stage: 'off', level: 0 }, liveOn = false, talkRaf = 0, smooth = 0, liveAt = 0;
const SAYS = { waiting: 'Go ahead, I\'m listening', hearing: 'I hear you', writing: 'Got that', thinking: 'Thinking', speaking: 'Speaking', off: 'Starting to listen' };
const HUE = { waiting: '--listen', hearing: '--listen', writing: '--work', thinking: '--work', speaking: '--speak', off: '--line' };
async function follow() {
  if (liveOn) return; liveOn = true;
  try {
    const r = await fetch('/voice/live', { headers: H }), reader = r.body.getReader(), dec = new TextDecoder(); let buf = '';
    while (!$('#talk').hidden) {
      const { value, done } = await reader.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); const lines = buf.split('\n'); buf = lines.pop();
      for (const ln of lines) if (ln) { live = JSON.parse(ln); smooth = Math.max(live.level, smooth * .72); wave.unshift(smooth); wave.length = WAVE; liveAt = performance.now(); }
      const need = live.stage === 'waiting' && !live.open;
      const t = need ? `Say "${state.name || 'Jan'}" to wake me` : SAYS[live.stage]; if ($('#talk-now').textContent !== t) $('#talk-now').textContent = t;
      $('#talk-stop').hidden = live.stage !== 'thinking';
    }
    reader.cancel();
  } catch { /* the screen says so below */ }
  liveOn = false; if (!$('#talk').hidden) { live = { stage: 'off', level: 0 }; setTimeout(() => { if (!$('#talk').hidden) follow(); }, 800); }
}
function drawTalk(ms) {
  if ($('#talk').hidden) return;
  const c = $('#voicedial'), g = c.getContext('2d'), w = c.width, mid = w / 2, css = getComputedStyle(document.documentElement), t = ms / 1000;
  const hot = css.getPropertyValue(HUE[live.stage] || '--listen'), line = css.getPropertyValue('--line'), n = 60, slide = still.matches ? 0 : Math.min(1, (ms - liveAt) / 50);
  g.clearRect(0, 0, w, w); g.lineCap = 'round'; g.lineWidth = w / 80;
  for (let i = 0; i < n; i++) {
    const k = Math.min(i, n - i), a = i / n * 6.2832 - 1.5708, v = (wave[k] || 0) * slide + (wave[k + 1] || 0) * (1 - slide);
    let len = w * .03 + v * w * .15, lit = v > .04;
    if (live.stage === 'thinking' || live.stage === 'writing') { const d = (((t * .55) % 1) - i / n + 1) % 1; lit = d < .34; len = w * (.03 + (lit ? (1 - d / .34) * .05 : 0)); }
    const x = Math.cos(a), y = Math.sin(a), r0 = w * .31;
    g.strokeStyle = lit ? hot : line; g.beginPath(); g.moveTo(mid + x * r0, mid + y * r0); g.lineTo(mid + x * (r0 + len), mid + y * (r0 + len)); g.stroke();
  }
  const was = mood; mood = { hearing: 'listening', waiting: 'listening', writing: 'thinking', off: 'idle' }[live.stage] || live.stage;
  g.save(); g.translate(mid - w * .36, mid - w * .3); g.scale(.72, .72); drawFace(g, w, css, live.stage === 'speaking' ? smooth * 172 : ms); g.restore(); mood = was;
  talkRaf = requestAnimationFrame(drawTalk);
}
async function openTalk() {
  $('#talk').hidden = false; $('#talk-you').textContent = ''; $('#talk-jan').replaceChildren(); $('#talk-now').textContent = SAYS.off; $('#talk-end').focus();
  wave.fill(0); cancelAnimationFrame(talkRaf); talkRaf = requestAnimationFrame(drawTalk);
  const r = await post('/voice', { on: true, talk: true });
  if (r.error || r.active === false) { $('#talk-now').textContent = r.message || r.error; return; }
  follow();
}
async function closeTalk(stop) {
  $('#talk').hidden = true; cancelAnimationFrame(talkRaf); $('#input').focus();
  await post('/voice', stop ? { on: false } : { on: true, talk: false }); refresh();
}

function onVoice(s, d = {}) {
  const b = $('#voice'), on = (v) => { b.classList.toggle('on', v); b.setAttribute('aria-pressed', String(v)); b.title = v ? (d.name ? `Listening. Say "${d.name}, …". Click to talk` : 'Listening. Click to talk') : 'Talk to Jan'; };
  if (s === 'listening' || s === 'woken' || s === 'on') { on(true); setMood('listening', s === 'woken' ? 'Yes?' : d.name ? `Say "${d.name}", then what you want` : 'Listening'); }
  else if (s === 'off') { on(false); moodHold = 0; setMood('idle'); }
  else if (s === 'answered') { closeTurn(d.text || '(no reply)'); setMood('idle'); }
}
async function stream() {
  for (;;) {
    try {
      const r = await fetch('/events', { headers: H }); if (!r.ok || !r.body) throw new Error('no stream');
      const reader = r.body.getReader(), dec = new TextDecoder(); let buf = '';
      for (;;) {
        const { value, done } = await reader.read(); if (done) break;
        buf += dec.decode(value, { stream: true }); const lines = buf.split('\n'); buf = lines.pop();
        for (const ln of lines) { if (!ln.trim()) continue; let e; try { e = JSON.parse(ln); } catch { continue; } onEvent(e); }
      }
    } catch { setMood('error', 'Lost contact with Jan. Trying again', 2000); }
    await new Promise((r) => setTimeout(r, 1500));
  }
}

/* ------------------------------------------------------------- approvals */
let modalId = null;
let phoneAsk = false;
function showModal(d) {
  modalId = d.approval_id; $('#modal-body').textContent = d.text || '';
  $('#modal-code-wrap').hidden = !d.code; if (d.code) { $('#modal-code').textContent = d.code; $('#modal-input').value = ''; }
  phoneAsk = /ASKED FROM TELEGRAM/.test(d.text || ''); $('#always').textContent = phoneAsk ? 'Always allow from Telegram' : 'Always allow'; $('#always').title = phoneAsk ? 'Jan does what you ask from Telegram without asking here, until you switch it off on the Schedule page' : 'Turns Auto on: Jan stops asking until you turn it off'; $('#always').hidden = !!d.code; $('#modal').hidden = false; (d.code ? $('#modal-input') : $('#allow')).focus();
}
function hideModal() { $('#modal').hidden = true; modalId = null; }
async function resolve(ok) {
  if (!modalId) return hideModal();
  const r = await post('/approve', { id: modalId, approved: ok, code: $('#modal-input').value });
  if (r.ok === false) return toast(r.message, true);
  hideModal();
}

/* ----------------------------------------------------------------- state */
let state = {}, page = 'home';
const LIVE = ['running', 'waiting', 'planning'];
let lessonSeen = '';
function drawLesson(l) {                               // the running lesson: topic, one dot per answer, a way out
  const box = $('#lesson'), key = JSON.stringify(l || null); if (key === lessonSeen) return; lessonSeen = key;
  box.hidden = !l; if (!l) return box.replaceChildren();
  const right = l.marks.filter((m) => m === 'right').length, dots = el('span', 'marks'), say = { right: 'right', part: 'partly right', wrong: 'not yet' };
  dots.setAttribute('role', 'img'); dots.setAttribute('aria-label', l.marks.length ? right + ' of ' + l.marks.length + ' right' : 'no answers yet');
  l.marks.forEach((m) => { const i = el('i', m); i.title = say[m]; dots.append(i); });
  const end = el('button', null, 'End lesson'); end.type = 'button'; end.onclick = () => send('end lesson');
  box.replaceChildren(el('b', null, trunc(l.topic, 60)), dots, el('span', 'count', l.marks.length ? right + ' of ' + l.marks.length : ''), end);
}
async function refresh() {
  if (document.hidden) return;
  const s = await get('/state'); if (s.error) return;
  state = s; const named = s.name || 'Jan';
  $('#name').textContent = named; document.title = named;
  $('#provider').textContent = s.provider && s.provider !== '—' ? s.provider : '';
  const au = $('#auto'); au.textContent = s.auto_approve ? 'Auto' : 'Asks first'; au.title = s.auto_approve ? 'Click so Jan asks before risky things' : 'Click to let Jan act without asking'; au.classList.toggle('on', !!s.auto_approve); au.setAttribute('aria-pressed', String(!!s.auto_approve)); feel(s.heart); greet(); drawIdeas();
  const live = (s.missions_list || []).filter((m) => LIVE.includes(m.status)), jobs = (s.jobs || []).filter((j) => j.status === 'running');
  const b = $('#b-work'), n = live.length + jobs.length; b.textContent = n || ''; b.classList.toggle('show', !!n);
  if (page === 'work') drawWork(s);
  drawLesson(s.lesson); drawFilm(drawPlan(s.plan) ? null : s.video); drawGoal(live);
  if (!sending && Date.now() >= moodHold) {
    if (s.busy) setMood('thinking', 'Thinking');
    else if (live.length) setMood('working', trunc(live[0].title || live[0].goal, 90));
    else if (jobs.length && !(s.video && jobs.length === 1)) setMood('working', `${jobs[0].agent} is working`);
    else if (s.working) setMood('working', 'Doing: ' + trunc(s.working, 80));
    else if ((s.thinking || []).length) setMood('thinking', 'Thinking through: ' + trunc(s.thinking[0], 80));
    else if (s.voice && s.voice.active) onVoice('on', {});
    else setMood('idle');
  }
  const p = (s.pending_approvals || [])[0]; if (p && $('#modal').hidden) showModal({ approval_id: p.id, text: p.preview, code: '' });
}

/* A video being made: its name, what is happening, and how far it is. */
let filmSure = 0;
const timeLeft = (s) => s < 60 ? 'less than a minute left' : s < 5400 ? `about ${Math.round(s / 60)} min left` : `about ${(s / 3600).toFixed(1).replace('.0', '')} hours left`;
function drawFilm(v) {
  $('#film').hidden = !v; if (!v) { filmSure = 0; return; }
  const pct = v.total ? Math.min(100, v.done / v.total * 100) : 0, bar = $('#film-bar');
  $('#film-name').textContent = v.name; $('#film-name').title = v.name;
  $('#film-step').textContent = v.step + (v.total ? ` ${v.done.toLocaleString()} of ${v.total.toLocaleString()}` : '');
  $('#film-left').textContent = v.left ? timeLeft(v.left) : v.minutes ? `${v.minutes} min so far` : '';
  bar.classList.toggle('open', !v.total); bar.firstElementChild.style.width = v.total ? pct + '%' : '';
  if (v.total) bar.setAttribute('aria-valuenow', Math.round(pct)); else bar.removeAttribute('aria-valuenow');
  const b = $('#film-stop'); b.hidden = !v.id; b.textContent = Date.now() < filmSure ? 'Really stop?' : 'Stop';
  b.onclick = async () => {                       // hours of work: one slip of the mouse must not end it
    if (Date.now() >= filmSure) { filmSure = Date.now() + 5000; b.textContent = 'Really stop?'; return; }
    filmSure = 0; await post('/job/stop', { id: v.id }); toast('The video was stopped. What was made so far is kept.'); refresh();
  };
}

/* A big goal in the background: which step it is at. */
let goalSure = 0;
function drawGoal(live) {
  const m = live[0]; $('#goal').hidden = !m; if (!m) { goalSure = 0; return; }
  const steps = m.steps || [], done = steps.filter((x) => x.status === 'done').length, bar = $('#goal-bar'), pct = steps.length ? done / steps.length * 100 : 0;
  $('#goal-name').textContent = m.title || m.goal; $('#goal-name').title = m.goal;
  $('#goal-step').textContent = m.phase || m.status; $('#goal-left').textContent = m.elapsed + (live.length > 1 ? `, ${live.length - 1} more` : '');
  bar.classList.toggle('open', !steps.length); bar.firstElementChild.style.width = steps.length ? Math.max(3, pct) + '%' : '';
  if (steps.length) bar.setAttribute('aria-valuenow', Math.round(pct)); else bar.removeAttribute('aria-valuenow');
  const b = $('#goal-stop'); b.textContent = Date.now() < goalSure ? 'Really stop?' : 'Stop';
  b.onclick = async () => {
    if (Date.now() >= goalSure) { goalSure = Date.now() + 5000; b.textContent = 'Really stop?'; return; }
    goalSure = 0; await post('/mission/cancel', { id: m.id }); toast('The goal was stopped.'); refresh();
  };
}

function drawWork(s) {
  const fill = (sel, list, none, make) => $(sel).replaceChildren(...(list.length ? list.map(make) : [el('div', 'end', none)]));
  const card = (title, status, meta, out, stop) => {
    const c = el('div', 'card'), top = el('div', 'top'); top.append(el('h4', null, title)); if (status) top.append(el('span', 'st ' + status, status));
    if (stop) top.append(button('Stop', async () => { await stop(); refresh(); })); c.append(top, el('div', 'meta', meta)); if (out) c.append(el('div', 'out', out)); return c;
  };
  fill('#missions', s.missions_list || [], 'Nothing yet. Start one above and Jan reports back when it is done.', (m) => {
    const c = card(m.goal, m.status, [m.phase, m.elapsed, m.cost ? '$' + m.cost : ''].filter(Boolean).join(', '), m.report || (m.error && 'Error: ' + m.error), LIVE.includes(m.status) && (() => post('/mission/cancel', { id: m.id })));
    if ((m.steps || []).length) { const ol = el('ol', 'goalsteps'); m.steps.forEach((x) => ol.append(el('li', x.status, x.title))); c.querySelector('.meta').after(ol); }
    return c;
  });
  $('#agents-line').textContent = (s.agents || []).length ? `Installed: ${s.agents.join(', ')}` : '';
  fill('#jobs', s.jobs || [], 'No agent has run since Jan started. Ask in chat, for example "use Claude to fix the tests in my project".', (j) =>
    card(j.agent, j.status, `${j.elapsed}s, ${j.lines} lines`, j.result, j.status === 'running' && (() => post('/job/stop', { id: j.id }))));
  fill('#flows', s.workflows || [], 'None saved. Do something once, then say "save that as a workflow".', (w) => {
    const c = card(plain(w.name), '', `${w.steps} steps${w.description ? '. ' + w.description : ''}`);
    c.querySelector('.top').append(button('Run', async (b) => { b.disabled = true; b.textContent = 'Running'; const r = await post('/workflow/run', { name: w.name }); b.disabled = false; b.textContent = 'Run'; toast(r.error || r.text || 'Finished', !!r.error); })); return c;
  });
}

/* ---------------------------------------------------------------- skills */
let skills = null, skillOpen = '', skillFolder = '';
const note = (t, bad) => { const n = $('#skill-note'); n.textContent = t || ''; n.classList.toggle('bad', !!bad); };
async function skillDo(what, body) { const r = await post('/skill/' + what, body); note(r.error || r.message, !!r.error); return r; }
function kinds(sel, list, by, all) {
  const had = sel.value, n = {}; list.forEach((x) => { n[x[by]] = (n[x[by]] || 0) + 1; });
  sel.replaceChildren(new Option(`${all} (${list.length})`, ''), ...Object.keys(n).sort((a, b) => a.localeCompare(b)).map((k) => new Option(`${k[0].toUpperCase() + k.slice(1)} (${n[k]})`, k))); sel.value = n[had] ? had : '';
}
async function fetchSkills() {
  const r = await get('/skills'); if (r.error) { note(r.error, true); return false; }
  skills = r.skills || []; skillFolder = r.folder; skills.forEach((s) => { s.hay = [s.name, s.description, s.triggers.join(' ')].join(' ').toLowerCase().replace(/-/g, ' '); }); return true;
}
async function loadSkills() {
  if (!await fetchSkills()) return;
  kinds($('#skill-kind'), skills, 'category', 'All kinds'); drawSkills();
  if (!skillOpen && skills.length) openSkill(skills[0].slug);
}
function drawSkills() {
  const q = $('#skill-q').value.toLowerCase().split(/\s+/).filter(Boolean), kind = $('#skill-kind').value, box = $('#skill-list');
  const all = skills.filter((s) => (!kind || s.category === kind) && q.every((w) => s.hay.includes(w)));
  box.replaceChildren(...all.slice(0, 150).map((s) => {           // drawing 1,500 rows makes the page stutter
    const row = el('div', 'row' + (s.slug === skillOpen ? ' sel' : '') + (s.enabled ? '' : ' off')), t = el('div', 't'); row.tabIndex = 0; row.dataset.slug = s.slug;
    t.append(el('b', null, s.name.replace(/-/g, ' ')), el('div', 'd', s.description)); row.append(t, toggle(s.enabled, `Use ${s.name}`, async () => { await skillDo('toggle', { name: s.slug, on: !s.enabled }); s.enabled = !s.enabled; drawSkills(); }));
    row.onclick = () => openSkill(s.slug); row.onkeydown = (e) => { if (e.key === 'Enter' && e.target === row) openSkill(s.slug); }; return row;
  }));
  if (!all.length) box.appendChild(el('div', 'end', skills.length ? 'No skill matches that.' : 'None yet. Put a folder with a SKILL.md into ' + skillFolder));
  if (all.length > 150) box.appendChild(el('div', 'end', `${all.length - 150} more. Search or choose a kind to see them.`));
}
function toggle(on, label, fn, danger) {
  const b = el('button', 'switch' + (on ? ' on' : '') + (danger ? ' danger' : '')); b.type = 'button'; b.setAttribute('role', 'switch'); b.setAttribute('aria-checked', String(!!on)); b.setAttribute('aria-label', label);
  b.onclick = (e) => { e.stopPropagation(); fn(b); }; return b;
}
async function openSkill(slug) {
  const s = await post('/skill/get', { name: slug }); if (s.error) return note(s.error, true);
  skillOpen = slug; document.querySelectorAll('#skill-list .row').forEach((r) => r.classList.toggle('sel', r.dataset.slug === slug));
  const v = $('#skill-view'); v.replaceChildren(el('h3', null, s.name.replace(/-/g, ' ')), el('p', 'muted', s.description)); v.scrollTop = 0;
  const bar = el('div', 'actions');
  bar.append(button('Use in chat', () => ask(`Use the ${s.name} skill: `), 'btn primary'), button('Edit', () => editSkill(s), 'btn'),
    button('Remove', async () => { const r = await skillDo('remove', { name: slug }); if (!r.error) { skillOpen = ''; v.innerHTML = ''; } loadSkills(); }, 'btn'));
  v.append(bar);
  if (s.triggers.length) v.append(el('p', 'small', 'Opens by itself when you say: ' + s.triggers.join(', ')));
  if (s.tools.length || s.added_tools.length) v.append(el('p', 'small', 'Uses: ' + s.tools.concat(s.added_tools).map(plain).join(', ')));
  if (s.source) v.append(el('p', 'small muted', `From ${s.source} (${s.license || 'licence not stated'})`));
  if (s.has_code) {
    const c = el('div', 'card'); c.append(el('h4', null, s.trusted ? 'This skill runs its own code' : 'This skill has code that is switched off'),
      el('div', 'meta', 'Its code can do anything on this PC that you can. Read it below, and only trust it if you know where it came from.'));
    if (s.code_error) c.append(el('div', 'out bad', s.code_error));
    c.append(button(s.trusted ? 'Stop trusting' : 'Trust and run', async () => { await skillDo('trust', { name: slug, on: !s.trusted }); await loadSkills(); openSkill(slug); }, 'btn'), el('pre', 'result', s.code)); v.append(c);
  }
  v.append(md(el('div'), s.body));
}
function editSkill(s) {
  const v = $('#skill-view'), f = el('form', 'fields'); v.replaceChildren(el('h3', null, s ? 'Edit ' + s.name : 'New skill'), f);
  const add = (key, label, val, tag) => { const l = el('label', null, label), i = el(tag || 'input'); i.value = val || ''; i.name = key; l.append(i); f.append(l); return i; };
  const n = add('name', 'Name', s && s.slug); if (s) n.readOnly = true;
  add('description', 'What is it for?', s && s.description); add('triggers', 'Words that open it, separated by commas', s && s.triggers.join(', ')); add('tools', 'Features it needs (optional)', s && s.tools.join(', '));
  const b = add('body', 'Instructions', s && s.body, 'textarea'); b.rows = 14; const save = el('button', 'btn primary', 'Save skill'); f.append(save);
  f.onsubmit = async (e) => { e.preventDefault(); const d = Object.fromEntries(new FormData(f)); d.overwrite = !!s; const r = await skillDo('save', d); if (!r.error) { skillOpen = s ? s.slug : ''; await loadSkills(); if (s) openSkill(s.slug); } };
  (s ? b : n).focus();
}

/* -------------------------------------------------------------- features */
let feats = null;
async function fetchFeatures() {
  if (feats) return true;
  const r = await get('/features'); if (r.error) { $('#feat-n').textContent = r.error; return false; }
  feats = r.features; feats.forEach((f) => { f.title = plain(f.name); f.hay = (f.title + ' ' + f.about + ' ' + f.group).toLowerCase(); }); return true;
}
/* Whole typed phrase at the start of the name, then in it, then words that begin one. */
function rank(list, q, name) {
  const all = q.join(' ');
  return list.filter((f) => q.every((w) => f.hay.includes(w))).map((f) => { const n = name(f); return [f, (n.startsWith(all) ? 100 : 0) + (n.includes(all) ? 50 : 0) + 10 * q.filter((w) => n.split(' ').some((x) => x.startsWith(w))).length - n.length / 100]; }).sort((a, b) => b[1] - a[1]).map((x) => x[0]);
}
async function loadFeatures() { if (!await fetchFeatures()) return; kinds($('#feat-kind'), feats, 'group', 'All kinds'); drawFeatures(); $('#feat-q').focus(); if (!$('#feat-view').children.length) $('#feat-view').append(el('h3', null, 'Pick a feature'), el('p', 'muted', 'Each one runs from here, or just ask for it in chat. Star the ones you use and they show on the first screen.')); }
function drawFeatures() {
  const q = $('#feat-q').value.toLowerCase().split(/\s+/).filter(Boolean), kind = $('#feat-kind').value, pins = keep.get('pins', []), used = keep.get('used', []);
  let list = feats.filter((f) => !kind || f.group === kind); list = q.length ? rank(list, q, (f) => f.title) : list;
  if (!q.length && !kind) { const first = [...new Set([...pins, ...used])], at = (f) => { const i = first.indexOf(f.name); return i < 0 ? 1e9 : i; }; list = [...list].sort((a, b) => at(a) - at(b)); }
  $('#feat-n').textContent = list.length === feats.length ? `${feats.length.toLocaleString()} things Jan can do. Your starred and recent ones come first.` : `${list.length} of ${feats.length.toLocaleString()}`;
  const box = $('#feat-list');
  box.replaceChildren(...list.slice(0, 150).map((f) => {
    const row = el('div', 'row' + (f.name === featOpen ? ' sel' : '')), t = el('div', 't'), pin = el('button', 'pin' + (pins.includes(f.name) ? ' on' : '')); row.tabIndex = 0;
    t.append(el('b', null, f.title), el('div', 'd', f.about)); pin.type = 'button'; pin.append(icon('pin')); pin.setAttribute('aria-label', `Star ${f.title}`); pin.setAttribute('aria-pressed', String(pins.includes(f.name)));
    pin.onclick = (e) => { e.stopPropagation(); const p = keep.get('pins', []); keep.set('pins', p.includes(f.name) ? p.filter((x) => x !== f.name) : [f.name, ...p].slice(0, 12)); drawFeatures(); drawIdeas(); };
    row.append(t, pin); row.onclick = () => { box.querySelectorAll('.sel').forEach((x) => x.classList.remove('sel')); row.classList.add('sel'); openFeature(f); };
    row.onkeydown = (e) => { if (e.key === 'Enter' && e.target === row) row.click(); }; return row;
  }));
  if (!list.length) box.appendChild(el('div', 'end', 'Nothing matches that. Ask for it in chat, Jan may still manage it.'));
  if (list.length > 150) box.appendChild(el('div', 'end', `${list.length - 150} more. Search or choose a kind to see them.`));
}
const TIERS = { safe: 'Only reads or works things out.', write: 'Saves files.', exec: 'Runs something on this PC.', instant: 'Acts straight away.', control: 'Uses your mouse and keyboard.', dangerous: 'Hard to undo, so it asks first.' };
let featOpen = '';
function openFeature(f) {
  featOpen = f.name; const v = $('#feat-view'), form = el('form', 'fields'), out = el('div'); v.replaceChildren(el('h3', null, f.title), el('p', null, f.about), el('p', 'muted small', TIERS[f.tier] || f.tier), form, out); v.scrollTop = 0;
  f.params.forEach((p) => {
    const l = el('label', null, plain(p.name) + (p.need ? '' : ' (optional)')); let i;
    if (p.choices.length || p.type === 'boolean') { i = el('select'); ['', ...(p.choices.length ? p.choices : ['yes', 'no'])].forEach((c) => i.appendChild(new Option(String(c), c))); }
    else i = el(/^(text|body|content|code|csv|data)$/.test(p.name) ? 'textarea' : 'input');
    if (/pass(word|phrase)|secret/.test(p.name)) { i.type = 'password'; i.autocomplete = 'off'; }
    i.name = p.name; i.required = p.need; i.placeholder = p.about || (p.type === 'array' ? 'separate with commas' : ''); l.append(i); form.append(l);
  });
  const go = el('button', 'btn primary', 'Run'); form.append(go);
  form.onsubmit = async (e) => {
    e.preventDefault(); go.disabled = true; go.textContent = 'Running'; out.replaceChildren();
    keep.set('used', [f.name, ...keep.get('used', []).filter((x) => x !== f.name)].slice(0, 12));
    const r = await post('/feature/run', { name: f.name, args: Object.fromEntries(new FormData(form)) }); go.disabled = false; go.textContent = 'Run';
    const text = r.error || r.text || '(nothing to show)'; out.append(el('pre', 'result' + (r.ok ? '' : ' bad'), text));
    if (r.image) { const im = el('img'); im.src = 'data:image/png;base64,' + r.image; im.alt = f.title; out.append(im); }
    const bar = el('div', 'actions'); bar.append(copyButton(() => text), button('Ask about this', () => ask(`About this result of ${f.title}:\n${trunc(text, 1500)}\n\n`), 'copy')); out.append(bar);
  };
  const first = form.querySelector('input,textarea,select'); if (first) first.focus(); else go.focus();
}
async function openByName(name) { go('features', true); if (!await fetchFeatures()) return; const f = feats.find((x) => x.name === name); if (!f) return; featOpen = name; await loadFeatures(); openFeature(f); }

/* "/" in the message box searches every feature. */
let palAt = 0, palHits = [];
function hidePalette() { $('#palette').hidden = true; palHits = []; }
function pickRow(title, about, kind, sel, fn) { const d = el('div', 'pick' + (sel ? ' sel' : '')); d.setAttribute('role', 'option'); d.setAttribute('aria-selected', String(sel)); d.append(el('b', null, title), el('span', 'd', about)); if (kind) d.append(el('span', 'k', kind)); d.onmousedown = (e) => { e.preventDefault(); fn(); }; return d; }
async function drawPalette() {
  const v = $('#input').value; if (!v.startsWith('/') || v.includes('\n')) return hidePalette(); if (!await fetchFeatures()) return;
  palHits = rank(feats, v.slice(1).toLowerCase().split(/\s+/).filter(Boolean), (f) => f.title).slice(0, 8); palAt = Math.min(palAt, Math.max(0, palHits.length - 1));
  const p = $('#palette'); p.hidden = false; p.replaceChildren(...(palHits.length ? palHits.map((f, i) => pickRow(f.title, f.about, '', i === palAt, () => choose(f))) : [el('div', 'end', 'No feature matches that.')]));
}
function choose(f) { $('#input').value = ''; autosize(); hidePalette(); openByName(f.name); }

/* Ctrl+K finds a page, feature, skill or old question, or asks a new one. */
let kAt = 0, kHits = [];
const PAGES = [['Chat', 'home'], ['Skills', 'skills'], ['Features', 'features'], ['Background work', 'work'], ['Schedule', 'schedule'], ['Notes', 'vault'], ['Models', 'models'], ['Settings', 'system']];
async function openFind() { $('#kbox').hidden = false; const q = $('#kq'); q.value = ''; q.focus(); kAt = 0; drawFind(); await Promise.all([fetchFeatures(), skills || fetchSkills()]); drawFind(); }
function closeFind() { $('#kbox').hidden = true; }
function drawFind() {
  const raw = $('#kq').value.trim(), q = raw.toLowerCase().split(/\s+/).filter(Boolean), hit = (t) => q.every((w) => t.toLowerCase().includes(w)); kHits = [];
  PAGES.filter((p) => hit(p[0])).slice(0, q.length ? 3 : 7).forEach(([t, p]) => kHits.push([t, '', 'page', () => go(p)]));
  if (q.length) {
    rank(feats || [], q, (f) => f.title).slice(0, 6).forEach((f) => kHits.push([f.title, f.about, 'feature', () => openByName(f.name)]));
    rank(skills || [], q, (s) => s.name.replace(/-/g, ' ')).slice(0, 4).forEach((s) => kHits.push([s.name.replace(/-/g, ' '), s.description, 'skill', () => { go('skills'); openSkill(s.slug); }]));
    kHits.push([`Ask: ${trunc(raw, 60)}`, '', 'chat', () => send(raw)]);
  }
  past.filter(hit).slice(0, q.length ? 2 : 5).forEach((t) => kHits.push([trunc(t, 60), '', 'asked before', () => ask(t)]));
  kAt = Math.max(0, Math.min(kAt, kHits.length - 1));
  $('#klist').replaceChildren(...kHits.map((h, i) => pickRow(h[0], h[1], h[2], i === kAt, () => { closeFind(); h[3](); })));
  const s = $('#klist .sel'); if (s) s.scrollIntoView({ block: 'nearest' });
}

/* ----------------------------------------------------------------- notes */
let notes = [];
async function loadNotes() { const r = await get('/vault/list'); notes = r.notes || []; drawNotes(); if (!$('#vault-body').children.length) $('#vault-body').append(el('p', 'muted', 'Choose a note, or search inside all of them.')); }
function drawNotes() {
  const q = $('#vault-q').value.toLowerCase().split(/\s+/).filter(Boolean), hits = notes.filter((n) => q.every((w) => n.toLowerCase().includes(w)));
  $('#vault-list').replaceChildren(...hits.slice(0, 250).map((p) => { const b = el('button', 'row'), t = el('div', 't'), cut = p.lastIndexOf('/'); t.append(el('b', null, p.slice(cut + 1).replace(/\.md$/, '')), el('div', 'd', p.slice(0, Math.max(0, cut)))); b.append(t);
    b.onclick = async () => { document.querySelectorAll('#vault-list .sel').forEach((x) => x.classList.remove('sel')); b.classList.add('sel'); const r = await post('/vault/read', { path: p }); showNote(p, r.text || r.error); }; return b; }));
  if (!hits.length) $('#vault-list').append(el('div', 'end', notes.length ? 'No name matches. Press Enter to search inside.' : 'No notes yet.'));
  if (hits.length > 250) $('#vault-list').append(el('div', 'end', `${hits.length - 250} more. Type part of a name.`));
}
function showNote(title, text) { const v = $('#vault-body'), bar = el('div', 'actions'); bar.append(button('Ask about this', () => ask(`About my note ${title}: `), 'btn')); v.replaceChildren(el('h3', null, title.split('/').pop().replace(/\.md$/, '')), bar, md(el('div'), text || 'Empty.')); v.scrollTop = 0; }

/* ---------------------------------------------------------------- models
 * Keys are sent once and never shown again. */
const modelNote = (t) => { $('#model-note').textContent = t || ''; };
async function loadModels() {
  const r = await post('/model/list', {}); if (r.error) return modelNote(r.error);
  $('#model-main').textContent = `Main: ${r.main}` + (r.last ? `. Last reply came from ${r.last}` : '');
  $('#model-list').replaceChildren(...r.providers.map((p) => {
    const c = el('div', 'card model'), top = el('div', 'top'), out = el('pre', 'model-out'), bar = el('div', 'actions'); out.hidden = true;
    const sw = toggle(p.on, `Use ${p.name}`, async () => { const x = await post('/model/switch', { id: p.id, on: !p.on }); modelNote(x.error || x.message); loadModels(); }); sw.disabled = !p.ready;
    top.append(el('h4', null, p.name), sw); c.append(top, el('div', 'meta', p.limits), el('div', 'meta', p.note + (p.logs && !/log/i.test(p.note) ? ' Prompts may be kept.' : '')));
    if (p.resting) c.append(el('div', 'meta', `${p.resting} of ${p.models.length} models resting after a limit or error`));
    if (p.needs_key && !p.ready) {
      const form = el('form', 'model-form'), inp = (ph, type) => { const i = el('input'); i.type = type; i.placeholder = ph; i.setAttribute('aria-label', `${p.name} ${ph}`); i.autocomplete = 'off'; form.append(i); return i; };
      const acct = p.needs_account ? inp('Account ID', 'text') : null, key = inp('API key', 'password'); form.append(el('button', 'btn primary', 'Save key'));
      form.onsubmit = async (e) => { e.preventDefault(); const x = await post('/model/key', { id: p.id, key: key.value, account: acct ? acct.value : '' }); key.value = ''; modelNote(x.error || x.message); if (!x.error) loadModels(); };
      const a = el('a', 'btn slim', 'Get a free key'); a.href = p.signup; a.target = '_blank'; a.rel = 'noreferrer'; c.append(form); bar.append(a);
    }
    if (p.ready) bar.append(button('Test', async (b) => { b.disabled = true; b.textContent = 'Testing'; const x = await post('/model/test', { id: p.id }); out.hidden = false; out.textContent = x.error || x.text; b.disabled = false; b.textContent = 'Test'; }));
    if (p.needs_key && p.ready) bar.append(button('Remove key', async () => { const x = await post('/model/key', { id: p.id, key: '' }); modelNote(x.error || x.message); loadModels(); }));
    c.append(bar, out); return c;
  }));
}

/* -------------------------------------------------------------- settings */
const DOTS = { marigold: '#f4b740', mint: '#6fd6ae', sky: '#86bbff', rose: '#f59ab5', lilac: '#c3a6ff' };
function look(k, v) { const l = { theme: 'dark', accent: 'marigold', size: 'normal', ...keep.get('look', {}) }; if (k) { l[k] = v; keep.set('look', l); document.documentElement.dataset[k] = v; spin(); drawSettings(); } return l; }
async function setting(key, value) { const r = await post('/setting', { key, value }); if (r.error) toast(r.error, true); await refresh(); drawSettings(); }
let screens = null, pc = null;
async function loadScreens() { [screens, pc] = await Promise.all([get('/screens'), get('/computer')]); if (page === 'system') drawSettings(); }
function screensSet(set, opt) {
  const x = screens || {}, save = async (k, v) => { await setting(k, v); loadScreens(); }, pick = el('div', 'seg');
  [...(x.screens || []).map((m) => [m.laptop ? 'laptop' : String(m.index), `${m.laptop ? 'Laptop' : 'Screen ' + (m.index + 1)} ${m.size}`, m.jan]), ['off', 'None', x.jan_screen === 'off']]
    .forEach(([v, t, on]) => { const b = button(t, () => save('desktop.jan_screen', v), on ? 'on' : 'off'); b.setAttribute('aria-pressed', String(!!on)); pick.append(b); });
  return set('Working side by side', opt('Work beside me', 'Jan leaves your mouse alone. If it really needs it, a big message asks you first.', toggle(!!x.beside, 'Work beside me', () => save('desktop.beside', !x.beside))),
    opt('Jan\u2019s screen', 'Apps and pages that Jan opens go here.', pick), opt('I\u2019m away', 'Jan may use the mouse freely until you switch this off or restart it.', toggle(!!x.away, 'I\u2019m away', () => save('desktop.away', !x.away))),
    opt('The message', '', button('Show me', () => post('/screens/show', {}))));
}
function computerSet(set, opt) {
  const c = pc || {}, run = async (name, args) => { const r = await post('/feature/run', { name, args }); toast(r.text || r.error, !r.ok); loadScreens(); };
  const acts = el('div', 'seg'); if (c.on) acts.append(button('Show in Brave', () => run('browser_to_screen', {})), button('Switch off', () => run('jan_computer', { off: true })));
  const rows = [opt(c.on ? 'On' : 'Off', c.on ? `${c.title || c.url}, for ${c.minutes} min, ${c.engine}` : 'A private, invisible browser with none of your logins. It starts by itself when Jan needs the web, and uses nothing while off.', c.on ? acts : null)];
  if (c.picture) { const i = el('img', 'pcview'); i.src = 'data:image/jpeg;base64,' + c.picture; i.alt = `What Jan\u2019s computer shows: ${c.title || c.url}`; rows.push(i); }
  (c.downloads || []).forEach((d) => rows.push(opt(d.name, d.note || 'Downloaded on Jan\u2019s computer', d.path ? button('Keep', () => run('keep_download', { name: d.name })) : null)));
  return set('Jan\u2019s own computer', ...rows);
}
function drawSettings() {
  const s = state, l = look(), box = $('#system'), kept = box.scrollTop, perm = s.permissions || {}, v = s.voice || {};
  const set = (title, ...rows) => { const d = el('div', 'set'); d.append(el('h3', null, title), ...rows); return d; };
  const opt = (t, d, c) => { const r = el('div', 'opt'), a = el('div'); a.append(el('b', null, t)); if (d) a.append(el('div', 'd', d)); r.append(a); if (c) r.append(c); return r; };
  const seg = (k, list) => { const g = el('div', 'seg'); list.forEach((x) => { const b = button(x[0].toUpperCase() + x.slice(1), () => look(k, x), l[k] === x ? 'on' : 'off'); b.setAttribute('aria-pressed', String(l[k] === x)); g.append(b); }); return g; };
  const dots = el('div', 'dots'); Object.entries(DOTS).forEach(([n, c]) => { const b = button('', () => look('accent', n), l.accent === n ? 'on' : 'off'); b.style.background = c; b.setAttribute('aria-label', n); b.title = n; dots.append(b); });
  const choice = (k, on) => { const g = el('div', 'seg'); [[true, 'Allow'], ['ask', 'Ask first'], [false, 'Never']].forEach(([x, t]) => { const b = button(t, () => setting('permissions.' + k, x), on === x ? 'on' : 'off'); b.setAttribute('aria-pressed', String(on === x)); g.append(b); }); return g; };
  const pick = (key, list, now) => { const g = el('div', 'seg'); list.forEach((x) => { const b = button(x[0].toUpperCase() + x.slice(1), () => setting(key, x), now === x ? 'on' : 'off'); b.setAttribute('aria-pressed', String(now === x)); g.append(b); }); return g; };
  const sw = (key, on, name, danger) => toggle(on, name, () => setting(key, !on), danger);
  box.replaceChildren(
    set('Look', opt('Theme', '', seg('theme', ['system', 'light', 'dark'])), opt('Colour', '', dots), opt('Text size', '', seg('size', ['small', 'normal', 'large']))),
    set('Jan\u2019s personality', opt('What to call you', 'Leave empty for your first name.', (() => { const i = el('input', 'callme'); i.value = heart.call_me || ''; i.maxLength = 30; i.setAttribute('aria-label', 'What to call you'); i.onchange = () => setting('identity.call_me', i.value); return i; })()),
      opt('Way of talking', '', pick('identity.tone', ['warm', 'playful', 'straight'], heart.tone)),
      opt('Feelings', 'They come from what really happens. Quiet hides the reasons, off hides them all.', pick('identity.feelings', ['full', 'quiet', 'off'], heart.level)),
      opt('Ask how things went', 'After an exam or an event you mentioned, once.', toggle(heart.check_ins, 'Ask how things went', () => setting('identity.check_ins', !heart.check_ins)))),
    screensSet(set, opt), computerSet(set, opt),
    set('Voice', opt('Jan\u2019s voice', 'Friday is a calm British woman, Jarvis a British man. Both are made on this PC.', pick('voice.persona_voice', ['friday', 'jarvis'], v.who)), opt('Listen for my voice', `Say "${s.name || 'Jan'}" first, then what you want.`, toggle(v.active, 'Listen', async () => { const r = await post('/voice', { on: !v.active }); toast(r.message || r.error, !!r.error); await refresh(); drawSettings(); })), opt('Speak replies aloud', '', sw('voice.speak_replies', v.speak, 'Speak replies'))),
    set('Thinking', opt('Think deeper in the background', 'A quick, cheap model talks with you while a stronger one does the work.' + (s.talking ? ` Talking now: ${s.talking.split('/').pop()}.` : ''), sw('brain.duo.on', s.deep, 'Think deeper'))),
    set('What Jan may do', opt('Auto', 'Jan stops asking, even for things that cannot be undone. It stays on after a restart, until you switch it off.', sw('permissions.auto_approve', s.auto_approve, 'Auto', true)),
      ...[['write_files', 'Change files'], ['run_commands', 'Run commands'], ['control_desktop', 'Use the mouse and keyboard'], ['launch_agents', 'Start coding agents']].map(([k, t]) => typeof perm[k] === 'boolean' ? opt(t, '', sw('permissions.' + k, perm[k], t)) : opt(t, '', choice(k, perm[k])))),
    set('What Jan remembers about you', ...((s.facts || []).length ? s.facts.map((f) => opt(plain(f.key), f.value, button('Forget', async () => { const r = await post('/feature/run', { name: 'forget', args: { key: f.key } }); toast(r.text || r.error, !r.ok); await refresh(); drawSettings(); }))) : [opt('Nothing yet', 'Tell Jan "remember that..." and it shows here.')])),
    set('About', opt('Models ready', (s.providers || []).join(', ') || 'none'), opt('Notes read', Object.entries(s.index || {}).map(([k, x]) => `${plain(k)} ${typeof x === 'object' ? JSON.stringify(x) : x}`).join(', '))));
  box.scrollTop = kept;
}

/* ------------------------------------------------------------------ wire */
const OPEN = { schedule: () => loadSchedule(true), home: () => { loadToday(); $('#input').focus(); }, skills: loadSkills, features: loadFeatures, work: () => drawWork(state), vault: loadNotes, models: loadModels, system: () => { drawSettings(); loadScreens(); } };
function go(p, bare) {
  if (page === p && !bare) { if (p === 'home') $('#input').focus(); return; }
  page = p; document.querySelectorAll('.tab').forEach((x) => { const on = x.dataset.tab === p; x.classList.toggle('active', on); if (on) x.setAttribute('aria-current', 'page'); else x.removeAttribute('aria-current'); });
  document.querySelectorAll('.panel').forEach((x) => x.classList.toggle('active', x.id === 'p-' + p));
  if (!bare) OPEN[p](); spin();
}
function wire() {
  wireSchedule();
  document.querySelectorAll('.tab').forEach((t) => { t.onclick = () => go(t.dataset.tab); });
  const i = $('#input');
  $('#composer').onsubmit = (e) => { e.preventDefault(); if (sending) return stopTurn(); const v = i.value; i.value = ''; autosize(); send(v); };
  i.addEventListener('keydown', (e) => {
    if (palHits.length && ['ArrowDown', 'ArrowUp', 'Enter', 'Tab'].includes(e.key)) {
      e.preventDefault(); if (e.key === 'Enter' || e.key === 'Tab') return choose(palHits[palAt]);
      palAt = (palAt + (e.key === 'ArrowDown' ? 1 : palHits.length - 1)) % palHits.length; return drawPalette();
    }
    if (e.key === 'Escape') { if (!$('#palette').hidden) hidePalette(); else if (sending) stopTurn(); return; }
    // The arrows only leave a message that is empty or already came from the past.
    if (e.key === 'ArrowUp' && (!i.value || pastAt >= 0)) { e.preventDefault(); return recall(1); }
    if (e.key === 'ArrowDown' && pastAt >= 0) { e.preventDefault(); return recall(-1); }
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!sending) $('#composer').requestSubmit(); }
  });
  i.addEventListener('input', () => { pastAt = -1; palAt = 0; autosize(); drawPalette(); });
  i.addEventListener('blur', () => setTimeout(hidePalette, 150));
  $('#clear').onclick = () => { if (sending) return; $('#convo').innerHTML = ''; $('#p-home').classList.remove('talking'); loadToday(); spin(); };
  $('#find').onclick = openFind; $('#kbox').onmousedown = (e) => { if (e.target.id === 'kbox') closeFind(); };
  $('#kq').addEventListener('input', () => { kAt = 0; drawFind(); });
  $('#kq').addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); kAt = (kAt + (e.key === 'ArrowDown' ? 1 : kHits.length - 1)) % Math.max(1, kHits.length); drawFind(); }
    if (e.key === 'Enter' && kHits[kAt]) { e.preventDefault(); closeFind(); kHits[kAt][3](); }
  });
  $('#skill-new').onclick = () => editSkill(null); $('#skill-q').oninput = drawSkills; $('#skill-kind').onchange = drawSkills;
  $('#skill-install').onsubmit = async (e) => { e.preventDefault(); const source = $('#skill-src').value.trim(); if (!source) return; note('Installing'); const r = await skillDo('install', { source }); if (!r.error) { $('#skill-src').value = ''; loadSkills(); } };
  $('#feat-form').onsubmit = (e) => { e.preventDefault(); const r = $('#feat-list .row'); if (r) r.click(); }; $('#feat-q').oninput = () => feats && drawFeatures(); $('#feat-kind').onchange = drawFeatures;
  $('#mission-form').onsubmit = async (e) => { e.preventDefault(); const goal = $('#mission-goal').value.trim(); if (!goal) return; const r = await post('/mission/start', { goal }); if (r.error) return toast(r.error, true); $('#mission-goal').value = ''; toast('Started. Jan will tell you when it is done.'); refresh(); };
  $('#vault-q').oninput = drawNotes; $('#vault-form').onsubmit = async (e) => { e.preventDefault(); const q = $('#vault-q').value.trim(); if (!q) return; const r = await post('/vault/search', { query: q }); showNote(`Found for "${q}"`, r.text || r.error); };
  $('#reindex').onclick = async () => { const b = $('#reindex'); b.disabled = true; const r = await post('/reindex', {}); b.disabled = false; toast(r.error || 'Notes read again.', !!r.error); loadNotes(); };
  $('#face').onclick = async () => { const l = await react('poke'); $('#line').textContent = l; $('#line').hidden = !l; };
  $('#voice').onclick = openTalk; $('#talk-end').onclick = () => closeTalk(true); $('#talk-chat').onclick = () => closeTalk(false); $('#talk-stop').onclick = stopTurn;
  $('#talk').addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); closeTalk(false); } });
  $('#auto').onclick = async () => { await setting('permissions.auto_approve', !state.auto_approve); refresh(); };
  $('#always').onclick = async () => { if (phoneAsk) { const r = await post('/schedule/telegram-free', { on: true }); toast(r.message || r.error, !!r.error); if (r.error) return; } else await setting('permissions.auto_approve', true); await resolve(true); refresh(); };
  $('#allow').onclick = () => resolve(true); $('#deny').onclick = () => resolve(false);
  $('#modal-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') resolve(true); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { if (!$('#modal').hidden) resolve(false); else if (!$('#kbox').hidden) closeFind(); }
    if ((e.ctrlKey || e.metaKey) && !e.altKey) {
      if (e.key.toLowerCase() === 'k') { e.preventDefault(); if ($('#kbox').hidden) openFind(); else closeFind(); }
      if (/^[1-8]$/.test(e.key)) { e.preventDefault(); go(PAGES[e.key - 1][1]); }
    }
  });
}
window.pushPrompt = (t) => send(t);

wire(); wireFiles(); blinkSoon(); spin(); refresh().then(loadToday); loadRecent(); stream();
setInterval(refresh, 3500);
