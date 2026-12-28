"""Reading and tending git repositories. Nothing here rewrites history, force
pushes or throws work away; the few that change anything say so."""
import re
import subprocess

from .core import Bad, cap, group
from .files import P
from .fixtures import made

group("git and GitHub")
R = made("repo")


def git(path, *a, ok=(0,), timeout=60) -> str:
    try:
        r = subprocess.run(["git", "-C", str(P(path, True)), "--no-pager", "--no-optional-locks", *a], capture_output=True, timeout=timeout, creationflags=0x08000000)
    except FileNotFoundError:
        raise Bad("git is not installed") from None
    except subprocess.TimeoutExpired:
        raise Bad("git took too long") from None
    if r.returncode not in ok:
        raise Bad(r.stderr.decode("utf-8", "replace").strip()[:300] or "git refused")
    return r.stdout.decode("utf-8", "replace").rstrip()


def ref(v: str) -> str:
    v = str(v).strip()
    if not re.fullmatch(r"[\w./@^~{}+-]{1,120}", v) or v.startswith("-"):
        raise Bad(f"{v[:40]!r} is not a branch, tag or commit")
    return v


def n(v, top=200) -> str:
    return str(max(1, min(int(v), top)))


@cap("Everything about where a repository stands: branch, changes, unpushed work, stashes.", "main", folder=R)
def git_overview(folder: str):
    s = git(folder, "status", "--short", "--branch").splitlines()
    st = git(folder, "stash", "list").splitlines()
    return f"{s[0][3:]}\n{len(s) - 1} changed file(s)\n" + "\n".join(s[1:15]) + f"\n{len(st)} stash(es)\nlast commit: {git(folder, 'log', '-1', '--format=%h %s (%cr)')}"


@cap("Commits not yet pushed.", lambda g: "no remote" in g or g, folder=R)
def git_unpushed(folder: str):
    if not git(folder, "remote"):
        return "there is no remote, so nothing has ever been pushed"
    return git(folder, "log", "--branches", "--not", "--remotes", "--format=%h %s (%cr)", "-40") or "everything is pushed"


@cap("Who changed each line of a file, and when.", "Ada", folder=R, file="app.py", start=1, end=1)
def git_blame(folder: str, file: str, start: int = 1, end: int = 40):
    return git(folder, "blame", "--date=short", f"-L{max(1, start)},{max(start, min(end, start + 200))}", "--", file, ok=(0,))


@cap("History of one file.", "say hello", folder=R, file="app.py")
def git_file_history(folder: str, file: str, how_many: int = 15):
    return git(folder, "log", "--follow", f"-{n(how_many)}", "--format=%h %cs %an: %s", "--", file) or "that file has no history"


@cap("Contents of a file as it was at a commit, tag or branch.", "hi", folder=R, file="app.py", at="HEAD~1")
def git_show_old_file(folder: str, file: str, at: str):
    return git(folder, "show", f"{ref(at)}:{file.replace(chr(92), '/')}")


@cap("What one commit changed.", "+x = 1", folder=R, commit="HEAD")
def git_show_commit(folder: str, commit: str = "HEAD"):
    return git(folder, "show", "--stat", "--patch", ref(commit))[:20000]


@cap("Who has worked on a repository and how much.", "Ada", folder=R)
def git_contributors(folder: str):
    return git(folder, "shortlog", "-sn", "--all", "--no-merges", "HEAD")


@cap("Files changed most often: usually where the bugs are.", "app.py", folder=R)
def git_hotspots(folder: str, how_many: int = 15):
    from collections import Counter
    c = Counter(x for x in git(folder, "log", "-2000", "--name-only", "--format=").splitlines() if x)
    return "\n".join(f"{k}x {f}" for f, k in c.most_common(int(n(how_many))))


@cap("Find the commit that added or removed some text.", "say hello", folder=R, text="x = 1")
def git_when_text_changed(folder: str, text: str):
    return git(folder, "log", "-20", f"-S{text}", "--format=%h %cs %an: %s") or "no commit added or removed that"


@cap("Search commit messages.", "first version", folder=R, words="first")
def git_search_messages(folder: str, words: str):
    return git(folder, "log", "--all", "-i", "-30", f"--grep={words}", "--format=%h %cs %an: %s") or "no message has that"


@cap("What was done in a period, such as 'yesterday' or '1 week ago'.", "say hello", folder=R, since="1 week ago")
def git_done_since(folder: str, since: str = "1 week ago"):
    return git(folder, "log", "--all", "--no-merges", f"--since={since}", "--format=%cs %an: %s") or "nothing in that time"


@cap("Differences between two branches, tags or commits.", "app.py", folder=R, first="HEAD~1", second="HEAD")
def git_compare(folder: str, first: str, second: str = "HEAD"):
    return git(folder, "diff", "--stat", ref(first), ref(second)) + "\n\n" + git(folder, "log", "--oneline", f"{ref(first)}..{ref(second)}")


