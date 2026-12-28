#!/usr/bin/env python3
"""
Fenerbahce Tarfin (ULK) 2026-27 EuroLeague Advanced Analytics Pipeline.
Fetches official EuroLeague JSON APIs (games, roster/headshots, boxscores,
play-by-play, shot coordinates), reconstructs exact 5-man lineups and
possessions, computes full NBA-style advanced stats, and outputs data.json.

Usage:
  python3 build_stats.py           # uses cached raw JSONs, fetches any new games
  python3 build_stats.py --refresh # re-fetches games list, roster, and all games
"""

import argparse
import json
import math
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from itertools import combinations

import numpy as np
import requests

SEASON_CODE = "E2026"
TEAM_CODE = "ULK"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
RAW_DIR = os.path.join(BASE_DIR, "raw")
PLAYERS_DIR = os.path.join(BASE_DIR, "players")
OUTPUT_JSON = os.path.join(BASE_DIR, "data.json")

GAMES_URL = f"https://api-live.euroleague.net/v2/competitions/E/seasons/{SEASON_CODE}/games?teamCode={TEAM_CODE}"
PEOPLE_URL = f"https://api-live.euroleague.net/v2/competitions/E/seasons/{SEASON_CODE}/clubs/{TEAM_CODE}/people"
BOXSCORE_URL = "https://live.euroleague.net/api/Boxscore?gamecode={gc}&seasoncode=" + SEASON_CODE
PBP_URL = "https://live.euroleague.net/api/PlaybyPlay?gamecode={gc}&seasoncode=" + SEASON_CODE
POINTS_URL = "https://live.euroleague.net/api/Points?gamecode={gc}&seasoncode=" + SEASON_CODE


def safe_div(num, den, mult=1.0, ndigits=2):
    if den is None or den == 0:
        return 0.0
    val = (num / den) * mult
    if not math.isfinite(val):
        return 0.0
    return round(val, ndigits)


def clean_float(val, ndigits=2):
    if val is None or not math.isfinite(val):
        return 0.0
    return round(float(val), ndigits)


def format_player_name(raw_name):
    """Convert 'BALDWIN IV, WADE' -> 'Wade Baldwin IV'."""
    if not raw_name:
        return ""
    raw_name = raw_name.strip()
    if "," in raw_name:
        last, first = [x.strip() for x in raw_name.split(",", 1)]
        full = f"{first} {last}"
    else:
        full = raw_name
    parts = full.split()
    out = []
    roman = {"II", "III", "IV", "V", "JR.", "JR", "SR.", "SR"}
    for p in parts:
        up = p.upper()
        if up in roman:
            out.append(up if up in {"II", "III", "IV", "V"} else p.capitalize())
        else:
            out.append("-".join(sub.capitalize() for sub in p.split("-")))
    return " ".join(out)


def slugify(text):
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def parse_clock(mt):
    if not mt or ":" not in mt:
        return None
    try:
        m, s = mt.strip().split(":")
        return int(m) * 60 + int(s)
    except Exception:
        return None


def parse_bs_min(ms):
    if not ms or ms == "DNP" or ":" not in ms:
        return 0
    m, s = ms.strip().split(":")
    return int(m) * 60 + int(s)


def fetch_data(refresh=False):
    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(PLAYERS_DIR, exist_ok=True)
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})

    games_path = os.path.join(RAW_DIR, "games.json")
    people_path = os.path.join(RAW_DIR, "people.json")

    if refresh or not os.path.exists(games_path):
        r = sess.get(GAMES_URL, timeout=20)
        r.raise_for_status()
        with open(games_path, "w") as f:
            f.write(r.text)

    if refresh or not os.path.exists(people_path):
        r = sess.get(PEOPLE_URL, timeout=20)
        r.raise_for_status()
        with open(people_path, "w") as f:
            f.write(r.text)

    games_data = json.load(open(games_path))
    people_data = json.load(open(people_path))

    completed = sorted(
        [g for g in games_data.get("data", []) if g.get("played") is True],
        key=lambda x: x["round"],
    )

    for g in completed:
        gc = g["gameCode"]
        for name, url in [
            ("boxscore", BOXSCORE_URL.format(gc=gc)),
            ("pbp", PBP_URL.format(gc=gc)),
            ("points", POINTS_URL.format(gc=gc)),
        ]:
            path = os.path.join(RAW_DIR, f"game_{gc}_{name}.json")
            if refresh or not os.path.exists(path):
                r = sess.get(url, timeout=20)
                r.raise_for_status()
                with open(path, "w") as f:
                    f.write(r.text)

    return completed, people_data, sess


def optimize_headshots_for_web(players_out):
    """Resize official headshots to ~320px WebP for the /basketball/ page."""
    ffmpeg = None
    for candidate in ("ffmpeg",):
        from shutil import which
        ffmpeg = which(candidate)
        if ffmpeg:
            break
    if not ffmpeg:
        print("ffmpeg not found; leaving original headshot files in place.")
        return
    import subprocess
    for player in players_out:
        slug = player.get("slug")
        if not slug:
            continue
        src = None
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            candidate = os.path.join(PLAYERS_DIR, f"{slug}{ext}")
            if os.path.exists(candidate) and os.path.getsize(candidate) > 0:
                src = candidate
                break
        if not src:
            continue
        dest = os.path.join(PLAYERS_DIR, f"{slug}.webp")
        if os.path.abspath(src) != os.path.abspath(dest) or os.path.getsize(src) > 80_000:
            subprocess.run(
                [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", src,
                    "-vf", "scale=320:-1:flags=lanczos",
                    "-c:v", "libwebp", "-quality", "82", "-compression_level", "6",
                    dest,
                ],
                check=True,
            )
            if os.path.abspath(src) != os.path.abspath(dest) and src.lower().endswith((".png", ".jpg", ".jpeg")):
                try:
                    os.remove(src)
                except OSError:
                    pass
        player["photo"] = f"players/{slug}.webp"


def download_headshots(people_by_id, active_pids, sess, refresh=False):
    downloaded = {}
    for pid in sorted(active_pids):
        pinfo = people_by_id.get(pid)
        if not pinfo:
            continue
        display_name = format_player_name(pinfo["person"]["name"])
        slug = slugify(display_name)
        hs_url = (pinfo.get("images") or {}).get("headshot") or (pinfo.get("images") or {}).get("action")
        if not hs_url:
            continue
        ext = ".png"
        if ".jpg" in hs_url.lower() or ".jpeg" in hs_url.lower():
            ext = ".jpg"
        elif ".webp" in hs_url.lower():
            ext = ".webp"
        filename = f"{slug}{ext}"
        filepath = os.path.join(PLAYERS_DIR, filename)
        if refresh or not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
            r = sess.get(hs_url, timeout=20)
            r.raise_for_status()
            with open(filepath, "wb") as f:
                f.write(r.content)
        downloaded[pid] = {
            "relPath": f"players/{filename}",
            "absPath": filepath,
            "url": hs_url,
            "bytes": os.path.getsize(filepath),
        }
    return downloaded


def clean_quarter_clocks(evs, qlen):
    """
    Assign a monotonic clock (in seconds remaining, qlen down to 0) to every event
    in a quarter, filtering out single-event clock glitches like an out-of-order
    00:00 buzzer beater placed before 10:00 start-of-quarter subs.
    """
    raw_clocks = []
    for ev in evs:
        pt = (ev.get("PLAYTYPE") or "").strip()
        if pt in ("EP", "EG"):
            raw_clocks.append(0)
        elif pt == "BP":
            raw_clocks.append(qlen)
        else:
            raw_clocks.append(parse_clock(ev.get("MARKERTIME")))

    n = len(evs)
    cleaned = [None] * n
    cur = qlen
    for i, c in enumerate(raw_clocks):
        if c is None:
            cleaned[i] = cur
            continue
        # Detect stray 00:00 or huge forward jump at start of quarter when next events are near cur
        if c < cur - 90:
            # Look ahead at next up to 5 non-None clocks
            future = [rc for rc in raw_clocks[i + 1 : i + 6] if rc is not None]
            if future and max(future) > c + 90 and max(future) <= cur:
                # Glitchy timestamp (e.g., Q1 00:00 shot placed at start of Q2)
                cleaned[i] = cur
                continue
        if c > cur:
            # Clock went backwards slightly (e.g., 03:34 -> 03:35 or 02:00 -> 03:00 typo)
            cleaned[i] = cur
            continue
        cur = c
        cleaned[i] = cur
    return cleaned


def new_stint_bucket():
    return {
        "sec": 0,
        "possOff": 0,
        "possDef": 0,
        "ptsFor": 0,
        "ptsAgainst": 0,
        "tmFgm": 0, "tmFga": 0, "tm3pm": 0, "tmFta": 0, "tmTov": 0, "tmOrb": 0, "tmDrb": 0,
        "oppFgm": 0, "oppFga": 0, "opp3pm": 0, "opp2pa": 0, "oppFta": 0, "oppTov": 0, "oppOrb": 0, "oppDrb": 0,
    }


