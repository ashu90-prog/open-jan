"""Play means play: videos opened and checked, plain names, and no "it is playing" over a search page. Nothing real is opened."""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from assistant.desktop import media, play, reflex, swift, tier1_commands as t1, tube  # noqa: E402

bad = 0


def ok(name, cond, extra=""):
    global bad
    bad += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name} {'' if cond else extra}")


for s, want in {"play the nights official music video on youtube": ("video", "the nights official music video"), "open youtube and play believer": ("video", "believer"), "youtube pe kesariya chala do": ("video", "kesariya"),
                "play believer": ("play", "believer"), "play the avengers trailer": ("video", "avengers trailer"), "search lofi beats on youtube and play it": ("video", "lofi beats"), "play a video about black holes": ("video", "black holes"),
                "play it on youtube": None, "play the first result": None, "play the rendered video": None, "play chess with me": None, "play a game": None, "play something": None, "play netflix": None, "play the video i downloaded": None,
                "play believer on youtube and send me a screenshot": None, "search youtube for lofi beats": None, "play the video": ("go", ""), "open spotify and play believer": ("play", "believer")}.items():
    ok(f"means: {s}", play.asked(s) == want, play.asked(s))
ok("inside several orders", [a.do for a in swift.plan("open brave and play believer on youtube", lambda _do, name: name.lower() == "brave") or []] == ["open", "music"], swift.plan("open brave and play believer on youtube", lambda _do, name: name.lower() == "brave"))

PAGE = '<script>var ytInitialData = {"a":[{"adSlotRenderer":{"videoRenderer":{"videoId":"adadadadada","title":{"runs":[{"text":"Buy this"}]}}}},{"videoRenderer":{"videoId":"aaaaaaaaaaa","title":{"runs":[{"text":"The Nights - live radio"}]}}},' \
       '{"videoRenderer":{"videoId":"bbbbbbbbbbb","title":{"runs":[{"text":"Avicii - The Nights"}]},"ownerText":{"runs":[{"text":"Avicii"}]},"lengthText":{"simpleText":"3:11"}}},' \
       '{"videoRenderer":{"videoId":"ccccccccccc","title":{"runs":[{"text":"The Nights (slowed remix)"}]},"lengthText":{"simpleText":"4:00"}}}]};</script>'
rows = tube.read(PAGE)
ok("the page is read, adverts are not", [v.id[0] for v in rows] == ["a", "b", "c"], rows)
ok("the real one is picked, not a stream or a remix", tube.pick(rows, "the nights official music video").id[0] == "b")
ok("a page that looks different: nothing", tube.read("<html>") == [] and tube.pick([], "x") is None)


class Raw:
    source_app_user_model_id = "Brave.exe"

    def __init__(self, status, title): self.s, self.t = status, title
    def get_playback_info(self): return types.SimpleNamespace(playback_status=self.s)
    def try_get_media_properties_async(self): return types.SimpleNamespace(get=lambda: types.SimpleNamespace(title=self.t, artist=""))
    def _to(self, s):
        self.s = s
        return types.SimpleNamespace(get=lambda: True)
    def try_play_async(self): return self._to(4)
    def try_pause_async(self): return self._to(5)


now, opened = [], []
media._sessions = lambda: now
media._manager = types.SimpleNamespace(get_current_session=lambda: now[0])
media.loud = lambda: []
reflex._open_windows = lambda: []
find = tube.find
tube.find = lambda q: tube.read(PAGE)


def opens(status):
    def go(_do, a):
        opened.append(a["target"])
        if status:
            now.append(Raw(status, "Avicii - The Nights"))
        return types.SimpleNamespace(ok=True, text="")
    return go


t1.execute = opens(4)
r = play.act("video", "the nights")
ok("the video itself is opened and it plays", r[0] and opened == ["https://www.youtube.com/watch?v=bbbbbbbbbbb"] and "Playing" in r[1], (r, opened))
real = tube.time.perf_counter
now.clear()
now.append(Raw(4, "Some song"))
r = play.act("video", "the nights")
ok("what played before is paused first", now[0].s == 5 and r[0], r)
skip = [0.0]
tube.time = types.SimpleNamespace(perf_counter=lambda: skip.__setitem__(0, skip[0] + .5) or skip[0], sleep=lambda _s: None)
now.clear()
t1.execute = opens(5)
r = play.act("video", "the nights")
ok("held back by the browser: started", r[0] and now[0].s == 4, r)
now.clear()
t1.execute = opens(0)
r = play.act("video", "the nights")
ok("not playing is never called playing", not r[0] and "does not report it playing" in r[1], r)


def boom(_q): raise OSError


tube.find = boom
r = play.act("video", "the nights")
ok("no internet: said, search opened", not r[0] and "nothing is playing" in r[1], r)
tube.find = lambda q: tube.read(PAGE)
t1.execute = opens(4)
play.spotify = lambda q: (False, f"Spotify showed no results for {q!r}.")
now.clear()
r = play.act("play", "the nights")
ok("not on Spotify: played from YouTube", r[0] and "YouTube" in r[1], r)

now.clear()
ok("'Already playing' over a search page is caught", play.untrue('Already playing the official music video for "The Nights" on YouTube.', "play the nights official music video on youtube") == "nothing is playing")
ok("'Playing X now' too", play.untrue('Playing "The Nights" on YouTube now.', "don't just search the video, play it") == "nothing is playing")
ok("an honest no passes", not play.untrue("The video is open but it is not playing yet.", "play the nights video"))
ok("other talk passes", not play.untrue("Messi is playing for Miami now.", "who does messi play for"))
now[:] = [Raw(4, "Avicii - The Nights")]
ok("a true claim passes", not play.untrue('Playing "The Nights" on YouTube now.', "play the nights video"))
print("all good" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
