"""Working starter code and config, written from what you name. Nothing is run or saved."""
import json
import re

from .core import Bad, cap, group, items, lines

group("writing code and config")


def ident(s, sep="_"):
    w = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+", str(s))
    if not w:
        raise Bad("give it a name made of letters")
    return sep.join(x.lower() for x in w)


def pascal(s):
    return "".join(x.capitalize() for x in ident(s).split("_"))


def camel(s):
    p = pascal(s)
    return p[0].lower() + p[1:]


TY = {"text": ("TEXT", "str", "string", "z.string()"), "string": ("TEXT", "str", "string", "z.string()"), "str": ("TEXT", "str", "string", "z.string()"),
      "int": ("INTEGER", "int", "number", "z.number().int()"), "number": ("REAL", "float", "number", "z.number()"), "float": ("REAL", "float", "number", "z.number()"),
      "bool": ("BOOLEAN", "bool", "boolean", "z.boolean()"), "date": ("DATE", "date", "string", "z.string().date()"), "datetime": ("TIMESTAMP", "datetime", "string", "z.string().datetime()"),
      "email": ("TEXT", "str", "string", "z.string().email()"), "url": ("TEXT", "str", "string", "z.string().url()"), "json": ("JSON", "dict", "Record<string, unknown>", "z.record(z.string(), z.unknown())")}


def fields(text):
    """'title:text, price:number, done:bool?' -> [(name, type, optional)]"""
    o = []
    for f in items(text):
        n, _, t = f.partition(":")
        t = (t or "text").strip().lower()
        opt = t.endswith("?")
        t = t.rstrip("?")
        if t not in TY:
            raise Bad(f"{t!r} is not a type I know; use " + ", ".join(TY))
        o.append((ident(n), t, opt))
    if not o:
        raise Bad("name at least one field, like: title:text, price:number")
    return o


def pyok(want):
    import ast

    def f(g):
        ast.parse(g)
        return want in g
    return f


def jsok(want):
    return lambda g: want in g and all(g.count(a) == g.count(b) for a, b in ("()", "{}", "[]"))


def yml(want):
    def f(g):
        import yaml
        list(yaml.safe_load_all(g))
        return want in g
    return f


F = "title:text, price:number, done:bool?"


# -- data and databases
@cap("SQL to create a table from field names and types, with an index. For SQLite or Postgres.", lambda g: _runs_sql(g), name="Product", fields_="title:text, price:number, made:date?")
def sql_create_table(name: str, fields_: str, database: str = "sqlite", index: str = ""):
    t, pg = ident(name) + "s", database.lower().startswith("p")
    c = ["id " + ("BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY" if pg else "INTEGER PRIMARY KEY")]
    c += [f"{n} {('DOUBLE PRECISION' if pg and TY[k][0] == 'REAL' else 'JSONB' if pg and k == 'json' else TY[k][0])}{'' if o else ' NOT NULL'}" for n, k, o in fields(fields_)]
    c += ["created_at TIMESTAMP" + ("TZ" if pg else "") + " NOT NULL DEFAULT " + ("now()" if pg else "CURRENT_TIMESTAMP")]
    return f"CREATE TABLE {t} (\n    " + ",\n    ".join(c) + "\n);" + "".join(f"\nCREATE INDEX idx_{t}_{ident(i)} ON {t} ({ident(i)});" for i in items(index))


def _runs_sql(g):
    import sqlite3
    c = sqlite3.connect(":memory:")
    c.executescript(g)
    return bool(c.execute("select count(*) from sqlite_master").fetchone()[0])


@cap("The four everyday SQL queries for a table, with safe placeholders.", "UPDATE products SET title = ?, price = ? WHERE id = ?", name="Product", fields_="title:text, price:number")
def sql_crud(name: str, fields_: str, placeholder: str = "?"):
    t, f = ident(name) + "s", [x[0] for x in fields(fields_)]
    p = placeholder
    return "\n".join([f"INSERT INTO {t} ({', '.join(f)}) VALUES ({', '.join([p] * len(f))});", f"SELECT id, {', '.join(f)} FROM {t} WHERE id = {p};",
                      f"SELECT id, {', '.join(f)} FROM {t} ORDER BY id DESC LIMIT {p} OFFSET {p};", f"UPDATE {t} SET {', '.join(x + ' = ' + p for x in f)} WHERE id = {p};", f"DELETE FROM {t} WHERE id = {p};"])


@cap("SQL to add, rename or drop a column, with the undo.", "ALTER TABLE users DROP COLUMN phone;", table="users", change="add", column="phone", type_="text")
def sql_migration(table: str, change: str, column: str, type_: str = "text", new_name: str = ""):
    t, c = ident(table), ident(column)
    ty = TY.get(type_.lower(), (type_.upper(),))[0]
    add, drop = f"ALTER TABLE {t} ADD COLUMN {c} {ty};", f"ALTER TABLE {t} DROP COLUMN {c};"
    if change == "add":
        up, down = add, drop
    elif change == "drop":
        up, down = drop, add + "  -- the old values are gone; take a backup first"
    elif change == "rename" and new_name:
        up, down = (f"ALTER TABLE {t} RENAME COLUMN {a} TO {b};" for a, b in ((c, ident(new_name)), (ident(new_name), c)))
    else:
        raise Bad("change is add, drop or rename (rename needs new_name)")
    return f"-- up\n{up}\n-- down\n{down}"


@cap("SQL row-level security so each user sees only their own rows (Postgres, Supabase).", "auth.uid()", table="notes")
def sql_row_security(table: str, owner_column: str = "user_id"):
    t, o = ident(table), ident(owner_column)
    return f"alter table {t} enable row level security;\n" + "\n".join(
        f'create policy "{t} {v}" on {t} for {v} to authenticated {c};' for v, c in (("select", f"using ((select auth.uid()) = {o})"), ("insert", f"with check ((select auth.uid()) = {o})"),
            ("update", f"using ((select auth.uid()) = {o}) with check ((select auth.uid()) = {o})"), ("delete", f"using ((select auth.uid()) = {o})")))


@cap("Pydantic model from fields.", pyok("class Product(BaseModel)"), name="product", fields_=F)
def make_pydantic_model(name: str, fields_: str):
    f = fields(fields_)
    d = [x for x in ("date", "datetime") if any(k == x for _, k, _ in f)]
    return ("from datetime import " + ", ".join(d) + "\n\n" if d else "") + f"from pydantic import BaseModel\n\n\nclass {pascal(name)}(BaseModel):\n" + "\n".join(f"    {n}: {TY[k][1]}{' | None = None' if o else ''}" for n, k, o in sorted(f, key=lambda x: x[2]))