def add_bucket(dst, src):
    for k in dst:
        dst[k] += src[k]


def compute_four_factors(b, is_team=True):
    if is_team:
        fgm, fga, fg3m, fta, tov, orb, opp_drb, poss = (
            b["tmFgm"], b["tmFga"], b["tm3pm"], b["tmFta"], b["tmTov"], b["tmOrb"], b["oppDrb"], b["possOff"]
        )
    else:
        fgm, fga, fg3m, fta, tov, orb, opp_drb, poss = (
            b["oppFgm"], b["oppFga"], b["opp3pm"], b["oppFta"], b["oppTov"], b["oppOrb"], b["tmDrb"], b["possDef"]
        )
    return {
        "efgPct": safe_div(fgm + 0.5 * fg3m, fga, 100.0),
        "tovPct": safe_div(tov, poss, 100.0),
        "orbPct": safe_div(orb, orb + opp_drb, 100.0),
        "ftr": safe_div(fta, fga, 100.0),
    }


def summarize_bucket(b):
    mins = b["sec"] / 60.0
    ortg = safe_div(b["ptsFor"], b["possOff"], 100.0)
    drtg = safe_div(b["ptsAgainst"], b["possDef"], 100.0)
    net = round(ortg - drtg, 2)
    avg_poss = 0.5 * (b["possOff"] + b["possDef"])
    pace = safe_div(avg_poss, mins, 40.0) if mins > 0 else 0.0
    return {
        "min": round(mins, 1),
        "possOff": b["possOff"],
        "possDef": b["possDef"],
        "ptsFor": b["ptsFor"],
        "ptsAgainst": b["ptsAgainst"],
        "plusMinus": b["ptsFor"] - b["ptsAgainst"],
        "ortg": ortg,
        "drtg": drtg,
        "netRtg": net,
        "pace": pace,
        "teamFourFactors": compute_four_factors(b, True),
        "oppFourFactors": compute_four_factors(b, False),
    }


def classify_shot_zone(x, y, is_three):
    if is_three:
        return "three"
    if x is None or y is None:
        return "midRange"
    dist = math.hypot(x, y)
    if dist <= 150:
        return "rim"
    if abs(x) <= 245 and y <= 423:
        return "paint"
    return "midRange"


