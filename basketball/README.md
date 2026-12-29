# Basketball analytics

Fenerbahce Tarfin 2026-27 EuroLeague pages live under `/basketball/`. The public site reads the processed JSON. Raw official feeds and round snapshots stay in git so later games can be rebuilt and compared.

## Folder layout

- `raw/`: official EuroLeague crawl. `games.json`, `people.json`, and one `boxscore`, `pbp`, and `points` JSON per game (`game_<code>_boxscore.json`, `game_<code>_pbp.json`, `game_<code>_points.json`).
- `history/`: lightweight round snapshots such as `after-r19.json`. Each file stores team record, ORtg, DRtg, Net Rating, Pace, Four Factors, Clutch, and player GP/MIN/PPG/TS%/eFG%/USG%/AST%/TOV%/On-Off NetRtg/PIE/RAPM.
- `scripts/`: rebuild tools. `build_stats.py` writes `data.json`. `build_wins_losses.py` writes `wins_losses_analysis.json`. `build_snapshot.py` writes `history/after-rN.json`. `build_game_compare.py --gamecode 193` writes `games/r20-panathinaikos/data.json`. `narratives.json` holds the Turkish win/loss writeups.
- `games/r20-panathinaikos/`: Round 20 game comparison page. The public page reads `data.json`.
- `players/`: optimized WebP headshots used by the pages.
- `data.json`: season dashboard payload for `/basketball/`.
- `wins_losses_analysis.json`: forensic payload for `/basketball/wins/` and `/basketball/losses/`.

`build_stats.py` and `build_wins_losses.py` resolve `basketball/raw/` from their own location. `build_wins_losses.py` loads `scripts/narratives.json` first, then `basketball/narratives.json`.

Raw files are committed for rebuilds and diffs. `.assetsignore` keeps `basketball/raw/` and `basketball/scripts/` off the public Cloudflare upload.

## Refresh after a new EuroLeague game

From `basketball/scripts/`:

```bash
python3 build_stats.py
python3 build_wins_losses.py
python3 build_snapshot.py
python3 build_game_compare.py --gamecode 193 --refresh
```

The Round 20 comparison page is rebuilt with `python3 build_game_compare.py --gamecode 193 --refresh`. `--refresh` re-downloads that game's boxscore, play-by-play, and shot files. The script works on a live snapshot and on the final boxscore.

`build_stats.py` reuses cached raw JSON and fetches only missing games, roster, boxscore, play-by-play, and shot files. Use `python3 build_stats.py --refresh` to re-download the full crawl.

After Round 20 (Panathinaikos) this writes `history/after-r20.json`. Diff that file against `history/after-r19.json` for round-over-round team and player deltas. Keep every later round as `history/after-rN.json`.

If a new game needs a written recap, add it to `scripts/narratives.json` before running `build_wins_losses.py`.