@cap("SQLAlchemy 2 model from fields.", pyok("Mapped[float]"), name="product", fields_=F)
def make_sqlalchemy_model(name: str, fields_: str):
    f = fields(fields_)
    d = [x for x in ("date", "datetime") if any(k == x for _, k, _ in f)]
    j = any(k == "json" for _, k, _ in f)
    return (f"from datetime import {', '.join(d)}\n\n" if d else "") + ("from sqlalchemy import JSON\n" if j else "") + "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\n\n\nclass Base(DeclarativeBase):\n    pass\n\n\n" + \
        f"class {pascal(name)}(Base):\n    __tablename__ = \"{ident(name)}s\"\n\n    id: Mapped[int] = mapped_column(primary_key=True)\n" + "\n".join(f"    {n}: Mapped[{TY[k][1]}{' | None' if o else ''}]" + (" = mapped_column(JSON)" if k == "json" else "") for n, k, o in f)


@cap("Prisma model from fields.", jsok("model Product"), name="product", fields_=F)
def make_prisma_model(name: str, fields_: str):
    m = {"INTEGER": "Int", "REAL": "Float", "BOOLEAN": "Boolean", "DATE": "DateTime", "TIMESTAMP": "DateTime", "JSON": "Json", "TEXT": "String"}
    return f"model {pascal(name)} {{\n  id        Int      @id @default(autoincrement())\n" + "\n".join(f"  {camel(n)} {m[TY[k][0]]}{'?' if o else ''}" for n, k, o in fields(fields_)) + "\n  createdAt DateTime @default(now())\n}"


@cap("Zod schema and its TypeScript type from fields.", jsok("z.infer"), name="product", fields_=F)
def make_zod_schema(name: str, fields_: str):
    n = pascal(name)
    return f'import {{ z }} from "zod";\n\nexport const {camel(name)}Schema = z.object({{\n' + "\n".join(f"  {camel(a)}: {TY[k][3]}{'.optional()' if o else ''}," for a, k, o in fields(fields_)) + f"\n}});\n\nexport type {n} = z.infer<typeof {camel(name)}Schema>;"


# -- backends
@cap("FastAPI routes to list, get, add, change and delete a thing, kept in memory.", pyok('@app.delete("/products/{id}"'), name="product", fields_=F)
def make_fastapi_app(name: str, fields_: str):
    n, p, s = pascal(name), ident(name) + "s", ident(name)
    return make_pydantic_model(name, fields_).replace("from pydantic", "from fastapi import FastAPI, HTTPException\nfrom pydantic") + f'''


app = FastAPI()
{p}: dict[int, {n}] = {{}}


def find(id: int) -> {n}:
    if id not in {p}:
        raise HTTPException(404, "{s} not found")
    return {p}[id]


@app.get("/{p}")
def list_{p}() -> dict[int, {n}]:
    return {p}


@app.get("/{p}/{{id}}")
def get_{s}(id: int) -> {n}:
    return find(id)


@app.post("/{p}", status_code=201)
def add_{s}(item: {n}) -> dict:
    id = max({p}, default=0) + 1
    {p}[id] = item
    return {{"id": id}}


@app.put("/{p}/{{id}}")
def change_{s}(id: int, item: {n}) -> {n}:
    find(id)
    {p}[id] = item
    return item


@app.delete("/{p}/{{id}}", status_code=204)
def delete_{s}(id: int) -> None:
    find(id)
    del {p}[id]'''


@cap("Express server with routes for a thing, kept in memory, with checks and an error handler.", jsok('app.delete("/products/:id"'), name="product", fields_=F)
def make_express_app(name: str, fields_: str):
    p, f = ident(name) + "s", fields(fields_)
    need = json.dumps([camel(n) for n, _, o in f if not o])
    keep = json.dumps([camel(n) for n, _, _ in f])
    return f'''import express from "express";

const app = express();
app.use(express.json({{ limit: "100kb" }}));

const {p} = new Map();
let next = 1;
const need = {need};
const keep = {keep};

function read(body = {{}}) {{
  const missing = need.filter((k) => body[k] === undefined);
  if (missing.length) throw Object.assign(new Error("missing: " + missing.join(", ")), {{ status: 400 }});
  return Object.fromEntries(keep.filter((k) => k in body).map((k) => [k, body[k]]));
}}
function find(id) {{
  const item = {p}.get(Number(id));
  if (!item) throw Object.assign(new Error("not found"), {{ status: 404 }});
  return item;
}}

app.get("/{p}", (req, res) => res.json([...{p}.values()]));
app.get("/{p}/:id", (req, res) => res.json(find(req.params.id)));
app.post("/{p}", (req, res) => {{
  const item = {{ id: next++, ...read(req.body) }};
  {p}.set(item.id, item);
  res.status(201).json(item);
}});
app.put("/{p}/:id", (req, res) => {{
  const item = {{ id: find(req.params.id).id, ...read(req.body) }};
  {p}.set(item.id, item);
  res.json(item);
}});
app.delete("/{p}/:id", (req, res) => {{
  {p}.delete(find(req.params.id).id);
  res.status(204).end();
}});

app.use((err, req, res, next) => res.status(err.status ?? 500).json({{ error: err.status ? err.message : "server error" }}));
app.listen(process.env.PORT ?? 3000);'''


@cap("Flask app with one form page that checks what is sent.", pyok("@app.post"), name="contact", fields_="name:text, email:email")
def make_flask_form(name: str, fields_: str):
    f, s = fields(fields_), ident(name)
    inp = "".join(f'<label>{n.replace("_", " ").title()} <input name="{n}" type="{dict(email="email", int="number", number="number", date="date", url="url").get(k, "text")}"{"" if o else " required"}></label><br>' for n, k, o in f)
    return f'''from flask import Flask, render_template_string, request

app = Flask(__name__)
PAGE = """<!doctype html><title>{name.title()}</title>
<form method="post">{inp}<button>Send</button></form><p>{{{{ message }}}}</p>"""
NEED = {[n for n, _, o in f if not o]!r}


@app.get("/{s}")
def show():
    return render_template_string(PAGE, message="")


@app.post("/{s}")
def send():
    missing = [k for k in NEED if not request.form.get(k, "").strip()]
    if missing:
        return render_template_string(PAGE, message="Please fill in: " + ", ".join(missing)), 400
    # TODO: save request.form here. Add Flask-WTF for CSRF protection before using it with logins.
    return render_template_string(PAGE, message="Thank you!")'''


