"""For building software: decoding, checking, converting, explaining."""
import base64
import hashlib
import hmac
import ipaddress
import json
import re
import struct
import textwrap
import time
import urllib.parse
from collections import Counter

from .core import Bad, cap, group, items, lines, num, nums

group("developer")


def J(t):
    try:
        return json.loads(t)
    except json.JSONDecodeError as e:
        l = lines(t)
        raise Bad(f"not valid JSON: {e.msg} at line {e.lineno}, column {e.colno}\n  {l[e.lineno - 1][:100] if l else ''}\n  {' ' * min(e.colno - 1, 99)}^") from None


dump = lambda v: json.dumps(v, indent=2, ensure_ascii=False)


@cap("Look inside a JWT: header, claims, and whether it has expired. Does not verify the signature.", "expired", token="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwiZXhwIjoxfQ.x")
def decode_jwt(token: str):
    p = token.strip().removeprefix("Bearer ").split(".")
    if len(p) != 3:
        raise Bad("a JWT has three parts separated by dots")
    h, c = (J(base64.urlsafe_b64decode(x + "=" * (-len(x) % 4)).decode("utf-8", "replace")) for x in p[:2])
    o = [f"header {json.dumps(h)}", dump(c)]
    if "exp" in c:
        d = c["exp"] - time.time()
        o.append(f"{'expired' if d < 0 else 'expires in'} {num(round(abs(d) / 3600, 1))} hours{' ago' if d < 0 else ''}")
    if str(h.get("alg", "")).lower() == "none":
        o.append("WARNING: alg is none, so anybody could have made this")
    return "\n".join(o)


@cap("Compare two version numbers the semver way.", "1.10.0 is newer", first="1.9.3", second="1.10.0")
def compare_versions(first: str, second: str):
    def k(v):
        m = re.match(r"v?(\d+(?:\.\d+)*)(?:-([\w.-]+))?", v.strip())
        if not m:
            raise Bad(f"{v!r} is not a version")
        n = [int(x) for x in m[1].split(".")]
        return n + [0] * (4 - len(n)), m[2] is None, [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in (m[2] or "").split(".")]
    a, b = k(first), k(second)
    return "they are the same" if a == b else f"{first if a > b else second} is newer"


@cap("The next major, minor and patch version.", "minor 1.3.0", version="1.2.3")
def bump_version(version: str):
    a, b, c = (int(x) for x in re.findall(r"\d+", version)[:3])
    return f"patch {a}.{b}.{c + 1} (fixes only)\nminor {a}.{b + 1}.0 (new features, nothing broken)\nmajor {a + 1}.0.0 (something incompatible)"


@cap("Whether a version satisfies a range such as ^1.2.0, ~1.2 or >=1.0 <2.", "yes", version="1.4.0", range="^1.2.0")
def version_in_range(version: str, range: str):
    t = lambda v: tuple((*map(int, re.findall(r"\d+", v)[:3]), 0, 0, 0)[:3])
    v, ok = t(version), True
    for p in range.replace(",", " ").split():
        m = re.match(r"(\^|~|>=|<=|>|<|==?)?\s*v?([\d.]+)", p)
        if not m:
            raise Bad(f"I cannot read {p!r}")
        a = t(m[2])
        n = m[2].count(".")
        up = {"^": (a[0] + 1, 0, 0) if a[0] else (0, a[1] + 1, 0) if a[1] else (0, 0, a[2] + 1), "~": (a[0], a[1] + 1, 0) if n else (a[0] + 1, 0, 0)}.get(m[1])
        ok &= a <= v < up if up else {">=": v >= a, "<=": v <= a, ">": v > a, "<": v < a}.get(m[1], v == a)
    return "yes" if ok else "no"


@cap("Everything about a subnet: range, mask, broadcast, hosts.", "254 usable", cidr="192.168.1.0/24")
def subnet_info(cidr: str):
    n = ipaddress.ip_network(cidr, strict=False)
    k = n.num_addresses
    u = k - 2 if n.version == 4 and n.prefixlen < 31 else k
    return f"network {n.network_address}, mask {n.netmask}, broadcast {n.broadcast_address}\nhosts {n[1] if k > 2 else n[0]} to {n[-2] if k > 2 else n[-1]}, {num(u)} usable\n{'private' if n.is_private else 'public'}"


@cap("Whether an IP address is inside a network.", "yes", ip="10.0.3.4", cidr="10.0.0.0/16")
def ip_in_subnet(ip: str, cidr: str):
    return "yes" if ipaddress.ip_address(ip) in ipaddress.ip_network(cidr, strict=False) else "no"


@cap("What kind of IP address this is, and the same address in other forms.", "private", ip="192.168.1.1")
def ip_info(ip: str):
    a = ipaddress.ip_address(ip)
    k = [n for n in ("is_loopback", "is_private", "is_multicast", "is_link_local", "is_global") if getattr(a, n)]
    return f"IPv{a.version}, {', '.join(x[3:].replace('_', ' ') for x in k)}\ndecimal {int(a)}, hex {int(a):x}\nreverse {a.reverse_pointer}"


@cap("Split a network into equal smaller ones.", "10.0.0.128/25", cidr="10.0.0.0/24", parts=2)
def split_subnet(cidr: str, parts: int):
    n = ipaddress.ip_network(cidr, strict=False)
    d = (parts - 1).bit_length()
    if d > 10:
        raise Bad("that is too many parts")
    return [str(x) for x in n.subnets(prefixlen_diff=d)]


@cap("Unix permissions between 755 and rwxr-xr-x, with what they allow.", "rwxr-xr-x", mode="755")
def chmod_convert(mode: str):
    m = mode.strip()
    if re.fullmatch(r"[0-7]{3,4}", m):
        d = m[-3:]
        s = "".join("".join(c if int(x) >> b & 1 else "-" for c, b in zip("rwx", (2, 1, 0))) for x in d)
    else:
        s = m[-9:]
        if not re.fullmatch(r"([r-][w-][x-]){3}", s):
            raise Bad("give 755 or rwxr-xr-x")
        d = "".join(str(sum(4 >> i for i, c in enumerate(s[k:k + 3]) if c != "-")) for k in (0, 3, 6))
    w = lambda x: ", ".join(n for n, c in (("read", "r"), ("write", "w"), ("run", "x")) if c in x) or "nothing"
    return f"{d} = {s}\nowner: {w(s[:3])}\ngroup: {w(s[3:6])}\neveryone: {w(s[6:])}" + ("\nWARNING: anybody on the machine can change it" if s[7] == "w" else "")