@cap("Branches already merged that could be tidied away.", "old-idea", folder=R)
def git_merged_branches(folder: str):
    b = [x.strip() for x in git(folder, "branch", "--merged").splitlines() if not x.startswith(("*", "+")) and x.strip() not in ("main", "master")]
    return "\n".join(b) or "none"


@cap("Branches by when they were last worked on.", "main", folder=R)
def git_branch_ages(folder: str):
    return git(folder, "for-each-ref", "--sort=-committerdate", "refs/heads", "--format=%(refname:short)  %(committerdate:relative)  %(subject)")


@cap("Biggest files ever stored in a repository, even deleted ones.", "app.py", folder=R)
def git_big_files(folder: str, how_many: int = 12):
    ids = dict(x.split(" ", 1) for x in git(folder, "rev-list", "--objects", "--all").splitlines() if " " in x)
    r = subprocess.run(["git", "-C", str(P(folder, True)), "cat-file", "--batch-check=%(objecttype) %(objectname) %(objectsize)"],
                       input="\n".join(ids).encode(), capture_output=True, timeout=60, creationflags=0x08000000).stdout.decode()
    b = sorted(((int(x.split()[2]), ids[x.split()[1]]) for x in r.splitlines() if x.startswith("blob")), reverse=True)
    from .files import size
    return "\n".join(f"{size(s)}  {f}" for s, f in b[:int(n(how_many))])


@cap("Tags and versions of a repository.", "v1.0", folder=R)
def git_tags(folder: str):
    return git(folder, "tag", "--sort=-creatordate", "--format=%(refname:short)  %(creatordate:short)  %(subject)") or "no tags"


@cap("Release notes made from commit messages since a tag.", "Fixed", folder=R, since="HEAD~1")
def git_release_notes(folder: str, since: str = ""):
    if not since:
        since = git(folder, "describe", "--tags", "--abbrev=0", ok=(0, 128))
    ls = git(folder, "log", "--no-merges", "--format=%s", *([f"{ref(since)}..HEAD"] if since else [])).splitlines()
    k = {"feat": "Added", "fix": "Fixed", "perf": "Faster", "docs": "Documentation", "refactor": "Tidied"}
    d = {}
    for x in ls:
        m = re.match(r"(\w+)(?:\([^)]*\))?!?:\s*(.+)", x)
        d.setdefault(k.get(m[1], "Other") if m else "Other", []).append(m[2] if m else x)
    return "\n\n".join(f"{h}\n" + "\n".join(f"- {t}" for t in d[h]) for h in [*k.values(), "Other"] if h in d) or "nothing since then"


@cap("A commit message suggested from what is changed now.", "app.py", folder=R)
def git_suggest_message(folder: str):
    f = [x[3:] for x in git(folder, "status", "--short").splitlines()]
    if not f:
        raise Bad("nothing has changed")
    new = [x[3:] for x in git(folder, "status", "--short").splitlines() if x.startswith(("??", "A"))]
    kind = "docs" if all(x.endswith((".md", ".txt")) for x in f) else "test" if all("test" in x for x in f) else "feat" if new else "fix"
    return f"{kind}: update {', '.join(f[:3])}" + (f" and {len(f) - 3} more" if len(f) > 3 else "") + "\n\nThis is only a start: say why it changed.\n\n" + git(folder, "diff", "HEAD", "--stat")


@cap("Commits by hour and weekday: when the work really happens.", "commits", folder=R)
def git_work_pattern(folder: str):
    from collections import Counter
    t = git(folder, "log", "--all", "-5000", "--format=%ad", "--date=format:%a %H").splitlines()
    d, h = Counter(x[:3] for x in t), Counter(int(x[4:]) for x in t)
    return f"{len(t)} commits\n" + "\n".join(f"{k} {'#' * round(30 * d[k] / max(d.values()))} {d[k]}" for k in "Mon Tue Wed Thu Fri Sat Sun".split()) + f"\nbusiest hour: {h.most_common(1)[0][0]}:00"


@cap("Lines added and removed by each person.", "Ada", folder=R)
def git_lines_by_author(folder: str):
    a, who = {}, ""
    for x in git(folder, "log", "-3000", "--no-merges", "--numstat", "--format=@%an").splitlines():
        if x.startswith("@"):
            who = x[1:]
        elif x and x[0].isdigit():
            p, m, _ = x.split("\t", 2)
            c = a.setdefault(who, [0, 0])
            c[0] += int(p)
            c[1] += int(m) if m.isdigit() else 0
    return "\n".join(f"{k}: +{v[0]:,} -{v[1]:,}" for k, v in sorted(a.items(), key=lambda t: -t[1][0]))