@cap("OpenAPI 3.1 description of a simple API for a thing.", yml("openapi: 3.1.0"), name="product", fields_=F)
def make_openapi(name: str, fields_: str):
    import yaml
    n, p, f = pascal(name), ident(name) + "s", fields(fields_)
    js = {"INTEGER": "integer", "REAL": "number", "BOOLEAN": "boolean", "JSON": "object"}
    fm = {"date": "date", "datetime": "date-time", "email": "email", "url": "uri"}
    ref = {"$ref": f"#/components/schemas/{n}"}
    body = {"required": True, "content": {"application/json": {"schema": ref}}}
    ok = lambda s: {"description": "OK", "content": {"application/json": {"schema": s}}}
    return yaml.safe_dump({"openapi": "3.1.0", "info": {"title": f"{n} API", "version": "1.0.0"}, "paths": {
        f"/{p}": {"get": {"operationId": f"list{n}s", "responses": {"200": ok({"type": "array", "items": dict(ref)})}}, "post": {"operationId": f"add{n}", "requestBody": body, "responses": {"201": ok(dict(ref))}}},
        f"/{p}/{{id}}": {"parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}], "get": {"operationId": f"get{n}", "responses": {"200": ok(dict(ref)), "404": {"description": "Not found"}}}, "delete": {"operationId": f"delete{n}", "responses": {"204": {"description": "Deleted"}}}}},
        "components": {"schemas": {n: {"type": "object", "required": [a for a, _, o in f if not o], "properties": {a: {"type": js.get(TY[k][0], "string"), **({"format": fm[k]} if k in fm else {})} for a, k, o in f}}}}}, sort_keys=False)


@cap("GraphQL type, queries and mutations for a thing.", jsok("type Query"), name="product", fields_=F)
def make_graphql_schema(name: str, fields_: str):
    n, m = pascal(name), {"INTEGER": "Int", "REAL": "Float", "BOOLEAN": "Boolean"}
    b = "\n".join(f"  {camel(a)}: {m.get(TY[k][0], 'String')}{'' if o else '!'}" for a, k, o in fields(fields_))
    c = camel(name)
    return f"type {n} {{\n  id: ID!\n{b}\n}}\n\ninput {n}Input {{\n{b}\n}}\n\ntype Query {{\n  {c}(id: ID!): {n}\n  {c}s(limit: Int = 20, offset: Int = 0): [{n}!]!\n}}\n\ntype Mutation {{\n  add{n}(input: {n}Input!): {n}!\n  update{n}(id: ID!, input: {n}Input!): {n}!\n  delete{n}(id: ID!): Boolean!\n}}"


# -- frontends
@cap("React form component in TypeScript, with labels, checks and a sending state.", jsok("export function ProductForm"), name="product", fields_=F)
def make_react_form(name: str, fields_: str):
    n, f = pascal(name), fields(fields_)
    ip = lambda a, k, o: (f'      <label>\n        {a.replace("_", " ").capitalize()}\n        <input name="{camel(a)}" ' + ('type="checkbox" />' if k == "bool" else f'type="{dict(int="number", number="number", float="number", date="date", email="email", url="url").get(k, "text")}"' + (' step="any"' if k in ("number", "float") else "") + ("" if o else " required") + " />") + "\n      </label>")
    return f'''import {{ useState, type FormEvent }} from "react";

export function {n}Form({{ onSave }}: {{ onSave: (data: Record<string, FormDataEntryValue>) => Promise<void> }}) {{
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {{
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    setError("");
    try {{
      await onSave(Object.fromEntries(new FormData(form)));
      form.reset();
    }} catch (err) {{
      setError(err instanceof Error ? err.message : "Something went wrong");
    }} finally {{
      setBusy(false);
    }}
  }}

  return (
    <form onSubmit={{submit}}>
{chr(10).join(ip(*x) for x in f)}
      {{error && <p role="alert">{{error}}</p>}}
      <button disabled={{busy}}>{{busy ? "Saving…" : "Save"}}</button>
    </form>
  );
}}'''


@cap("A React hook ready to use: fetch, local storage, debounce, media query, outside click or interval.", jsok("export function useDebounce"), kind="debounce")
def make_react_hook(kind: str):
    H = {"fetch": '''import { useEffect, useState } from "react";

export function useFetch<T>(url: string) {
  const [state, set] = useState<{ data?: T; error?: Error; loading: boolean }>({ loading: true });
  useEffect(() => {
    const stop = new AbortController();
    set({ loading: true });
    fetch(url, { signal: stop.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((data: T) => set({ data, loading: false }))
      .catch((error: Error) => error.name !== "AbortError" && set({ error, loading: false }));
    return () => stop.abort();
  }, [url]);
  return state;
}''', "local storage": '''import { useEffect, useState } from "react";

export function useLocalStorage<T>(key: string, first: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      return JSON.parse(localStorage.getItem(key) ?? "null") ?? first;
    } catch {
      return first;
    }
  });
  useEffect(() => localStorage.setItem(key, JSON.stringify(value)), [key, value]);
  return [value, setValue] as const;
}''', "debounce": '''import { useEffect, useState } from "react";

export function useDebounce<T>(value: T, ms = 300) {
  const [late, setLate] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setLate(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return late;
}''', "media query": '''import { useSyncExternalStore } from "react";

export function useMediaQuery(query: string) {
  return useSyncExternalStore(
    (tell) => {
      const m = matchMedia(query);
      m.addEventListener("change", tell);
      return () => m.removeEventListener("change", tell);
    },
    () => matchMedia(query).matches,
    () => false,
  );
}''', "outside click": '''import { useEffect, type RefObject } from "react";

export function useOutsideClick(ref: RefObject<HTMLElement | null>, act: () => void) {
  useEffect(() => {
    const on = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) act();
    };
    document.addEventListener("pointerdown", on);
    return () => document.removeEventListener("pointerdown", on);
  }, [ref, act]);
}''', "interval": '''import { useEffect, useRef } from "react";

export function useInterval(act: () => void, ms: number | null) {
  const last = useRef(act);
  useEffect(() => {
    last.current = act;
  });
  useEffect(() => {
    if (ms === null) return;
    const t = setInterval(() => last.current(), ms);
    return () => clearInterval(t);
  }, [ms]);
}'''}
    if kind.lower() not in H:
        raise Bad("kind is " + ", ".join(H))
    return H[kind.lower()]


@cap("A complete landing page in one HTML file from a name, a line and features. Works on phones and in dark mode.", lambda g: "<h1>Fast notes" in g and g.count("<li>") == 2, name="Notely", headline="Fast notes", features="Offline\nFree", button="Try it")
def make_landing_page(name: str, headline: str, features: str, line: str = "", button: str = "Get started", link: str = "#"):
    from html import escape as e
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(name)}: {e(headline)}</title>
<meta name="description" content="{e(line or headline)}">
<style>
:root {{ color-scheme: light dark; --ink: light-dark(#1a1d24, #eceef3); --bg: light-dark(#fff, #14161c); --accent: light-dark(#2456d6, #86a8ff); }}
body {{ margin: 0; font: 1.05rem/1.6 system-ui, sans-serif; color: var(--ink); background: var(--bg); }}
main {{ max-width: 60rem; margin: auto; padding: 12vh 1.25rem 4rem; }}
h1 {{ font-size: clamp(2.2rem, 7vw, 4.2rem); line-height: 1.05; margin: 0 0 1rem; text-wrap: balance; }}
.go {{ display: inline-block; margin: 1rem 0 3rem; padding: .8rem 1.4rem; background: var(--accent); color: var(--bg); text-decoration: none; border-radius: .4rem; }}
.go:focus-visible {{ outline: 3px solid var(--ink); outline-offset: 3px; }}
ul {{ display: grid; gap: 1rem 2rem; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); padding: 0; list-style: none; }}
li {{ border-top: 1px solid color-mix(in srgb, var(--ink) 25%, transparent); padding-top: .8rem; }}
</style>
</head>
<body>
<main>
<p>{e(name)}</p>
<h1>{e(headline)}</h1>
<p>{e(line)}</p>
<a class="go" href="{e(link, True)}">{e(button)}</a>
<ul>
{chr(10).join(f"<li>{e(x)}</li>" for x in items(features))}
</ul>
</main>
</body>
</html>'''


@cap("HTML email that shows properly in mail apps: tables and inline styles.", "<table", subject="Welcome", body="Hi there\nThanks for joining", button="Open", link="https://example.com")
def make_html_email(subject: str, body: str, button: str = "", link: str = ""):
    from html import escape as e
    b = "".join(f'<p style="margin:0 0 16px">{e(x)}</p>' for x in lines(body) if x)
    go = f'<a href="{e(link, True)}" style="display:inline-block;background:#2456d6;color:#ffffff;padding:12px 22px;text-decoration:none;border-radius:6px">{e(button)}</a>' if button else ""
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{e(subject)}</title></head><body style="margin:0;background:#f3f4f7"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px"><table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:100%;background:#ffffff;font:16px/1.6 Arial,sans-serif;color:#1a1d24"><tr><td style="padding:32px"><h1 style="font-size:22px;margin:0 0 16px">{e(subject)}</h1>{b}{go}</td></tr></table></td></tr></table></body></html>'


@cap("Web app manifest so a site can be installed on a phone.", lambda g: json.loads(g)["display"] == "standalone", name="My App", colour="#112233")
def make_web_manifest(name: str, colour: str = "#ffffff", short_name: str = ""):
    return json.dumps({"name": name, "short_name": (short_name or name)[:12], "start_url": "/", "display": "standalone", "background_color": colour, "theme_color": colour,
                       "icons": [{"src": f"/icon-{s}.png", "sizes": f"{s}x{s}", "type": "image/png", "purpose": "any"} for s in (192, 512)] + [{"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}, indent=2)


@cap("Service worker that makes a site work offline, with a version to clear old files.", jsok("caches.open"), files="/, /style.css")
def make_service_worker(files: str, version: str = "v1"):
    return f'''const CACHE = "{version}";
const FILES = {json.dumps(items(files))};

self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES))));

