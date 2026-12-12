"""Build puzzles ahead of time:  python prebuild.py [days]

Writes puzzles.json (from yesterday onward). A small hosted server then only has to
read them instead of spending minutes solving each day itself.
"""
import datetime as dt
import json
import sys
from multiprocessing import Pool

import daily


def build(day: str):
    return day, daily.to_json(daily.get(day))


if __name__ == "__main__":
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    start = dt.date.today() - dt.timedelta(days=1)
    wanted = [str(start + dt.timedelta(n)) for n in range(days + 1)]
    daily.PUZZLES.unlink(missing_ok=True)        # rebuild from the current code
    with Pool() as pool:
        puzzles = {}
        for day, data in pool.imap(build, wanted):
            puzzles[day] = data
            print("built", day, flush=True)
    puzzles["_format"] = daily.FORMAT
    daily.PUZZLES.write_text(json.dumps(puzzles, separators=(",", ":")))
    print(f"saved {len(puzzles) - 1} days to {daily.PUZZLES.name}")