@cap("Files git is ignoring.", lambda g: True, folder=R)
def git_ignored(folder: str):
    return "\n".join(x[3:] for x in git(folder, "status", "--short", "--ignored").splitlines() if x.startswith("!!")) or "none"


@cap("Why git ignores a file: the rule that matches.", "nothing", folder=R, file="app.py")
def git_why_ignored(folder: str, file: str):
    return git(folder, "check-ignore", "-v", "--no-index", "--", file, ok=(0, 1)) or "nothing ignores it"


@cap("Secrets that were ever committed: looks through history for keys and passwords, showing only where.", "nothing", folder=R)
def git_leaked_secrets(folder: str):
    rx = r"(AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|ghp_[0-9A-Za-z]{36}|sk-[0-9A-Za-z_-]{20,}|hf_[0-9A-Za-z]{30,}|xox[baprs]-[0-9A-Za-z-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY)"
    out, c = [], ""
    for x in git(folder, "log", "--all", "-p", "-G" + r"(AKIA|AIza|ghp_|sk-|hf_|xox|PRIVATE KEY)", "--format=@%h %cs %an").splitlines():
        if x.startswith("@"):
            c = x[1:]
        elif x.startswith("+++"):
            f = x[6:]
        elif x.startswith("+") and re.search(rx, x):
            out.append(f"{c}: {f}")
    return "\n".join(dict.fromkeys(out)) + "\nReplace these keys: removing the file does not remove them from history." if out else "nothing that looks like a key"


@cap("Unfinished merges, rebases and conflicts.", "no conflicts", folder=R)
def git_conflicts(folder: str):
    f = git(folder, "diff", "--name-only", "--diff-filter=U")
    return f"these files have conflicts:\n{f}" if f else "no conflicts"


@cap("Commits lost by a reset or rebase that can still be saved.", lambda g: True, folder=R)
def git_find_lost(folder: str):
    return git(folder, "reflog", "-25", "--format=%h %cr: %gs") or "nothing recorded"


@cap("Remotes of a repository, with any password in the address hidden.", "no remotes", folder=R)
def git_remotes(folder: str):
    return re.sub(r"://[^/@\s]+@", "://(hidden)@", git(folder, "remote", "-v")) or "no remotes"


@cap("All git repositories under a folder and which have unsaved work.", "repo", folder=lambda: str(P(R(), True).parent))
def find_repositories(folder: str):
    import os
    out = []
    for d, sub, _f in os.walk(P(folder, True)):
        if ".git" in sub:
            try:
                k = len(git(d, "status", "--short", timeout=10).splitlines())
            except Bad:
                k = -1
            out.append(f"{d}: {'clean' if not k else 'could not read' if k < 0 else f'{k} change(s)'}")
            sub[:] = []
        sub[:] = [s for s in sub if s not in ("node_modules", ".venv", "venv", "AppData", "dist", "build")]
        if len(out) >= 60:
            break
    return "\n".join(out) or "none found"


@cap("How a repository is set up: size, commits, first commit, checks.", "commits: 2", folder=R)
def git_repo_facts(folder: str):
    c = git(folder, "count-objects", "-vH")
    return (f"commits: {git(folder, 'rev-list', '--count', '--all')}\nfirst: {git(folder, 'log', '--reverse', '--format=%cs %s').splitlines()[0]}\n"
            f"files: {len(git(folder, 'ls-files').splitlines())}\nstored: {re.search(r'size-pack: (.+)', c)[1]}\n"
            f"has README: {'yes' if re.search(r'(?im)^readme', git(folder, 'ls-files')) else 'no'}")


@cap("Make a new branch and move to it. Your changes come along.", "now on try-this", _tier="write", folder=lambda: _copy(), name="try-this")
def git_new_branch(folder: str, name: str):
    git(folder, "switch", "-c", ref(name))
    return f"now on {name}"


@cap("Put changes aside to come back to later, new files included.", "put aside", _tier="write", folder=lambda: _copy(), note="half done")
def git_put_aside(folder: str, note: str = "from Jan"):
    git(folder, "stash", "push", "-u", "-m", note)
    return "put aside; git_bring_back returns it"


@cap("Bring back what was put aside, keeping a copy until it worked.", "brought back", _tier="write", folder=lambda: _stashed())
def git_bring_back(folder: str):
    git(folder, "stash", "pop")
    return "brought back"


@cap("Tag the current commit as a version.", "tagged", _tier="write", folder=lambda: _copy(), name="v1.1")
def git_tag_version(folder: str, name: str, note: str = ""):
    git(folder, "-c", "tag.gpgsign=false", "tag", ref(name), *(["-m", note] if note else []))
    return f"tagged {name} (not pushed)"


