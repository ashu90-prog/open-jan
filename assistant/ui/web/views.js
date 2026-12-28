/* How an answer looks. Jan picks the shape by how the answer is written (see "Shape" in brain/prompt.py);
 * dress() turns that shape into something to look at: steps, a time line, tiles, two sides, a chart, a tick
 * list, question cards, a route, a letter, a pick, one big number. It only rearranges what md() built from
 * text, so nothing a model writes is ever inserted as HTML, and every other place still shows plain text. */
const V = (() => {
  const txt = (n) => n.textContent.replace(/[\u00a0\u202f\u2009]/g, ' ').replace(/[\u2011]/g, '-').trim();
  const DAY = 'mon|tue|wed|thu|fri|sat|sun', MON = 'jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec';
  const WHEN = new RegExp(`^((?:(?:${DAY})[a-z]*|(?:${MON})[a-z]*|today|tomorrow|tonight|morning|noon|afternoon|evening|night|now|day \\d+|week \\d+|month \\d+|\\d{1,2}(?:[:.]\\d\\d)?\\s?(?:am|pm)|\\d{1,2}:\\d\\d|\\d{1,2}(?:st|nd|rd|th)?\\s(?:${MON})[a-z]*|\\d{4})(?:[\\s,\\d:.]|am|pm|to|[-\\u2013]|(?:${DAY}|${MON})[a-z]*)*?)\\s*(?::(?!\\d)|\\s[-\\u2013\\u2014]|\\u2014)\\s*`, 'i');
  const MOMENT = new RegExp(`^(?:(?:(?:${DAY}|${MON})[a-z]*|today|tomorrow|morning|noon|afternoon|evening|night|day|week|\\d{1,4}(?:[:.]\\d\\d)?(?:st|nd|rd|th)?|am|pm|a\\.m\\.|p\\.m\\.|to|[-\u2013\u2014,])\\s*)+$`, 'i');
  const PERIOD = new RegExp(`^(?:(?:${DAY}|${MON})[a-z]*(?:\\s\\d{1,4})?|\\d{4}|\\d{1,2}(?::\\d\\d)?\\s?(?:am|pm)|\\d{1,2}:\\d\\d|(?:day|week|month|year|class)\\s\\d+|\\d{1,2}\\s(?:${MON})[a-z]*|q[1-4](?:\\s\\d{4})?)$`, 'i');
  /* The time a line starts with, the longest that is still a time ("9:00 AM - 11:00 AM: ..."), and where the rest begins. */
  function when(t) {
    const m = WHEN.exec(t); if (!m) return null; let best = [m[1].trim(), m[0].length];
    for (const k of t.slice(0, 48).matchAll(/:(?!\d)|\s[-\u2013\u2014]|\u2014/g)) { const p = t.slice(0, k.index); if (p.length > best[0].length && MOMENT.test(p)) best = [p.trim(), k.index + k[0].length + /^\s*/.exec(t.slice(k.index + k[0].length))[0].length]; }
    return best;
  }
  const PRO = /^(?:pros|good(?: points| sides?)?|advantages|benefits|for|do|strengths|upsides?|why yes)\b\s*:?$/i;
  const CON = /^(?:cons|bad(?: points| sides?)?|disadvantages|drawbacks|against|don['\u2019]?ts?|weaknesses|downsides?|risks|why not)\b\s*:?$/i;
  const PICK = /^(?:my pick|pick|best(?: choice| one)?|winner|verdict|recommendation|start with|do this first|answer|result)\s*:?$/i;
  const NOTE = /^(warning|careful|important|tip|note|remember)\s*[:!]\s*/i;

  /* Remove the first n characters of an element's text, across its child nodes. */
  function cut(node, n) {
    const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT); let t;
    while (n > 0 && (t = walk.nextNode())) { const k = Math.min(n, t.data.length); t.data = t.data.slice(k); n -= k; }
    [...node.querySelectorAll('b,i,code')].forEach((x) => { if (!x.textContent) x.remove(); });
    return node;
  }
  /* "**Label:** the rest" -> the label; the rest stays in the element. */
  function label(li) {
    const b = li.firstChild; if (!b || b.nodeName !== 'B') return null;
    const next = li.childNodes[1], name = b.textContent.trim();
    if (!/:$/.test(name) && !(next && next.nodeType === 3 && /^\s*[:\u2013\u2014-]/.test(next.data))) return null;
    return name.replace(/\s*:$/, '');
  }
  function unlabel(li) { li.firstChild.remove(); const n = li.firstChild; if (n && n.nodeType === 3) n.data = n.data.replace(/^\s*[:\u2013\u2014-]?\s*/, ''); return li; }
  const moved = (from, cls, tag) => { const d = el(tag || 'div', cls); d.append(...from.childNodes); return d; };

  /* ---- lists ---- */
  let ticks = null;
  function tickList(list, items) {
    ticks = ticks || keep.get('ticks', {});
    const box = el('div', 'v v-ticks'), count = el('div', 'v-count'), key = (s) => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) | 0; return h; };
    const tell = () => { const a = [...box.querySelectorAll('input')], n = a.filter((x) => x.checked).length; count.textContent = `${n} of ${a.length} done`; count.style.setProperty('--p', a.length ? n / a.length : 0); };
    items.forEach((li) => {
      const on = /^\[x\]/i.test(txt(li)), row = el('label'), c = el('input'); c.type = 'checkbox'; cut(li, li.textContent.indexOf(']') + 1);
      const k = key(txt(li)); c.checked = ticks[k] ?? on;
      c.onchange = () => { ticks[k] = c.checked; const all = Object.keys(ticks); if (all.length > 300) delete ticks[all[0]]; keep.set('ticks', ticks); tell(); };
      row.append(c, moved(li, '', 'span')); box.append(row);
    });
    box.prepend(count); tell(); list.replaceWith(box);
  }
  function timeLine(list, items) {
    const box = el('ol', 'v v-time');
    items.forEach((li) => { const m = when(li.textContent.trimStart()), row = el('li'); cut(li, li.textContent.length - li.textContent.trimStart().length + m[1]); row.append(el('time', null, m[0]), moved(li, 'what')); box.append(row); });
    list.replaceWith(box);
  }
  function tiles(list, items, names, small) {
    const box = el('dl', small ? 'v v-facts' : 'v v-cards');
    items.forEach((li, i) => { const d = el('div'); d.append(el('dt', null, names[i]), moved(unlabel(li), '', 'dd')); box.append(d); });
    list.replaceWith(box);
  }
  function lists(root) {
    root.querySelectorAll(':scope > ul, :scope > ol').forEach((list) => {
      const items = [...list.children], n = items.length;
      if (items.every((x) => /^\[[ x]\]\s/i.test(txt(x)))) return tickList(list, items);
      if (n >= 2 && items.every((x) => WHEN.test(txt(x)) && txt(x).length > 6)) return timeLine(list, items);
      if (list.nodeName === 'OL') { if (n >= 2 && !list.closest('.v')) list.classList.add('v', 'v-steps'); return; }
      const names = items.map(label);
      if (n >= 2 && n <= 9 && names.every(Boolean) && !list.querySelector('ul,ol')) {
        const rest = items.map((x, i) => txt(x).length - names[i].length);
        if (rest.every((r) => r > 0)) tiles(list, items, names, Math.max(...rest) <= 30);
      }
    });
  }

  /* ---- two sides ---- */
  function sides(root) {
    const kids = [...root.children], head = (n) => n && /^(?:H\d|P)$/.test(n.nodeName) && txt(n).length < 26 ? txt(n) : '';
    for (let i = 0; i + 3 < kids.length; i++) {
      const a = head(kids[i]), b = head(kids[i + 2]);
      if (!a || !b || kids[i + 1].nodeName !== 'UL' || kids[i + 3].nodeName !== 'UL') continue;
      if (!(PRO.test(a) && CON.test(b)) && !(CON.test(a) && PRO.test(b))) continue;
      const box = el('div', 'v v-two');
      [[a, kids[i + 1]], [b, kids[i + 3]]].forEach(([t, l]) => { const s = el('section', PRO.test(t) ? 'yes' : 'no'); s.append(el('h4', null, t.replace(/:$/, '')), l); box.append(s); });
      kids[i].replaceWith(box); kids[i + 2].remove(); i += 3;
    }
  }

  /* ---- charts: one measure, one colour, every bar labelled, the table one click away ---- */
  const BIG = { thousand: 1e3, k: 1e3, lakh: 1e5, million: 1e6, mn: 1e6, m: 1e6, crore: 1e7, billion: 1e9, bn: 1e9, b: 1e9, trillion: 1e12, kb: 1e3, mb: 1e6, gb: 1e9, tb: 1e12 };
  const NUM = /^(?:~|\u2248|about |around |approx\.? )?\s?([\u20b9$\u20ac\u00a3]|rs\.?\s)?\s?(\d[\d,]*\.?\d*|\.\d+)\s?(%|[a-z\u00b0\u00b2\u00b3/]{1,7}(?:\s[a-z/]{1,8})?)?$/i;
  function numbers(cells) {
    const m = cells.map((c) => NUM.exec(c)); if (!m.every(Boolean)) return null;
    // "1.45 billion" and "335 million" are the same measure at different sizes, and so are GB and MB; "5 km" and "5 kg" are not.
    const word = (x) => (x[3] || '').toLowerCase().split(' ')[0].replace(/s$/, ''), size = (x) => BIG[word(x)], bytes = (x) => /^[kmgt]b$/.test(word(x));
    const unit = (x) => (x[1] || '') + '|' + (size(x) ? (bytes(x) ? 'bytes' : '') + (x[3] || '').toLowerCase().split(' ').slice(1).join(' ') : (x[3] || '').toLowerCase().replace(/s$/, ''));
    if (new Set(m.map(unit)).size > 1) return null;
    return m.map((x) => parseFloat(x[2].replace(/,/g, '')) * (size(x) || 1));
  }
  function bars(rows, vals, title) {
    const f = el('div', 'v-bars'), top = Math.max(...vals) || 1; f.setAttribute('role', 'img'); f.setAttribute('aria-label', title + ': ' + rows.map((r) => r.join(' ')).join(', '));
    rows.forEach((r, i) => { const b = el('div', 'bar-row' + (vals[i] === top ? ' top' : '')), t = el('i'), track = el('span', 'track'); t.style.width = Math.max(0.6, vals[i] / top * 100) + '%'; b.title = r.join(': '); track.append(t); b.append(el('span', 'name', r[0]), track, el('span', 'val', r[1])); f.append(b); });
    return f;
  }
  function line(rows, vals, title) {
    const NS = 'http://www.w3.org/2000/svg', W = 640, H = 210, L = 14, R = 14, T = 30, B = 30, s = (t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
    const hi = Math.max(...vals), lo0 = Math.min(...vals), lo = lo0 > hi * 0.5 ? lo0 - (hi - lo0 || hi) * 0.35 : 0, n = vals.length;
    const x = (i) => L + 26 + i * (W - L - R - 52) / (n - 1), y = (v) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B);
    const box = el('div', 'v-line'), g = s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': title + ': ' + rows.map((r) => r.join(' ')).join(', ') });
    g.append(s('line', { x1: L, x2: W - R, y1: H - B, y2: H - B, class: 'axis' }));
    g.append(s('polyline', { points: vals.map((v, i) => `${x(i)},${y(v)}`).join(' '), class: 'path' }));
    const say = (i, cls) => { const t = s('text', { x: x(i), y: y(vals[i]) - 12, class: cls, 'text-anchor': 'middle' }); t.textContent = rows[i][1]; return t; };
    const every = Math.ceil(n / 8), named = new Set([0, n - 1, vals.indexOf(hi), vals.indexOf(lo0)]);
    vals.forEach((v, i) => {
      if (i % every === 0 || i === n - 1 && (n - 1) % every > every / 2) { const t = s('text', { x: x(i), y: H - 9, class: 'tick', 'text-anchor': 'middle' }); t.textContent = trunc(rows[i][0], 9); g.append(t); }
      if (n <= 8 || named.has(i)) g.append(say(i, 'val'));
      g.append(s('circle', { cx: x(i), cy: y(v), r: 4.5, class: 'dot' }));
    });
    const rule = s('line', { y1: T - 6, y2: H - B, class: 'rule' }), tip = el('div', 'v-tip'); rule.style.display = tip.style.display = 'none'; g.append(rule); box.append(g, tip);
    g.addEventListener('pointermove', (e) => { const b = g.getBoundingClientRect(), px = (e.clientX - b.left) / b.width * W; let i = Math.round((px - L - 26) / ((W - L - R - 52) / (n - 1))); i = Math.max(0, Math.min(n - 1, i)); rule.setAttribute('x1', x(i)); rule.setAttribute('x2', x(i)); rule.style.display = tip.style.display = ''; tip.textContent = rows[i].join(': '); tip.style.left = Math.max(12, Math.min(88, x(i) / W * 100)) + '%'; });
    g.addEventListener('pointerleave', () => { rule.style.display = tip.style.display = 'none'; });
    if (lo > 0) box.append(el('div', 'v-base', 'The scale does not start at zero'));
    return box;
  }
  function tables(root) {
    root.querySelectorAll(':scope > table').forEach((t) => {
      const all = [...t.rows].map((r) => [...r.cells].map(txt)), head = all[0], rows = all.slice(1).filter((r) => r.length === head.length);
      if (!rows.length) return;
      if (head.length <= 3 && rows.length >= 2 && !/\d/.test(head.join('')) && rows.every((r) => MOMENT.test(r[0]) && /[:a-z]|\d{4}/i.test(r[0])) && !numbers(rows.map((r) => r[1]))) {
        const box = el('ol', 'v v-time');                  // a day written as a table is still a day
        [...t.rows].slice(1).forEach((r) => { const li = el('li'), w = moved(r.cells[1], 'what'), more = r.cells[2]; if (more && txt(more)) w.append(moved(more, 'more')); li.append(el('time', null, txt(r.cells[0])), w); box.append(li); });
        t.replaceWith(box); return;
      }
      const wrap = el('div', 'v v-table'); t.replaceWith(wrap); wrap.append(t);
      for (let c = 1; c < head.length; c++) if (numbers(rows.map((r) => r[c]))) [...t.rows].forEach((r) => r.cells[c] && r.cells[c].classList.add('num'));
      const vals = head.length === 2 && rows.length >= 3 && rows.length <= 24 ? numbers(rows.map((r) => r[1])) : null;
      if (!vals || new Set(vals).size < 2) return;
      const time = rows.length >= 4 && rows.every((r) => PERIOD.test(r[0])); if (!time && rows.length > 14) return;
      const chart = (time ? line : bars)(rows, vals, head[1]), cap = el('div', 'v-cap'); wrap.className = 'v v-chart'; t.hidden = true;
      cap.append(el('b', null, head[1]), button('Show table', (b) => { t.hidden = !t.hidden; chart.hidden = !t.hidden; b.textContent = t.hidden ? 'Show table' : 'Show chart'; }, 'copy')); wrap.prepend(cap, chart);
    });
  }

  /* ---- single paragraphs ---- */
  function cards(root) {                                  // Q: ... / A: ... -> press to see the answer
    const Q = /^\s*q(?:uestion)?\s?\d*\s*[:.)]\s*/i, A = /^\s*a(?:nswer)?\s?\d*\s*[:.)]\s*/i; let run = null;
    [...root.children].forEach((p) => {
      if (p.nodeName !== 'P') { run = null; return; }
      const parts = [el('div')]; [...p.childNodes].forEach((k) => { if (k.nodeName === 'BR') parts.push(el('div')); else parts.at(-1).append(k.cloneNode(true)); });
      if (Q.test(parts[0].textContent) && parts.length === 1 && p.nextElementSibling?.nodeName === 'P' && A.test(p.nextElementSibling.textContent)) { const a = el('div'); a.append(...[...p.nextElementSibling.childNodes].map((x) => x.cloneNode(true))); parts.push(a); p.nextElementSibling.dataset.gone = '1'; }
      if (p.dataset.gone) { p.remove(); return; }
      if (parts.length < 2 || !Q.test(parts[0].textContent) || !A.test(parts[1].textContent)) { run = null; return; }
      cut(parts[0], Q.exec(parts[0].textContent)[0].length); cut(parts[1], A.exec(parts[1].textContent)[0].length);
      const d = el('details'), s = moved(parts[0], '', 'summary'), a = el('div', 'ans'); a.append(...parts.slice(1)); d.append(s, a);
      if (!run) { run = el('div', 'v v-quiz'); p.before(run); } run.append(d); p.remove();
    });
  }
  function singles(root) {
    [...root.children].forEach((p) => {
      if (p.nodeName === 'BLOCKQUOTE') { const m = NOTE.exec(txt(p)); if (m) { cut(p, p.textContent.indexOf(m[0]) + m[0].length); p.className = 'v v-note ' + (/warn|care|import/i.test(m[1]) ? 'hot' : ''); p.prepend(el('b', 'tag', m[1][0].toUpperCase() + m[1].slice(1).toLowerCase())); } return; }
      if (p.nodeName !== 'P') return;
      const s = txt(p), b = p.firstChild;
      if (p.childNodes.length === 1 && b.nodeName === 'B' && s.length < 90 && p.nextElementSibling && !/^[^a-z]*\d[^a-z]*$/i.test(s) && !(p === root.firstElementChild && /\d/.test(s) && s.length <= 22)) { p.replaceWith(moved(b, 'v-head', 'h4')); return; }
      if (p.childNodes.length === 1 && b.nodeName === 'B' && s.length <= 22 && /\d/.test(s) && p === root.firstElementChild) { p.className = 'v v-big'; return; }
      if (/^[^\u2192]{1,40}(?:\s*(?:\u2192|->)\s*[^\u2192]{1,40}){2,}$/.test(s) && !p.querySelector('br')) { const f = el('div', 'v v-flow'); s.split(/\s*(?:\u2192|->)\s*/).forEach((x) => f.append(el('span', null, x.replace(/\.$/, '')))); p.replaceWith(f); return; }
      if (b && b.nodeName === 'B') { const name = label(p); if (name && PICK.test(name)) { const d = el('div', 'v v-pick'); d.append(el('span', 'tag', name), moved(unlabel(p), '', 'p')); p.replaceWith(d); } }
    });
    root.querySelectorAll(':scope > .codebox').forEach((c) => { if (/^(?:draft|email|mail|message|letter|whatsapp)$/.test(c.dataset.lang || '')) c.classList.add('v', 'v-letter'); });
  }
  /* ---- photos, videos, sound ---- */
  const FILE = /[A-Za-z]:\\(?:[^<>:"|?*\n`\\]+\\)*[^<>:"|?*\n`\\]+?\.(?:jpe?g|png|gif|webp|bmp|mp4|webm|mov|m4v|mp3|wav|m4a|ogg|flac)\b/gi;
  const kindOf = (p) => (/\.(?:mp4|webm|mov|m4v)$/i.test(p) ? 'video' : /\.(?:mp3|wav|m4a|ogg|flac)$/i.test(p) ? 'audio' : 'img');
  const src = (p) => '/media?token=' + encodeURIComponent(TOKEN) + '&path=' + encodeURIComponent(p);
  /* Take the "![caption](file)" lines out of an answer, and notice files it names. Only files on this PC. */
  function media(text) {
    const items = [], add = (path, cap) => { if (items.length < 12 && !items.some((x) => x.path.toLowerCase() === path.toLowerCase())) items.push({ path, cap: cap || path.split('\\').pop() }); };
    const rest = String(text || '').replace(/^[ \t]*!\[([^\]\n]*)\]\((.+)\)[ \t]*$/gm, (all, cap, p) => { if (/^[a-z]:[\\/]/i.test(p) && p.replace(/\//g, '\\').match(FILE)) { add(p.replace(/\//g, '\\'), cap); return ''; } return /^https?:/i.test(p) ? `[${cap || 'picture'}](${p})` : all; });
    (rest.replace(/```[\s\S]*?```/g, '').match(FILE) || []).forEach((p) => add(p));
    return { text: rest.trim(), items };
  }
  function look(items, at) {                                // one picture, as big as the window
    const d = el('dialog', 'v-look'), stage = el('div', 'stage'), cap = el('p'), go = (n) => { at = (at + n + items.length) % items.length; const i = el('img'); i.src = src(items[at].path); i.alt = items[at].cap; stage.replaceChildren(i); cap.textContent = items[at].cap; };
    const b = (name, sign, fn) => { const x = el('button', name, sign); x.type = 'button'; x.setAttribute('aria-label', { prev: 'Previous picture', next: 'Next picture', shut: 'Close' }[name]); x.onclick = fn; return x; };
    d.append(stage, cap, b('shut', '\u00d7', () => d.close())); if (items.length > 1) d.append(b('prev', '\u2039', () => go(-1)), b('next', '\u203a', () => go(1)));
    d.onkeydown = (e) => { if (items.length > 1 && e.key === 'ArrowLeft') go(-1); if (items.length > 1 && e.key === 'ArrowRight') go(1); };
    d.onclick = (e) => { if (e.target === d || e.target === stage) d.close(); }; d.onclose = () => d.remove(); document.body.append(d); go(0); d.showModal();
  }
  function gallery(items) {
    const pics = items.filter((x) => kindOf(x.path) === 'img'), box = el('div', 'v v-media n' + Math.min(items.length, 5));
    items.forEach((it) => {
      const k = kindOf(it.path), f = el('figure', k), m = el(k); m.src = src(it.path);
      const cap = el('figcaption'), open = button('Show in folder', () => post('/reveal', { path: it.path }), 'copy'); cap.append(el('span', null, it.cap), open);
      if (k === 'img') { m.alt = it.cap; m.loading = 'lazy'; const b = el('button', 'pic'); b.type = 'button'; b.setAttribute('aria-label', 'Open ' + it.cap); b.onclick = () => look(pics, pics.indexOf(it)); b.append(m); f.append(b); }
      else { m.controls = true; m.preload = 'metadata'; m.setAttribute('aria-label', it.cap); f.append(m); }
      m.onerror = () => f.replaceChildren(el('p', 'gone', 'This file has been moved or deleted: ' + it.cap));
      f.append(cap); box.append(f);
    });
    return box;
  }
  function dress(root) {
    try { sides(root); tables(root); cards(root); lists(root); singles(root); } catch (e) { console.warn('dress', e); }
    return !!root.querySelector('.v');
  }
  return { dress, media, gallery };
})();
