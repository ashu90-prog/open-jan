"""Hindi and Hinglish: quick orders, the name, and what may leave the PC. No network, no microphone."""
import asyncio, sys, time
sys.path.insert(0, ".")
from assistant.brain.desi import english
from assistant.voice.manager import VoiceManager
from assistant.voice.stt import GHOST, ODD
from assistant.voice.wake import called

bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond
    print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")

for said, want in [("Brave pe Myntra kholo", "open Myntra in Brave"), ("यूट्यूब खोलो।", "open youtube"), ("Notepad बंद करो", "close Notepad"),
                   ("Myntra pe red dress dhundo", "search Myntra for red dress"), ("mera assignment kholo", None), ("नहीं नहीं, कमांड प्रॉंट खोलो.", "open cmd"), ("open notepad", None), ("file kholo", None)]:
    ok(said, english(said) == want, english(said))
ok("name in Hindi letters", called("जान, यूट्यूब खोलो")[0])
ok("a silence ghost is dropped", GHOST.match("Thank you.") and not GHOST.match("Thank you, now open Notepad"))
ok("wrong script is noticed", ODD.search("یوٹیوب کھولو") and not ODD.search("यूट्यूब खोलो youtube"))

class Fake:
    def __init__(s, t): s.t, s.n = t, 0
    def transcribe(s, pcm): s.n += 1; return s.t
class Cfg(dict):
    name = "Jan"
    def get(s, k, d=None): return dict.get(s, k, d)
class Bus:
    def emit(s, *a, **k): pass
def hear(rough, cloud, open_=False, busy=False):
    v = VoiceManager(Cfg(), Bus(), on_utterance=None); v._stt, v._cloud = Fake(rough), Fake(cloud)
    v._get_stt = lambda: v._stt; v._get_cloud = lambda: v._cloud; v._open_until = time.time() + 9 if open_ else 0
    return asyncio.run(v._words(b"", time.time(), busy)), v._cloud.n
ok("other people's talk stays on the PC", hear("the match was great yesterday", "x") == ("the match was great yesterday", 0))
ok("said to Jan goes to Whisper", hear("Jan Brave Pimentra column", "Jan, Brave pe Myntra kholo") == ("Jan, Brave pe Myntra kholo", 1))
ok("a misheard name still counts", hear("Hey then you tube colo", "Hey Jan, YouTube kholo")[1] == 1)
ok("right after a reply no name is needed", hear("zzz", "aur batao", open_=True) == ("aur batao", 1))
ok("offline when Whisper is down", hear("Jan open notepad", "") == ("Jan open notepad", 1))
ok("while answering, only the offline model listens", hear("stop", "x", busy=True) == ("stop", 0))
print("ALL GOOD" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