def compute_rapm(stints, player_ids, lam=1500.0):
    """
    Weighted Ridge regression on stints for ULK players.
    Since we track ULK 5-man lineups against aggregate opponent, each stint has:
      - offensive target: 100 * ptsFor / possOff - league_avg_ortg (weight = possOff)
      - defensive target: 100 * ptsAgainst / possDef - league_avg_drtg (weight = possDef)
    Returns dict[pid] -> {offRapm, defRapm, totalRapm}.
    """
    idx_map = {pid: i for i, pid in enumerate(player_ids)}
    p = len(player_ids)

    # Filter stints with possessions
    off_rows, off_y, off_w = [], [], []
    def_rows, def_y, def_w = [], [], []

    tot_pf = sum(s["ptsFor"] for s in stints)
    tot_po = sum(s["possOff"] for s in stints)
    tot_pa = sum(s["ptsAgainst"] for s in stints)
    tot_pd = sum(s["possDef"] for s in stints)
    avg_ortg = 100.0 * tot_pf / tot_po if tot_po else 100.0
    avg_drtg = 100.0 * tot_pa / tot_pd if tot_pd else 100.0

    for s in stints:
        row = np.zeros(p, dtype=np.float64)
        for pid in s["lineup"]:
            if pid in idx_map:
                row[idx_map[pid]] = 1.0
        if s["possOff"] > 0:
            off_rows.append(row)
            off_y.append(100.0 * s["ptsFor"] / s["possOff"] - avg_ortg)
            off_w.append(float(s["possOff"]))
        if s["possDef"] > 0:
            def_rows.append(row)
            # Positive defRapm = better defense (allows FEWER points than average)
            def_y.append(avg_drtg - 100.0 * s["ptsAgainst"] / s["possDef"])
            def_w.append(float(s["possDef"]))

    def solve_ridge(rows, y_list, w_list):
        if not rows:
            return np.zeros(p)
        X = np.vstack(rows)
        y = np.array(y_list, dtype=np.float64)
        w = np.array(w_list, dtype=np.float64)
        # Weighted ridge: (X^T W X + lam * I) beta = X^T W y
        Xw = X * w[:, None]
        A = X.T @ Xw + lam * np.eye(p)
        b = Xw.T @ y
        return np.linalg.solve(A, b)

    beta_off = solve_ridge(off_rows, off_y, off_w)
    beta_def = solve_ridge(def_rows, def_y, def_w)

    out = {}
    for pid, i in idx_map.items():
        o = clean_float(beta_off[i], 2)
        d = clean_float(beta_def[i], 2)
        out[pid] = {
            "offRapm": o,
            "defRapm": d,
            "totalRapm": clean_float(o + d, 2),
        }
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="Re-fetch all API payloads")
    args = parser.parse_args()

    completed, people_data, sess = fetch_data(refresh=args.refresh)
    people_by_id = {}
    for p in people_data:
        code = "P" + p["person"]["code"].strip()
        people_by_id[code] = p

    # Accumulators
    player_bs = defaultdict(lambda: {
        "gp": 0, "gs": 0, "secBs": 0, "pts": 0,
        "fg2m": 0, "fg2a": 0, "fg3m": 0, "fg3a": 0, "ftm": 0, "fta": 0,
        "orb": 0, "drb": 0, "reb": 0, "ast": 0, "stl": 0, "blk": 0,
        "blkAgainst": 0, "tov": 0, "pf": 0, "pfd": 0, "pir": 0, "plusMinus": 0,
        "pieNum": 0.0, "pieDen": 0.0, "gameScoreSum": 0.0, "rawName": "", "dorsal": ""
    })

    # On/off buckets per player
    player_on = defaultdict(new_stint_bucket)
    player_off = defaultdict(new_stint_bucket)
    team_total_bucket = new_stint_bucket()

    # Lineup buckets
    lineup_5 = defaultdict(new_stint_bucket)
    lineup_3 = defaultdict(new_stint_bucket)
    lineup_2 = defaultdict(new_stint_bucket)

    # All individual stints for RAPM
    all_stints = []

    # Assisted vs unassisted
    player_ast_fg = defaultdict(lambda: {
        "fg2_ast": 0, "fg2_unast": 0, "fg3_ast": 0, "fg3_unast": 0
    })

    # Assist network: (passer, scorer) -> counts
    assist_pairs = defaultdict(lambda: {"ast2p": 0, "ast3p": 0, "astFt": 0, "ptsCreated": 0})
    player_ast_created = defaultdict(lambda: {"ast2p": 0, "ast3p": 0, "astFt": 0, "ast2pPts": 0, "ast3pPts": 0, "astFtPts": 0})

    # Quarter splits
    def new_q_split():
        return {"sec": 0, "pts": 0, "fgm": 0, "fga": 0, "fg3m": 0, "fg3a": 0, "ftm": 0, "fta": 0, "plusMinus": 0}
    player_quarters = defaultdict(lambda: {q: new_q_split() for q in ("Q1", "Q2", "Q3", "Q4", "OT")})
    team_quarters = {q: new_q_split() for q in ("Q1", "Q2", "Q3", "Q4", "OT")}

    # Clutch (last 2:00 of Q4 + all OT, margin <= 5)
    def new_clutch():
        return {
            "gamesSet": set(), "sec": 0, "pts": 0,
            "fgm": 0, "fga": 0, "fg3m": 0, "fg3a": 0, "ftm": 0, "fta": 0,
            "ast": 0, "tov": 0, "stl": 0, "blk": 0, "plusMinus": 0,
            "onCourtTmFga": 0, "onCourtTmFta": 0, "onCourtTmTov": 0,
        }
    player_clutch = defaultdict(new_clutch)
    team_clutch = new_clutch()

    # Situational: And-1, ATO, Second-Chance, Points off Turnovers
    player_and1 = defaultdict(int)
    def new_sit():
        return {"poss": 0, "pts": 0, "fgm": 0, "fga": 0, "tov": 0}
    team_ato = new_sit()
    player_ato = defaultdict(new_sit)
    team_sc = new_sit()
    player_sc = defaultdict(new_sit)
    team_pot = new_sit()
    player_pot = defaultdict(new_sit)

    # Official Points API tags & shot charts
    player_shots = defaultdict(list)
    player_zones = defaultdict(lambda: {z: {"fgm": 0, "fga": 0} for z in ("rim", "paint", "midRange", "three")})
    player_points_tags = defaultdict(lambda: {"fastbreakPts": 0, "secondChancePts": 0, "potPts": 0})
    team_points_tags = {"fastbreakPts": 0, "secondChancePts": 0, "potPts": 0}

    # Minute reconstruction diagnostics
    minute_diffs = []
    games_summary = []
    wins = 0
    losses = 0

    for g in completed:
        gc = g["gameCode"]
        rnd = g["round"]
        is_home = g["local"]["club"]["code"] == TEAM_CODE
        fb_side = g["local"] if is_home else g["road"]
        opp_side = g["road"] if is_home else g["local"]
        fb_score_final = int(fb_side["score"])
        opp_score_final = int(opp_side["score"])
        res_wl = "W" if fb_score_final > opp_score_final else "L"
        if res_wl == "W":
            wins += 1
        else:
            losses += 1

        bs = json.load(open(os.path.join(RAW_DIR, f"game_{gc}_boxscore.json")))
        pbp = json.load(open(os.path.join(RAW_DIR, f"game_{gc}_pbp.json")))
        pts_api = json.load(open(os.path.join(RAW_DIR, f"game_{gc}_points.json")))

        # Quarter scores from game feed
        def extract_partials(side):
            p = side.get("partials") or {}
            qs = [p.get("partials1", 0), p.get("partials2", 0), p.get("partials3", 0), p.get("partials4", 0)]
            ep = p.get("extraPeriods") or {}
            for k in sorted(ep.keys()):
                qs.append(ep[k])
            return qs

        fb_qs = extract_partials(fb_side)
        opp_qs = extract_partials(opp_side)

        # --- BOX SCORE AGGREGATION ---
        # Compute game-level PIE denominator (both teams combined)
        game_pie_den = 0.0
        ulk_bs_game = {}
        ulk_starters = set()
        ulk_played_game = set()
        ulk_team_pts_sum = 0

        for st in bs["Stats"]:
            for ps in st["PlayersStats"]:
                m_sec = parse_bs_min(ps.get("Minutes"))
                fgm = int(ps.get("FieldGoalsMade2", 0)) + int(ps.get("FieldGoalsMade3", 0))
                fga = int(ps.get("FieldGoalsAttempted2", 0)) + int(ps.get("FieldGoalsAttempted3", 0))
                ftm = int(ps.get("FreeThrowsMade", 0))
                fta = int(ps.get("FreeThrowsAttempted", 0))
                orb = int(ps.get("OffensiveRebounds", 0))
                drb = int(ps.get("DefensiveRebounds", 0))
                ast = int(ps.get("Assistances", 0))
                stl = int(ps.get("Steals", 0))
                blk = int(ps.get("BlocksFavour", 0))
                pf = int(ps.get("FoulsCommited", 0))
                tov = int(ps.get("Turnovers", 0))
                pts = int(ps.get("Points", 0))

                p_pie = pts + fgm + ftm - fga - fta + drb + 0.5 * orb + ast + stl + 0.5 * blk - pf - tov
                game_pie_den += p_pie

                if ps.get("Team", "").strip() == TEAM_CODE:
                    pid = ps["Player_ID"].strip()
                    ulk_team_pts_sum += pts
                    if ps.get("IsStarter") == 1:
                        ulk_starters.add(pid)
                    if m_sec > 0 or ps.get("IsStarter") == 1:
                        ulk_played_game.add(pid)
                        ulk_bs_game[pid] = (ps, m_sec, p_pie)

        assert ulk_team_pts_sum == fb_score_final, f"Game {gc}: player pts {ulk_team_pts_sum} != {fb_score_final}"

        for pid, (ps, m_sec, p_pie) in ulk_bs_game.items():
            d = player_bs[pid]
            d["rawName"] = ps["Player"]
            d["dorsal"] = str(ps.get("Dorsal", "")).strip()
            d["gp"] += 1
            if ps.get("IsStarter") == 1:
                d["gs"] += 1
            d["secBs"] += m_sec
            fg2m = int(ps.get("FieldGoalsMade2", 0))
            fg2a = int(ps.get("FieldGoalsAttempted2", 0))
            fg3m = int(ps.get("FieldGoalsMade3", 0))
            fg3a = int(ps.get("FieldGoalsAttempted3", 0))
            ftm = int(ps.get("FreeThrowsMade", 0))
            fta = int(ps.get("FreeThrowsAttempted", 0))
            orb = int(ps.get("OffensiveRebounds", 0))
            drb = int(ps.get("DefensiveRebounds", 0))
            reb = int(ps.get("TotalRebounds", 0))
            ast = int(ps.get("Assistances", 0))
            stl = int(ps.get("Steals", 0))
            blk = int(ps.get("BlocksFavour", 0))
            blka = int(ps.get("BlocksAgainst", 0))
            tov = int(ps.get("Turnovers", 0))
            pf = int(ps.get("FoulsCommited", 0))
            pfd = int(ps.get("FoulsReceived", 0))
            pir = int(ps.get("Valuation", 0))
            pm = int(ps.get("Plusminus", 0))
            pts = int(ps.get("Points", 0))

            d["pts"] += pts
            d["fg2m"] += fg2m; d["fg2a"] += fg2a
            d["fg3m"] += fg3m; d["fg3a"] += fg3a
            d["ftm"] += ftm; d["fta"] += fta
            d["orb"] += orb; d["drb"] += drb; d["reb"] += reb
            d["ast"] += ast; d["stl"] += stl; d["blk"] += blk
            d["blkAgainst"] += blka; d["tov"] += tov
            d["pf"] += pf; d["pfd"] += pfd; d["pir"] += pir
            d["plusMinus"] += pm
            d["pieNum"] += p_pie
            d["pieDen"] += game_pie_den

            fgm = fg2m + fg3m
            fga = fg2a + fg3a
            gsc = pts + 0.4 * fgm - 0.7 * fga - 0.4 * (fta - ftm) + 0.7 * orb + 0.3 * drb + stl + 0.7 * ast + 0.7 * blk - 0.4 * pf - tov
            d["gameScoreSum"] += gsc

        # --- SHOT CHART & POINTS API ---
        for row in pts_api.get("Rows", []):
            if (row.get("TEAM") or "").strip() != TEAM_CODE:
                continue
            pid = (row.get("ID_PLAYER") or "").strip()
            act = (row.get("ID_ACTION") or "").strip()
            pts_val = int(row.get("POINTS") or 0)
            fb_flag = str(row.get("FASTBREAK")) == "1"
            sc_flag = str(row.get("SECOND_CHANCE")) == "1"
            pot_flag = str(row.get("POINTS_OFF_TURNOVER")) == "1"

            if pts_val > 0:
                if fb_flag:
                    player_points_tags[pid]["fastbreakPts"] += pts_val
                    team_points_tags["fastbreakPts"] += pts_val
                if sc_flag:
                    player_points_tags[pid]["secondChancePts"] += pts_val
                    team_points_tags["secondChancePts"] += pts_val
                if pot_flag:
                    player_points_tags[pid]["potPts"] += pts_val
                    team_points_tags["potPts"] += pts_val

            if act in ("2FGM", "2FGA", "3FGM", "3FGA"):
                x = row.get("COORD_X")
                y = row.get("COORD_Y")
                is_three = act.startswith("3")
                made = act.endswith("M")
                zone = classify_shot_zone(x, y, is_three)
                player_zones[pid][zone]["fga"] += 1
                if made:
                    player_zones[pid][zone]["fgm"] += 1
                minute_num = int(row.get("MINUTE") or 1)
                q_label = "OT" if minute_num > 40 else f"Q{min(4, (minute_num - 1) // 10 + 1)}"
                player_shots[pid].append({
                    "x": x, "y": y, "made": made, "pts": 3 if is_three else 2,
                    "zone": zone, "q": q_label, "clock": (row.get("CONSOLE") or "").strip(),
                    "gc": gc, "r": rnd, "opp": opp_side["club"]["code"],
                    "fb": fb_flag, "sc": sc_flag, "pot": pot_flag,
                })

        # --- PLAY-BY-PLAY SIMULATION ---
        code_a = (pbp.get("CodeTeamA") or "").strip()
        ulk_is_a = (code_a == TEAM_CODE)

        on_court = set(ulk_starters)
        recon_sec = defaultdict(int)
        game_bucket = new_stint_bucket()

        # Track current score dynamically
        cur_fb_score = 0
        cur_opp_score = 0

        # Active stint state for RAPM & lineup accumulation
        cur_stint = new_stint_bucket()
        cur_stint_lineup = tuple(sorted(on_court))

        def flush_stint():
            nonlocal cur_stint, cur_stint_lineup
            if cur_stint["sec"] > 0 or cur_stint["possOff"] > 0 or cur_stint["possDef"] > 0 or cur_stint["ptsFor"] > 0 or cur_stint["ptsAgainst"] > 0:
                lu = cur_stint_lineup
                add_bucket(team_total_bucket, cur_stint)
                add_bucket(game_bucket, cur_stint)
                if len(lu) == 5:
                    add_bucket(lineup_5[lu], cur_stint)
                    for trio in combinations(lu, 3):
                        add_bucket(lineup_3[trio], cur_stint)
                    for pair in combinations(lu, 2):
                        add_bucket(lineup_2[pair], cur_stint)
                    all_stints.append({"lineup": lu, **cur_stint})
                lu_set = set(lu)
                for p in ulk_played_game:
                    if p in lu_set:
                        add_bucket(player_on[p], cur_stint)
                    else:
                        add_bucket(player_off[p], cur_stint)
            cur_stint = new_stint_bucket()
            cur_stint_lineup = tuple(sorted(on_court))

        quarters = [
            ("FirstQuarter", "Q1", 600),
            ("SecondQuarter", "Q2", 600),
            ("ThirdQuarter", "Q3", 600),
            ("ForthQuarter", "Q4", 600),
        ]
        if pbp.get("ExtraTime"):
            quarters.append(("ExtraTime", "OT", 300))

        for qk, q_label, qlen in quarters:
            evs = pbp.get(qk) or []
            clocks = clean_quarter_clocks(evs, qlen)
            cur_clock = qlen

            # Possession state within quarter
            poss_team = None  # "ULK" or "OPP"
            # Situational possession flags for ULK offense
            ato_active = False
            ato_counted = False
            sc_active = False
            sc_counted = False
            pot_active = False
            pot_counted = False
            # Track who acted on ATO/SC/POT
            pending_ulk_timeout = False

            def end_ulk_poss():
                nonlocal poss_team, ato_active, ato_counted, sc_active, sc_counted, pot_active, pot_counted
                cur_stint["possOff"] += 1
                poss_team = None
                ato_active = False; ato_counted = False
                sc_active = False; sc_counted = False
                pot_active = False; pot_counted = False

            def end_opp_poss():
                nonlocal poss_team
                cur_stint["possDef"] += 1
                poss_team = None

            def start_ulk_poss(from_opp_tov=False):
                nonlocal poss_team, ato_active, ato_counted, sc_active, sc_counted, pot_active, pot_counted, pending_ulk_timeout
                poss_team = "ULK"
                if pending_ulk_timeout:
                    ato_active = True
                    ato_counted = False
                    pending_ulk_timeout = False
                if from_opp_tov:
                    pot_active = True
                    pot_counted = False

            # Helper to check if current event is the last FT of a trip
            def is_last_ft_of_trip(idx):
                ev_i = evs[idx]
                tm_i = (ev_i.get("CODETEAM") or "").strip()
                clk_i = clocks[idx]
                for j in range(idx + 1, min(len(evs), idx + 8)):
                    ev_j = evs[j]
                    pt_j = (ev_j.get("PLAYTYPE") or "").strip()
                    tm_j = (ev_j.get("CODETEAM") or "").strip()
                    if clocks[j] < clk_i:
                        break
                    if pt_j in ("FTM", "FTA") and tm_j == tm_i:
                        return False
                    if pt_j in ("D", "O", "2FGM", "2FGA", "3FGM", "3FGA", "TO"):
                        break
                return True

            # Check if a FT trip is a technical/unsportsmanlike (team retains possession)
            def is_retained_poss_ft(idx):
                clk_i = clocks[idx]
                for j in range(idx - 1, max(-1, idx - 8), -1):
                    if clocks[j] > clk_i:
                        break
                    pt_j = (evs[j].get("PLAYTYPE") or "").strip()
                    if pt_j in ("CMT1", "CMT2", "CMU_FL", "CMU_DI", "CMTI", "C", "B"):
                        return True
                    if pt_j in ("CM", "OF"):
                        return False
                return False

            for i, ev in enumerate(evs):
                pt = (ev.get("PLAYTYPE") or "").strip()
                tm = (ev.get("CODETEAM") or "").strip()
                pid = (ev.get("PLAYER_ID") or "").strip()
                clk = clocks[i]
                is_ulk = (tm == TEAM_CODE)

                # Advance time
                if clk < cur_clock:
                    dt = cur_clock - clk
                    cur_stint["sec"] += dt
                    for p in on_court:
                        recon_sec[p] += dt
                        player_quarters[p][q_label]["sec"] += dt
                    team_quarters[q_label]["sec"] += dt

                    # Clutch time: last 2:00 of Q4 (clk <= 120) or all OT, margin <= 5
                    if abs(cur_fb_score - cur_opp_score) <= 5:
                        if q_label == "OT":
                            c_dt = dt
                        elif q_label == "Q4":
                            # Overlap of [clk, cur_clock] with [0, 120]
                            hi = min(cur_clock, 120)
                            lo = min(clk, 120)
                            c_dt = max(0, hi - lo)
                        else:
                            c_dt = 0
                        if c_dt > 0:
                            team_clutch["sec"] += c_dt
                            team_clutch["gamesSet"].add(gc)
                            for p in on_court:
                                player_clutch[p]["sec"] += c_dt
                                player_clutch[p]["gamesSet"].add(gc)
                    cur_clock = clk

                # Determine if THIS event is in clutch
                in_clutch = (
                    abs(cur_fb_score - cur_opp_score) <= 5
                    and ((q_label == "Q4" and clk <= 120) or q_label == "OT")
                )

                # Handle substitutions (flush stint first!)
                if is_ulk and pt in ("IN", "OUT"):
                    flush_stint()
                    if pt == "IN":
                        on_court.add(pid)
                    else:
                        on_court.discard(pid)
                    cur_stint_lineup = tuple(sorted(on_court))
                    continue

                # Handle ULK timeout
                if pt == "TOUT" and is_ulk:
                    pending_ulk_timeout = True
                    continue

                # If ULK has a live offensive event and timeout was just called, activate ATO
                if is_ulk and pt in ("2FGM", "2FGA", "3FGM", "3FGA", "TO", "FTM", "FTA"):
                    if pending_ulk_timeout:
                        ato_active = True
                        ato_counted = False
                        pending_ulk_timeout = False
                    if poss_team != "ULK":
                        poss_team = "ULK"

                # --- SCORING & EVENT PROCESSING ---
                pts_scored = 0
                if pt == "2FGM":
                    pts_scored = 2
                elif pt == "3FGM":
                    pts_scored = 3
                elif pt == "FTM":
                    pts_scored = 1

                if is_ulk:
                    # Situational possession start counting
                    if pt in ("2FGM", "2FGA", "3FGM", "3FGA", "TO", "FTM", "FTA"):
                        if ato_active and not ato_counted:
                            team_ato["poss"] += 1
                            ato_counted = True
                            if pid:
                                player_ato[pid]["poss"] += 1
                        if sc_active and not sc_counted:
                            team_sc["poss"] += 1
                            sc_counted = True
                            if pid:
                                player_sc[pid]["poss"] += 1
                        if pot_active and not pot_counted:
                            team_pot["poss"] += 1
                            pot_counted = True
                            if pid:
                                player_pot[pid]["poss"] += 1

                    if pt in ("2FGM", "2FGA", "3FGM", "3FGA"):
                        cur_stint["tmFga"] += 1
                        if pid:
                            player_quarters[pid][q_label]["fga"] += 1
                            if pt.startswith("3"):
                                player_quarters[pid][q_label]["fg3a"] += 1
                        team_quarters[q_label]["fga"] += 1
                        if pt.startswith("3"):
                            team_quarters[q_label]["fg3a"] += 1

                        if ato_active:
                            team_ato["fga"] += 1
                            if pid: player_ato[pid]["fga"] += 1
                        if sc_active:
                            team_sc["fga"] += 1
                            if pid: player_sc[pid]["fga"] += 1
                        if pot_active:
                            team_pot["fga"] += 1
                            if pid: player_pot[pid]["fga"] += 1

                        if in_clutch:
                            team_clutch["fga"] += 1
                            team_clutch["gamesSet"].add(gc)
                            for p in on_court:
                                player_clutch[p]["onCourtTmFga"] += 1
                            if pid:
                                player_clutch[pid]["fga"] += 1
                                player_clutch[pid]["gamesSet"].add(gc)
                                if pt.startswith("3"):
                                    player_clutch[pid]["fg3a"] += 1
                            if pt.startswith("3"):
                                team_clutch["fg3a"] += 1

                        if pt in ("2FGM", "3FGM"):
                            cur_stint["tmFgm"] += 1
                            if pt == "3FGM":
                                cur_stint["tm3pm"] += 1
                            cur_stint["ptsFor"] += pts_scored
                            if pid:
                                player_quarters[pid][q_label]["fgm"] += 1
                                player_quarters[pid][q_label]["pts"] += pts_scored
                                if pt == "3FGM":
                                    player_quarters[pid][q_label]["fg3m"] += 1
                            team_quarters[q_label]["fgm"] += 1
                            team_quarters[q_label]["pts"] += pts_scored
                            if pt == "3FGM":
                                team_quarters[q_label]["fg3m"] += 1
                            for p in on_court:
                                player_quarters[p][q_label]["plusMinus"] += pts_scored
                            team_quarters[q_label]["plusMinus"] += pts_scored

                            if ato_active:
                                team_ato["fgm"] += 1; team_ato["pts"] += pts_scored
                                if pid: player_ato[pid]["fgm"] += 1; player_ato[pid]["pts"] += pts_scored
                            if sc_active:
                                team_sc["fgm"] += 1; team_sc["pts"] += pts_scored
                                if pid: player_sc[pid]["fgm"] += 1; player_sc[pid]["pts"] += pts_scored
                            if pot_active:
                                team_pot["fgm"] += 1; team_pot["pts"] += pts_scored
                                if pid: player_pot[pid]["fgm"] += 1; player_pot[pid]["pts"] += pts_scored

                            if in_clutch:
                                team_clutch["fgm"] += 1; team_clutch["pts"] += pts_scored
                                team_clutch["plusMinus"] += pts_scored
                                if pt == "3FGM": team_clutch["fg3m"] += 1
                                if pid:
                                    player_clutch[pid]["fgm"] += 1
                                    player_clutch[pid]["pts"] += pts_scored
                                    if pt == "3FGM": player_clutch[pid]["fg3m"] += 1
                                for p in on_court:
                                    player_clutch[p]["plusMinus"] += pts_scored

                            # Check if assisted (look ahead for AS by ULK within 3s; EuroLeague often logs AS 1s after FG)
                            assisted_by = None
                            for j in range(i + 1, min(len(evs), i + 5)):
                                if clocks[j] < clk - 3:
                                    break
                                if (evs[j].get("PLAYTYPE") or "").strip() == "AS" and (evs[j].get("CODETEAM") or "").strip() == TEAM_CODE:
                                    assisted_by = (evs[j].get("PLAYER_ID") or "").strip()
                                    break
                                if (evs[j].get("PLAYTYPE") or "").strip() in ("2FGM", "3FGM", "2FGA", "3FGA", "TO"):
                                    break

                            if pid:
                                if pt == "2FGM":
                                    if assisted_by:
                                        player_ast_fg[pid]["fg2_ast"] += 1
                                    else:
                                        player_ast_fg[pid]["fg2_unast"] += 1
                                else:
                                    if assisted_by:
                                        player_ast_fg[pid]["fg3_ast"] += 1
                                    else:
                                        player_ast_fg[pid]["fg3_unast"] += 1

                            # Check And-1: RV by same player + FT at same clock
                            has_rv = False
                            has_ft = False
                            for j in range(i + 1, min(len(evs), i + 8)):
                                if clocks[j] < clk:
                                    break
                                pt_j = (evs[j].get("PLAYTYPE") or "").strip()
                                pid_j = (evs[j].get("PLAYER_ID") or "").strip()
                                if pt_j == "RV" and pid_j == pid:
                                    has_rv = True
                                if pt_j in ("FTM", "FTA") and pid_j == pid:
                                    has_ft = True
                            if has_rv and has_ft and pid:
                                player_and1[pid] += 1
                                # Possession continues until the bonus FT finishes!
                            else:
                                end_ulk_poss()

                            cur_fb_score += pts_scored

                    elif pt in ("FTM", "FTA"):
                        cur_stint["tmFta"] += 1
                        if pid:
                            player_quarters[pid][q_label]["fta"] += 1
                        team_quarters[q_label]["fta"] += 1
                        if in_clutch:
                            team_clutch["fta"] += 1
                            for p in on_court:
                                player_clutch[p]["onCourtTmFta"] += 1
                            if pid:
                                player_clutch[pid]["fta"] += 1
                                player_clutch[pid]["gamesSet"].add(gc)
                        if pt == "FTM":
                            cur_stint["ptsFor"] += 1
                            if pid:
                                player_quarters[pid][q_label]["ftm"] += 1
                                player_quarters[pid][q_label]["pts"] += 1
                            team_quarters[q_label]["ftm"] += 1
                            team_quarters[q_label]["pts"] += 1
                            for p in on_court:
                                player_quarters[p][q_label]["plusMinus"] += 1
                            team_quarters[q_label]["plusMinus"] += 1
                            if ato_active:
                                team_ato["pts"] += 1
                                if pid: player_ato[pid]["pts"] += 1
                            if sc_active:
                                team_sc["pts"] += 1
                                if pid: player_sc[pid]["pts"] += 1
                            if pot_active:
                                team_pot["pts"] += 1
                                if pid: player_pot[pid]["pts"] += 1
                            if in_clutch:
                                team_clutch["ftm"] += 1; team_clutch["pts"] += 1
                                team_clutch["plusMinus"] += 1
                                if pid:
                                    player_clutch[pid]["ftm"] += 1
                                    player_clutch[pid]["pts"] += 1
                                for p in on_court:
                                    player_clutch[p]["plusMinus"] += 1
                            cur_fb_score += 1
                            if is_last_ft_of_trip(i) and not is_retained_poss_ft(i):
                                end_ulk_poss()

                    elif pt == "AS":
                        if in_clutch:
                            team_clutch["ast"] += 1
                            if pid:
                                player_clutch[pid]["ast"] += 1
                        # Link AS to preceding 2FGM, 3FGM, or FTM trip by ULK (allow up to 3s offset)
                        linked = False
                        for j in range(i - 1, max(-1, i - 6), -1):
                            if clocks[j] > clk + 3:
                                break
                            pe = evs[j]
                            if (pe.get("CODETEAM") or "").strip() != TEAM_CODE:
                                continue
                            ppt = (pe.get("PLAYTYPE") or "").strip()
                            spid = (pe.get("PLAYER_ID") or "").strip()
                            if ppt == "2FGM" and pid and spid:
                                assist_pairs[(pid, spid)]["ast2p"] += 1
                                assist_pairs[(pid, spid)]["ptsCreated"] += 2
                                player_ast_created[pid]["ast2p"] += 1
                                player_ast_created[pid]["ast2pPts"] += 2
                                linked = True
                                break
                            elif ppt == "3FGM" and pid and spid:
                                assist_pairs[(pid, spid)]["ast3p"] += 1
                                assist_pairs[(pid, spid)]["ptsCreated"] += 3
                                player_ast_created[pid]["ast3p"] += 1
                                player_ast_created[pid]["ast3pPts"] += 3
                                linked = True
                                break
                            elif ppt == "FTM" and pid and spid:
                                # Count total FTMs by spid at this timestamp
                                ft_pts = 0
                                for k in range(max(0, i - 4), min(len(evs), i + 5)):
                                    if clocks[k] == clk and (evs[k].get("PLAYTYPE") or "").strip() == "FTM" and (evs[k].get("PLAYER_ID") or "").strip() == spid:
                                        ft_pts += 1
                                ft_pts = max(1, ft_pts)
                                assist_pairs[(pid, spid)]["astFt"] += 1
                                assist_pairs[(pid, spid)]["ptsCreated"] += ft_pts
                                player_ast_created[pid]["astFt"] += 1
                                player_ast_created[pid]["astFtPts"] += ft_pts
                                linked = True
                                break

                    elif pt == "TO":
                        cur_stint["tmTov"] += 1
                        if ato_active:
                            team_ato["tov"] += 1
                            if pid: player_ato[pid]["tov"] += 1
                        if sc_active:
                            team_sc["tov"] += 1
                            if pid: player_sc[pid]["tov"] += 1
                        if pot_active:
                            team_pot["tov"] += 1
                            if pid: player_pot[pid]["tov"] += 1
                        if in_clutch:
                            team_clutch["tov"] += 1
                            for p in on_court:
                                player_clutch[p]["onCourtTmTov"] += 1
                            if pid:
                                player_clutch[pid]["tov"] += 1
                        end_ulk_poss()

                    elif pt == "O":
                        cur_stint["tmOrb"] += 1
                        # Offensive rebound starts a second-chance sequence (same possession continues, mark sc_active)
                        sc_active = True
                        sc_counted = False

                    elif pt == "D":
                        cur_stint["tmDrb"] += 1
                        end_opp_poss()
                        start_ulk_poss(from_opp_tov=False)

                    elif pt == "ST":
                        if in_clutch:
                            team_clutch["stl"] += 1
                            if pid: player_clutch[pid]["stl"] += 1

                    elif pt == "FV":
                        if in_clutch:
                            team_clutch["blk"] += 1
                            if pid: player_clutch[pid]["blk"] += 1

                else:
                    # OPPONENT EVENT
                    if pt in ("2FGM", "2FGA", "3FGM", "3FGA"):
                        cur_stint["oppFga"] += 1
                        if pt in ("2FGM", "2FGA"):
                            cur_stint["opp2pa"] += 1
                        if pt in ("2FGM", "3FGM"):
                            cur_stint["oppFgm"] += 1
                            if pt == "3FGM":
                                cur_stint["opp3pm"] += 1
                            cur_stint["ptsAgainst"] += pts_scored
                            for p in on_court:
                                player_quarters[p][q_label]["plusMinus"] -= pts_scored
                            team_quarters[q_label]["plusMinus"] -= pts_scored
                            if in_clutch:
                                team_clutch["plusMinus"] -= pts_scored
                                for p in on_court:
                                    player_clutch[p]["plusMinus"] -= pts_scored
                            # Check if opponent got an And-1 (bonus FT at same clock)
                            opp_and1 = False
                            for j in range(i + 1, min(len(evs), i + 7)):
                                if clocks[j] < clk:
                                    break
                                pt_j = (evs[j].get("PLAYTYPE") or "").strip()
                                if pt_j in ("FTM", "FTA") and (evs[j].get("CODETEAM") or "").strip() == tm:
                                    opp_and1 = True
                                    break
                            if not opp_and1:
                                end_opp_poss()
                            cur_opp_score += pts_scored

                    elif pt in ("FTM", "FTA"):
                        cur_stint["oppFta"] += 1
                        if pt == "FTM":
                            cur_stint["ptsAgainst"] += 1
                            for p in on_court:
                                player_quarters[p][q_label]["plusMinus"] -= 1
                            team_quarters[q_label]["plusMinus"] -= 1
                            if in_clutch:
                                team_clutch["plusMinus"] -= 1
                                for p in on_court:
                                    player_clutch[p]["plusMinus"] -= 1
                            cur_opp_score += 1
                            if is_last_ft_of_trip(i) and not is_retained_poss_ft(i):
                                end_opp_poss()

                    elif pt == "TO":
                        cur_stint["oppTov"] += 1
                        end_opp_poss()
                        start_ulk_poss(from_opp_tov=True)

                    elif pt == "O":
                        cur_stint["oppOrb"] += 1

                    elif pt == "D":
                        cur_stint["oppDrb"] += 1
                        end_ulk_poss()

            # Flush remaining clock at end of quarter
            if cur_clock > 0:
                cur_stint["sec"] += cur_clock
                for p in on_court:
                    recon_sec[p] += cur_clock
                    player_quarters[p][q_label]["sec"] += cur_clock
                team_quarters[q_label]["sec"] += cur_clock
                if abs(cur_fb_score - cur_opp_score) <= 5:
                    c_dt = cur_clock if q_label == "OT" else (min(cur_clock, 120) if q_label == "Q4" else 0)
                    if c_dt > 0:
                        team_clutch["sec"] += c_dt
                        for p in on_court:
                            player_clutch[p]["sec"] += c_dt
                cur_clock = 0
            flush_stint()

        # Verify reconstructed minutes vs box score minutes for this game
        for pid, (ps, m_sec, _) in ulk_bs_game.items():
            minute_diffs.append((abs(recon_sec.get(pid, 0) - m_sec), gc, pid, recon_sec.get(pid, 0), m_sec))

        gb_sum = summarize_bucket(game_bucket)
        games_summary.append({
            "round": rnd,
            "gameCode": gc,
            "date": (g.get("date") or "")[:10],
            "homeAway": "H" if is_home else "A",
            "opponent": opp_side["club"].get("abbreviatedName") or opp_side["club"].get("name"),
            "opponentFullName": opp_side["club"].get("name"),
            "opponentCode": opp_side["club"]["code"],
            "opponentCrest": (opp_side["club"].get("images") or {}).get("crest"),
            "fbScore": fb_score_final,
            "oppScore": opp_score_final,
            "result": res_wl,
            "margin": fb_score_final - opp_score_final,
            "isOT": len(fb_qs) > 4,
            "quarterScores": {"fb": fb_qs, "opp": opp_qs},
            "attendance": g.get("audience"),
            "venue": (g.get("venue") or {}).get("name"),
            "gameUrl": f"https://www.euroleaguebasketball.com/en/euroleague/game-center/2026-27/{slugify(g['local']['club']['name'])}-{slugify(g['road']['club']['name'])}/{SEASON_CODE}/{gc}/",
            "analytics": gb_sum,
        })

    # Download official player headshots
    active_pids = sorted(player_bs.keys())
    headshots = download_headshots(people_by_id, active_pids, sess, refresh=args.refresh)

    # Compute Ridge RAPM
    rapm_map = compute_rapm(all_stints, active_pids, lam=1500.0)

    # Build player records
    today = date(2026, 12, 28)
    players_out = []
    player_meta_lookup = {}

    for pid in active_pids:
        bs_d = player_bs[pid]
        pinfo = people_by_id.get(pid) or {}
        person = pinfo.get("person") or {}
        display_name = format_player_name(person.get("name") or bs_d["rawName"])
        slug = slugify(display_name)
        player_meta_lookup[pid] = {"id": pid, "name": display_name, "slug": slug}

        bdate_str = (person.get("birthDate") or "")[:10]
        age = None
        if bdate_str and len(bdate_str) == 10:
            try:
                bd = datetime.strptime(bdate_str, "%Y-%m-%d").date()
                age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
            except Exception:
                pass

        mins = bs_d["secBs"] / 60.0
        gp = bs_d["gp"]
        fgm = bs_d["fg2m"] + bs_d["fg3m"]
        fga = bs_d["fg2a"] + bs_d["fg3a"]
        pts = bs_d["pts"]
        ftm = bs_d["ftm"]
        fta = bs_d["fta"]
        tov = bs_d["tov"]
        ast = bs_d["ast"]

        on_b = player_on[pid]
        off_b = player_off[pid]
        on_sum = summarize_bucket(on_b)
        off_sum = summarize_bucket(off_b)
        diff_sum = {
            "ortg": clean_float(on_sum["ortg"] - off_sum["ortg"]),
            "drtg": clean_float(on_sum["drtg"] - off_sum["drtg"]),
            "netRtg": clean_float(on_sum["netRtg"] - off_sum["netRtg"]),
            "pace": clean_float(on_sum["pace"] - off_sum["pace"]),
            "teamEfgPct": clean_float(on_sum["teamFourFactors"]["efgPct"] - off_sum["teamFourFactors"]["efgPct"]),
            "oppEfgPct": clean_float(on_sum["oppFourFactors"]["efgPct"] - off_sum["oppFourFactors"]["efgPct"]),
            "teamTovPct": clean_float(on_sum["teamFourFactors"]["tovPct"] - off_sum["teamFourFactors"]["tovPct"]),
            "oppTovPct": clean_float(on_sum["oppFourFactors"]["tovPct"] - off_sum["oppFourFactors"]["tovPct"]),
            "teamOrbPct": clean_float(on_sum["teamFourFactors"]["orbPct"] - off_sum["teamFourFactors"]["orbPct"]),
            "oppOrbPct": clean_float(on_sum["oppFourFactors"]["orbPct"] - off_sum["oppFourFactors"]["orbPct"]),
            "teamFtr": clean_float(on_sum["teamFourFactors"]["ftr"] - off_sum["teamFourFactors"]["ftr"]),
            "oppFtr": clean_float(on_sum["oppFourFactors"]["ftr"] - off_sum["oppFourFactors"]["ftr"]),
        }

        used_poss = fga + 0.44 * fta + tov
        on_tm_used = on_b["tmFga"] + 0.44 * on_b["tmFta"] + on_b["tmTov"]
        usg_pct = safe_div(used_poss, on_tm_used, 100.0)
        ast_pct = safe_div(ast, max(1, on_b["tmFgm"] - fgm), 100.0)
        tov_pct = safe_div(tov, used_poss, 100.0)
        ast_to = safe_div(ast, tov, 1.0) if tov > 0 else float(ast)
        ppp = safe_div(pts, used_poss, 1.0, 3)

        # Rebounding & Defense rates (on-court exact PBP denominators)
        orb_pct = safe_div(bs_d["orb"], on_b["tmOrb"] + on_b["oppDrb"], 100.0)
        drb_pct = safe_div(bs_d["drb"], on_b["tmDrb"] + on_b["oppOrb"], 100.0)
        trb_pct = safe_div(bs_d["reb"], on_b["tmOrb"] + on_b["tmDrb"] + on_b["oppOrb"] + on_b["oppDrb"], 100.0)
        stl_pct = safe_div(bs_d["stl"], on_b["possDef"], 100.0)
        blk_pct = safe_div(bs_d["blk"], on_b["opp2pa"], 100.0)

        # Assisted vs Unassisted
        afg = player_ast_fg[pid]
        fg2_tot = afg["fg2_ast"] + afg["fg2_unast"]
        fg3_tot = afg["fg3_ast"] + afg["fg3_unast"]
        fg_ast_tot = afg["fg2_ast"] + afg["fg3_ast"]
        fg_unast_tot = afg["fg2_unast"] + afg["fg3_unast"]
        fg_tot_pbp = fg_ast_tot + fg_unast_tot

        # Points Created
        ac = player_ast_created[pid]
        ast_pts = ac["ast2pPts"] + ac["ast3pPts"] + ac["astFtPts"]
        tot_pts_created = pts + ast_pts

        # Shot Zones
        z_raw = player_zones[pid]
        z_fga_tot = sum(z_raw[z]["fga"] for z in z_raw)
        rp_fgm = z_raw["rim"]["fgm"] + z_raw["paint"]["fgm"]
        rp_fga = z_raw["rim"]["fga"] + z_raw["paint"]["fga"]

        def fmt_zone(zm, za):
            return {
                "fgm": zm, "fga": za,
                "fgPct": safe_div(zm, za, 100.0),
                "freqPct": safe_div(za, z_fga_tot, 100.0),
            }

        shot_zones_out = {
            "rim": fmt_zone(z_raw["rim"]["fgm"], z_raw["rim"]["fga"]),
            "paint": fmt_zone(z_raw["paint"]["fgm"], z_raw["paint"]["fga"]),
            "rimAndPaint": fmt_zone(rp_fgm, rp_fga),
            "midRange": fmt_zone(z_raw["midRange"]["fgm"], z_raw["midRange"]["fga"]),
            "three": fmt_zone(z_raw["three"]["fgm"], z_raw["three"]["fga"]),
        }

        # Quarter splits
        q_out = {}
        for ql in ("Q1", "Q2", "Q3", "Q4", "OT"):
            qs = player_quarters[pid][ql]
            q_out[ql] = {
                "min": round(qs["sec"] / 60.0, 1),
                "pts": qs["pts"],
                "fgm": qs["fgm"], "fga": qs["fga"],
                "fgPct": safe_div(qs["fgm"], qs["fga"], 100.0),
                "fg3m": qs["fg3m"], "fg3a": qs["fg3a"],
                "fg3Pct": safe_div(qs["fg3m"], qs["fg3a"], 100.0),
                "ftm": qs["ftm"], "fta": qs["fta"],
                "plusMinus": qs["plusMinus"],
            }

        # Clutch
        cl = player_clutch[pid]
        cl_used = cl["fga"] + 0.44 * cl["fta"] + cl["tov"]
        cl_tm_used = cl["onCourtTmFga"] + 0.44 * cl["onCourtTmFta"] + cl["onCourtTmTov"]
        clutch_out = {
            "games": len(cl["gamesSet"]),
            "min": round(cl["sec"] / 60.0, 1),
            "pts": cl["pts"],
            "fgm": cl["fgm"], "fga": cl["fga"],
            "fgPct": safe_div(cl["fgm"], cl["fga"], 100.0),
            "fg3m": cl["fg3m"], "fg3a": cl["fg3a"],
            "fg3Pct": safe_div(cl["fg3m"], cl["fg3a"], 100.0),
            "ftm": cl["ftm"], "fta": cl["fta"],
            "ftPct": safe_div(cl["ftm"], cl["fta"], 100.0),
            "tsPct": safe_div(cl["pts"], 2.0 * (cl["fga"] + 0.44 * cl["fta"]), 100.0),
            "usgPct": safe_div(cl_used, cl_tm_used, 100.0),
            "ast": cl["ast"], "tov": cl["tov"], "stl": cl["stl"], "blk": cl["blk"],
            "plusMinus": cl["plusMinus"],
        }

        def fmt_sit(sd):
            return {
                "poss": sd["poss"], "pts": sd["pts"],
                "ppp": safe_div(sd["pts"], sd["poss"], 1.0, 3),
                "fgm": sd["fgm"], "fga": sd["fga"],
                "fgPct": safe_div(sd["fgm"], sd["fga"], 100.0),
                "tov": sd["tov"],
            }

        hs = headshots.get(pid) or {}

        players_out.append({
            "id": pid,
            "slug": slug,
            "name": display_name,
            "rawName": bs_d["rawName"],
            "jersey": pinfo.get("dorsal") or bs_d["dorsal"],
            "position": pinfo.get("positionName") or "",
            "heightCm": person.get("height"),
            "weightKg": person.get("weight"),
            "birthDate": bdate_str or None,
            "age": age,
            "country": (person.get("country") or {}).get("name"),
            "countryCode": (person.get("country") or {}).get("code"),
            "photo": hs.get("relPath"),
            "photoUrl": hs.get("url"),
            "traditional": {
                "gp": gp, "gs": bs_d["gs"],
                "min": round(mins, 1), "mpg": safe_div(mins, gp, 1.0, 1),
                "pts": pts, "ppg": safe_div(pts, gp, 1.0, 1),
                "fg2m": bs_d["fg2m"], "fg2a": bs_d["fg2a"], "fg2Pct": safe_div(bs_d["fg2m"], bs_d["fg2a"], 100.0),
                "fg3m": bs_d["fg3m"], "fg3a": bs_d["fg3a"], "fg3Pct": safe_div(bs_d["fg3m"], bs_d["fg3a"], 100.0),
                "fgm": fgm, "fga": fga, "fgPct": safe_div(fgm, fga, 100.0),
                "ftm": ftm, "fta": fta, "ftPct": safe_div(ftm, fta, 100.0),
                "orb": bs_d["orb"], "drb": bs_d["drb"], "reb": bs_d["reb"], "rpg": safe_div(bs_d["reb"], gp, 1.0, 1),
                "ast": ast, "apg": safe_div(ast, gp, 1.0, 1),
                "stl": bs_d["stl"], "spg": safe_div(bs_d["stl"], gp, 1.0, 1),
                "blk": bs_d["blk"], "bpg": safe_div(bs_d["blk"], gp, 1.0, 1),
                "blkAgainst": bs_d["blkAgainst"],
                "tov": tov, "tpg": safe_div(tov, gp, 1.0, 1),
                "pf": bs_d["pf"], "pfd": bs_d["pfd"], "foulDiff": bs_d["pfd"] - bs_d["pf"],
                "pir": bs_d["pir"], "pirPg": safe_div(bs_d["pir"], gp, 1.0, 1),
                "plusMinus": bs_d["plusMinus"], "plusMinusPg": safe_div(bs_d["plusMinus"], gp, 1.0, 1),
            },
            "efficiency": {
                "tsPct": safe_div(pts, 2.0 * (fga + 0.44 * fta), 100.0),
                "efgPct": safe_div(fgm + 0.5 * bs_d["fg3m"], fga, 100.0),
                "threePAr": safe_div(bs_d["fg3a"], fga, 100.0),
                "ftr": safe_div(fta, fga, 100.0),
                "usgPct": usg_pct,
                "ppp": ppp,
                "per40": {
                    "pts": safe_div(pts, mins, 40.0, 1),
                    "reb": safe_div(bs_d["reb"], mins, 40.0, 1),
                    "ast": safe_div(ast, mins, 40.0, 1),
                    "stl": safe_div(bs_d["stl"], mins, 40.0, 1),
                    "blk": safe_div(bs_d["blk"], mins, 40.0, 1),
                    "tov": safe_div(tov, mins, 40.0, 1),
                    "pir": safe_div(bs_d["pir"], mins, 40.0, 1),
                },
            },
            "playmaking": {
                "astPct": ast_pct,
                "tovPct": tov_pct,
                "astTo": ast_to,
                "pointsCreated": {
                    "ownPts": pts,
                    "assistPts": ast_pts,
                    "totalPtsCreated": tot_pts_created,
                    "per40": safe_div(tot_pts_created, mins, 40.0, 1),
                    "ast2p": ac["ast2p"], "ast3p": ac["ast3p"], "astFt": ac["astFt"],
                    "ast2pPts": ac["ast2pPts"], "ast3pPts": ac["ast3pPts"], "astFtPts": ac["astFtPts"],
                },
            },
            "assisted": {
                "fg": {
                    "assisted": fg_ast_tot, "unassisted": fg_unast_tot, "total": fg_tot_pbp,
                    "assistedPct": safe_div(fg_ast_tot, fg_tot_pbp, 100.0),
                    "unassistedPct": safe_div(fg_unast_tot, fg_tot_pbp, 100.0),
                },
                "fg2": {
                    "assisted": afg["fg2_ast"], "unassisted": afg["fg2_unast"], "total": fg2_tot,
                    "assistedPct": safe_div(afg["fg2_ast"], fg2_tot, 100.0),
                    "unassistedPct": safe_div(afg["fg2_unast"], fg2_tot, 100.0),
                },
                "fg3": {
                    "assisted": afg["fg3_ast"], "unassisted": afg["fg3_unast"], "total": fg3_tot,
                    "assistedPct": safe_div(afg["fg3_ast"], fg3_tot, 100.0),
                    "unassistedPct": safe_div(afg["fg3_unast"], fg3_tot, 100.0),
                },
            },
            "shotZones": shot_zones_out,
            "shots": player_shots[pid],
            "onOff": {
                "on": on_sum,
                "off": off_sum,
                "diff": diff_sum,
            },
            "reboundingDefense": {
                "orbPct": orb_pct,
                "drbPct": drb_pct,
                "trbPct": trb_pct,
                "stlPct": stl_pct,
                "blkPct": blk_pct,
                "and1s": player_and1[pid],
            },
            "situational": {
                "ato": fmt_sit(player_ato[pid]),
                "secondChance": fmt_sit(player_sc[pid]),
                "pointsOffTurnovers": fmt_sit(player_pot[pid]),
                "officialTags": player_points_tags[pid],
            },
            "quarters": q_out,
            "clutch": clutch_out,
            "composite": {
                "pie": safe_div(bs_d["pieNum"], bs_d["pieDen"], 100.0),
                "avgGameScore": safe_div(bs_d["gameScoreSum"], gp, 1.0, 2),
                "totalGameScore": clean_float(bs_d["gameScoreSum"], 1),
                **rapm_map.get(pid, {"offRapm": 0.0, "defRapm": 0.0, "totalRapm": 0.0}),
            },
        })

    players_out.sort(key=lambda x: -x["traditional"]["min"])

    # Build Assist Network
    assist_network = []
    for (ppid, spid), vals in assist_pairs.items():
        tot = vals["ast2p"] + vals["ast3p"] + vals["astFt"]
        if tot == 0:
            continue
        pm = player_meta_lookup.get(ppid, {"id": ppid, "name": ppid, "slug": ppid.lower()})
        sm = player_meta_lookup.get(spid, {"id": spid, "name": spid, "slug": spid.lower()})
        assist_network.append({
            "passerId": ppid, "passerName": pm["name"], "passerSlug": pm["slug"],
            "scorerId": spid, "scorerName": sm["name"], "scorerSlug": sm["slug"],
            "totalAssists": tot,
            "ast2p": vals["ast2p"], "ast3p": vals["ast3p"], "astFt": vals["astFt"],
            "pointsCreated": vals["ptsCreated"],
        })
    assist_network.sort(key=lambda x: (-x["totalAssists"], -x["pointsCreated"]))

    # Format Lineups
    def format_lineups(bucket_dict, min_minutes):
        res = []
        for lu, b in bucket_dict.items():
            mins = b["sec"] / 60.0
            if mins < min_minutes:
                continue
            sb = summarize_bucket(b)
            res.append({
                "players": [player_meta_lookup.get(pid, {"id": pid, "name": pid, "slug": pid.lower()}) for pid in lu],
                "min": sb["min"],
                "possOff": sb["possOff"],
                "possDef": sb["possDef"],
                "ptsFor": sb["ptsFor"],
                "ptsAgainst": sb["ptsAgainst"],
                "ortg": sb["ortg"],
                "drtg": sb["drtg"],
                "netRtg": sb["netRtg"],
                "plusMinus": sb["plusMinus"],
                "teamEfgPct": sb["teamFourFactors"]["efgPct"],
                "oppEfgPct": sb["oppFourFactors"]["efgPct"],
            })
        res.sort(key=lambda x: -x["min"])
        return res

    lineups_out = {
        "twoMan": format_lineups(lineup_2, 0.0),
        "threeMan": format_lineups(lineup_3, 5.0),
        "fiveMan": format_lineups(lineup_5, 2.0),
    }

    # Team summary
    team_sum = summarize_bucket(team_total_bucket)
    team_q_out = {}
    for ql in ("Q1", "Q2", "Q3", "Q4", "OT"):
        qs = team_quarters[ql]
        team_q_out[ql] = {
            "min": round(qs["sec"] / 60.0, 1),
            "pts": qs["pts"],
            "fgm": qs["fgm"], "fga": qs["fga"],
            "fgPct": safe_div(qs["fgm"], qs["fga"], 100.0),
            "fg3m": qs["fg3m"], "fg3a": qs["fg3a"],
            "fg3Pct": safe_div(qs["fg3m"], qs["fg3a"], 100.0),
            "ftm": qs["ftm"], "fta": qs["fta"],
            "plusMinus": qs["plusMinus"],
        }

    team_clutch_out = {
        "games": len(team_clutch["gamesSet"]),
        "min": round(team_clutch["sec"] / 60.0, 1),
        "pts": team_clutch["pts"],
        "fgm": team_clutch["fgm"], "fga": team_clutch["fga"],
        "fgPct": safe_div(team_clutch["fgm"], team_clutch["fga"], 100.0),
        "fg3m": team_clutch["fg3m"], "fg3a": team_clutch["fg3a"],
        "fg3Pct": safe_div(team_clutch["fg3m"], team_clutch["fg3a"], 100.0),
        "ftm": team_clutch["ftm"], "fta": team_clutch["fta"],
        "ftPct": safe_div(team_clutch["ftm"], team_clutch["fta"], 100.0),
        "tsPct": safe_div(team_clutch["pts"], 2.0 * (team_clutch["fga"] + 0.44 * team_clutch["fta"]), 100.0),
        "ast": team_clutch["ast"], "tov": team_clutch["tov"], "stl": team_clutch["stl"], "blk": team_clutch["blk"],
        "plusMinus": team_clutch["plusMinus"],
    }

    # Lineup minute reconstruction accuracy
    avg_diff_sec = sum(d[0] for d in minute_diffs) / len(minute_diffs) if minute_diffs else 0.0
    max_diff_sec = max((d[0] for d in minute_diffs), default=0)
    within_2s = sum(1 for d in minute_diffs if d[0] <= 2)
    within_5s = sum(1 for d in minute_diffs if d[0] <= 5)

    final_payload = {
        "meta": {
            "team": "Fenerbahce Tarfin Istanbul",
            "teamCode": TEAM_CODE,
            "season": "2026-27",
            "seasonCode": SEASON_CODE,
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "gamesCount": len(games_summary),
            "record": {"wins": wins, "losses": losses, "winPct": safe_div(wins, len(games_summary), 100.0)},
            "playersCount": len(players_out),
            "photosDownloaded": len(headshots),
            "shotCoordinatesCaptured": True,
            "totalShotsTracked": sum(len(p["shots"]) for p in players_out),
            "clutchDefinition": "Last 2:00 of Q4 + all OT, score margin <= 5 points",
            "rapmNote": "Ridge-regularized RAPM (lambda=1500) across 19 games; small sample size, interpret alongside On/Off and PIE.",
            "lineupReconstructionAccuracy": {
                "playerGamesChecked": len(minute_diffs),
                "avgAbsDiffSeconds": round(avg_diff_sec, 2),
                "maxAbsDiffSeconds": max_diff_sec,
                "within2Seconds": within_2s,
                "within5Seconds": within_5s,
                "within2SecondsPct": safe_div(within_2s, len(minute_diffs), 100.0),
            },
        },
        "team": {
            "summary": team_sum,
            "ppg": safe_div(team_sum["ptsFor"], len(games_summary), 1.0, 1),
            "oppPpg": safe_div(team_sum["ptsAgainst"], len(games_summary), 1.0, 1),
            "marginPg": safe_div(team_sum["plusMinus"], len(games_summary), 1.0, 1),
            "quarters": team_q_out,
            "clutch": team_clutch_out,
            "situational": {
                "ato": {
                    "poss": team_ato["poss"], "pts": team_ato["pts"],
                    "ppp": safe_div(team_ato["pts"], team_ato["poss"], 1.0, 3),
                    "fgm": team_ato["fgm"], "fga": team_ato["fga"],
                    "fgPct": safe_div(team_ato["fgm"], team_ato["fga"], 100.0),
                    "tov": team_ato["tov"],
                },
                "secondChance": {
                    "poss": team_sc["poss"], "pts": team_sc["pts"],
                    "ppp": safe_div(team_sc["pts"], team_sc["poss"], 1.0, 3),
                    "fgm": team_sc["fgm"], "fga": team_sc["fga"],
                    "fgPct": safe_div(team_sc["fgm"], team_sc["fga"], 100.0),
                    "tov": team_sc["tov"],
                },
                "pointsOffTurnovers": {
                    "poss": team_pot["poss"], "pts": team_pot["pts"],
                    "ppp": safe_div(team_pot["pts"], team_pot["poss"], 1.0, 3),
                    "fgm": team_pot["fgm"], "fga": team_pot["fga"],
                    "fgPct": safe_div(team_pot["fgm"], team_pot["fga"], 100.0),
                    "tov": team_pot["tov"],
                },
                "officialTags": team_points_tags,
            },
        },
        "games": games_summary,
        "players": players_out,
        "assistNetwork": assist_network,
        "lineups": lineups_out,
    }

    optimize_headshots_for_web(players_out)

    # Strict JSON serialization (allow_nan=False guarantees ZERO NaN/Infinity!)
    raw_json = json.dumps(final_payload, ensure_ascii=False, allow_nan=False, indent=2)
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        f.write(raw_json)

    print(f"SUCCESS: Wrote {OUTPUT_JSON} ({len(raw_json):,} bytes)")
    print(f"Games: {len(games_summary)} ({wins}-{losses})")
    print(f"Players: {len(players_out)}, Headshots: {len(headshots)}")
    print(f"Lineup accuracy: avg_diff={avg_diff_sec:.2f}s, max_diff={max_diff_sec}s, within_2s={within_2s}/{len(minute_diffs)} ({safe_div(within_2s, len(minute_diffs), 100.0)}%)")
    print(f"Lineups count: 2-man={len(lineups_out['twoMan'])}, 3-man(>5m)={len(lineups_out['threeMan'])}, 5-man(>2m)={len(lineups_out['fiveMan'])}")
    print(f"Assist pairs: {len(assist_network)}, Total shots with x,y: {final_payload['meta']['totalShotsTracked']}")
    print(f"Team ORtg={team_sum['ortg']}, DRtg={team_sum['drtg']}, NetRtg={team_sum['netRtg']}, Pace={team_sum['pace']}")


if __name__ == "__main__":
    main()
