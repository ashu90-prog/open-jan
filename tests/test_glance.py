"""What one look answers, in three languages, and what must be left to the model."""
import json
import sys
import tempfile
import time
import types
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assistant.brain.glance import look, topic          # noqa: E402
from assistant.brain.instant import match               # noqa: E402
from assistant.memory.calendar import Calendar          # noqa: E402

YES = {"battery": "how much battery is left|battery kitni bachi hai|is it charging|बैटरी कितनी बची है|what's my battery level|battery status",
       "disk": "how much space is left|kitna gb bacha hai c drive me|कितनी जगह बची है|how much free space do i have|is my disk full|c drive full hai kya",
       "todo": "what's on my to do list|show my todos|मेरे बचे हुए काम दिखाओ|which tasks are pending|mere kaam dikhao|what tasks do i have",
       "reminders": "which reminders do i have|mere reminders dikhao|कौन से रिमाइंडर लगे हैं|show my reminders|any reminders set|do i have any reminders",
       "clock": "what time is it|time kya hai|kitne baje hai|कितने बजे हैं|tell me the time|time batao",
       "date": "what's the date|what date is it today|aaj date kya hai|आज तारीख क्या है|what is today's date|date batao",
       "plans": "kal kya kya hai|am i free on friday|what's on tomorrow|do i have anything on sunday|sunday free hai kya|मेरा आज का शेड्यूल बताओ|what's my schedule|is tomorrow busy|कल क्या करना है|anything planned for monday|what's on 30 january|am i free on jan 30"}
NO = """what is on tomorrow's chemistry paper|how do i make my battery last|what time does the shop close|remind me to call mom|add milk to my todo|date a girl|what's taking up space on my disk
is space infinite|time flies|what did i do yesterday|kal mausam kaisa hai|how long does a battery take to charge|what happened today in the world|the time machine|who is free|free fire kya hai
space ke bare me batao|delete my reminders|what is a reminder|what is time|best plan for monday|today was awful|what is happening|write a schedule for friday|is it free|what is a calendar|what happened on 26 january 1950|my birthday is on 30 january""".replace("\n", "|")
bad = n = 0


def check(name, ok, got=""):
    global bad, n
    n += 1
    if not ok:
        bad += 1
        print("  FAIL", name, "->", got)


for want, asked in YES.items():
    for q in asked.split("|"):
        check(q, (topic(q) or ("",))[0] == want, topic(q))
for q in NO.split("|"):
    check(f"left alone: {q}", topic(q) is None, topic(q))
for q, e in (("what's 18 percent of 2500", "18% of 2500"), ("2500 ka 18 percent kitna hota hai", "18% of 2500"), ("45 guna 12 kitna hota hai", "45*12"), ("2500 का 18 प्रतिशत कितना है", "18% of 2500"),
             ("250 divided by 8", "250/8")):
    check(q, (match(q) or ("", {}))[1].get("expression") == e, match(q))
d = Path(tempfile.mkdtemp())
(d / "state").mkdir()
a = types.SimpleNamespace(cfg={"paths.logs": str(d / "logs")}, calendar=Calendar(d / "a.db"))
check("empty list", look(a, "show my todos") == "Your to-do list is empty.")
check("empty day", look(a, "what's on tomorrow") == "Nothing is planned for tomorrow.", look(a, "what's on tomorrow"))
to = date.today() + timedelta(days=1)
a.calendar.add("Dentist", to.isoformat(), "16:00", False, "", "", 1)
(d / "state/todo.json").write_text(json.dumps([{"task": "file", "due": to.isoformat()}, {"task": "milk"}, {"task": "old", "done": True}]))
(d / "state/reminders.json").write_text(json.dumps([{"what": "stretch", "due": time.time() + 600}, {"what": "gone", "due": 5}]))
r = look(a, "kal kya kya hai")
check("a full day", all(x in r for x in ("Tomorrow you have", "Dentist at 16:00", "due: file")) and "milk" not in r, r)
a.calendar.add("Leap birthday", "2008-02-29", "", True, "", "", 1)
check("29 February", a.calendar.all()[-1].next_occurrence(date(2027, 1, 5)) == date(2027, 2, 28) and a.calendar.all()[-1].next_occurrence(date(2028, 1, 5)) == date(2028, 2, 29))
r = look(a, "mere kaam dikhao")
check("the list", "2 things to do" in r and "file (due tomorrow)" in r and "old" not in r, r)
check("reminders", "stretch" in look(a, "show my reminders") and "gone" not in look(a, "show my reminders"))
for q in ("battery kitni hai", "kitna gb bacha hai", "time kya hai", "aaj date kya hai"):
    check(q + " answers", bool(look(a, q)), look(a, q))
    print("   ", q, "->", look(a, q))
print(f"{n - bad} of {n} right")
raise SystemExit(bool(bad))
