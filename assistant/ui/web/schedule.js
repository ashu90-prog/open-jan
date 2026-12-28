/* The Schedule page: what Jan does by itself, how far it is, and where the videos go. Loaded before app.js; uses its helpers when called. */
/* Buttons side by side. */
const bar = (...b) => { const d = el('div', 'taskbar'); d.append(...b); return d; };
let sch = null, schTimer = 0, schSure = '';
const hm = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const dayWord = (t) => { const d = new Date(t * 1000), n = new Date(), k = Math.round((new Date(d.toDateString()) - new Date(n.toDateString())) / 864e5); return k === 0 ? 'today' : k === 1 ? 'tomorrow' : d.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'short' }); };
const inWords = (s) => { const m = Math.max(1, Math.round(s / 60)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`; };
const SERVICES = { instagram: 'Instagram', youtube: 'YouTube' };

/* One line above the message box, only while something runs or is about to. */
function drawPlan(list) {
  const p = (list || []).find((x) => x.running && !x.out) || (list || []).find((x) => x.soon) || (list || []).find((x) => x.out), box = $('#plan'), wait = (list || []).filter((x) => x.state === 'waiting').length;
  const b = $('#b-plan'); b.textContent = wait || ''; b.classList.toggle('show', !!wait); b.title = wait ? 'Waiting for your yes' : '';
  box.hidden = !p; if (!p) return false;
  const at = (p.steps || []).find((x) => x.state === 'making'), bar = $('#plan-bar');
  $('#plan-name').textContent = p.title;
  $('#plan-step').textContent = p.out ? `Video finished, goes out at ${hm(p.out)}` : p.running ? (at ? `${at.name}: ${at.says}` : 'Running') : `Starting soon, at ${hm(p.next)}`;
  $('#plan-left').textContent = p.out ? `in ${inWords(p.out - Date.now() / 1000)}` : p.running ? (at ? `this one ready at about ${hm(Date.now() / 1000 + at.left)}` : `since ${hm(p.began)}`) : `in ${inWords(p.next - Date.now() / 1000)}`;
  bar.hidden = !p.running || !!p.out; bar.classList.toggle('open', !at); bar.firstElementChild.style.width = at ? Math.max(2, at.percent) + '%' : '';
  if (at) bar.setAttribute('aria-valuenow', at.percent); else bar.removeAttribute('aria-valuenow');
  $('#plan-open').onclick = () => go('schedule');
  return !!at;
}

async function loadSchedule(all) {
  clearTimeout(schTimer);
  const s = await get('/schedule');
  if (page !== 'schedule') return;
  if (s.error) $('#sch-tasks').replaceChildren(el('div', 'end', s.error));
  else {
    const fresh = all || !sch || JSON.stringify([sch.channels, sch.tubes, sch.tubing, sch.telegram, sch.boxes, sch.live, sch.insta, sch.maker, sch.cloud]) !== JSON.stringify([s.channels, s.tubes, s.tubing, s.telegram, s.boxes, s.live, s.insta, s.maker, s.cloud]); sch = s; drawAhead(s); drawTasks(s);
    if (fresh && (all || !$('#sch-more').contains(document.activeElement) || document.activeElement.tagName === 'BUTTON')) { drawChannels(s); drawLinks(s); }
  }
  schTimer = setTimeout(loadSchedule, 5000);
}
async function schDo(what, body, all = true) {
  const r = await post('/schedule/' + what, body); toast(r.error || r.message, !!r.error || r.bad); await loadSchedule(all); refresh(); return r;
}
function sureButton(text, key, run, cls) {
  const b = button(schSure === key ? 'Really?' : text, () => { if (schSure !== key) { schSure = key; b.textContent = 'Really?'; setTimeout(() => { if (schSure === key) { schSure = ''; b.textContent = text; } }, 5000); return; } schSure = ''; run(); }, cls || 'btn slim');
  return b;
}

const STATE = { waiting: 'Not started', making: 'Making', uploaded: 'Uploaded', ready: 'Ready', failed: 'Did not work' };
function filmRow(x, t) {
  const r = el('div', 'filmrow ' + x.state), top = el('div', 'filmtop'); top.append(el('b', null, x.name));
  const say = x.state === 'making' ? `${x.says}${x.total ? ` ${x.done.toLocaleString()} of ${x.total.toLocaleString()}` : ''}, ${x.percent}%` : x.state === 'waiting' ? (x.starts ? `starts at about ${hm(x.starts)}` : STATE.waiting) : STATE[x.state];
  top.append(el('span', null, say));
  const end = x.state === 'making' ? `ready at about ${hm(Date.now() / 1000 + x.left)}, in ${inWords(x.left)}` : x.state === 'waiting' && x.starts ? '' : x.ended ? `at ${hm(x.ended)}` : '';
  top.append(el('span', 'end-at', end)); r.append(top);
  if (x.state === 'making') { const b = el('div', 'filmbar'), i = el('i'); b.setAttribute('role', 'progressbar'); b.setAttribute('aria-label', x.name); b.setAttribute('aria-valuenow', x.percent); i.style.width = Math.max(2, x.percent) + '%'; b.append(i); r.append(b); }
  if (x.title) r.append(el('div', 'meta', `"${x.title}"`));
  if (x.state === 'making' && x.began) r.append(el('div', 'meta', `Started at ${hm(x.began)}${x.maker ? `, built by ${x.maker}` : ''}`));
  (x.posts || []).forEach((p) => { const l = el('div', 'meta', `${SERVICES[p.service] || p.service}: ${p.state === 'sent' ? 'posted' : p.state === 'error' ? 'refused' : p.state}`); if (/^https:/.test(p.link || '')) { const a = el('a', null, ' open'); a.href = p.link; a.target = '_blank'; a.rel = 'noreferrer'; l.append(a); } r.append(l); });
  if (x.says && x.state !== 'making') r.append(el('div', 'meta' + (x.state === 'failed' ? ' badtext' : ''), x.says));
  return r;
}
const LAST = { done: 'went well', failed: 'did not work', stopped: 'was stopped', 'broken off': 'was broken off', running: 'is running' };
function taskCard(t) {
  const c = el('div', 'card task' + (t.state === 'waiting' ? ' asks' : '')), top = el('div', 'top'); top.append(el('h4', null, t.title));
  const st = t.state === 'waiting' ? ['queued', 'Needs your yes'] : t.out ? ['done', `Finished, goes out at ${hm(t.out)}`] : t.running ? ['running', 'Running now'] : t.soon ? ['queued', 'Starting soon'] : t.state === 'off' ? ['', 'Paused'] : t.state === 'done' && t.failed ? ['failed', 'Did not work'] : t.state === 'done' ? ['done', 'Done'] : null;
  if (st) top.append(el('span', 'st ' + st[0], st[1])); c.append(top);
  const line = [t.when[0].toUpperCase() + t.when.slice(1)]; if (t.by) line.push(t.kind === 'shorts' ? `goes out at ${t.by}` : `finished by ${t.by} if it fits`);
  if (t.running) { line.push(t.late > 5 ? `started ${t.late} min late, at ${hm(t.began)}` : `started on time, at ${hm(t.began)}`); if (t.ready) line.push(`all ready at about ${hm(t.ready)}`); }
  else if (t.next) line.push(`next ${dayWord(t.next)} at ${hm(t.next)}, in ${inWords(t.next - Date.now() / 1000)}`);
  c.append(el('div', 'meta', line.map((x) => x[0].toUpperCase() + x.slice(1)).join('. ') + '.'));
  if (t.prompt) c.append(el('div', 'out', t.prompt));
  if (t.source === 'telegram') c.append(el('div', 'meta', 'Asked from Telegram.'));
  if (t.steps.length && t.state !== 'waiting') { const w = el('div', 'filmrows'); t.steps.forEach((x) => w.append(filmRow(x, t))); c.append(w); }
  if (t.last) c.append(el('div', 'meta', `Last time, ${dayWord(t.last.began)} at ${hm(t.last.began)}, it ${LAST[t.last.status] || t.last.status}${t.last.status === 'done' && t.last.ended ? ` and took ${inWords(t.last.ended - t.last.began)}` : ''}.${t.last.status === 'failed' && t.last.note ? ' ' + t.last.note : ''}`));
  const a = el('div', 'taskbar');
  if (t.state === 'waiting') a.append(button('Allow', () => schDo('allow', { id: t.id }), 'btn primary slim'), button('No, delete it', () => schDo('delete', { id: t.id }), 'btn slim'));
  else {
    if (t.running) a.append(sureButton('Stop', 'stop' + t.id, () => schDo('stop', { id: t.id })));
    else { if (t.state !== 'done') a.append(button(t.state === 'off' ? 'Go on' : 'Pause', () => schDo(t.state === 'off' ? 'allow' : 'pause', { id: t.id }), 'btn slim')); a.append(sureButton('Run now', 'run' + t.id, () => schDo('run', { id: t.id }))); }
    if (t.kind === 'shorts' && !t.running) a.append(button(t.per_day === 2 ? '2 a day for each' : '1 a day for each', () => schDo('change', { id: t.id, per_day: t.per_day === 2 ? 1 : 2 }), 'btn slim'));
    a.append(sureButton('Delete', 'del' + t.id, () => schDo('delete', { id: t.id })));
  }
  c.append(a); return c;
}
/* What happens next: the coming days hour by hour, foreseen from the tasks, the stories and the last times. */
let schWeek = false;
const quoted = (t) => t ? `"${t}"` : 'A new story';
function eventRow(r, now) {
  const over = ['done', 'failed', 'stopped'].includes(r.state), live = r.state === 'running', e = el('div', `ev ${r.kind}${over ? ' over' : ''}${live ? ' live' : ''}`), t = el('time', null, hm(r.at)), w = el('div', 'what');
  t.dateTime = new Date(r.at * 1000).toISOString();
  const line = (x) => w.append(el('div', null, x)), more = (x, bad) => w.append(el('div', 'meta' + (bad ? ' badtext' : ''), x));
  if (r.kind === 'out') {
    const by = new Map(); r.where.forEach((x) => by.set(x.title, [...(by.get(x.title) || []), x]));
    if (!by.size) line(`${quoted(r.film)} for ${r.channel}`);
    by.forEach((v, k) => { line(quoted(k)); more(`${r.state === 'done' ? 'Posted to' : r.state === 'failed' ? 'Refused by' : 'Goes to'} ${v.map((x) => `${SERVICES[x.service] || x.service} ${x.account}`).join(' and ')}${v[0].made ? '' : '. Not made yet'}`, r.state === 'failed'); });
    if (r.state === 'set') more("In Buffer's schedule. It goes out even if the PC is off");
    if (r.state === 'ready') more('Video finished' + (r.needs > now ? `. The PC has to be on at ${hm(r.needs)}` : ''));
    if (r.state === 'late') more('Later than you wanted: it is not made yet', true);
  } else if (r.kind === 'make') {
    const f = r.films || [];
    if (over || !f.length) line(`${r.task}: ${{ done: 'done', failed: 'did not work', stopped: 'was stopped', running: 'all made, waits for the set time' }[r.state] || 'nothing to make'}`);
    else { line(`${live ? 'Making' : 'Makes'} ${f.map((x) => x.title ? `"${x.title}"` : 'a new story').join(' and ')}`); more(`${[...new Set(f.map((x) => x.channel))].join(' and ')}, ready by about ${hm(r.end)}`); }
  } else { line(r.task + ({ done: ': done', failed: ': did not work', stopped: ': was stopped', running: ': running now' }[r.state] || '')); if (r.note && !over) more(r.note); if (r.end && !over) more(`Done by about ${hm(r.end)}`); }
  if (r.kind !== 'do' && r.note && !over) more(r.note);
  e.append(t, w); return e;
}
function nextText(r) {
  if (r.kind === 'out') return ((t) => `${t.join(' and ') || quoted(r.film)} ${!t.length ? 'is kept' : t.length > 1 ? 'go out' : 'goes out'}`)([...new Set(r.where.map((x) => quoted(x.title)))]);
  return r.kind === 'make' ? (r.films || []).length ? `Jan starts making ${r.films[0].title ? `"${r.films[0].title}"` : 'a new story'} for ${r.films[0].channel}` : `${r.task} starts` : `${r.task} starts`;
}
function drawAhead(s) {
  const box = $('#sch-ahead'), now = s.now, rows = s.ahead || []; if (!rows.length) return box.replaceChildren();
  const n = rows.find((r) => r.at > now && !['done', 'failed', 'stopped'].includes(r.state)), out = rows.find((r) => r.kind === 'out' && r.at > now && r !== n && r.state !== 'failed'), top = el('div', 'card');
  [n, out].filter(Boolean).forEach((r) => { const l = el('div', 'nextup'); l.append(el('b', null, `in ${inWords(r.at - now)}`), el('span', null, `${nextText(r)}, ${dayWord(r.at)} at ${hm(r.at)}`)); top.append(l); });
  const days = new Map(); rows.forEach((r) => { const k = new Date(r.at * 1000).toDateString(); days.set(k, [...(days.get(k) || []), r]); });
  const grid = el('div', 'days'), all = [...days.values()], shown = schWeek ? all : all.filter((d) => ['today', 'tomorrow'].includes(dayWord(d[0].at)));
  (shown.length ? shown : all.slice(0, 1)).forEach((d) => { const c = el('div', 'day'), w = dayWord(d[0].at); c.append(el('h4', null, w[0].toUpperCase() + w.slice(1)), ...d.map((r) => eventRow(r, now))); grid.append(c); });
  const had = box.contains(document.activeElement), b = button(schWeek ? 'Only today and tomorrow' : 'Show the whole week', () => { schWeek = !schWeek; drawAhead(sch); }, 'btn slim');
  box.replaceChildren(el('h3', 'sub', 'What happens next'), ...(n || out ? [top] : []), grid, ...(all.length > shown.length || schWeek ? [bar(b)] : [])); if (had) b.focus({ preventScroll: true });
}
function drawTasks(s) {
  if ($('#sch-tasks').contains(document.activeElement) && schSure) return;       // a question is open: do not pull the button away
  $('#sch-tasks').replaceChildren(...(s.tasks.length ? s.tasks.map(taskCard) : [el('div', 'end', 'Nothing is scheduled. Tell Jan in the chat, for example "every day at 7 am tell me the news", or use the line above.')]));
}

function field(label, node) { const l = el('label', 'fieldline'); l.append(el('span', null, label), node); return l; }
function choose1(list, now, pick, label) { const x = el('select'); x.setAttribute('aria-label', label); list.forEach(([v, t]) => { const o = el('option', null, t); o.value = v; o.selected = v === now; x.append(o); }); x.onchange = () => pick(x.value); return x; }
let accounts = null;
async function pickAccounts(id, box) {
  if (sch.live && sch.live.at && !sch.live.error) accounts = [...sch.insta.map((x) => ({ ...x, service: 'instagram', via: 'instagram' })), ...sch.tubes.map((x) => ({ ...x, service: 'youtube', via: 'youtube' })), ...sch.live.accounts];
  if (!accounts) { const r = await post('/schedule/accounts', {}); if (r.error) return toast(r.error, true); accounts = r.accounts; }
  box.replaceChildren(...Object.entries(SERVICES).map(([k, n]) => {
    const list = accounts.filter((x) => x.service === k), now = (sch.channels.find((c) => c.id === id).ids || {})[k];
    return list.length ? field(`${n}. A finished video goes there at once, as a test`, choose1([['', 'Do not post there'], ...list.map((x) => [x.id, x.name + (x.off ? ' (connect it again in Buffer)' : x.via ? ' (its own API)' : ` (through Buffer${sch.boxes.length > 1 ? ' key ' + (x.box || 1) : ''})`)])], now || '', (v) => schDo('account', { channel: id, service: k, account: v }, false), `${n} account`)) : el('div', 'meta', `No ${n} account is connected yet.`);
  }));
}
function drawChannels(s) {
  $('#sch-channels').replaceChildren(...s.channels.map((c) => {
    const d = el('div', 'card'), top = el('div', 'top'); top.append(el('h4', null, c.name)); d.append(top, el('div', 'meta', c.about[0].toUpperCase() + c.about.slice(1) + (c.id === 'song' ? '. Jan writes a Hindi song and a free computer sings it. Or put a song into Documents\\Jan\\Songs: it comes first. A famous one is made ready for you to post with the official sound in Instagram.' : `. ${c.seconds ? c.seconds + ' seconds' : 'As long as the script needs'}, voice ${c.voice[0].toUpperCase() + c.voice.slice(1)}.`) + `${c.coming ? ` ${c.coming} written part${c.coming > 1 ? 's' : ''} still to come.` : ''}`));
    const acc = el('div', 'accs'), on = Object.entries(c.accounts).filter(([, n]) => n);
    acc.append(el('div', 'meta', on.length ? 'Posts to ' + on.map(([k, n]) => `${SERVICES[k]} ${n}`).join(' and ') : s.buffer || s.insta.length ? 'No account chosen. Videos are made and kept.' : 'Connect your accounts below to post. Until then videos are made and kept.'));
    if (on.length && s.boxes.length && c.keys.length) { const mates = s.channels.filter((o) => o.id !== c.id && o.keys.some((k) => k !== 'own' && c.keys.includes(k))).map((o) => o.name), by = c.keys.filter((k) => k !== 'own').map((k) => `Buffer key ${k}`); acc.append(el('div', 'meta', [by.length ? `Uses ${by.join(' and ')}${mates.length ? ', shared with ' + mates.join(' and ') : ', its own'}` : '', c.keys.includes('own') ? 'Uses an API of its own without Buffer' : ''].filter(Boolean).join('. ') + '.')); }
    const some = s.buffer || s.insta.length || s.tubes.length;
    if (some) acc.append(bar(button('Choose accounts', () => pickAccounts(c.id, acc), 'btn slim'), ...(s.buffer && s.more_boxes ? [button('Own key for this show', () => { acc.replaceChildren(el('div', 'meta', 'Make another Buffer account for this show, connect its channel there, create an API key, and paste it here. The limit of one Short in 24 hours belongs to the YouTube channel, so another key does not raise it.'), link1('https://publish.buffer.com/settings/api', 'Open Buffer'), keyForm(`Buffer key only for ${c.name}`, 'buffer', { channel: c.id })); acc.querySelector('input').focus(); }, 'btn slim')] : []))); d.append(acc);
    const w = el('textarea'); w.rows = 2; w.value = c.wish; w.placeholder = 'A wish for the stories, for example "more funny ones, no ghosts"'; w.maxLength = 600; w.onchange = () => schDo('channel', { channel: c.id, wish: w.value }, false);
    d.append(field('Wish', w)); if (c.id !== 'song') d.append(field('Voice', choose1([['fenrir', 'Fenrir, lively'], ['sarah', 'Sarah, lively'], ['eric', 'Eric, bright'], ['puck', 'Puck, young'], ['heart', 'Heart, warm'], ['michael', 'Michael, American'], ['adam', 'Adam, American'], ['george', 'George, British'], ['emma', 'Emma, British']], c.voice, (v) => schDo('channel', { channel: c.id, voice: v }, false), 'Voice')));
    if (c.rules.length || c.trying) {
      const l = el('details', 'learned'); l.append(el('summary', null, `What Jan learned (${c.rules.length})`)); const u = el('ul');
      c.rules.forEach((r) => { const i = el('li', null, r.do); i.append(el('div', 'meta', `${r.sure === 'good' ? 'Shown' : 'Not proven yet'}: ${r.why}`)); u.append(i); });
      l.append(u); if (c.trying) l.append(el('div', 'meta', `Trying next: ${c.trying}`)); d.append(l);
    }
    if (c.films.length) d.append(el('div', 'meta', 'Latest videos. Say which were good, so the next ones get better.'));
    c.films.forEach((f) => {
      const seen = (f.posts || []).reduce((n, p) => n + (p.views || 0), 0), r = el('div', 'filmdone'); r.append(el('span', null, f.title), el('span', 'meta', ({ posted: 'posted', partly: 'posted in part', ready: 'ready', failed: 'did not work', making: 'being made' }[f.state] || f.state) + (seen ? `, ${seen.toLocaleString()} views` : '')));
      if (['ready', 'scheduled', 'posted', 'partly'].includes(f.state)) [['good', 'Good'], ['bad', 'Not good']].forEach(([k, n]) => { const b = button(n, () => schDo('mark', { id: f.id, good: f.mark === k ? null : k === 'good' }), 'btn slim' + (f.mark === k ? ' primary' : '')); b.setAttribute('aria-pressed', String(f.mark === k)); b.setAttribute('aria-label', `${n}: ${f.title}`); r.append(b); });
      if (f.film && ['ready', 'scheduled', 'posted', 'partly'].includes(f.state)) r.append(button('Show', () => post('/reveal', { path: f.film }), 'btn slim'));
      if (['ready', 'partly'].includes(f.state) && on.length) r.append(sureButton('Post', 'post' + f.id, () => schDo('post', { id: f.id })));
      d.append(r); (f.posts || []).filter((p) => p.error).forEach((p) => d.append(el('div', 'meta badtext', `${SERVICES[p.service]}: ${p.error}`)));
    });
    return d;
  }));
}
function link1(u, x) { const a = el('a', 'meta', x); a.href = u; a.target = '_blank'; a.rel = 'noreferrer'; return a; }
function keyForm(label, what, more) {
  const f = el('form', 'model-form'), i = el('input'); i.type = 'password'; i.placeholder = label; i.autocomplete = 'off'; i.setAttribute('aria-label', label); f.append(i, el('button', 'btn primary', 'Connect'));
  f.onsubmit = async (e) => { e.preventDefault(); const key = i.value.trim(); if (!key) return; i.value = ''; const r = await schDo(what, { key, ...(more || {}) }); accounts = r.accounts || null; }; return f;
}
function offBuffer(b) { return sureButton('Disconnect', 'buffer' + b, () => { accounts = null; schDo('buffer', { key: '', box: b }); }); }
function drawLinks(s) {
  const card = (t, d, ...more) => { const c = el('div', 'card'); c.append(el('h4', null, t), el('div', 'meta', d), ...more); return c; }, t = s.telegram;
  const link = (u, x) => { const a = el('a', 'meta', x); a.href = u; a.target = '_blank'; a.rel = 'noreferrer'; return a; };
  $('#sch-links').replaceChildren(
    card('Buffer: YouTube and Instagram', s.buffer ? 'Live from Buffer. What you connect, rename or remove there shows up here by itself. The free plan takes three accounts and lets one Short in 24 hours through for each YouTube channel.' : 'Jan posts through Buffer, which is free for three accounts. Connect your YouTube channels and Instagram there, make an API key, and paste it here.',
      ...(s.buffer ? [...s.boxes.flatMap((b) => [...(s.boxes.length > 1 ? [bar(el('b', null, `Buffer account ${b || 1}`), offBuffer(b))] : []), ...s.live.accounts.filter((x) => (x.box || '') === b).map((x) => { const r = el('div', 'filmdone'), by = s.channels.filter((c) => c.accounts[x.service] === x.name).map((c) => c.name); r.append(el('span', null, `${SERVICES[x.service]}: ${x.name}`), el('span', 'meta' + (x.off ? ' badtext' : ''), x.off ? 'connect it again in Buffer' : by.length ? 'gets ' + by.join(' and ') : 'connected, not chosen yet')); return r; })]),
        el('div', 'meta' + (s.live.error ? ' badtext' : ''), s.live.error || (s.live.at ? `Checked at ${hm(s.live.at)}` : 'Asking Buffer')),
        bar(button('Check now', () => { accounts = null; schDo('accounts', {}, false); }, 'btn slim'), link('https://publish.buffer.com', 'Open Buffer'), ...(s.boxes.length > 1 ? [] : [offBuffer(s.boxes[0])])),
        ...(s.more_boxes ? [el('div', 'meta', 'Another Buffer account can be used beside this one: paste its key here.'), keyForm('Key of another Buffer account', 'buffer')] : [])] : [link('https://publish.buffer.com/settings/api', 'Open Buffer'), keyForm('Buffer API key', 'buffer')])),
    card('YouTube without Buffer', s.tubes.length ? 'Connected with YouTube\'s own free API: up to 100 uploads a day, and no 24 hour rule. Choose the channel for a show above. Another show can have its own.' : 'Free, with YouTube\'s own API: up to 100 uploads a day instead of Buffer\'s one in 24 hours. Each show can have its own.',
      ...s.tubes.map((x) => { const r = el('div', 'filmdone'); r.append(el('span', null, x.name), sureButton('Disconnect', 'tube' + x.id, () => { accounts = null; schDo('tube-off', { id: x.id }); })); return r; }),
      ...(s.tubing ? [el('div', 'meta', s.tubing + '.')] : []), tubeSteps(),
      keyForm('Client ID and client secret, with a space between', 'tube')),
    card('Instagram without Buffer', s.live.accounts.some((x) => x.service === 'instagram') && !s.insta.length ? 'Not needed: your Instagram is connected through Buffer. This is only for more accounts than Buffer takes for free.' : s.insta.length ? 'Connected with Instagram\'s own API. Choose the account for each channel above. Jan renews the tokens by itself.' : 'Free, with Instagram\'s own API. Make a Meta app once, create a token for each account there, and paste them here one after another. The accounts must be creator or business accounts and public.',
      ...s.insta.map((x) => { const r = el('div', 'filmdone'); r.append(el('span', null, x.name), sureButton('Disconnect', 'insta' + x.id, () => { accounts = null; schDo('insta-off', { id: x.id }); })); return r; }),
      link('https://developers.facebook.com/apps/', 'Open Meta apps'), keyForm('Instagram token', 'insta')),
    card('Telegram', !t.key ? 'Talk to Jan from your phone. In Telegram, write to @BotFather, send /newbot, and paste the token it gives you here.'
      : !['pairing', 'on', 'connecting'].includes(t.state) ? `Not connected: ${t.state}.` : t.state === 'pairing' || t.code ? `Send this code to ${t.bot ? '@' + t.bot : 'your new bot'} in Telegram: ${t.code}` : t.state === 'on' ? `Connected to ${t.who} through @${t.bot}. ${t.free ? 'Jan does everything you ask from there without asking here, also while you are away.' : 'What acts on this PC still needs your yes here.'}` : `Telegram: ${t.state}.`,
      ...(t.key ? [bar(...(t.state === 'on' && !t.code ? [t.free ? button('Ask me here again', () => schDo('telegram-free', { on: false }), 'btn slim') : sureButton('Always allow', 'tgfree', () => schDo('telegram-free', { on: true }))] : []), ...(t.code ? [button('New code', () => schDo('telegram-code', {}), 'btn slim')] : []), sureButton('Disconnect', 'telegram', () => schDo('telegram', { key: '' })))] : [keyForm('Bot token', 'telegram')])),
    card('Who builds the videos', 'The first one builds them. When it is out of quota or fails, the other takes over.', (() => { const g = el('div', 'seg fit'); [['antigravity', 'Antigravity first'], ['claude', 'Claude first']].forEach(([k, n]) => { const b = button(n, () => schDo('maker', { first: k }), s.maker[0] === k ? 'on' : 'off'); b.setAttribute('aria-pressed', String(s.maker[0] === k)); g.append(b); }); return g; })()),
    ...(s.cloud || []).map((c) => card(c.name, c.busy ? `Free computer: ${c.busy}.` : !c.installed ? 'Its tool is not installed.' : c.on ? (c.can.length ? `Free computers render about three quarters of each film, this PC the rest. It showed that it can do: ${c.can.join(', ')}.${c.rest ? ` Resting for ${inWords(c.rest)}, its free hours are used up.` : ''}` : `It cannot help yet: ${c.why || 'press Test'}`)
      : c.id === 'kaggle' ? 'A free computer that renders a part of each reel. Make an account, confirm your phone number there (needed for its graphics card), create an API token and paste it here.' : 'A free computer from Google that renders a part of each film. Sign in once with your Google account, then press Test.',
      ...(c.busy || !c.installed ? [] : [...(c.id === 'kaggle' && !c.on ? [link('https://www.kaggle.com/settings/api', 'Open Kaggle'), keyForm('Kaggle API token', 'kaggle')] : []),
        bar(...(c.id === 'colab' ? [button('Sign in', () => schDo('colab', {}), 'btn slim')] : []), ...(c.id === 'colab' || c.on ? [button('Test', () => schDo('cloud-test', { name: c.id }), 'btn slim')] : []), ...(c.on ? [sureButton('Disconnect', 'off' + c.id, () => schDo('cloud-off', { name: c.id }))] : []))]))));
}
let tubeOpen = false;
function tubeSteps() {
  const d = el('details', 'learned'), o = el('ol'); d.open = tubeOpen; d.ontoggle = () => { tubeOpen = d.open; }; d.append(el('summary', null, 'How to get the two values (about 5 minutes, once)'));
  [['Sign in with the Google account that owns the channel, and make a project.', 'https://console.cloud.google.com/projectcreate', 'New project'], ['Switch on the YouTube Data API v3 for it.', 'https://console.cloud.google.com/apis/library/youtube.googleapis.com', 'Open the API'],
    ['Set up the sign-in screen. As audience choose Personal if it is offered, then nothing has to be checked by Google. If only External is there, press Publish app afterwards, or the sign-in ends after a week.', 'https://console.cloud.google.com/auth/overview', 'Open sign-in screen'],
    ['Create a client of the type Desktop app. Copy the client ID and the client secret, and paste both below.', 'https://console.cloud.google.com/auth/clients', 'Open clients']].forEach(([t, u, n]) => { const i = el('li', null, t + ' '); i.append(link1(u, n)); o.append(i); });
  d.append(o); return d;
}
function wireSchedule() {
  const f = $('#sch-form');
  f.onsubmit = async (e) => {
    e.preventDefault(); const v = $('#sch-what').value.trim(); if (!v) return;
    const r = await schDo('add', { title: trunc(v, 60), prompt: v, at: $('#sch-at').value, repeat: $('#sch-repeat').value }, false); if (!r.error) $('#sch-what').value = '';
  };
}