self.addEventListener("activate", (e) =>
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))));

// Network first, so visitors get new content; the saved copy is for when there is no network.
self.addEventListener("fetch", (e) => {{
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  e.respondWith(
    fetch(e.request)
      .then((r) => {{
        if (r.ok) {{
          const copy = r.clone();
          e.waitUntil(caches.open(CACHE).then((c) => c.put(e.request, copy)));
        }}
        return r;
      }})
      .catch(() => caches.match(e.request).then((r) => r ?? caches.match("/")).then((r) => r ?? Response.error())),
  );
}});'''


@cap("Browser extension (Manifest V3) starter: manifest and a script that runs on chosen sites.", lambda g: '"manifest_version": 3' in g, name="Note saver", sites="https://example.com/*")
def make_browser_extension(name: str, sites: str, about: str = ""):
    m = {"manifest_version": 3, "name": name, "version": "1.0.0", "description": about or name, "permissions": ["storage"], "content_scripts": [{"matches": items(sites), "js": ["content.js"]}], "action": {"default_title": name}}
    return f"--- manifest.json\n{json.dumps(m, indent=2)}\n\n--- content.js\nconsole.log({json.dumps(name + ' is running on')}, location.href);\n\nLoad it at chrome://extensions with Developer mode on, then Load unpacked."


@cap("Accessible HTML table, form control or widget: dialog, tabs, accordion, menu button, toggle.", jsok("<dialog"), kind="dialog")
def make_html_widget(kind: str):
    W = {"dialog": '<button type="button" onclick="document.getElementById(\'d\').showModal()">Open</button>\n<dialog id="d" aria-labelledby="dt">\n  <h2 id="dt">Title</h2>\n  <p>Text</p>\n  <form method="dialog"><button>Close</button></form>\n</dialog>',
         "accordion": '<details name="faq" open>\n  <summary>First question</summary>\n  <p>Answer</p>\n</details>\n<details name="faq">\n  <summary>Second question</summary>\n  <p>Answer</p>\n</details>',
         "toggle": '<button type="button" role="switch" aria-checked="false" onclick="this.setAttribute(\'aria-checked\', this.getAttribute(\'aria-checked\') !== \'true\')">Notifications</button>\n<style>[role=switch][aria-checked=true] { background: #2456d6; color: #fff; }</style>',
         "menu button": '<button type="button" popovertarget="m">Menu</button>\n<nav id="m" popover aria-label="Main">\n  <a href="/">Home</a>\n  <a href="/about">About</a>\n</nav>',
         "tabs": '''<div role="tablist" aria-label="Sections">
  <button role="tab" id="t1" aria-controls="p1" aria-selected="true">One</button>
  <button role="tab" id="t2" aria-controls="p2" aria-selected="false" tabindex="-1">Two</button>