@cap("Break a user-agent string into browser, system and device.", "Chrome 120 on Windows", agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36")
def parse_user_agent(agent: str):
    b = next((f"{n} {m[1]}" for n, p in (("Edge", r"Edg/(\d+)"), ("Opera", r"OPR/(\d+)"), ("Samsung Internet", r"SamsungBrowser/(\d+)"), ("Firefox", r"Firefox/(\d+)"), ("Chrome", r"Chrom(?:e|ium)/(\d+)"), ("Safari", r"Version/(\d+).*Safari"), ("curl", r"curl/(\d+)")) if (m := re.search(p, agent))), "unknown browser")
    o = next((n for n, p in (("iOS", r"iPhone|iPad"), ("Android", "Android"), ("Windows", "Windows"), ("macOS", "Mac OS X"), ("Linux", "Linux")) if re.search(p, agent)), "unknown system")
    bot = re.search(r"bot|crawl|spider|slurp|headless", agent, re.I)
    return f"{b} on {o}, {'tablet' if 'iPad' in agent else 'phone' if re.search('Mobile|iPhone', agent) else 'computer'}{' - looks like a bot' if bot else ''}"


@cap("A curl command as Python httpx code.", 'httpx.post("https://x.com"', command="curl -X POST https://x.com -H 'A: b' -d '{\"q\":1}'")
def curl_to_python(command: str):
    import shlex
    a = shlex.split(command.replace("\\\n", " ").replace("^\n", " "))
    m, u, h, d, i = None, "", {}, None, 1
    while i < len(a):
        x = a[i]
        if x in ("-X", "--request"):
            i += 1
            m = a[i]
        elif x in ("-H", "--header"):
            i += 1
            k, _, v = a[i].partition(":")
            h[k.strip()] = v.strip()
        elif x in ("-d", "--data", "--data-raw", "--data-binary", "--json"):
            i += 1
            d = a[i]
        elif x in ("-u", "--user"):
            i += 1
            h["Authorization"] = "Basic " + base64.b64encode(a[i].encode()).decode()
        elif not x.startswith("-"):
            u = x
        i += 1
    o = ["import httpx", "", f"r = httpx.{(m or ('POST' if d else 'GET')).lower()}({json.dumps(u)}"]
    if h:
        o[-1] += f",\n    headers={json.dumps(h, indent=4)}"
    if d:
        try:
            o[-1] += f",\n    json={json.loads(d)!r}"
        except json.JSONDecodeError:
            o[-1] += f",\n    data={d!r}"
    return "\n".join(o) + ")\nr.raise_for_status()\nprint(r.text)"


@cap("Sort a JSON document's keys so two can be compared.", '"a": 1,\n  "b"', text='{"b":2,"a":1}')
def json_sort_keys(text: str):
    return json.dumps(J(text), indent=2, sort_keys=True, ensure_ascii=False)


@cap("JSON on one line with no spare spaces.", '{"a":1,"b":[1,2]}', text='{ "a": 1, "b": [1, 2] }')
def json_minify(text: str):
    return json.dumps(J(text), separators=(",", ":"), ensure_ascii=False)


@cap("Repair nearly-JSON: single quotes, trailing commas, comments, bare keys, Python words.", '"a": 1', text="{a: 1, 'b': True, /* x */ }")
def json_repair(text: str):
    t = re.sub(r"/\*.*?\*/|(?<![:\"'])//[^\n]*", "", text, flags=re.S)
    t = re.sub(r"'((?:[^'\\]|\\.)*)'", lambda m: json.dumps(m[1].replace("\\'", "'")), t)
    t = re.sub(r"([{,]\s*)([A-Za-z_$][\w$-]*)\s*:", r'\1"\2":', t)
    for a, b in (("True", "true"), ("False", "false"), ("None", "null"), ("undefined", "null"), ("NaN", "null")):
        t = re.sub(rf"\b{a}\b(?=\s*[,}}\]])", b, t)
    t = re.sub(r",(\s*[}\]])", r"\1", t)
    t += "]" * max(0, t.count("[") - t.count("]")) + "}" * max(0, t.count("{") - t.count("}"))
    return dump(J(t))


@cap("Nested JSON as flat paths.", "a.b[0] = 1", text='{"a":{"b":[1]}}')
def json_flatten(text: str):
    o = []

    def f(v, p):
        if isinstance(v, dict) and v:
            for k, x in v.items():
                f(x, f"{p}.{k}" if p else k)
        elif isinstance(v, list) and v:
            for i, x in enumerate(v):
                f(x, f"{p}[{i}]")
        else:
            o.append(f"{p} = {json.dumps(v, ensure_ascii=False)}")
    f(J(text), "")
    return "\n".join(o[:2000])


@cap("The shape of a JSON document: every key, its type, how often it is there.", "users[].age  number", text='{"users":[{"name":"a","age":1},{"name":"b"}]}')
def json_structure(text: str):
    c, T = Counter(), {}
    nm = {str: "string", bool: "true/false", int: "number", float: "number", type(None): "null", list: "list", dict: "object"}

    def f(v, p):
        c[p] += 1
        T.setdefault(p, set()).add(nm[type(v)])
        for k, x in (v.items() if isinstance(v, dict) else ()):
            f(x, f"{p}.{k}" if p else k)
        for x in v if isinstance(v, list) else ():
            f(x, p + "[]")
    f(J(text), "")
    return "\n".join(f"{p or '(top)'}  {' or '.join(sorted(T[p]))}" + (f"  x{n}" if n > 1 else "") for p, n in c.items())


@cap("A JSON Schema worked out from an example.", '"required"', text='{"name":"a","age":3}')
def json_to_schema(text: str):
    def f(v):
        if isinstance(v, dict):
            return {"type": "object", "properties": {k: f(x) for k, x in v.items()}, "required": list(v)}
        if isinstance(v, list):
            return {"type": "array", "items": f(v[0]) if v else {}}
        return {"type": {str: "string", bool: "boolean", int: "integer", float: "number"}.get(type(v), "null")}
    return dump(f(J(text)))


@cap("TypeScript interfaces from example JSON.", "name: string;", text='{"name":"a","tags":["x"],"o":{"n":1}}')
def json_to_typescript(text: str, name: str = "Root"):
    o = []

    def f(v, n):
        if isinstance(v, dict):
            b = [f"  {k if re.fullmatch(r'[A-Za-z_$][\w$]*', k) else json.dumps(k)}: {f(x, k[:1].upper() + k[1:])};" for k, x in v.items()]
            o.append(f"interface {n} {{\n" + "\n".join(b) + "\n}")
            return n
        if isinstance(v, list):
            return (f(v[0], n.rstrip("s")) if v else "unknown") + "[]"
        return {str: "string", bool: "boolean", int: "number", float: "number"}.get(type(v), "null")
    f(J(text), name)
    return "\n\n".join(reversed(o))


@cap("Python dataclasses from example JSON.", "name: str", text='{"name":"a","age":3}')
def json_to_dataclass(text: str, name: str = "Root"):
    o = []

    def f(v, n):
        if isinstance(v, dict):
            b = [f"    {re.sub(r'\W', '_', k)}: {f(x, re.sub(r'\W', '', k.title()))}" for k, x in v.items()] or ["    pass"]
            o.append(f"@dataclass\nclass {n}:\n" + "\n".join(b))
            return n
        if isinstance(v, list):
            return f"list[{f(v[0], n.rstrip('s')) if v else 'object'}]"
        return {str: "str", bool: "bool", int: "int", float: "float"}.get(type(v), "object | None")
    f(J(text), name)
    return "from dataclasses import dataclass\n\n\n" + "\n\n\n".join(o)


@cap("YAML to JSON.", '"a": 1', text="a: 1\nb: [x, y]")
def yaml_to_json(text: str):
    import yaml
    try:
        return json.dumps(yaml.safe_load(text), indent=2, ensure_ascii=False, default=str)
    except yaml.YAMLError as e:
        raise Bad(f"not valid YAML: {e}") from None


@cap("JSON to YAML.", "a: 1", text='{"a":1,"b":["x"]}')
def json_to_yaml(text: str):
    import yaml
    return yaml.safe_dump(J(text), sort_keys=False, allow_unicode=True)


@cap("TOML to JSON.", '"name": "jan"', text='[project]\nname = "jan"')
def toml_to_json(text: str):
    import tomllib
    try:
        return json.dumps(tomllib.loads(text), indent=2, default=str)
    except tomllib.TOMLDecodeError as e:
        raise Bad(f"not valid TOML: {e}") from None


@cap("XML to JSON.", '"id": "1"', text='<a id="1"><b>x</b></a>')
def xml_to_json(text: str):
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise Bad("XML with a DOCTYPE is refused: entities can be used to exhaust memory")
    import xml.etree.ElementTree as E

    def f(e):
        d = dict(e.attrib)
        for c in e:
            v = f(c)
            t = c.tag.split("}")[-1]
            d[t] = (d[t] if isinstance(d[t], list) else [d[t]]) + [v] if t in d else v
        s = (e.text or "").strip()
        return ({**d, "text": s} if s else d) if d else s
    try:
        r = E.fromstring(text)
    except E.ParseError as x:
        raise Bad(f"not valid XML: {x}") from None
    return dump({r.tag: f(r)})


@cap("Settings from an .ini file as JSON.", '"port": "80"', text="[web]\nport=80")
def ini_to_json(text: str):
    import configparser
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text if text.lstrip().startswith("[") else "[default]\n" + text)
    return dump({s: dict(c[s]) for s in c.sections()})


