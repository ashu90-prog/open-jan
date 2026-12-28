import { loadPyodide } from '/pyodide.mjs';
const EXTRA = { openpyxl: ['openpyxl', 'et_xmlfile'], docx: ['python_docx', '@lxml', '@typing-extensions'], pypdf: ['pypdf'], xlsxwriter: ['xlsxwriter'],
  reportlab: ['reportlab', '@pillow', '@charset-normalizer'], pptx: ['python_pptx', '@lxml', '@pillow', '@typing-extensions', 'xlsxwriter'] };
const have = new Set(); let py, wheels;
async function boot() {
  if (py) return; py = await loadPyodide({ indexURL: self.location.origin + '/', packageBaseUrl: self.location.origin + '/lib/', env: { HOME: '/work', MPLBACKEND: 'agg' } });
  wheels = await (await fetch('/wheels')).json();
  py.FS.mkdirTree('/work'); await py.runPythonAsync(await (await fetch('/prelude.py')).text());
}
let trouble = '';
const quiet = { messageCallback() {}, errorCallback(t) { trouble += t + '\n'; } };
async function need(text) {
  const names = [];
  for (const k in EXTRA) if (new RegExp('\\b' + k + '\\b').test(text) || (k === 'openpyxl' && /excel/i.test(text))) names.push(k);
  for (const k of names) for (const x of EXTRA[k]) { if (have.has(x)) continue; have.add(x);
    if (x[0] === '@') await py.loadPackage(x.slice(1), quiet); else await py.loadPackage('/lib/' + wheels.find(f => f.startsWith(x + '-')), quiet); }
  if (/\bpytest\b/.test(text)) await py.loadPackage('pytest', quiet);
  try { await py.loadPackagesFromImports(text, quiet); } catch (e) { if (!/SyntaxError|IndentationError/.test(String(e))) trouble += String(e).slice(-300); }
}
onmessage = async (e) => {
  const m = e.data;
  try {
    await boot();
    for (const f of m.put || []) { const r = await fetch('/in/' + f.key); const b = new Uint8Array(await r.arrayBuffer());
      const to = '/work/' + f.name; py.FS.mkdirTree(to.slice(0, to.lastIndexOf('/'))); py.FS.writeFile(to, b); }
    if (m.code === undefined) { postMessage({ id: m.id, ok: true, out: '', files: [] }); return; }
    trouble = ''; await need(m.code + '\n' + py.globals.get('_all_code')());
    const run = py.globals.get('_run'); const o = run(m.code, m.space);
    postMessage({ id: m.id, ok: o.ok, out: o.out + (trouble && !o.ok ? '\n(loading a library failed: ' + trouble.slice(0, 400) + ')' : ''), files: o.files, gone: o.gone });
  } catch (err) { postMessage({ id: m.id, ok: false, out: String(err).slice(-1500), files: [] }); }
};