</div>
<div role="tabpanel" id="p1" aria-labelledby="t1">First</div>
<div role="tabpanel" id="p2" aria-labelledby="t2" hidden>Second</div>
<script>
const tabs = [...document.querySelectorAll("[role=tab]")];
const pick = (t) => {
  for (const x of tabs) {
    const on = x === t;
    x.setAttribute("aria-selected", on);
    x.tabIndex = on ? 0 : -1;
    document.getElementById(x.getAttribute("aria-controls")).hidden = !on;
  }
  t.focus();
};
tabs.forEach((t, i) => {
  t.onclick = () => pick(t);
  t.onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (step) pick(tabs[(i + step + tabs.length) % tabs.length]);
  };
});
</script>'''}
    if kind.lower() not in W:
        raise Bad("kind is " + ", ".join(W))
    return W[kind.lower()]


@cap("CSS for a common layout: centre, sidebar, card grid, sticky footer, holy grail, or scroll row.", jsok("auto-fit"), kind="card grid")
def css_layout(kind: str):
    L = {"centre": ".box { display: grid; place-items: center; min-height: 100dvh; }",
         "sidebar": ".page { display: grid; grid-template-columns: minmax(12rem, 18rem) minmax(0, 1fr); gap: 1.5rem; }\n@media (max-width: 48rem) { .page { grid-template-columns: 1fr; } }",
         "card grid": ".cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(16rem, 100%), 1fr)); gap: 1rem; }",
         "sticky footer": "body { min-height: 100dvh; display: grid; grid-template-rows: auto 1fr auto; margin: 0; }",
         "holy grail": 'body { display: grid; min-height: 100dvh; margin: 0; grid: "head head head" auto "nav main side" 1fr "foot foot foot" auto / 12rem 1fr 12rem; }\nheader { grid-area: head; } nav { grid-area: nav; } main { grid-area: main; } aside { grid-area: side; } footer { grid-area: foot; }\n@media (max-width: 48rem) { body { grid: "head" auto "main" 1fr "nav" auto "side" auto "foot" auto / 1fr; } }',
         "scroll row": ".row { display: flex; gap: 1rem; overflow-x: auto; scroll-snap-type: x mandatory; }\n.row > * { flex: 0 0 min(80%, 20rem); scroll-snap-align: start; }"}
    if kind.lower() not in L:
        raise Bad("kind is " + ", ".join(L))
    return L[kind.lower()]


@cap("CSS colour theme with light and dark values from one main colour.", jsok("prefers-color-scheme: dark"), colour="#3366ff")
def css_theme(colour: str):
    import colorsys
    from .images_more import rgb
    h, _, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb(colour)))
    c = lambda li, k=1.0: "#%02x%02x%02x" % tuple(round(255 * v) for v in colorsys.hls_to_rgb(h, li, s * k))
    v = lambda **k: "".join(f"\n  --{a}: {b};" for a, b in k.items())
    return f":root {{{v(bg=c(.985, .3), panel=c(.95, .3), text=c(.12, .3), muted=c(.38, .2), line=c(.86, .25), accent=c(.42))}\n}}\n@media (prefers-color-scheme: dark) {{\n  :root {{{v(bg=c(.08, .3), panel=c(.13, .3), text=c(.93, .3), muted=c(.68, .2), line=c(.24, .25), accent=c(.72))}\n  }}\n}}"


@cap("CSS keyframe animation: fade in, slide up, pulse, spin, shake or shimmer. Respects reduced motion.", jsok("prefers-reduced-motion"), kind="fade in")
def css_animation(kind: str, seconds: float = 0.4):
    K = {"fade in": ("from { opacity: 0; }", "ease-out both"), "slide up": ("from { opacity: 0; transform: translateY(1rem); }", "ease-out both"), "pulse": ("50% { transform: scale(1.06); }", "ease-in-out infinite"),
         "spin": ("to { transform: rotate(1turn); }", "linear infinite"), "shake": ("25% { transform: translateX(-6px); } 75% { transform: translateX(6px); }", "ease-in-out 2"), "shimmer": ("from { background-position: 200% 0; } to { background-position: -200% 0; }", "linear infinite")}
    if kind.lower() not in K:
        raise Bad("kind is " + ", ".join(K))
    n = ident(kind, "-")
    return f"@keyframes {n} {{ {K[kind.lower()][0]} }}\n.{n} {{ animation: {n} {seconds:g}s {K[kind.lower()][1]}; }}\n@media (prefers-reduced-motion: reduce) {{ .{n} {{ animation: none; }} }}"


# -- running and shipping
@cap("GitHub Actions file that tests a project on every push: python, node, rust or go.", yml("pytest"), language="python")
def make_github_action(language: str, command: str = ""):
    L = {"python": ("actions/setup-python@v5", "python-version", "3.12", "pip install -r requirements.txt", "pytest -q"), "node": ("actions/setup-node@v4", "node-version", "22", "npm ci", "npm test"),
         "go": ("actions/setup-go@v5", "go-version", "stable", "go mod download", "go test ./..."), "rust": ("", "", "", "cargo fetch", "cargo test")}
    if language.lower() not in L:
        raise Bad("language is " + ", ".join(L))
    a, k, v, i, t = L[language.lower()]
    return f"name: test\non:\n  push:\n    branches: [main]\n  pull_request:\npermissions:\n  contents: read\njobs:\n  test:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n      - uses: actions/checkout@v4\n" + (f"      - uses: {a}\n        with:\n          {k}: \"{v}\"\n" if a else "") + f"      - run: {i}\n      - run: {command or t}"


@cap("GitHub Actions file that publishes a folder to GitHub Pages.", yml("deploy-pages"), folder="dist", build="npm ci && npm run build")
def make_pages_action(folder: str = ".", build: str = ""):
    return "name: pages\non:\n  push:\n    branches: [main]\npermissions:\n  contents: read\n  pages: write\n  id-token: write\nconcurrency: pages\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n    environment:\n      name: github-pages\n      url: ${{ steps.out.outputs.page_url }}\n    steps:\n      - uses: actions/checkout@v4\n" + (f"      - run: {json.dumps(build)}\n" if build else "") + f"      - uses: actions/upload-pages-artifact@v3\n        with:\n          path: {folder}\n      - id: out\n        uses: actions/deploy-pages@v4"


@cap("Docker Compose file for an app with postgres, redis, mysql or mongo.", yml("postgres"), port=8000, services_="postgres, redis")
def make_docker_compose(port: int, services_: str = ""):
    import yaml
    S = {"postgres": ("postgres:17", {"POSTGRES_PASSWORD": "${DB_PASSWORD:?set DB_PASSWORD in .env}"}, "/var/lib/postgresql/data"), "mysql": ("mysql:8", {"MYSQL_ROOT_PASSWORD": "${DB_PASSWORD:?set DB_PASSWORD in .env}", "MYSQL_DATABASE": "app"}, "/var/lib/mysql"),
         "redis": ("redis:7-alpine", {}, "/data"), "mongo": ("mongo:7", {}, "/data/db")}
    want = [x.lower() for x in items(services_)]
    if bad := [x for x in want if x not in S]:
        raise Bad(f"I know {', '.join(S)}, not {bad[0]}")
    d = {"services": {"app": {"build": ".", "ports": [f"{port}:{port}"], "env_file": ".env", "restart": "unless-stopped", **({"depends_on": want} if want else {})}}}
    for s in want:
        im, env, v = S[s]
        d["services"][s] = {"image": im, "restart": "unless-stopped", "volumes": [f"{s}:{v}"], **({"environment": env} if env else {})}
    if want:
        d["volumes"] = {s: {} for s in want}
    return yaml.safe_dump(d, sort_keys=False)


@cap("Nginx site: serve a folder or pass to an app, with compression, caching and security headers.", jsok("proxy_pass http://127.0.0.1:3000"), domain="example.com", port=3000)
def make_nginx_site(domain: str, port: int = 0, folder: str = "/var/www/site"):
    b = f"    location / {{\n        proxy_pass http://127.0.0.1:{port};\n        proxy_http_version 1.1;\n        proxy_set_header Host $host;\n        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n        proxy_set_header X-Forwarded-Proto $scheme;\n        proxy_set_header Upgrade $http_upgrade;\n        proxy_set_header Connection $connection_upgrade;\n    }}" if port else \
        f"    root {folder};\n    index index.html;\n    location / {{\n        try_files $uri $uri/ =404;\n    }}\n    location ~* \\.(css|js|png|jpg|webp|svg|woff2)$ {{\n        expires 30d;\n    }}"
    m = "map $http_upgrade $connection_upgrade {\n    default upgrade;\n    '' close;\n}\n" if port else ""
    return m + f"server {{\n    listen 80;\n    listen [::]:80;\n    server_name {domain};\n    server_tokens off;\n    gzip on;\n    gzip_types text/css application/javascript application/json image/svg+xml;\n    add_header X-Content-Type-Options nosniff always;\n    add_header Referrer-Policy strict-origin-when-cross-origin always;\n{b}\n}}\n# then: sudo certbot --nginx -d {domain}"


@cap("Caddy site: automatic HTTPS in a few lines, for a folder or an app.", jsok("reverse_proxy localhost:3000"), domain="example.com", port=3000)
def make_caddyfile(domain: str, port: int = 0, folder: str = "/srv/site"):
    return f"{domain} {{\n\tencode zstd gzip\n" + (f"\treverse_proxy localhost:{port}\n" if port else f"\troot * {folder}\n\tfile_server\n") + "}"


@cap("Systemd service so a program starts with Linux and restarts if it stops.", "Restart=on-failure", name="mybot", command="/usr/bin/python3 /opt/bot/main.py", user="bot")
def make_systemd_service(name: str, command: str, user: str = "", folder: str = ""):
    return f"# /etc/systemd/system/{ident(name, '-')}.service\n[Unit]\nDescription={name}\nAfter=network-online.target\nWants=network-online.target\n\n[Service]\nExecStart={command}\n" + (f"WorkingDirectory={folder}\n" if folder else "") + (f"User={user}\n" if user else "") + f"Restart=on-failure\nRestartSec=5\nNoNewPrivileges=true\nPrivateTmp=true\n\n[Install]\nWantedBy=multi-user.target\n\n# sudo systemctl enable --now {ident(name, '-')}"


@cap("PowerShell to run a command every day or at sign-in on Windows, with the undo.", "Register-ScheduledTask", name="Backup", command="C:/tools/backup.bat", at="21:00")
def make_windows_task(name: str, command: str, at: str = "", arguments: str = ""):
    q = lambda s: "'" + s.replace("'", "''") + "'"
    if at and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", at):
        raise Bad("the time should look like 21:00; leave it out to run at sign-in")
    return f"$a = New-ScheduledTaskAction -Execute {q(command)}" + (f" -Argument {q(arguments)}" if arguments else "") + f"\n$t = New-ScheduledTaskTrigger " + (f"-Daily -At {q(at)}" if at else "-AtLogOn -User $env:USERNAME") + f"\n$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries\nRegister-ScheduledTask -TaskName {q(name)} -Action $a -Trigger $t -Settings $s\n# undo: Unregister-ScheduledTask -TaskName {q(name)} -Confirm:$false"


@cap("Cloudflare Worker starter: JSON API, redirect or proxy with CORS.", jsok("export default"), kind="api")
def make_cloudflare_worker(kind: str = "api", target: str = "https://example.com"):
    t = json.dumps(target)
    K = {"api": '''export default {
  async fetch(request) {
    const { pathname } = new URL(request.url);
    if (pathname === "/hello") return Response.json({ message: "Hello" });
    return Response.json({ error: "not found" }, { status: 404 });
  },
};''', "redirect": f'''export default {{
  fetch(request) {{
    const {{ pathname, search }} = new URL(request.url);
    return Response.redirect({t} + pathname + search, 301);
  }},
}};''', "proxy": f'''const TARGET = {t};
const CORS = {{ "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, OPTIONS" }};