@cap("Compare two .env files by key only, never showing values.", "missing from the second: B", first="A=1\nB=2", second="A=9")
def compare_env(first: str, second: str):
    k = lambda t: {m[1] for l in lines(t) if (m := re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)\s*=", l))}
    a, b = k(first), k(second)
    return f"missing from the second: {', '.join(sorted(a - b)) or 'nothing'}\nmissing from the first: {', '.join(sorted(b - a)) or 'nothing'}"


@cap("A safe .env.example with the values taken out.", "API_KEY=", text="API_KEY=abc\nPORT=80 # web")
def env_example(text: str):
    return "\n".join(re.sub(r"^(\s*(?:export\s+)?\w+\s*=).*?(\s+#.*)?$", lambda m: m[1] + (m[2] or ""), l) for l in lines(text))


@cap("Tidy an SQL query so it can be read.", "SELECT a\nFROM t\nWHERE", sql="select a from t where b=1 and c=2 order by a")
def format_sql(sql: str):
    keep = []
    s = re.sub(r"'(?:[^']|'')*'", lambda m: keep.append(m[0]) or f"\0{len(keep) - 1}\0", " ".join(sql.split()))
    for k in "select from where group by order by having limit offset union all union insert into values update set delete from left join right join inner join full join cross join join on and or as distinct in not null is like between case when then else end asc desc with create table count sum avg min max".split(" ") and ["left join", "right join", "inner join", "full join", "cross join", "group by", "order by", "union all", "insert into", "delete from", "select", "from", "where", "having", "limit", "offset", "union", "values", "update", "set", "join", "on", "and", "or", "as", "distinct", "in", "not", "null", "is", "like", "between", "case", "when", "then", "else", "end", "asc", "desc", "with"]:
        s = re.sub(rf"\b{k}\b", k.upper(), s, flags=re.I)
    s = re.sub(r" (FROM|WHERE|GROUP BY|ORDER BY|HAVING|LIMIT|UNION ALL|UNION|VALUES|SET|(?:LEFT |RIGHT |INNER |FULL |CROSS )?JOIN)\b", r"\n\1", s)
    s = re.sub(r" (AND|OR)\b", r"\n  \1", s)
    return re.sub("\0(\\d+)\0", lambda m: keep[int(m[1])], s)


@cap("Danger signs in SQL: no WHERE, SELECT *, leading wildcards, glued-in values.", "no WHERE", sql="DELETE FROM users")
def check_sql(sql: str):
    s, o = " ".join(sql.split()), []
    if re.search(r"\b(delete from|update)\b", s, re.I) and not re.search(r"\bwhere\b", s, re.I):
        o.append("no WHERE: this changes every row")
    if re.search(r"select \*", s, re.I):
        o.append("SELECT * fetches columns you may not need and breaks when they change")
    if re.search(r"like '%", s, re.I):
        o.append("LIKE '%...' cannot use an index")
    if re.search(r"['\"]\s*\+|\{\w+\}|%s?'|\$\{", s):
        o.append("values look glued into the text: use parameters, or it can be injected")
    if re.search(r"\bdrop (table|database)|truncate\b", s, re.I):
        o.append("this destroys data outright")
    if re.search(r"\bfrom\s+\w+\s*,\s*\w+", s, re.I) and not re.search(r"\bwhere\b", s, re.I):
        o.append("two tables with no join condition: every row pairs with every other")
    if re.search(r"= null|<> null|!= null", s, re.I):
        o.append("= NULL is never true; use IS NULL")
    return o or "nothing obviously wrong"


@cap("CREATE TABLE and INSERT statements from CSV.", "CREATE TABLE people", csv="name,age\nAda,36", table="people")
def csv_to_sql(csv: str, table: str = "data"):
    import csv as C
    r = list(C.reader(csv.strip().splitlines()))
    h = [re.sub(r"\W+", "_", x.strip().lower()).strip("_") or f"c{i}" for i, x in enumerate(r[0])]
    ty = []
    for i in range(len(h)):
        v = [x[i] for x in r[1:] if i < len(x) and x[i] != ""]
        ty.append("INTEGER" if v and all(re.fullmatch(r"-?\d+", x) for x in v) else "REAL" if v and all(re.fullmatch(r"-?\d*\.?\d+", x) for x in v) else "TEXT")
    q = lambda x, t: "NULL" if x == "" else x if t != "TEXT" else "'" + x.replace("'", "''") + "'"
    return f"CREATE TABLE {table} ({', '.join(f'{a} {b}' for a, b in zip(h, ty))});\n" + "\n".join(f"INSERT INTO {table} VALUES ({', '.join(q(x, t) for x, t in zip(row, ty))});" for row in r[1:501])


@cap("Run an SQL query over CSV text. The table is called t.", "Bo", csv="name,age\nAda,36\nBo,20", query="select name from t where age < 30")
def query_csv(csv: str, query: str):
    import sqlite3
    if not re.match(r"\s*(select|with)\b", query, re.I):
        raise Bad("only SELECT queries")
    d = sqlite3.connect(":memory:")
    d.executescript(csv_to_sql(csv, "t"))
    try:
        c = d.execute(query)
        rows = c.fetchmany(200)
    except sqlite3.Error as e:
        raise Bad(f"{e}. Columns: {', '.join(x[1] for x in d.execute('pragma table_info(t)'))}") from None
    return " | ".join(x[0] for x in c.description) + "\n" + "\n".join(" | ".join(map(str, r)) for r in rows)


@cap("A name in every programming style.", "myVariableName", text="my variable name")
def name_styles(text: str):
    w = [x.lower() for x in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)]
    return {"snake": "_".join(w), "camel": w[0] + "".join(x.title() for x in w[1:]), "pascal": "".join(x.title() for x in w), "kebab": "-".join(w), "constant": "_".join(w).upper(), "dot": ".".join(w)}


