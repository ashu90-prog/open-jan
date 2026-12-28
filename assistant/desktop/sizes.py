"""How much room each folder takes, counted by several threads and remembered for ten minutes.

Windows hands over each file's size with the folder listing, so no file is
opened or looked up on its own.
"""
import os
import threading
import time
from pathlib import Path
from queue import Empty, LifoQueue

_kept: dict = {}


def count(root, seconds: float = 20, fresh: bool = False) -> tuple[list, bool]:
    """([(bytes, files, name)] biggest first, whether everything was counted). Loose files come as '(files here)'."""
    root = Path(root)
    key = str(root).lower()
    if not fresh and key in _kept and time.time() - _kept[key][0] < 600:
        return _kept[key][1], True
    todo, end = LifoQueue(), time.time() + seconds
    top = [e for e in os.scandir(root) if not (e.is_symlink() or e.is_junction())]
    names = [e.name for e in top if e.is_dir(follow_symlinks=False)]
    for i, n in enumerate(names):
        todo.put((i, str(root / n)))
    left, lock = [len(names)], threading.Lock()
    tallies = []

    def work():
        mine = [[0, 0] for _ in names]
        tallies.append(mine)
        while left[0] > 0 and time.time() < end:
            try:
                i, d = todo.get(timeout=.05)
            except Empty:
                continue
            size = files = new = 0
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if not e.is_junction():
                                    todo.put((i, e.path))
                                    new += 1
                            else:
                                size += e.stat(follow_symlinks=False).st_size
                                files += 1
                        except OSError:
                            pass
            except OSError:
                pass
            mine[i][0] += size
            mine[i][1] += files
            with lock:
                left[0] += new - 1
    ts = [threading.Thread(target=work, daemon=True) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    rows = [(sum(m[i][0] for m in tallies), sum(m[i][1] for m in tallies), n) for i, n in enumerate(names)]
    loose = [e.stat(follow_symlinks=False).st_size for e in top if e.is_file(follow_symlinks=False)]
    if loose:
        rows.append((sum(loose), len(loose), "(files here)"))
    rows.sort(reverse=True)
    done = left[0] <= 0
    if done:
        if len(_kept) > 20:
            _kept.clear()
        _kept[key] = (time.time(), rows)
    return rows, done