export default {{
  async fetch(request) {{
    if (request.method === "OPTIONS") return new Response(null, {{ headers: CORS }});
    if (request.method !== "GET") return new Response("only GET", {{ status: 405, headers: CORS }});
    const {{ pathname, search }} = new URL(request.url);
    const r = await fetch(TARGET + pathname + search);
    const out = new Response(r.body, r);
    for (const [k, v] of Object.entries(CORS)) out.headers.set(k, v);
    return out;
  }},
}};'''}
    if kind not in K:
        raise Bad("kind is api, redirect or proxy")
    return K[kind]


@cap("Makefile, package.json scripts or a PowerShell task file from 'name: command' lines.", "test:\n\tpytest -q", tasks="test: pytest -q\nrun: python main.py")
def make_task_file(tasks: str, kind: str = "make"):
    t = [[y.strip() for y in x.split(":", 1)] for x in items(tasks)]
    if any(len(x) < 2 for x in t):
        raise Bad("each line should be 'name: command'")
    if kind == "npm":
        return json.dumps({"scripts": dict(t)}, indent=2)
    if kind == "powershell":
        return f"param([ValidateSet({', '.join(repr(a) for a, _ in t)})][string]$Task)\nswitch ($Task) {{\n" + "\n".join(f"    '{a}' {{ {b} }}" for a, b in t) + "\n}"
    return ".PHONY: " + " ".join(a for a, _ in t) + "\n\n" + "\n\n".join(f"{a}:\n\t{b}" for a, b in t)


@cap("pyproject.toml for a Python package or app, with tests and lint set up.", lambda g: __import__("tomllib").loads(g)["project"]["name"] == "my-tool", name="My Tool", needs="httpx, rich")
def make_pyproject(name: str, needs: str = "", about: str = "", command: str = ""):
    n = ident(name, "-")
    m = ident(name)
    return f'[project]\nname = {json.dumps(n)}\nversion = "0.1.0"\ndescription = {json.dumps(about or name)}\nrequires-python = ">=3.11"\ndependencies = {json.dumps(items(needs))}\n' + (f'\n[project.scripts]\n{command} = "{m}.cli:main"\n' if command else "") + '\n[dependency-groups]\ndev = ["pytest", "ruff"]\n\n[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n\n[tool.ruff]\nline-length = 100\n\n[tool.pytest.ini_options]\ntestpaths = ["tests"]'


@cap("EditorConfig, Prettier or ESLint settings.", "indent_style", kind="editorconfig")
def make_editor_settings(kind: str = "editorconfig", indent: int = 2):
    K = {"editorconfig": f"root = true\n\n[*]\ncharset = utf-8\nend_of_line = lf\nindent_style = space\nindent_size = {indent}\ninsert_final_newline = true\ntrim_trailing_whitespace = true\n\n[*.py]\nindent_size = 4\n\n[Makefile]\nindent_style = tab\n\n[*.md]\ntrim_trailing_whitespace = false",
         "prettier": json.dumps({"tabWidth": indent, "printWidth": 100, "semi": True, "singleQuote": False, "trailingComma": "all"}, indent=2),
         "eslint": 'import js from "@eslint/js";\nimport ts from "typescript-eslint";\n\nexport default ts.config(js.configs.recommended, ...ts.configs.recommended, { ignores: ["dist"] });'}
    if kind not in K:
        raise Bad("kind is " + ", ".join(K))
    return K[kind]


# -- python pieces
@cap("Python command-line program from its options: 'name:type' with ? for optional.", pyok("add_argument"), name="resize", options="path:text, width:int?, verbose:bool?")
def make_python_cli(name: str, options: str, about: str = ""):
    o = []
    for n, k, opt in fields(options):
        ty = "" if TY[k][1] in ("str", "date", "datetime", "dict") else f", type={TY[k][1]}"
        o.append(f'    p.add_argument("--{n.replace("_", "-")}", action="store_true")' if k == "bool" else f'    p.add_argument("{"--" + n.replace("_", "-") if opt else n}"{ty})')
    return f'"""{about or name}"""\nimport argparse\n\n\ndef main(argv=None) -> int:\n    p = argparse.ArgumentParser(description=__doc__)\n' + "\n".join(o) + '\n    a = p.parse_args(argv)\n    print(a)          # TODO: the work goes here\n    return 0\n\n\nif __name__ == "__main__":\n    raise SystemExit(main())'


@cap("Pytest tests from a function and examples 'input -> expected'.", pyok("parametrize"), function="shop.total", examples="[1, 2] -> 3\n[] -> 0")
def make_pytest(function: str, examples: str):
    import ast
    mod, _, fn = function.rpartition(".")
    c = []
    for ln in lines(examples):
        if ln.strip():
            a, _, b = ln.rpartition("->")
            try:
                ast.parse(f"f({a})\n{b.strip()}")
            except SyntaxError:
                raise Bad(f"{ln!r} should be Python values like [1, 2] -> 3") from None
            c.append(f"    (({a.strip()},), {b.strip()}),")
    if not c:
        raise Bad("give at least one example")
    return f"import pytest\n\n{f'from {mod} import {fn}' if mod else f'from main import {fn}'}\n\n\n@pytest.mark.parametrize(\"args, expected\", [\n" + "\n".join(c) + f"\n])\ndef test_{fn}(args, expected):\n    assert {fn}(*args) == expected"


@cap("A Python decorator: retry, timer, cache with expiry, or rate limit.", pyok("def retry"), kind="retry")
def make_python_decorator(kind: str):
    K = {"retry": '''import functools