@cap("Explain a regular expression piece by piece.", "one or more", pattern=r"^\d+-[a-z]*$")
def explain_regex(pattern: str):
    try:
        re.compile(pattern)
    except re.error as e:
        raise Bad(f"that pattern is broken: {e}") from None
    T = {"^": "start of the text", "$": "end of the text", r"\d": "a digit", r"\D": "not a digit", r"\w": "a letter, digit or _", r"\W": "not a letter, digit or _", r"\s": "a space of any kind", r"\S": "not a space", r"\b": "edge of a word", ".": "any character", "|": "OR", ")": "end of group"}
    Q = {"*": "any number of times", "+": "one or more times", "?": "optional", "*?": "any number, as few as possible", "+?": "one or more, as few as possible", "??": "optional, preferably not"}
    o = []
    for t in re.findall(r"\\.|\[\^?\]?[^\]]*\]|\(\?(?:P?<\w+>|<?[=!:])|\(|\)|\{\d*,?\d*\}\??|[*+?]\??|[\^$.|]|[^\\\[\](){}*+?^$.|]+", pattern):
        e = T.get(t) or (f"^ {Q[t]}" if t in Q and o else None)
        if not e:
            e = f"one character that is {'not ' if t[1:2] == '^' else ''}in {t}" if t[0] == "[" else f"^ repeated {t}" if t[0] == "{" else {"(?:": "group, not captured", "(?=": "only if followed by", "(?!": "only if NOT followed by", "(?<=": "only if preceded by", "(?<!": "only if NOT preceded by", "(": "capture group"}.get(t) or (f"group named {t.strip('(?P<>')}" if t.startswith("(?") else f"the text {t.lstrip(chr(92))!r}")
        o.append(f"{t:<12} {e}")
    return "\n".join(o)


@cap("A regular expression that matches the examples you give.", r"\d{3}-\d{4}", examples="555-1234, 123-9876")
def regex_from_examples(examples: str):
    v = items(examples)
    f = lambda s: re.findall(r"\d+|[a-z]+|[A-Z]+|\s+|[^\w\s]|_", s)
    k = lambda t: r"\d" if t[0].isdigit() else "[a-z]" if t[0].islower() else "[A-Z]" if t[0].isupper() else r"\s" if t[0].isspace() else re.escape(t[0])
    p = [f(x) for x in v]
    if len({tuple(k(t) for t in x) for x in p}) != 1:
        return "|".join(re.escape(x) for x in v) + "\n(they have no common shape, so this only lists them)"
    o = ""
    for c in zip(*p):
        n = sorted({len(t) for t in c})
        o += k(c[0]) if len(set(c)) > 1 or c[0].isalnum() and len(v) == 1 or c[0].isspace() or not c[0].isalnum() else re.escape(c[0])
        if len(set(c)) > 1 or (len(v) == 1 and c[0].isalnum()):
            o += "" if n == [1] else f"{{{n[0]}}}" if len(n) == 1 else f"{{{n[0]},{n[-1]}}}"
    return o.replace(r"\-", "-")


@cap("Contrast between two colours and whether text will be readable (WCAG).", "21", foreground="#000", background="#fff")
def colour_contrast(foreground: str, background: str):
    def l(h):
        h = h.lstrip("#")
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
            raise Bad("give colours like #1a2b3c")
        r = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055)**2.4 for c in r]
        return .2126 * r[0] + .7152 * r[1] + .0722 * r[2]
    a, b = sorted((l(foreground), l(background)), reverse=True)
    c = (a + .05) / (b + .05)
    return f"{c:.2f}:1 - body text {'passes AAA' if c >= 7 else 'passes AA' if c >= 4.5 else 'FAILS (needs 4.5)'}, large text {'passes' if c >= 3 else 'FAILS (needs 3)'}"


