# 🔪 Daily Slice

## Run it

    pip install -r requirements.txt
    python app.py

Wait for `READY`, then open http://localhost:8080 and keep the terminal open.
For a phone on the same Wi-Fi, use `http://YOUR-COMPUTER-IP:8080` (find the IP with `ipconfig` on Windows).

To try another day, set `DAILY_SLICE_DATE`, e.g. `2026-12-25`. Tests: `python test_slice.py`

## Free play

Open `/free` (or press **Free play**). Pick a shape for each round or roll random ones, then
**Copy link** to give someone the same three. The link carries only shape names and numbers, e.g.
`/free?s=star-0.twist-48213.boss-907`. Nothing is saved, there's no streak, and the 500 guarantee
applies to the daily puzzle only. A `localhost` link works only on your own computer.

## The rounds

Every day picks from many silhouettes, then (rounds 2 and 3) one rule twist:

| Round | Shapes | Rules (one is picked) |
|---|---|---|
| 1 Warm-Up | pentagons, triangles, kites, hexagons, houses, octagons... | none |
| 2 The Twist | dented blobs, L-shape, arrow, star, plus, T, U, staircase | **red zone** (don't touch) · **two red zones** · **green patch** (one cut must cross it) · **odd couple** (dots A and B in different pieces) |
| 3 The Boss | jagged blobs, spiky stars, lightning bolt, comb | **star** (a cut must pass through it) · **two stars** · **trio** (dots A, B, C in different pieces) · **star + red zone** |

To add a shape, add a line to `SILHOUETTES` in `shapes.py`. To add a rule, extend `Level`, `slicer.evaluate`, `art._extras`
and the `_round2` / `_round3` builders.

## Scoring (max 500)

- Originality: up to 100 per round. Rarer than 80% of the crowd is full marks.
- Stickers: eight achievements worth 200 in total, each once per day.
- Wood Shavings: -30, once per day.

| Sticker | Points | How |
|---|---|---|
| Fair Share | 30 | Biggest and smallest pieces within 10% |
| Compass Arrow | 30 | Two triangles that touch |
| Twin Blades | 25 | Two cuts within 4° of parallel (only practical in round 3) |
| Connect the Dots | 25 | One cut through two corners |
| Look-Alikes | 25 | Two pieces within 2% of each other |
| Big Cheese | 25 | One piece of 50% to 60% |
| Bullseye | 20 | Cut through the × |
| Square Deal | 20 | Two cuts crossing at a right angle |

## The 500 guarantee

Before a day is used, `daily.py` finds a three-round solution that scores 500 and still works
when the drag is about 2px off. If it can't, it picks new shapes. It is checked against the
bot crowd; many real players making the same cuts could lower that solution's originality.

## Files

| File | Job |
|---|---|
| `shapes.py` | Date-seeded levels |
| `slicer.py` | Cuts, rule checks, star snapping |
| `badges.py` | The achievements |
| `scorer.py` | 250 bot players and the originality score |
| `freeplay.py` | Practice shapes and share links |
| `daily.py` | Builds a day and proves 500 is possible |
| `art.py` | Hand-drawn SVG |
| `style.css`, `patrick-hand.woff2` | Styles and the handwriting font (Patrick Hand, open licence) |
| `storage.py` | SQLite results, streaks, share card |
| `app.py` | The screen |

## Put it online (Render)

1. `python prebuild.py 60` (takes 10 to 20 minutes; only when `puzzles.json` is missing or running out).
2. Upload the contents of this folder to a GitHub repository, with `app.py` at the top level.
3. In Render: New > Web Service, pick the repository, language Python 3.
   Build command `pip install -r requirements.txt`, start command `python app.py`.
4. Environment variables: `PYTHON_VERSION=3.12.8`, `DAILY_SLICE_TZ=America/Los_Angeles`,
   `STORAGE_SECRET=` any long random text.

On the free plan the database is wiped on each restart or sleep (streaks and real players' cuts).
To keep it, use a paid instance with a disk and set `DAILY_SLICE_DB=/var/data/daily_slice.db`.

The brag card links to `SITE_URL` (or Render's own `RENDER_EXTERNAL_URL`), falling back to `https://daily-slice.onrender.com/`.