import random
import time


def retry(times=3, wait=0.5, on=(Exception,)):
    """Try again with a growing, slightly random wait. The last error is raised."""
    def deco(fn):
        @functools.wraps(fn)
        def run(*a, **k):
            for i in range(times):
                try:
                    return fn(*a, **k)
                except on:
                    if i == times - 1:
                        raise
                    time.sleep(wait * 2 ** i * random.uniform(0.8, 1.2))
        return run
    return deco''', "timer": '''import functools
import time


def timer(fn):
    @functools.wraps(fn)
    def run(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            print(f"{fn.__name__}: {time.perf_counter() - t:.3f} s")
    return run''', "cache": '''import functools
import time


def cache_for(seconds):
    """Remember answers for a while. Arguments must be hashable."""
    def deco(fn):
        kept = {}

        @functools.wraps(fn)
        def run(*a, **k):
            key, now = (a, tuple(sorted(k.items()))), time.monotonic()
            if key in kept and now - kept[key][0] < seconds:
                return kept[key][1]
            kept[key] = (now, fn(*a, **k))
            return kept[key][1]
        return run
    return deco''', "rate limit": '''import functools
import threading
import time


def rate_limit(per_second):
    """Space calls out, across threads."""
    gap, lock, last = 1 / per_second, threading.Lock(), [0.0]

    def deco(fn):
        @functools.wraps(fn)
        def run(*a, **k):
            with lock:
                wait = last[0] + gap - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                last[0] = time.monotonic()
            return fn(*a, **k)
        return run
    return deco'''}
    if kind.lower() not in K:
        raise Bad("kind is " + ", ".join(K))
    return K[kind.lower()]


@cap("Python or JavaScript code to call an API, with a timeout, retry and error check.", pyok("raise_for_status"), url="https://api.example.com/x", method="POST", language="python")
def make_api_client(url: str, method: str = "GET", language: str = "python"):
    m = method.upper()
    if m not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise Bad("method is GET, POST, PUT, PATCH or DELETE")
    b = m in ("POST", "PUT", "PATCH")
    if language.lower().startswith("j") or language.lower().startswith("t"):
        return f'const res = await fetch({json.dumps(url)}, {{\n  method: "{m}",\n  signal: AbortSignal.timeout(15000),\n  headers: {{ Authorization: `Bearer ${{process.env.API_KEY}}`' + (', "Content-Type": "application/json"' if b else "") + " },\n" + ("  body: JSON.stringify({}),\n" if b else "") + "});\nif (!res.ok) throw new Error(`HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);\nconst data = await res.json();"
    return f'import os\n\nimport httpx\n\nwith httpx.Client(timeout=15, transport=httpx.HTTPTransport(retries=2)) as http:\n    r = http.request("{m}", {json.dumps(url)}, headers={{"Authorization": f"Bearer {{os.environ[\'API_KEY\']}}"}}' + (", json={}" if b else "") + ")\n    r.raise_for_status()\n    data = r.json()\nprint(data)"


@cap("Discord or Telegram bot starter in Python; the token stays in an environment variable.", pyok("BOT_TOKEN"), kind="telegram")
def make_chat_bot(kind: str = "discord"):
    if kind == "telegram":
        return '''import os

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Hello! Send me something.")


async def reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"You said: {update.message.text}")


