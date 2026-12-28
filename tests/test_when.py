"""Moments in everyday words. Now is fixed: Thursday 24 December 2026, 14:00."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assistant.memory.when import read          # noqa: E402

NOW = datetime(2026, 12, 24, 14, 0)
CASES = """in 20 minutes|24 14:20
in 2 hours|24 16:00
20m|24 14:20
1h 30m|24 15:30
half an hour|24 14:30
in an hour|24 15:00
in half an hour|24 14:30
after 10 mins|24 14:10
in 3 days|27
in 2 weeks|2027-01-07
in 1 month|2027-01-24
in 3 days at 6 pm|27 18:00
2 days ago|22
tomorrow|25
tomorrow at 5pm|25 17:00
tomorrow at 5|25 17:00
tomorrow at 9|25 09:00
tomorrow 7:30 am|25 07:30
tomorrow morning|25 08:00
tomorrow evening at 6|25 18:00
tonight|24 21:00
tonight at 9|24 21:00
today at 5|24 17:00
at 5|24 17:00
at 5 pm|24 17:00
at 1|25 13:00
at 11|24 23:00
9 am|25 09:00
18:30|24 18:30
6pm|24 18:00
noon|25 12:00
midnight|25 00:00
day after tomorrow|26
friday|25
next friday|25
thursday|31
on monday at 10|28 10:00
monday 18:30|28 18:30
next week|31
next month|2027-01-24
end of the month|31
this weekend|26
14 feb|2027-02-14
14 feb 2030|2030-02-14
feb 14, 2030|2030-02-14
14th February 2030 at 9 am|2030-02-14 09:00
5 January 2027|2027-01-05
5th jan at 4:15 pm|2027-01-05 16:15
14/2|2027-02-14
14/02/2028|2028-02-14
2027-03-01|2027-03-01
2027-03-01 08:15|2027-03-01 08:15
2026-12-24 10:00|24 10:00
2027-03-01 02:05|2027-03-01 02:05
1 january 2020|2020-01-01
29 feb|2028-02-29
the 5th|2027-01-05
25th|25
kal|25
kal subah|25 08:00
kal shaam 6 baje|25 18:00
kal shaam ko 5 baje|25 17:00
aaj raat 9 baje|24 21:00
aaj raat ko|24 21:00
parso 4 baje|26 16:00
do ghante baad|24 16:00
2 ghante mein|24 16:00
10 minute mein|24 14:10
paanch baje|24 17:00
somvaar ko 10 baje|28 10:00
yesterday|23
32 feb|none
14/13|none
25:00|none
banana|none
whenever|none
|none
at 13 pm|none
xyzzy 7|none"""


def main() -> int:
    bad = 0
    rows = CASES.splitlines()
    for row in rows:
        said, want = row.split("|")
        m = read(said, NOW)
        got = "none" if m is None else (f"{m.at:%d}" if (m.at.year, m.at.month) == (2026, 12) and len(want.split()[0]) < 3
                                        else f"{m.at:%Y-%m-%d}") + (f" {m.at:%H:%M}" if m.timed else "")
        if got != want:
            bad += 1
            print(f"  FAIL {said!r}: wanted {want}, got {got}")
    print(f"{len(rows) - bad} of {len(rows)} moments right")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