@cap("A colour scheme from one colour: opposite, neighbours, triad, tints and shades.", "opposite", colour="#3366cc")
def colour_scheme(colour: str):
    import colorsys
    h = colour.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise Bad("give a colour like #3366cc")
    H, L, S = colorsys.rgb_to_hls(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    x = lambda a, b=L: "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb((H + a / 360) % 1, max(0, min(1, b)), S))
    return {"opposite": x(180), "neighbours": f"{x(-30)} {x(30)}", "triad": f"{x(120)} {x(240)}", "four": f"{x(90)} {x(180)} {x(270)}", "lighter": " ".join(x(0, L + (1 - L) * k) for k in (.25, .5, .75, .9)), "darker": " ".join(x(0, L * k) for k in (.8, .6, .4, .2))}


@cap("CSS for a gradient between colours.", "linear-gradient(90deg, #f00, #00f)", colours="#f00, #00f", angle=90)
def css_gradient(colours: str, angle: int = 135):
    return f"background: linear-gradient({angle}deg, {', '.join(items(colours))});"


@cap("CSS clamp() so a size grows smoothly between two screen widths.", "clamp(1rem", small=16, large=24, from_width=320, to_width=1280)
def css_fluid_size(small: float, large: float, from_width: float = 320, to_width: float = 1280):
    s = (large - small) / (to_width - from_width)
    b = small - s * from_width
    return f"font-size: clamp({small / 16:g}rem, {b / 16:.4g}rem + {s * 100:.4g}vw, {large / 16:g}rem);"


@cap("px to rem, or rem to px.", "1.5rem", value="24px")
def px_rem(value: str, root: float = 16):
    v = nums(value)[0]
    return f"{v * root:g}px" if "rem" in value else f"{v / root:g}rem"


@cap("Shrink CSS.", "a{color:red}", css="a { color : red ; } /* x */")
def minify_css(css: str):
    s = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return re.sub(r"\s*([{};,>])\s*", r"\1", re.sub(r"\s*:\s*(?=[^{}]*[;}])", ":", " ".join(s.split()))).replace(";}", "}").strip()


@cap("Indent HTML so it can be read.", "  <p>", html="<div><p>Hi</p></div>")
def format_html(html: str):
    o, d = [], 0
    v = "area base br col embed hr img input link meta source track wbr".split()
    for t in re.findall(r"<!--.*?-->|<(?:script|style)[^>]*>.*?</(?:script|style)>|<[^>]+>|[^<]+", html, re.S | re.I):
        s = t.strip()
        if not s:
            continue
        m = re.match(r"<(/?)([\w-]+)", s)
        if m and m[1]:
            d = max(0, d - 1)
        o.append("  " * d + s)
        if m and not m[1] and not s.endswith("/>") and m[2].lower() not in v + ["script", "style"]:
            d += 1
    return "\n".join(o)


@cap("Tags in HTML that are never closed, or closed twice.", "<b>", html="<div><b>Hi</div>")
def check_html(html: str):
    v = set("area base br col embed hr img input link meta source track wbr".split())
    s, o = [], []
    h = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", html, flags=re.S | re.I)
    for m in re.finditer(r"<(/?)([a-zA-Z][\w-]*)[^>]*?(/?)>", h):
        n, ln = m[2].lower(), h.count("\n", 0, m.start()) + 1
        if n in v or m[3]:
            continue
        if not m[1]:
            s.append((n, ln))
        elif any(x == n for x, _ in s):
            while s[-1][0] != n:
                x, l = s.pop()
                o.append(f"<{x}> opened on line {l} is never closed")
            s.pop()
        else:
            o.append(f"</{n}> on line {ln} closes nothing")
    o += [f"<{x}> opened on line {l} is never closed" for x, l in s]
    if re.search(r"<img(?![^>]*\balt=)[^>]*>", html, re.I):
        o.append("an image has no alt text")
    ids = Counter(re.findall(r"\bid=[\"']([^\"']+)", html))
    return o + [f"id '{k}' is used {n} times" for k, n in ids.items() if n > 1] or "every tag is closed"


@cap("HTML to markdown.", "# Hi", html="<h1>Hi</h1><p>A <b>bold</b> <a href='u'>link</a></p>")
def html_to_markdown(html: str):
    import html as H
    s = re.sub(r"(?is)<(script|style|head)\b.*?</\1>|<!--.*?-->", "", html)
    s = re.sub(r"(?is)<h([1-6])[^>]*>(.*?)</h\1>", lambda m: f"\n\n{'#' * int(m[1])} {m[2].strip()}\n\n", s)
    for p, r in ((r"<(b|strong)\b[^>]*>(.*?)</\1>", r"**\2**"), (r"<(i|em)\b[^>]*>(.*?)</\1>", r"*\2*"), (r"<pre[^>]*>(?:<code[^>]*>)?(.*?)(?:</code>)?</pre>", r"\n```\n\1\n```\n"), (r"<code[^>]*>(.*?)</code>", r"`\1`"), (r"<img[^>]*?alt=[\"']([^\"']*)[\"'][^>]*?src=[\"']([^\"']+)[^>]*>", r"![\1](\2)"), (r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", r"[\2](\1)"), (r"<li[^>]*>\s*(.*?)\s*</li>", r"\n- \1"), (r"<br\s*/?>", "\n"), (r"<hr\s*/?>", "\n\n---\n\n"), (r"</?(p|div|ul|ol|section|article|table|tr|blockquote)\b[^>]*>", "\n\n")):
        s = re.sub(r"(?is)" + p, r, s)
    return re.sub(r"\n{3,}", "\n\n", H.unescape(re.sub(r"<[^>]+>", "", s))).strip()


@cap("Commit messages checked against the conventional style.", "good", message="fix(auth): stop expired tokens being accepted")
def check_commit_message(message: str):
    l = lines(message.strip())
    o = []
    m = re.match(r"(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([\w./-]+\))?!?: (.+)", l[0])
    if not m:
        o.append("start with a type: feat, fix, docs, refactor, test, chore ...")
    sub = m[3] if m else l[0]
    if len(l[0]) > 72:
        o.append(f"the first line is {len(l[0])} characters; keep it under 72")
    if sub.endswith("."):
        o.append("no full stop on the first line")
    if re.match(r"(added|fixed|changed|updated|removed|adds|fixes|updates)\b", sub, re.I):
        o.append("say what it does, not what you did: 'add', 'fix'")
    if len(l) > 1 and l[1].strip():
        o.append("leave the second line blank")
    if re.fullmatch(r"(update|fix|changes|wip|stuff|misc)s?", sub.strip(), re.I):
        o.append("that says nothing about what changed")
    return o or "good"


@cap("A summary of a diff or patch: files, lines added and removed.", "a.py: +1 -1", diff="--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x\n+y")
def summarise_diff(diff: str):
    c, f = {}, None
    for l in lines(diff):
        if l.startswith("+++ "):
            f = re.sub(r"^[ab]/", "", l[4:].split("\t")[0])
            c[f] = [0, 0]
        elif f and l.startswith("+"):
            c[f][0] += 1
        elif f and l.startswith("-") and not l.startswith("---"):
            c[f][1] += 1
    return "\n".join(f"{n}: +{a} -{b}" for n, (a, b) in sorted(c.items(), key=lambda t: -sum(t[1]))) + f"\n{len(c)} files, +{sum(x[0] for x in c.values())} -{sum(x[1] for x in c.values())}" if c else "that is not a diff"


@cap("The part of a Python traceback that matters: the error, where, and what it usually means.", "line 3", traceback='Traceback (most recent call last):\n  File "a.py", line 3, in f\n    x["k"]\nKeyError: \'k\'')
def read_traceback(traceback: str):
    f = re.findall(r'File "([^"]+)", line (\d+), in (\S+)\n\s+(.*)', traceback)
    e = re.findall(r"^(\w[\w.]*(?:Error|Exception|Interrupt|Exit|Warning)\b.*)$", traceback, re.M)
    if not f and not e:
        raise Bad("I cannot find a traceback in that")
    mine = [x for x in f if "site-packages" not in x[0] and "\\Lib\\" not in x[0] and "/lib/python" not in x[0]]
    w = {"KeyError": "that key is not in the dictionary; use .get() or print the keys", "IndexError": "the list is shorter than you think", "AttributeError": "the object is not the type you expect; if it says NoneType, something returned nothing", "TypeError": "a value has the wrong type, or a function got the wrong arguments", "ValueError": "right type, unusable value", "ModuleNotFoundError": "not installed in this Python environment", "ImportError": "the name does not exist in that module, or two modules import each other", "FileNotFoundError": "the path is relative to where the program was started, not to the script", "PermissionError": "on Windows, another program usually has it open", "UnicodeDecodeError": "open the file with encoding='utf-8'", "ZeroDivisionError": "check for zero first", "NameError": "misspelt, or not defined yet", "UnboundLocalError": "assigned somewhere in the function, so Python treats it as local everywhere in it", "RecursionError": "the function never reaches its stopping case", "JSONDecodeError": "that is not JSON; print the first 200 characters", "ConnectionError": "nothing answered at that address", "TimeoutError": "it took too long"}
    x = (mine or f or [("?", "?", "?", "")])[-1]
    n = e[-1] if e else "?"
    k = n.split(":")[0].split(".")[-1]
    return f"{n}\nin {x[2]}, {x[0]} line {x[1]}\n  {x[3]}" + (f"\nusually: {w[k]}" if k in w else "")


@cap("Summarise a log: levels, the commonest errors, and the busiest minute.", "ERROR 2", log="2025-01-01 10:00:01 ERROR db 12 down\n2025-01-01 10:00:09 ERROR db 13 down\n2025-01-01 10:01:00 INFO ok")
def summarise_log(log: str):
    lv, er, mi = Counter(), Counter(), Counter()
    for l in lines(log):
        m = re.search(r"\b(FATAL|CRITICAL|ERROR|WARN(?:ING)?|INFO|DEBUG|TRACE)\b", l, re.I)
        t = re.search(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d", l)
        if t:
            mi[t[0]] += 1
        if m:
            lv[m[1].upper()] += 1
            if m[1].upper()[0] in "FCE":
                er[re.sub(r"\d+", "#", l[m.end():]).strip()[:140]] += 1
    return " ".join(f"{k} {v}" for k, v in lv.most_common()) + ("\ncommonest errors:\n" + "\n".join(f"  {n}x {k}" for k, n in er.most_common(8)) if er else "\nno errors") + (f"\nbusiest minute {mi.most_common(1)[0][0]} ({mi.most_common(1)[0][1]} lines)" if mi else "")


@cap("Stats from a web server access log: top pages, addresses and errors.", "200: 1", log='1.2.3.4 - - [01/Jan/2025:10:00:00 +0000] "GET /a HTTP/1.1" 200 512')
def access_log_stats(log: str):
    P, I, C = Counter(), Counter(), Counter()
    for m in re.finditer(r'^(\S+) .*?"(?:GET|POST|PUT|DELETE|HEAD|PATCH|OPTIONS) (\S+)[^"]*" (\d{3})', log, re.M):
        I[m[1]] += 1
        P[m[2].split("?")[0]] += 1
        C[m[3]] += 1
    if not C:
        raise Bad("those do not look like access log lines")
    f = lambda c: ", ".join(f"{k}: {v}" for k, v in c.most_common(8))
    return f"{sum(C.values())} requests\nstatus {f(C)}\npages {f(P)}\naddresses {f(I)}"


@cap("Time complexity in real terms: how long an algorithm takes as the input grows.", "n^2", n=1000)
def big_o_table(n: int):
    import math
    o = []
    for k, f in (("log n", lambda x: math.log2(x)), ("n", lambda x: x), ("n log n", lambda x: x * math.log2(x)), ("n^2", lambda x: x**2), ("n^3", lambda x: x**3), ("2^n", lambda x: 2.0**x if x < 1000 else math.inf)):
        s = f(max(n, 2)) / 1e8
        o.append(f"{k:<8} " + ("instant" if s < .001 else f"{s * 1000:.0f} ms" if s < 1 else f"{s:.0f} s" if s < 120 else f"{s / 3600:.1f} hours" if s < 86400 else f"{s / 86400:.0f} days" if s < 3.2e7 else "longer than you will live"))
    return "\n".join(o) + "\n(at a hundred million simple steps a second)"


@cap("A six-digit login code (TOTP) from its secret, as an authenticator app makes it.", lambda g: re.match(r"\d{6} ", g), secret="JBSWY3DPEHPK3PXP", _tier="exec")
def totp_code(secret: str):
    s = re.sub(r"\s", "", secret).upper()
    try:
        k = base64.b32decode(s + "=" * (-len(s) % 8))
    except Exception:
        raise Bad("that is not a base32 secret") from None
    t = int(time.time())
    h = hmac.new(k, struct.pack(">Q", t // 30), hashlib.sha1).digest()
    o = h[-1] & 15
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 10**6:06d} (good for {30 - t % 30} seconds)"


@cap("HMAC signature of a message, for checking a webhook.", "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8", message="The quick brown fox jumps over the lazy dog", key="key")
def hmac_sign(message: str, key: str, algorithm: str = "sha256"):
    return hmac.new(key.encode(), message.encode(), algorithm).hexdigest()


@cap("What kind of hash or id a string looks like.", "SHA-256", value="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
def identify_hash(value: str):
    v = value.strip()
    if re.fullmatch(r"[0-9a-fA-F]+", v):
        return {32: "MD5 (or a UUID without dashes)", 40: "SHA-1 (or a git commit)", 56: "SHA-224", 64: "SHA-256", 96: "SHA-384", 128: "SHA-512", 8: "CRC32", 7: "a short git commit", 24: "a MongoDB ObjectId"}.get(len(v), f"hex, {len(v)} characters: no standard hash is that long")
    for p, n in ((r"\$2[aby]\$", "bcrypt"), (r"\$argon2", "Argon2"), (r"\$6\$", "SHA-512 crypt"), (r"\$1\$", "MD5 crypt"), (r"[0-9a-f]{8}-[0-9a-f]{4}-7", "UUID v7 (starts with a time)"), (r"[0-9a-f]{8}-[0-9a-f]{4}-4", "UUID v4 (random)"), (r"[0-9a-f]{8}-[0-9a-f]{4}-", "UUID"), (r"eyJ", "a JWT"), (r"[0-9A-HJKMNP-TV-Z]{26}$", "a ULID")):
        if re.match(p, v, re.I if "ULID" not in n else 0):
            return n
    return "base64, perhaps" if re.fullmatch(r"[A-Za-z0-9+/]+=*", v) and len(v) % 4 == 0 else "not one I recognise"


@cap("When a UUID v1/v7, ULID, Mongo ObjectId or snowflake id was made.", "2014-11-26", value="54759eb3c090d83494e2d804")
def id_timestamp(value: str):
    from datetime import datetime, timezone
    v = value.strip()
    if re.fullmatch(r"[0-9a-f]{24}", v, re.I):
        t = int(v[:8], 16)
        n = "Mongo ObjectId"
    elif re.match(r"[0-9a-f]{8}-[0-9a-f]{4}-7", v, re.I):
        t, n = int(v.replace("-", "")[:12], 16) / 1000, "UUID v7"
    elif re.match(r"[0-9a-f]{8}-[0-9a-f]{4}-1", v, re.I):
        import uuid
        t, n = (uuid.UUID(v).time - 0x01b21dd213814000) / 1e7, "UUID v1"
    elif re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", v):
        a = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
        t = 0
        for c in v[:10]:
            t = t * 32 + a.index(c)
        t, n = t / 1000, "ULID"
    elif re.fullmatch(r"\d{17,19}", v):
        t, n = ((int(v) >> 22) + 1420070400000) / 1000, "Discord snowflake"
    else:
        raise Bad("that id has no time inside it")
    return f"{n}, made {datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d %H:%M:%S} UTC"


@cap("How a number is stored: signed, unsigned, float bits and byte order.", "11111011", number=-5, bits=8)
def number_in_memory(number: float, bits: int = 32):
    if bits not in (8, 16, 32, 64):
        raise Bad("bits must be 8, 16, 32 or 64")
    f = struct.pack(">f", number)
    o = {"32-bit float": " ".join(f"{b:08b}" for b in f) + f" (stored as {struct.unpack('>f', f)[0]!r})"}
    n = int(number)
    if n == number:
        if not -(1 << bits - 1) <= n < 1 << bits:
            raise Bad(f"{n} does not fit in {bits} bits")
        u = n & (1 << bits) - 1
        s = f"{u:0{bits}b}"
        o = {f"{bits}-bit": " ".join(textwrap.wrap(s, 8)), "hex": f"0x{u:0{bits // 4}X}", "as unsigned": str(u), "as signed": str(u - (1 << bits) if u >> bits - 1 else u), "little-endian": u.to_bytes(bits // 8, "little").hex(" "), **o}
    return "\n".join(f"{k}: {v}" for k, v in o.items())


@cap("AND, OR, XOR and shifts of two numbers, in binary.", "and  8", a=12, b=10)
def bitwise_calc(a: int, b: int):
    n = max(8, a.bit_length(), b.bit_length())
    return "\n".join(f"{k:<4} {v:<6} {v & (1 << n + 8) - 1:0{n}b}" for k, v in (("a", a), ("b", b), ("and", a & b), ("or", a | b), ("xor", a ^ b), ("a<<1", a << 1), ("a>>1", a >> 1)))


@cap("What an escape sequence, percent-encoding or entity really says.", "café <b>", text=r"caf\u00e9 %3Cb%3E")
def decode_escapes(text: str):
    import html
    t = re.sub(r"\\u\{?([0-9a-fA-F]{4,6})\}?|\\x([0-9a-fA-F]{2})", lambda m: chr(int(m[1] or m[2], 16)), text)
    t = t.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return html.unescape(urllib.parse.unquote(t)).replace("\\n", "\n").replace("\\t", "\t")


@cap("Repair text garbled by the wrong encoding.", "café – “ok”", text="cafÃ© â€“ â€œokâ€\x9d")
def fix_mojibake(text: str):
    t = text
    for _ in range(3):
        b = bytearray()
        try:
            for c in t:
                try:
                    b += c.encode("cp1252")
                except UnicodeEncodeError:
                    b += c.encode("latin-1")
            n = b.decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            break
        if n == t:
            break
        t = n
    return t


@cap("A URL with tracking junk removed.", "https://x.com/a?id=1", url="https://x.com/a?id=1&utm_source=n&fbclid=z")
def clean_url(url: str):
    u = urllib.parse.urlsplit(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if not re.match(r"(utm_|fbclid|gclid|dclid|msclkid|mc_[ce]id|igsh|igshid|si$|ref_?$|ref_src|spm|_hs|yclid|vero_|feature$|pp$)", k)]
    return urllib.parse.urlunsplit(u._replace(query=urllib.parse.urlencode(q)))


@cap("Whether a link looks like a trick: look-alike letters, hidden address, misleading host.", "suspicious", url="http://paypal.com.secure-login.xyz/a")
def check_link_safety(url: str):
    u = urllib.parse.urlsplit(url if "://" in url else "http://" + url)
    h, o = u.hostname or "", []
    if u.username:
        o.append(f"everything before @ is a decoy; it really goes to {h}")
    if h.startswith("xn--") or ".xn--" in h or any(ord(c) > 127 for c in h):
        o.append("the name has look-alike letters from another alphabet")
    if re.fullmatch(r"[\d.]+", h):
        o.append("a bare number instead of a name")
    p = h.split(".")
    base = ".".join(p[-3:] if len(p) > 2 and p[-2] in ("co", "com", "gov", "ac", "org", "net") and len(p[-1]) == 2 else p[-2:])
    for b in ("paypal", "google", "apple", "microsoft", "amazon", "facebook", "instagram", "whatsapp", "netflix", "sbi", "hdfc", "icici", "paytm", "phonepe", "flipkart", "irctc", "github"):
        if b in h and not re.match(rf"{b}(pay|mail|usercontent|bank)?\.", base):
            o.append(f"it mentions {b} but really belongs to {base}")
            break
    if re.search(r"\.(xyz|top|tk|ml|ga|cf|gq|click|zip|mov|icu|buzz)$", h):
        o.append("an ending often used by scams")
    if u.scheme == "http":
        o.append("not encrypted")
    if h.count(".") > 4 or len(h) > 60:
        o.append("an unusually long name")
    s = len([x for x in o if x != "not encrypted"])
    return ("suspicious:\n- " if s else "nothing alarming in the address" + (":\n- " if o else "")) + "\n- ".join(o) + f"\nreal site: {base}"


@cap("A query string built properly from 'key=value' pairs.", "q=a+b&n=1", pairs="q=a b, n=1", base="")
def build_query(pairs: str, base: str = ""):
    q = urllib.parse.urlencode([tuple(x.split("=", 1)) for x in items(pairs)])
    return f"{base}{'&' if '?' in base else '?'}{q}" if base else q


@cap("What an HTTP header does.", "cached", name="Cache-Control")
def explain_http_header(name: str):
    h = {"cache-control": "how long, and by whom, the response may be cached. no-store: never; no-cache: check first; max-age: seconds", "etag": "a fingerprint of the content, so a client can ask 'has it changed?' and get 304", "content-type": "what the body is, such as application/json; charset=utf-8", "authorization": "who is asking, usually Bearer <token>", "access-control-allow-origin": "CORS: which other sites' pages may read this response. * is everybody, but not with cookies", "content-security-policy": "where scripts and images may come from; the main defence against injected script", "strict-transport-security": "tells browsers to use only https for this site from now on", "x-frame-options": "whether other sites may put this page in a frame; stops clickjacking", "set-cookie": "stores a cookie. HttpOnly hides it from script, Secure needs https, SameSite limits cross-site sending", "retry-after": "how long to wait before trying again, with 429 or 503", "location": "where a redirect goes, or where the new thing is after 201", "user-agent": "what program is asking", "accept": "what formats the client can use", "accept-encoding": "what compression the client understands", "content-encoding": "how the body is compressed", "referrer-policy": "how much of the current address is told to sites you click through to", "x-content-type-options": "nosniff: believe the Content-Type, do not guess", "vary": "which request headers change the answer, so caches keep them apart", "origin": "which site the request came from; servers check it for CORS and CSRF", "x-forwarded-for": "the visitor's address as reported by a proxy; anybody can fake it unless your own proxy sets it"}
    k = name.lower().strip()
    if k not in h:
        raise Bad("I can explain: " + ", ".join(h))
    return h[k]


@cap("Security headers missing from a set of response headers.", "Content-Security-Policy", headers="Content-Type: text/html\nX-Frame-Options: DENY")
def audit_security_headers(headers: str):
    h = {l.split(":")[0].strip().lower(): l for l in lines(headers) if ":" in l}
    n = {"Strict-Transport-Security": "forces https", "Content-Security-Policy": "stops injected scripts", "X-Content-Type-Options": "stops type guessing", "X-Frame-Options": "stops clickjacking (or use CSP frame-ancestors)", "Referrer-Policy": "stops addresses leaking", "Permissions-Policy": "limits camera, mic and location"}
    o = [f"missing {k}: {v}" for k, v in n.items() if k.lower() not in h]
    o += [f"{k} gives away what you run: {h[k].split(':', 1)[1].strip()}" for k in ("server", "x-powered-by") if k in h and re.search(r"\d", h[k])]
    if "set-cookie" in h:
        o += [f"a cookie is missing {a}" for a in ("Secure", "HttpOnly", "SameSite") if a.lower() not in h["set-cookie"].lower()]
    return o or "all the usual ones are there"


@cap("What a well-known port is for.", "HTTPS", port=443)
def port_meaning(port: int):
    p = {20: "FTP data", 21: "FTP", 22: "SSH", 23: "Telnet (unencrypted; avoid)", 25: "SMTP mail", 53: "DNS", 67: "DHCP", 80: "HTTP", 110: "POP3 mail", 123: "NTP time", 135: "Windows RPC", 139: "NetBIOS", 143: "IMAP mail", 389: "LDAP", 443: "HTTPS", 445: "Windows file sharing (never expose it)", 465: "SMTP over TLS", 587: "SMTP submission", 993: "IMAP over TLS", 1433: "SQL Server", 1883: "MQTT", 3000: "Node and React dev servers", 3306: "MySQL", 3389: "Remote Desktop (never expose it)", 5000: "Flask", 5173: "Vite", 5432: "PostgreSQL", 5555: "Android adb over wifi", 5900: "VNC", 6379: "Redis (no password by default)", 8000: "Python and Django dev servers", 8022: "Termux SSH", 8080: "HTTP, alternative", 8443: "HTTPS, alternative", 8787: "Jan's own window", 8888: "Jupyter", 9200: "Elasticsearch", 11434: "Ollama", 20128: "9router", 27017: "MongoDB"}
    return p.get(port) or ("a system port" if port < 1024 else "a registered port, nothing common" if port < 49152 else "a temporary port, picked by the system for one connection")


@cap("A .gitignore for the languages and tools you name.", "node_modules/", stacks="node, python")
def make_gitignore(stacks: str):
    g = {"python": "__pycache__/ *.pyc .venv/ dist/ build/ *.egg-info/ .pytest_cache/", "node": "node_modules/ dist/ .next/ npm-debug.log* .vite/", "java": "*.class target/ .gradle/ build/", "android": "*.apk local.properties .gradle/ build/ captures/", "rust": "target/", "go": "bin/ vendor/", "c": "*.o *.exe *.obj build/", "unity": "Library/ Temp/ Obj/ Logs/", "vscode": ".vscode/*", "jetbrains": ".idea/", "ml": "*.ckpt *.safetensors *.onnx wandb/ data/", "tauri": "src-tauri/target/"}
    o = ["# secrets", ".env", ".env.*", "!.env.example", "*.pem", "*.key", "", "# system", ".DS_Store", "Thumbs.db", "*.log"]
    for s in items(stacks):
        if s.lower() not in g:
            raise Bad(f"I know: {', '.join(g)}")
        o += ["", f"# {s}"] + g[s.lower()].split()
    return "\n".join(o)


@cap("A licence text for a project: MIT, or a plain comparison of the common ones.", "Permission is hereby granted", name="Asha", year="2026", licence="mit")
def make_licence(name: str, year: str, licence: str = "mit"):
    if licence.lower() != "mit":
        return "MIT: do anything, keep the notice\nApache-2.0: the same, plus a patent promise\nGPL-3.0: anything built from it must also be open\nAGPL-3.0: the same even when it is only run as a service\nUnlicense: no conditions at all\nno licence: nobody may legally reuse it"
    return f"MIT License\n\nCopyright (c) {year} {name}\n\n" + textwrap.fill('Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:', 78) + "\n\n" + textwrap.fill("The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.", 78) + "\n\n" + textwrap.fill('THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.', 78)


@cap("A Dockerfile to start from.", "FROM python", kind="python")
def make_dockerfile(kind: str, start: str = ""):
    d = {"python": ("python:3.12-slim", "COPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt", '["python", "main.py"]'), "node": ("node:22-alpine", "COPY package*.json ./\nRUN npm ci --omit=dev", '["node", "index.js"]'), "static": ("nginx:alpine", "", "")}
    if kind not in d:
        raise Bad("python, node or static")
    b, i, c = d[kind]
    if kind == "static":
        return f"FROM {b}\nCOPY . /usr/share/nginx/html\nEXPOSE 80"
    return f"FROM {b}\nWORKDIR /app\n{i}\nCOPY . .\n# do not run as root\n{'RUN useradd -m app' if kind == 'python' else ''}\nUSER {'app' if kind == 'python' else 'node'}\nCMD {json.dumps(start.split()) if start else c}".replace("\n\n", "\n")


@cap("A README skeleton for a project.", "## Install", name="Jan", about="A desktop assistant")
def make_readme(name: str, about: str, install: str = "", usage: str = ""):
    f = lambda c: f"```bash\n{c}\n```"
    return f"# {name}\n\n{about}\n\n## Why\n\nWhat it does that nothing else does.\n\n## Install\n\n{f(install or '# how to install it')}\n\n## Use\n\n{f(usage or '# the first thing to try')}\n\n## How it works\n\n## Limits\n\nWhat it does not do yet.\n\n## Licence\n\nMIT"


@cap("Estimate tokens in a text, and what sending it to a model costs.", "tokens", text="Hello there, how are you?", price_per_million=3)
def estimate_tokens(text: str, price_per_million: float = 0):
    n = sum(max(1, round(len(w) / 4.5)) if w.isascii() else len(w) for w in re.findall(r"\w+|[^\w\s]", text))
    return f"about {num(n)} tokens ({num(len(text))} characters)" + (f", costing {n * price_per_million / 1e6:.6f}" if price_per_million else "")


@cap("Turn an indented outline into a folder tree picture.", "└── c", outline="a\n  b\n  c")
def ascii_tree(outline: str):
    r = [((len(l) - len(l.lstrip())) // 2, l.strip()) for l in lines(outline.replace("\t", "  ")) if l.strip()]
    o = []
    for i, (d, n) in enumerate(r):
        more = lambda k, i=i: next((x == k for x, _ in r[i + 1:] if x <= k), False)
        o.append("".join("│   " if more(k) else "    " for k in range(1, d)) + (("├── " if more(d) else "└── ") if d else "") + n)
    return "\n".join(o)


@cap("A flowchart in Mermaid from 'a -> b -> c' lines.", "flowchart", steps="start -> check\ncheck -> done")
def make_mermaid(steps: str, direction: str = "TD"):
    ids, o = {}, [f"flowchart {direction}"]

    def i(n):
        n = n.strip()
        if n not in ids:
            ids[n] = f"n{len(ids)}"
            o.append(f"  {ids[n]}{'{' if n.endswith('?') else '['}\"{n}\"{'}' if n.endswith('?') else ']'}")
        return ids[n]
    for l in lines(steps):
        p = re.split(r"\s*->\s*", l)
        for a, b in zip(p, p[1:]):
            m = re.match(r"\((.+?)\)\s*(.+)", b)
            x, y = i(a), i(m[2] if m else b)
            o.append(f"  {x} -->{'|' + m[1] + '|' if m else ''} {y}")
    return "\n".join(o)