@cap("Undo a commit safely by adding a new one that reverses it.", "reversed", _tier="write", folder=lambda: _clean(), commit="HEAD")
def git_reverse_commit(folder: str, commit: str):
    git(folder, "-c", "commit.gpgsign=false", "revert", "--no-edit", ref(commit))
    return f"reversed {commit} with a new commit; nothing was erased"


@cap("Start tracking a folder with git, with a suitable ignore file.", "ready", _tier="write", folder=lambda: _plain())
def git_start(folder: str):
    p = P(folder, True)
    if (p / ".git").exists():
        raise Bad("it is already a repository")
    git(p, "init", "-b", "main")
    if not (p / ".gitignore").exists():
        (p / ".gitignore").write_text(".env\n.venv/\nnode_modules/\n__pycache__/\ndist/\nbuild/\n*.log\n.DS_Store\n", encoding="utf-8")
    return "ready: nothing has been committed yet"


def _copy():
    import shutil
    import tempfile
    from .fixtures import room
    d = tempfile.mkdtemp(dir=room())
    shutil.copytree(R(), d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.lock"))
    for k, v in (("user.name", "Ada"), ("user.email", "a@example.com")):
        git(d, "config", k, v)
    return d


def _stashed():
    d = _copy()
    git(d, "stash", "push", "-u")
    return d


def _clean():
    d = _copy()
    git(d, "checkout", "--", ".")
    return d


def _plain():
    import tempfile
    from .fixtures import room
    return tempfile.mkdtemp(dir=room())


# -- GitHub, through its own signed-in tool
def gh(*a, timeout=40):
    try:
        r = subprocess.run(["gh", *a], capture_output=True, timeout=timeout, creationflags=0x08000000)
    except FileNotFoundError:
        raise Bad("the GitHub tool (gh) is not installed") from None
    except subprocess.TimeoutExpired:
        raise Bad("GitHub took too long") from None
    o = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode:
        raise Bad(r.stderr.decode("utf-8", "replace").strip()[:300] or "GitHub refused")
    return o


def slug(s):
    from .live import repo
    return repo(s)


@cap("Your own GitHub projects, newest work first.", lambda g: True)
def my_github_repos(how_many: int = 20):
    return gh("repo", "list", "--limit", n(how_many, 100)) or "none"


@cap("Open pull requests of a project.", lambda g: True, repository="psf/black")
def pull_requests(repository: str):
    return gh("pr", "list", "-R", slug(repository), "--limit", "20") or "none are open"


@cap("Open issues of a project.", lambda g: True, repository="psf/black")
def github_issues(repository: str, search: str = ""):
    return gh("issue", "list", "-R", slug(repository), "--limit", "20", *(["--search", search] if search else [])) or "none are open"


@cap("Did the automatic checks (GitHub Actions) pass?", lambda g: True, repository="psf/black")
def build_status(repository: str):
    return gh("run", "list", "-R", slug(repository), "--limit", "10") or "no runs"


@cap("Why a GitHub Actions run failed: the end of its log.", lambda g: True, repository="psf/black")
def why_build_failed(repository: str):
    i = gh("run", "list", "-R", slug(repository), "--status", "failure", "--limit", "1", "--json", "databaseId", "--jq", ".[0].databaseId")
    return gh("run", "view", i, "-R", slug(repository))[-6000:] if i else "no failed run"


@cap("Pull requests waiting for you to look at.", lambda g: True)
def reviews_waiting():
    return gh("search", "prs", "--review-requested=@me", "--state=open", "--limit", "20") or "none"


@cap("Your GitHub notifications.", lambda g: True)
def github_notifications():
    return gh("api", "notifications", "--jq", '.[] | "\\(.repository.full_name): \\(.subject.title)"')[:6000] or "none"


@cap("Open an issue on a GitHub project. This is public.", None, _tier="exec", repository="x/y", title="t")
def open_issue(repository: str, title: str, body: str = ""):
    return gh("issue", "create", "-R", slug(repository), "--title", title, "--body", body or title)


@cap("Make a new GitHub repository from a folder. Private unless told otherwise.", None, _tier="exec", folder="x", name="y")
def publish_to_github(folder: str, name: str, public: bool = False):
    git(folder, "rev-parse", "HEAD")
    return gh("repo", "create", name, "--public" if public else "--private", "--source", str(P(folder, True)), "--push", timeout=300)


@cap("Copy a GitHub project onto this PC.", None, _tier="write", repository="x/y", to_folder="x")
def clone_repo(repository: str, to_folder: str):
    s = slug(repository)
    d = P(to_folder, True) / s.split("/")[1]
    if d.exists():
        raise Bad(f"{d} already exists")
    r = subprocess.run(["git", "clone", "--depth", "50", f"https://github.com/{s}.git", str(d)], capture_output=True, timeout=300, creationflags=0x08000000)
    if r.returncode:
        raise Bad(r.stderr.decode("utf-8", "replace").strip()[-300:])
    return f"copied to {d}"