app = Application.builder().token(os.environ["BOT_TOKEN"]).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, reply))
app.run_polling()      # pip install python-telegram-bot'''
    if kind == "discord":
        return '''import os

import discord
from discord import app_commands

client = discord.Client(intents=discord.Intents.default())
tree = app_commands.CommandTree(client)


@tree.command(description="Say hello")
async def hello(where: discord.Interaction):
    await where.response.send_message(f"Hello {where.user.display_name}!", ephemeral=True)


@client.event
async def on_ready():
    await tree.sync()
    print(f"signed in as {client.user}")


client.run(os.environ["BOT_TOKEN"])      # pip install discord.py'''
    raise Bad("kind is discord or telegram")


@cap("Turn a list of values into an enum in Python, TypeScript or SQL.", pyok("IN_PROGRESS"), name="status", values="todo, in progress, done", language="python")
def make_enum(name: str, values: str, language: str = "python"):
    v = [(ident(x).upper(), ident(x)) for x in items(values)]
    n = pascal(name)
    if language.lower().startswith("t"):
        return f"export const {n} = {{\n" + "\n".join(f'  {pascal(b)}: "{b}",' for _, b in v) + f"\n}} as const;\nexport type {n} = (typeof {n})[keyof typeof {n}];"
    if language.lower() == "sql":
        return f"CREATE TYPE {ident(name)} AS ENUM (" + ", ".join(f"'{b}'" for _, b in v) + ");"
    return f"from enum import StrEnum\n\n\nclass {n}(StrEnum):\n" + "\n".join(f'    {a} = "{b}"' for a, b in v)


@cap("State machine in Python from 'from -> to' lines; wrong moves are refused.", pyok("ALLOWED"), name="order", moves="new -> paid\npaid -> sent")
def make_state_machine(name: str, moves: str):
    g = {}
    for ln in items(moves):
        a, s, b = ln.partition("->")
        if not s or not b.strip():
            raise Bad(f"write each move as 'from -> to', not {ln!r}")
        g.setdefault(ident(a), []).append(ident(b))
        g.setdefault(ident(b), [])
    first = next(iter(g))
    return "ALLOWED = {\n" + "\n".join(f"    {k!r}: {v!r}," for k, v in g.items()) + f"\n}}\n\n\nclass {pascal(name)}:\n    def __init__(self, state={first!r}):\n        self.state = state\n\n    def move(self, to):\n        if to not in ALLOWED[self.state]:\n            raise ValueError(f\"cannot go from {{self.state}} to {{to}}; allowed: {{ALLOWED[self.state]}}\")\n        self.state = to"


@cap("SVG icon or shape as code: star, heart, arrow, check, cross, menu, search, badge or spinner.", "<svg", kind="star")
def make_svg(kind: str, size_px: int = 24, colour: str = "currentColor"):
    import math
    pts = " ".join(f"{12 + r * math.sin(i * math.pi / 5):.2f},{12 - r * math.cos(i * math.pi / 5):.2f}" for i in range(10) for r in [10 if i % 2 == 0 else 4.2])
    st = 'fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
    S = {"star": f'<polygon points="{pts}" fill="{{c}}"/>', "heart": '<path d="M12 21C5 15 2 11.5 2 8a5 5 0 0 1 10-1.500A5 5 0 0 1 22 8c0 3.500-3 7-10 13z" fill="{c}"/>', "arrow": f'<path d="M5 12h14M13 6l6 6-6 6" {st}/>', "check": f'<path d="M4 12l6 6L20 6" {st}/>',
         "cross": f'<path d="M6 6l12 12M18 6L6 18" {st}/>', "menu": f'<path d="M4 6h16M4 12h16M4 18h16" {st}/>', "search": f'<path d="M10 4a6 6 0 1 0 0 12a6 6 0 0 0 0-12M15 15l6 6" {st}/>', "badge": '<circle cx="12" cy="12" r="10" fill="{c}"/>',
         "spinner": f'<path d="M12 3a9 9 0 1 0 9 9" {st}><animateTransform attributeName="transform" type="rotate" from="0 12 12" to="360 12 12" dur="1s" repeatCount="indefinite"/></path>'}
    if kind.lower() not in S:
        raise Bad("kind is " + ", ".join(S))
    from html import escape
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size_px}" height="{size_px}" viewBox="0 0 24 24">{S[kind.lower()].replace("{c}", escape(colour, True))}</svg>'


@cap("Ordered checklist for launching a project: website, app, api or extension.", "backup", kind="api")
def launch_checklist(kind: str = "website"):
    base = ["works in a private window on a fresh account", "errors are logged and you get told", "secrets are in environment variables, not in the code", "there is a backup and you have restored it once", "there is a way to go back to the last version"]
    K = {"website": ["loads in under 3 seconds on a phone", "title, description and share picture on every page", "sitemap and robots.txt", "404 page", "works with the keyboard alone", "privacy page", "domain and HTTPS renew themselves"],
         "app": ["tested on the oldest system you support", "works offline or says why not", "store screenshots and description", "asks for permissions only when needed", "crash reports", "privacy page link"],
         "api": ["rate limit", "every input is checked", "right status codes", "documentation with a copyable example", "version in the path", "health check address"],
         "extension": ["asks for the fewest permissions", "works after a browser restart", "store screenshots", "privacy statement", "tested on a slow page"]}
    if kind not in K:
        raise Bad("kind is " + ", ".join(K))
    return "\n".join(f"[ ] {x}" for x in K[kind] + base)
