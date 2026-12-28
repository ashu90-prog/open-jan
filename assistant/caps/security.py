"""Keeping accounts, files and code safe. Uses the `cryptography` library, never home-made ciphers."""
import base64
import hashlib
import json
import math
import re
import secrets
from pathlib import Path

from .core import Bad, cap, group, items, lines
from .files import P, free, size
from .fixtures import made, room

group("security and privacy")
W = {"_tier": "write"}
MAGIC = b"JANENC1\n"


def _key(password, salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    if len(password) < 8:
        raise Bad("use a password of at least 8 characters")
    return base64.urlsafe_b64encode(Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(password.encode()))


def _tmp(name, text="hello"):
    def f():
        p = room() / name
        p.write_text(text, encoding="utf-8")
        return str(p)
    return f


@cap("Lock a file with a password (AES). The original stays. If the password is lost the file cannot be opened.", ".locked", **W, path=_tmp("lock.txt"), password="correct horse 9")
def encrypt_file(path: str, password: str):
    from cryptography.fernet import Fernet
    p = P(path)
    if p.stat().st_size > 500e6:
        raise Bad("that is over 500 MB; use BitLocker or 7-Zip for something this big")
    salt = secrets.token_bytes(16)
    q = free(p.with_name(p.name + ".locked"))
    q.write_bytes(MAGIC + salt + Fernet(_key(password, salt)).encrypt(p.read_bytes()))
    return f"locked copy -> {q}\nThe original is still there, unlocked."


@cap("Open a file locked by encrypt_file.", "opened, 5 B", **W, path=lambda: encrypt_file(_tmp("hello.txt")(), "correct horse 9").split("-> ")[1].split("\n")[0], password="correct horse 9")
def decrypt_file(path: str, password: str):
    from cryptography.fernet import Fernet, InvalidToken
    p = P(path)
    b = p.read_bytes()
    if not b.startswith(MAGIC):
        raise Bad("that file was not locked by encrypt_file")
    n = len(MAGIC)
    try:
        d = Fernet(_key(password, b[n:n + 16])).decrypt(b[n + 16:])
    except InvalidToken:
        raise Bad("wrong password, or the file was changed") from None
    q = free(p.with_name(p.name.removesuffix(".locked")))
    q.write_bytes(d)
    return f"opened, {size(len(d))} -> {q}"


@cap("Lock a short text with a password so it can be sent openly.", lambda g: decrypt_text(g, "correct horse 9") == "meet at 5", text="meet at 5", password="correct horse 9")
def encrypt_text(text: str, password: str):
    from cryptography.fernet import Fernet
    s = secrets.token_bytes(16)
    return base64.urlsafe_b64encode(s).decode() + "." + Fernet(_key(password, s)).encrypt(text.encode()).decode()


@cap("Open a text locked by encrypt_text.", "hi", locked=lambda: encrypt_text("hi", "correct horse 9"), password="correct horse 9")
def decrypt_text(locked: str, password: str):
    from cryptography.fernet import Fernet, InvalidToken
    a, _, b = locked.strip().partition(".")
    try:
        return Fernet(_key(password, base64.urlsafe_b64decode(a))).decrypt(b.encode()).decode()
    except (InvalidToken, ValueError) as e:
        if isinstance(e, Bad):
            raise
        raise Bad("wrong password, or the text is not complete") from None


COMMON = set("password 123456 12345678 123456789 qwerty abc123 111111 iloveyou admin welcome monkey dragon letmein football sunshine princess master login india cricket krishna sairam".split())


@cap("How strong a password is, why, and how to make it better. Nothing is sent anywhere.", "weak", password="Password1")
def password_strength(password: str):
    p, why = password, []
    n = sum(k for r, k in ((r"[a-z]", 26), (r"[A-Z]", 26), (r"\d", 10), (r"[^A-Za-z0-9]", 33)) if re.search(r, p))
    bits = len(p) * math.log2(n) if n else 0
    low = re.sub(r"[^a-z0-9]", "", p.lower().translate(str.maketrans("@$!013457", "asioieast")))
    if p.lower() in COMMON or re.sub(r"\d+$", "", p.lower()) in COMMON or any(c in low for c in COMMON if len(c) > 4 and c.isalpha()):
        bits, _ = min(bits, 14), why.append("it is built on one of the most common passwords")
    if re.fullmatch(r"[A-Za-z][a-z]{2,11}[@#._-]?\d{0,4}[!@#$.]?", p) and bits > 30:
        bits, _ = 30, why.append("it is one word with a few digits, which is the first thing guessed")
    if re.search(r"(.)\1\1", p):
        bits, _ = bits * .7, why.append("a character repeats")
    if re.search(r"(?:0123|1234|2345|3456|4567|5678|6789|abcd|qwer|asdf|zxcv)", p.lower()):
        bits, _ = bits * .7, why.append("it has a run such as 1234 or qwerty")
    if re.search(r"(?:19|20)\d\d", p):
        bits, _ = bits - 8, why.append("it has a year")
    if len(p) < 12:
        why.append("it is short; length helps most")
    v = "very weak" if bits < 28 else "weak" if bits < 45 else "fair" if bits < 60 else "strong" if bits < 90 else "very strong"
    return f"{v}, about {max(0, bits):.0f} bits" + "".join("\n- " + w for w in why) + ("\nTry six or more random words." if bits < 60 else "")


@cap("Easy to remember password of random words.", lambda g: len(g.split("\n")[0].split()) == 6, words=6)
def make_passphrase(words: int = 6):
    from .wordlist import WORDS as L
    n = max(3, min(words, 12))
    return " ".join(secrets.choice(L) for _ in range(n)) + f"\nabout {n * math.log2(len(set(L))):.0f} bits; add a word for more"


@cap("Make a random key for an app: hex, base64 or url-safe text.", lambda g: len(g) == 64, size_bytes=32, form="hex")
def make_secret_key(size_bytes: int = 32, form: str = "hex"):
    b = secrets.token_bytes(max(8, min(size_bytes, 256)))
    f = {"hex": b.hex, "base64": lambda: base64.b64encode(b).decode(), "url": lambda: base64.urlsafe_b64encode(b).decode().rstrip("=")}
    if form not in f:
        raise Bad("form is hex, base64 or url")
    return f[form]()


@cap("Make an SSH key pair (Ed25519) in a folder. Gives back only the public key.", "ssh-ed25519", **W, name="janssh", folder=lambda: str(room()))
def make_ssh_key(name: str = "id_ed25519", folder: str = "", comment: str = ""):
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    d = Path(folder).expanduser() if folder else Path.home() / ".ssh"
    d.mkdir(parents=True, exist_ok=True)
    q = d / re.sub(r"[^\w.-]", "_", name)
    if q.exists() or q.with_name(q.name + ".pub").exists():
        raise Bad(f"{q} is already there; choose another name so that key is not lost")
    k = Ed25519PrivateKey.generate()
    pub = k.public_key().public_bytes(s.Encoding.OpenSSH, s.PublicFormat.OpenSSH).decode() + (f" {comment}" if comment else "")
    q.write_bytes(k.private_bytes(s.Encoding.PEM, s.PrivateFormat.OpenSSH, s.NoEncryption()))
    q.with_name(q.name + ".pub").write_text(pub + "\n", encoding="utf-8")
    return f"{pub}\nprivate key -> {q} (keep it on this computer)"


@cap("Check a downloaded file against the checksum its maker published.", "matches", path=_tmp("sum.txt"), expected="2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824")
def verify_checksum(path: str, expected: str):
    e = re.sub(r"\s", "", expected.lower())
    a = {32: "md5", 40: "sha1", 64: "sha256", 96: "sha384", 128: "sha512"}.get(len(e))
    if not a or not re.fullmatch(r"[0-9a-f]+", e):
        raise Bad("that is not an MD5, SHA-1, SHA-256 or SHA-512 checksum")
    with P(path).open("rb") as f:
        g = hashlib.file_digest(f, a).hexdigest()
    return f"{a} matches: the file is what the maker published" if g == e else f"DOES NOT MATCH. Do not open it.\nexpected {e}\ngot      {g}"


@cap("Look at a message for signs of a scam: hurry, prizes, OTP requests, odd links.", "likely a scam", text="URGENT! Your bank account is blocked. Share OTP or click http://bit.ly/x now to claim prize")
def scam_check(text: str):
    R = [(3, r"\botp\b|one.time (?:code|password)|\bcvv\b|\bpin\b", "asks for an OTP, PIN or CVV; no real company does"), (2, r"urgent|immediately|within \d+ (?:hour|minute)|last (?:chance|warning)|act now|\bnow\b.*!", "hurries you"),
         (2, r"won|winner|lottery|prize|lucky draw|claim", "offers a prize"), (2, r"blocked|suspend|deactivat|expire|disconnect|kyc", "threatens to close something"),
         (2, r"https?://(?:bit\.ly|tinyurl|t\.co|cutt\.ly|is\.gd|rb\.gy|\d+\.\d+)|https?://[^\s/]*(?:-login|verify|secure-|kyc|update-)", "has a hidden or odd link"), (2, r"\.apk\b|anydesk|teamviewer|screen shar", "wants an app installed or your screen"),
         (2, r"gift card|processing fee|registration fee|advance|refund|customs", "asks for money first or offers a refund"), (2, r"work from home|earn .{0,20}(?:day|daily|per task)|part.?time job", "promises easy earnings"),
         (3, r"digital arrest|cbi|police|court|narcotic|parcel", "pretends to be the police or a courier"), (1, r"dear (?:customer|user|sir)", "does not know your name")]
    h = [(w, why) for w, r, why in R if re.search(r, text, re.I)]
    s = sum(w for w, _ in h)
    return ("likely a scam" if s >= 5 else "suspicious" if s >= 2 else "no usual warning signs; that does not prove it is safe") + "".join("\n- " + y for _, y in h) + ("\nDo not click or reply. Reach the company through its own app or number. In India report it at 1930 or cybercrime.gov.in." if s >= 2 else "")


@cap("Is an email sender who they say? Compares the name shown with the address.", "suspicious", sender="PayPal Support <help@paypa1-secure.ru>")
def sender_check(sender: str):
    m = re.search(r"^(.*?)<?([\w.+-]+)@([\w.-]+)>?\s*$", sender.strip())
    if not m:
        raise Bad("give the sender like: Name <someone@example.com>")
    n, d, o = m[1].lower(), m[3].lower(), []
    B = "paypal amazon google microsoft apple netflix flipkart paytm phonepe sbi hdfc icici axis instagram facebook whatsapp linkedin github irctc".split()
    norm = d.translate(str.maketrans("01345", "oleas"))
    reg = ".".join(d.split(".")[-2:])
    for b in B:
        if (b in n or b in norm) and reg.split(".")[0] != b and not d.endswith((f"{b}.com", f"{b}.co.in", f"{b}.in", f"{b}.bank.in")):
            o.append(f"uses the name {b} but the address is {d}")
    if any(d.endswith(x) for x in (".ru", ".tk", ".xyz", ".top", ".click", ".cf", ".zip")):
        o.append("the domain ending is common in spam")
    if d in ("gmail.com", "outlook.com", "yahoo.com") and re.search(r"support|bank|team|service|security", n):
        o.append("a company would not write from a free address")
    if re.search(r"[^\x00-\x7f]|xn--", sender):
        o.append("has look-alike letters from another alphabet")
    return ("suspicious" + "".join("\n- " + x for x in dict.fromkeys(o))) if o else "nothing odd in the address; it can still be forged, so do not trust links on that alone"


@cap("Find secrets left in text or code (keys, tokens, passwords) and hide them.", "[hidden]", text="key = 'AKIAABCDEFGHIJKLMNOP'")
def hide_secrets(text: str):
    R = [r"AKIA[0-9A-Z]{16}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"github_pat_\w{30,}", r"sk-[\w-]{20,}", r"AIza[\w-]{30,}", r"hf_[A-Za-z0-9]{20,}", r"xox[abprs]-[\w-]{10,}", r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+",
         r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", r"(?<=://)[^\s/:@]+:[^\s/@]+(?=@)"]
    n = 0
    for r in R:
        text, k = re.subn(r, "[hidden]", text, flags=re.S)
        n += k
    text, k = re.subn(r"(?i)((?:password|passwd|secret|token|api[_-]?key)[\"']?\s*[:=]\s*)([\"']?)(?!\[hidden)[^\s\"',;]{6,}\2", r"\1[hidden]", text)
    return text + f"\n\n{n + k} hidden" + ("; change any that was already shared" if n + k else "")


@cap("Which of your files are readable secrets: .env, keys, saved passwords, inside a folder. Names only.", ".env", folder=lambda: _envdir())
def exposed_secret_files(folder: str):
    import os
    o, k = [], 0
    for d, ds, fs in os.walk(P(folder, True)):
        ds[:] = [x for x in ds if x not in ("node_modules", ".venv", "venv", ".git", "__pycache__", "site-packages")]
        for f in fs:
            k += 1
            if re.search(r"^\.env(?!\.example|\.sample)|\.(pem|key|pfx|p12|kdbx|ppk)$|^id_(rsa|ed25519|ecdsa)$|credentials|password|service.account|secret", f, re.I) and not f.endswith((".py", ".js", ".ts", ".md", ".pub")):
                p = Path(d)
                rep = next((q for q in (p, *p.parents) if (q / ".git").is_dir()), None)
                ig = (rep / ".gitignore").read_text("utf-8", "ignore") if rep and (rep / ".gitignore").is_file() else ""
                o.append(f"{p / f}" + (" - in a git folder and .gitignore does not name it" if rep and f not in ig and Path(f).suffix not in ig else ""))
        if k > 200000:
            o.append("stopped after 200,000 files")
            break
    return "\n".join(o[:100]) or "none found"


def _envdir():
    d = room() / "envs"
    d.mkdir(exist_ok=True)
    (d / ".env").write_text("A=1")
    return str(d)


@cap("Check a password list you paste (site, password) for reused and weak ones. It is not saved.", "used 2 times", table="a.com, hunter2hunter2\nb.com, hunter2hunter2")
def audit_passwords(table: str):
    from collections import defaultdict
    g, weak = defaultdict(list), []
    for ln in lines(table):
        s, _, p = ln.partition(",")
        if p.strip():
            g[p.strip()].append(s.strip())
            if "weak" in (v := password_strength(p.strip()).split(",")[0]):
                weak.append(f"{s.strip()}: {v}")
    if not g:
        raise Bad("put one 'site, password' on each line")
    return "\n".join([f"used {len(v)} times: {', '.join(v)}" for v in g.values() if len(v) > 1] + weak) or "none is weak or reused"


@cap("Make a content security policy header for a site from what it loads.", "script-src 'self' https://cdn.example.com", scripts="https://cdn.example.com", images="data:")
def make_csp(scripts: str = "", styles: str = "", images: str = "", connect: str = "", frames: str = ""):
    j = lambda n, v: f"{n} 'self'" + "".join(" " + x for x in items(v))
    return "Content-Security-Policy: " + "; ".join(["default-src 'self'", j("script-src", scripts), j("style-src", styles), j("img-src", images), j("connect-src", connect), f"frame-src {' '.join(items(frames)) or chr(39) + 'none' + chr(39)}", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'"]) + "\nTry it first as Content-Security-Policy-Report-Only."


@cap("Look for common security mistakes in code: injection, eval, weak hashes, debug on, no timeout.", "SQL built", code='db.execute(f"select * from t where id={x}")')
def code_security_check(code: str):
    R = [(r"(?:execute|query)\s*\(\s*(?:f[\"']|[\"'].*[\"']\s*(?:%|\+)|`[^`]*\$\{)", "SQL built from text: use placeholders"), (r"\beval\s*\(|\bexec\s*\(|new Function\(", "runs text as code"), (r"shell\s*=\s*True|os\.system\(|child_process.*exec\(", "goes through a shell: pass a list of arguments"),
         (r"innerHTML\s*=|dangerouslySetInnerHTML|document\.write|v-html", "puts raw HTML in the page: escape it or use textContent"), (r"\b(?:md5|sha1)\s*\(", "weak hash: use sha256, or argon2 or scrypt for passwords"), (r"verify\s*=\s*False|rejectUnauthorized:\s*false", "turns off certificate checks"),
         (r"debug\s*=\s*True", "debug mode on"), (r"pickle\.loads?\(|yaml\.load\((?!.*Safe)", "opens data that can run code"), (r"random\.(?:random|randint|choice)\(.*(?:token|key|password)|(?:token|key|password)\w*\s*=.*(?:random\.|Math\.random)", "secrets made with a guessable random"),
         (r"requests\.(?:get|post|put|delete)\((?!.*timeout)", "network call with no timeout"), (r"Access-Control-Allow-Origin[\"']?\s*[:,]\s*[\"']\*", "any site may read this"), (r"(?i)(?:password|secret|api_?key|token)\s*=\s*[\"'][^\"']{8,}[\"']", "a secret written in the code"), (r"chmod\s*\(?\s*0?o?777", "file open to everyone")]
    o = [f"line {i}: {w}" for i, ln in enumerate(lines(code), 1) for r, w in R if re.search(r, ln)]
    return "\n".join(o) or "none of the common mistakes; this is a pattern check, not a full review"


@cap("What a phone app permission lets an app do, and when it is reasonable.", "SMS", permission="SMS")
def app_permission(permission: str):
    T = {"sms": "SMS: reads your messages, including OTPs. Reasonable only for your messaging app.", "contacts": "Contacts: copies names and numbers of people who never agreed. Reasonable for calling and chat apps.",
         "location": "Location: where you live, study and go. Give 'only while using', and approximate where you can.", "accessibility": "Accessibility: can read the screen and press buttons for you. The most abused one; never for an app you did not go looking for.",
         "camera": "Camera: takes pictures while the app is open. A green dot shows when it is on.", "microphone": "Microphone: records while the app is open. A green dot shows when it is on.", "storage": "Files and storage: reads every file. Choose 'selected photos' instead where offered.",
         "display over other apps": "Display over other apps: can draw a fake screen over a real one. Only for chat bubbles and screen filters.", "notifications": "Notification access: reads every notification, including OTPs. Only for watches and launchers.",
         "phone": "Phone: sees call state and your number. Reasonable for calling apps.", "device admin": "Device admin: can lock or erase the phone and is hard to uninstall. Only for work or parental control you set up.", "install unknown apps": "Install unknown apps: lets this app install others. Keep it off."}
    k = permission.lower().strip()
    return next((v for a, v in T.items() if a in k or k in a), None) or "I know: " + ", ".join(T)


@cap("What to do, in order, if an account is hacked or money is taken.", "1930", what="bank")
def hacked_help(what: str = "account"):
    B = {"bank": ["call your bank's number from the back of the card and block the card, UPI and net banking", "in India call 1930 at once; money can often be stopped in the first hour", "report at cybercrime.gov.in and keep the number", "write to the bank the same day and keep a copy", "change the net banking password from another device"],
         "account": ["from a device you trust, change the password", "sign out all other sessions", "turn on two-step sign-in, with an app rather than SMS", "check the recovery email and phone are yours", "look for forwarding rules and unknown connected apps", "change the same password anywhere else you used it", "tell friends if messages were sent from it"],
         "phone": ["turn on aeroplane mode", "uninstall apps you do not know; look in accessibility and device admin first", "change your main email password from another device", "back up photos, then factory reset if it goes on", "call your bank if a bank app was on it"],
         "computer": ["disconnect from the internet", "run a full scan and a Microsoft Defender offline scan", "change passwords from another device", "check start-up programs and browser extensions", "reinstall Windows if you cannot be sure"]}
    k = next((x for x in B if x in what.lower()), "account")
    return "\n".join(f"{i}. {x}" for i, x in enumerate(B[k], 1))
