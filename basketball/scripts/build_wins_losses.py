#!/usr/bin/env python3
"""
Forensic Win/Loss Play-by-Play Analysis for Fenerbahce Tarfin (ULK) 2026-27 EuroLeague.
Uses cached official raw JSONs in basketball/raw/ and basketball/data.json.
Produces basketball/wins_losses_analysis.json.
"""

import json
import math
import os
import re
from collections import defaultdict
from datetime import datetime
from itertools import combinations

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
RAW_DIR = os.path.join(BASE_DIR, "raw")
DATA_JSON = os.path.join(BASE_DIR, "data.json")
OUT_JSON = os.path.join(BASE_DIR, "wins_losses_analysis.json")
NARRATIVES_CANDIDATES = [
    os.path.join(SCRIPT_DIR, "narratives.json"),
    os.path.join(BASE_DIR, "narratives.json"),
]


def find_narratives_json():
    for path in NARRATIVES_CANDIDATES:
        if os.path.exists(path):
            return path
    return NARRATIVES_CANDIDATES[0]

TEAM_CODE = "ULK"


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


def parse_clock(mt):
    if not mt or ":" not in mt:
        return None
    try:
        m, s = mt.strip().split(":")
        return int(m) * 60 + int(s)
    except Exception:
        return None


def fmt_clock(sec):
    sec = max(0, int(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def parse_bs_min(ms):
    if not ms or ms == "DNP" or ":" not in ms:
        return 0
    m, s = ms.strip().split(":")
    return int(m) * 60 + int(s)


def clean_quarter_clocks(evs, qlen):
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
        if c < cur - 90:
            future = [rc for rc in raw_clocks[i + 1 : i + 6] if rc is not None]
            if future and max(future) > c + 90 and max(future) <= cur:
                cleaned[i] = cur
                continue
        if c > cur:
            cleaned[i] = cur
            continue
        cur = c
        cleaned[i] = cur
    return cleaned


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


def new_bucket():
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


def find_decisive_runs(events, for_fb=True, top_k=3, max_dur_sec=360, min_net=7):
    """
    Find top_k non-overlapping scoring runs from chronological game events.
    Each event in events has:
      elapsedSec, q, clock, fbScore, oppScore, fbPts, oppPts, lineup,
      actorId, actorName, playType, isUlk, assistedBy
    """
    # Only consider scoring events as endpoints
    score_idxs = [i for i, e in enumerate(events) if e["fbPts"] > 0 or e["oppPts"] > 0]
    if not score_idxs:
        return []

    candidates = []
    for a_pos in range(len(score_idxs)):
        i = score_idxs[a_pos]
        # Start event must be scored by the run team
        if for_fb and events[i]["fbPts"] == 0:
            continue
        if not for_fb and events[i]["oppPts"] == 0:
            continue

        start_t = events[i]["elapsedSec"]
        # Pre-run score (just before event i)
        pre_fb = events[i]["fbScore"] - events[i]["fbPts"]
        pre_opp = events[i]["oppScore"] - events[i]["oppPts"]

        for b_pos in range(a_pos, len(score_idxs)):
            j = score_idxs[b_pos]
            end_t = events[j]["elapsedSec"]
            dur = end_t - start_t
            if dur > max_dur_sec:
                break
            # End event must be scored by the run team
            if for_fb and events[j]["fbPts"] == 0:
                continue
            if not for_fb and events[j]["oppPts"] == 0:
                continue

            fb_p = events[j]["fbScore"] - pre_fb
            opp_p = events[j]["oppScore"] - pre_opp
            net = (fb_p - opp_p) if for_fb else (opp_p - fb_p)
            team_p = fb_p if for_fb else opp_p
            other_p = opp_p if for_fb else fb_p

            if net >= min_net and team_p >= 8:
                # Prefer high net, high dominance ratio, and compact duration
                # Require opponent scored at most half of run team's points (or <= 4)
                if other_p <= max(4, team_p * 0.45):
                    score = net * 100.0 + team_p * 3.0 - dur * 0.05
                    candidates.append((score, i, j, fb_p, opp_p, net, dur, pre_fb, pre_opp))

    candidates.sort(key=lambda x: x[0], reverse=True)
    selected = []
    used_intervals = []

    for cand in candidates:
        score, i, j, fb_p, opp_p, net, dur, pre_fb, pre_opp = cand
        st = events[i]["elapsedSec"]
        et = events[j]["elapsedSec"]
        # Check overlap with already selected runs (allow no overlap in time)
        overlap = False
        for ust, uet in used_intervals:
            if not (et < ust or st > uet):
                overlap = True
                break
        if overlap:
            continue
        used_intervals.append((st, et))
        selected.append((i, j, fb_p, opp_p, net, dur, pre_fb, pre_opp))
        if len(selected) >= top_k:
            break

    # Sort selected runs chronologically
    selected.sort(key=lambda x: events[x[0]]["elapsedSec"])
    return selected


def main():
    base_data = json.load(open(DATA_JSON))
    games_raw = json.load(open(os.path.join(RAW_DIR, "games.json")))
    completed = sorted(
        [g for g in games_raw.get("data", []) if g.get("played") is True],
        key=lambda x: x["round"],
    )

    player_meta = {}
    for p in base_data["players"]:
        player_meta[p["id"]] = {
            "id": p["id"],
            "slug": p["slug"],
            "name": p["name"],
            "photo": p["photo"],
            "jersey": p["jersey"],
            "position": p["position"],
        }

    game_meta_by_gc = {g["gameCode"]: g for g in base_data["games"]}

    # Macro accumulators by "W" / "L"
    macro_bucket = {"W": new_bucket(), "L": new_bucket()}
    macro_box = {
        "W": defaultdict(int),
        "L": defaultdict(int),
    }
    macro_opp_box = {
        "W": defaultdict(int),
        "L": defaultdict(int),
    }
    macro_zones = {
        "W": {z: {"fgm": 0, "fga": 0} for z in ("rim", "paint", "midRange", "three")},
        "L": {z: {"fgm": 0, "fga": 0} for z in ("rim", "paint", "midRange", "three")},
    }
    macro_ato = {"W": defaultdict(int), "L": defaultdict(int)}
    macro_sc_pbp = {"W": defaultdict(int), "L": defaultdict(int)}
    macro_pot_pbp = {"W": defaultdict(int), "L": defaultdict(int)}
    macro_tags = {"W": defaultdict(int), "L": defaultdict(int)}
    macro_clutch = {"W": defaultdict(int), "L": defaultdict(int)}
    macro_quarters = {
        "W": defaultdict(lambda: defaultdict(int)),
        "L": defaultdict(lambda: defaultdict(int)),
    }
    macro_flow = {
        "W": {"leadSec": [], "trailSec": [], "tiedSec": [], "maxLead": [], "maxDef": [], "lc": [], "tt": [], "comebacks": [], "blown": [], "wireToWire": [], "home": 0, "away": 0},
        "L": {"leadSec": [], "trailSec": [], "tiedSec": [], "maxLead": [], "maxDef": [], "lc": [], "tt": [], "comebacks": [], "blown": [], "wireToWire": [], "home": 0, "away": 0},
    }

    # Player splits W vs L
    p_bs = {
        "W": defaultdict(lambda: defaultdict(int)),
        "L": defaultdict(lambda: defaultdict(int)),
    }
    p_on = {
        "W": defaultdict(new_bucket),
        "L": defaultdict(new_bucket),
    }
    p_off = {
        "W": defaultdict(new_bucket),
        "L": defaultdict(new_bucket),
    }
    # For USG% in W/L: track team on-court FGA, FTA, TOV while player is on court (already in p_on!)

    # Lineup splits W vs L
    lu5 = {"W": defaultdict(new_bucket), "L": defaultdict(new_bucket)}
    lu3 = {"W": defaultdict(new_bucket), "L": defaultdict(new_bucket)}
    lu2 = {"W": defaultdict(new_bucket), "L": defaultdict(new_bucket)}

    wins_list = []
    losses_list = []
    all_games_for_thresholds = []

    for g in completed:
        gc = g["gameCode"]
        gm = game_meta_by_gc[gc]
        res_wl = gm["result"]  # "W" or "L"
        is_home = gm["homeAway"] == "H"
        if is_home:
            macro_flow[res_wl]["home"] += 1
        else:
            macro_flow[res_wl]["away"] += 1

        bs = json.load(open(os.path.join(RAW_DIR, f"game_{gc}_boxscore.json")))
        pbp = json.load(open(os.path.join(RAW_DIR, f"game_{gc}_pbp.json")))
        pts_api = json.load(open(os.path.join(RAW_DIR, f"game_{gc}_points.json")))

        # --- BOX SCORE ---
        ulk_starters = set()
        ulk_played = set()
        fb_players_game = []
        opp_players_game = []
        fb_box_g = defaultdict(int)
        opp_box_g = defaultdict(int)

        for st in bs["Stats"]:
            for ps in st["PlayersStats"]:
                m_sec = parse_bs_min(ps.get("Minutes"))
                tm = (ps.get("Team") or "").strip()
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
                tov = int(ps.get("Turnovers", 0))
                pf = int(ps.get("FoulsCommited", 0))
                pir = int(ps.get("Valuation", 0))
                pm = int(ps.get("Plusminus", 0))
                pts = int(ps.get("Points", 0))
                fga = fg2a + fg3a
                fgm = fg2m + fg3m

                if tm == TEAM_CODE:
                    pid = ps["Player_ID"].strip()
                    if ps.get("IsStarter") == 1:
                        ulk_starters.add(pid)
                    if m_sec > 0 or ps.get("IsStarter") == 1:
                        ulk_played.add(pid)
                        d = p_bs[res_wl][pid]
                        d["gp"] += 1
                        if ps.get("IsStarter") == 1:
                            d["gs"] += 1
                        d["sec"] += m_sec
                        d["pts"] += pts
                        d["fg2m"] += fg2m; d["fg2a"] += fg2a
                        d["fg3m"] += fg3m; d["fg3a"] += fg3a
                        d["ftm"] += ftm; d["fta"] += fta
                        d["orb"] += orb; d["drb"] += drb; d["reb"] += reb
                        d["ast"] += ast; d["stl"] += stl; d["blk"] += blk
                        d["tov"] += tov; d["pf"] += pf; d["pir"] += pir
                        d["plusMinus"] += pm

                        pm_info = player_meta.get(pid, {
                            "id": pid, "slug": "", "name": format_player_name(ps["Player"]),
                            "photo": "", "jersey": str(ps.get("Dorsal", "")).strip(), "position": ""
                        })
                        fb_players_game.append({
                            "id": pid,
                            "slug": pm_info["slug"],
                            "name": pm_info["name"],
                            "photo": pm_info["photo"],
                            "jersey": pm_info["jersey"],
                            "min": round(m_sec / 60.0, 1),
                            "pts": pts, "reb": reb, "ast": ast, "stl": stl, "blk": blk, "tov": tov,
                            "fg2m": fg2m, "fg2a": fg2a, "fg3m": fg3m, "fg3a": fg3a,
                            "ftm": ftm, "fta": fta,
                            "tsPct": safe_div(pts, 2.0 * (fga + 0.44 * fta), 100.0),
                            "plusMinus": pm,
                            "pir": pir,
                        })
                    fb_box_g["pts"] += pts
                    fb_box_g["fg2m"] += fg2m; fb_box_g["fg2a"] += fg2a
                    fb_box_g["fg3m"] += fg3m; fb_box_g["fg3a"] += fg3a
                    fb_box_g["ftm"] += ftm; fb_box_g["fta"] += fta
                    fb_box_g["orb"] += orb; fb_box_g["drb"] += drb; fb_box_g["reb"] += reb
                    fb_box_g["ast"] += ast; fb_box_g["stl"] += stl; fb_box_g["blk"] += blk
                    fb_box_g["tov"] += tov
                else:
                    if m_sec > 0 or pts > 0:
                        opp_players_game.append({
                            "name": format_player_name(ps["Player"]),
                            "jersey": str(ps.get("Dorsal", "")).strip(),
                            "min": round(m_sec / 60.0, 1),
                            "pts": pts, "reb": reb, "ast": ast,
                            "fgm": fgm, "fga": fga,
                            "fgPct": safe_div(fgm, fga, 100.0),
                            "fg3m": fg3m, "fg3a": fg3a,
                            "ftm": ftm, "fta": fta,
                            "pir": pir, "plusMinus": pm,
                        })
                    opp_box_g["pts"] += pts
                    opp_box_g["fg2m"] += fg2m; opp_box_g["fg2a"] += fg2a
                    opp_box_g["fg3m"] += fg3m; opp_box_g["fg3a"] += fg3a
                    opp_box_g["ftm"] += ftm; opp_box_g["fta"] += fta
                    opp_box_g["orb"] += orb; opp_box_g["drb"] += drb; opp_box_g["reb"] += reb
                    opp_box_g["ast"] += ast; opp_box_g["stl"] += stl; opp_box_g["blk"] += blk
                    opp_box_g["tov"] += tov

            # Also add team rebounds/turnovers from Totr if any? Boxscore team totals:
            # We use player sums for FG/FT/AST/STL/BLK and PBP bucket for Four Factors (consistent with data.json!)

        for k, v in fb_box_g.items():
            macro_box[res_wl][k] += v
        for k, v in opp_box_g.items():
            macro_opp_box[res_wl][k] += v

        # --- SHOT ZONES & POINTS TAGS ---
        game_zones = {z: {"fgm": 0, "fga": 0} for z in ("rim", "paint", "midRange", "three")}
        game_tags = {"fastbreakPts": 0, "secondChancePts": 0, "potPts": 0}
        for row in pts_api.get("Rows", []):
            if (row.get("TEAM") or "").strip() != TEAM_CODE:
                continue
            act = (row.get("ID_ACTION") or "").strip()
            pts_val = int(row.get("POINTS") or 0)
            if pts_val > 0:
                if str(row.get("FASTBREAK")) == "1":
                    game_tags["fastbreakPts"] += pts_val
                    macro_tags[res_wl]["fastbreakPts"] += pts_val
                if str(row.get("SECOND_CHANCE")) == "1":
                    game_tags["secondChancePts"] += pts_val
                    macro_tags[res_wl]["secondChancePts"] += pts_val
                if str(row.get("POINTS_OFF_TURNOVER")) == "1":
                    game_tags["potPts"] += pts_val
                    macro_tags[res_wl]["potPts"] += pts_val
            if act in ("2FGM", "2FGA", "3FGM", "3FGA"):
                zone = classify_shot_zone(row.get("COORD_X"), row.get("COORD_Y"), act.startswith("3"))
                game_zones[zone]["fga"] += 1
                macro_zones[res_wl][zone]["fga"] += 1
                if act.endswith("M"):
                    game_zones[zone]["fgm"] += 1
                    macro_zones[res_wl][zone]["fgm"] += 1

        # --- PBP SIMULATION ---
        on_court = set(ulk_starters)
        game_bucket = new_bucket()
        game_lu5 = defaultdict(new_bucket)
        cur_stint = new_bucket()
        cur_stint_lu = tuple(sorted(on_court))

        cur_fb = 0
        cur_opp = 0
        time_leading = 0
        time_trailing = 0
        time_tied = 0
        lead_changes = 0
        times_tied = 0
        prev_leader = 0  # 1=FB, -1=OPP, 0=tied (only flip lead_changes when prev non-zero leader flips)
        last_nonzero_leader = 0

        max_lead = {"pts": 0, "quarter": "Q1", "clock": "10:00", "fbScore": 0, "oppScore": 0, "elapsedSec": 0}
        max_def = {"pts": 0, "quarter": "Q1", "clock": "10:00", "fbScore": 0, "oppScore": 0, "elapsedSec": 0}

        game_ato = defaultdict(int)
        game_sc = defaultdict(int)
        game_pot = defaultdict(int)
        game_clutch = defaultdict(int)
        fb_fgm_assisted = 0
        fb_fgm_total = 0

        pbp_events_log = []  # for decisive runs & timeline

        def flush_stint():
            nonlocal cur_stint, cur_stint_lu
            if cur_stint["sec"] > 0 or cur_stint["possOff"] > 0 or cur_stint["possDef"] > 0 or cur_stint["ptsFor"] > 0 or cur_stint["ptsAgainst"] > 0:
                lu = cur_stint_lu
                add_bucket(macro_bucket[res_wl], cur_stint)
                add_bucket(game_bucket, cur_stint)
                if len(lu) == 5:
                    add_bucket(game_lu5[lu], cur_stint)
                    add_bucket(lu5[res_wl][lu], cur_stint)
                    for trio in combinations(lu, 3):
                        add_bucket(lu3[res_wl][trio], cur_stint)
                    for pair in combinations(lu, 2):
                        add_bucket(lu2[res_wl][pair], cur_stint)
                lu_set = set(lu)
                for p in ulk_played:
                    if p in lu_set:
                        add_bucket(p_on[res_wl][p], cur_stint)
                    else:
                        add_bucket(p_off[res_wl][p], cur_stint)
            cur_stint = new_bucket()
            cur_stint_lu = tuple(sorted(on_court))

        quarters = [
            ("FirstQuarter", "Q1", 600, 0),
            ("SecondQuarter", "Q2", 600, 600),
            ("ThirdQuarter", "Q3", 600, 1200),
            ("ForthQuarter", "Q4", 600, 1800),
        ]
        if pbp.get("ExtraTime"):
            quarters.append(("ExtraTime", "OT", 300, 2400))

        # Quarter scoring tracking from PBP for macro_quarters
        for q_idx, (qk, q_label, qlen, q_offset) in enumerate(quarters):
            macro_quarters[res_wl][q_label]["games"] += 1
            if q_idx < len(gm["quarterScores"]["fb"]):
                macro_quarters[res_wl][q_label]["fbPts"] += gm["quarterScores"]["fb"][q_idx]
                macro_quarters[res_wl][q_label]["oppPts"] += gm["quarterScores"]["opp"][q_idx]
                macro_quarters[res_wl][q_label]["plusMinus"] += gm["quarterScores"]["fb"][q_idx] - gm["quarterScores"]["opp"][q_idx]

            evs = pbp.get(qk) or []
            clocks = clean_quarter_clocks(evs, qlen)
            cur_clock = qlen

            poss_team = None
            ato_active = False; ato_counted = False
            sc_active = False; sc_counted = False
            pot_active = False; pot_counted = False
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
                    ato_active = True; ato_counted = False; pending_ulk_timeout = False
                if from_opp_tov:
                    pot_active = True; pot_counted = False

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
                raw_pname = (ev.get("PLAYER") or "").strip()
                clk = clocks[i]
                is_ulk = (tm == TEAM_CODE)
                elapsed_sec = q_offset + (qlen - clk)

                if clk < cur_clock:
                    dt = cur_clock - clk
                    cur_stint["sec"] += dt
                    if cur_fb > cur_opp:
                        time_leading += dt
                    elif cur_fb < cur_opp:
                        time_trailing += dt
                    else:
                        time_tied += dt

                    if abs(cur_fb - cur_opp) <= 5:
                        if q_label == "OT":
                            c_dt = dt
                        elif q_label == "Q4":
                            hi = min(cur_clock, 120)
                            lo = min(clk, 120)
                            c_dt = max(0, hi - lo)
                        else:
                            c_dt = 0
                        if c_dt > 0:
                            game_clutch["sec"] += c_dt
                            macro_clutch[res_wl]["sec"] += c_dt
                    cur_clock = clk

                in_clutch = (
                    abs(cur_fb - cur_opp) <= 5
                    and ((q_label == "Q4" and clk <= 120) or q_label == "OT")
                )

                if is_ulk and pt in ("IN", "OUT"):
                    flush_stint()
                    if pt == "IN":
                        on_court.add(pid)
                    else:
                        on_court.discard(pid)
                    cur_stint_lu = tuple(sorted(on_court))
                    continue

                if pt == "TOUT" and is_ulk:
                    pending_ulk_timeout = True
                    continue

                if is_ulk and pt in ("2FGM", "2FGA", "3FGM", "3FGA", "TO", "FTM", "FTA"):
                    if pending_ulk_timeout:
                        ato_active = True; ato_counted = False; pending_ulk_timeout = False
                    if poss_team != "ULK":
                        poss_team = "ULK"

                pts_scored = 2 if pt == "2FGM" else (3 if pt == "3FGM" else (1 if pt == "FTM" else 0))

                if is_ulk:
                    if pt in ("2FGM", "2FGA", "3FGM", "3FGA", "TO", "FTM", "FTA"):
                        if ato_active and not ato_counted:
                            game_ato["poss"] += 1; macro_ato[res_wl]["poss"] += 1; ato_counted = True
                        if sc_active and not sc_counted:
                            game_sc["poss"] += 1; macro_sc_pbp[res_wl]["poss"] += 1; sc_counted = True
                        if pot_active and not pot_counted:
                            game_pot["poss"] += 1; macro_pot_pbp[res_wl]["poss"] += 1; pot_counted = True

                    if pt in ("2FGM", "2FGA", "3FGM", "3FGA"):
                        cur_stint["tmFga"] += 1
                        macro_quarters[res_wl][q_label]["fga"] += 1
                        if pt.startswith("3"):
                            macro_quarters[res_wl][q_label]["fg3a"] += 1
                        if ato_active:
                            game_ato["fga"] += 1; macro_ato[res_wl]["fga"] += 1
                        if sc_active:
                            game_sc["fga"] += 1; macro_sc_pbp[res_wl]["fga"] += 1
                        if pot_active:
                            game_pot["fga"] += 1; macro_pot_pbp[res_wl]["fga"] += 1
                        if in_clutch:
                            game_clutch["fga"] += 1; macro_clutch[res_wl]["fga"] += 1
                            if pt.startswith("3"):
                                game_clutch["fg3a"] += 1; macro_clutch[res_wl]["fg3a"] += 1

                        if pt in ("2FGM", "3FGM"):
                            cur_stint["tmFgm"] += 1
                            fb_fgm_total += 1
                            macro_quarters[res_wl][q_label]["fgm"] += 1
                            if pt == "3FGM":
                                cur_stint["tm3pm"] += 1
                                macro_quarters[res_wl][q_label]["fg3m"] += 1
                            cur_stint["ptsFor"] += pts_scored
                            if ato_active:
                                game_ato["fgm"] += 1; game_ato["pts"] += pts_scored
                                macro_ato[res_wl]["fgm"] += 1; macro_ato[res_wl]["pts"] += pts_scored
                            if sc_active:
                                game_sc["fgm"] += 1; game_sc["pts"] += pts_scored
                                macro_sc_pbp[res_wl]["fgm"] += 1; macro_sc_pbp[res_wl]["pts"] += pts_scored
                            if pot_active:
                                game_pot["fgm"] += 1; game_pot["pts"] += pts_scored
                                macro_pot_pbp[res_wl]["fgm"] += 1; macro_pot_pbp[res_wl]["pts"] += pts_scored
                            if in_clutch:
                                game_clutch["fgm"] += 1; game_clutch["ptsFor"] += pts_scored; game_clutch["plusMinus"] += pts_scored
                                macro_clutch[res_wl]["fgm"] += 1; macro_clutch[res_wl]["ptsFor"] += pts_scored; macro_clutch[res_wl]["plusMinus"] += pts_scored
                                if pt == "3FGM":
                                    game_clutch["fg3m"] += 1; macro_clutch[res_wl]["fg3m"] += 1

                            assisted_by = None
                            for j in range(i + 1, min(len(evs), i + 5)):
                                if clocks[j] < clk - 3:
                                    break
                                if (evs[j].get("PLAYTYPE") or "").strip() == "AS" and (evs[j].get("CODETEAM") or "").strip() == TEAM_CODE:
                                    assisted_by = (evs[j].get("PLAYER_ID") or "").strip()
                                    break
                                if (evs[j].get("PLAYTYPE") or "").strip() in ("2FGM", "3FGM", "2FGA", "3FGA", "TO"):
                                    break
                            if assisted_by:
                                fb_fgm_assisted += 1

                            has_rv = False; has_ft = False
                            for j in range(i + 1, min(len(evs), i + 8)):
                                if clocks[j] < clk:
                                    break
                                pt_j = (evs[j].get("PLAYTYPE") or "").strip()
                                pid_j = (evs[j].get("PLAYER_ID") or "").strip()
                                if pt_j == "RV" and pid_j == pid:
                                    has_rv = True
                                if pt_j in ("FTM", "FTA") and pid_j == pid:
                                    has_ft = True
                            if not (has_rv and has_ft and pid):
                                end_ulk_poss()

                            cur_fb += pts_scored
                            pbp_events_log.append({
                                "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                                "fbScore": cur_fb, "oppScore": cur_opp,
                                "fbPts": pts_scored, "oppPts": 0,
                                "lineup": tuple(sorted(on_court)),
                                "actorId": pid, "actorName": player_meta.get(pid, {}).get("name", format_player_name(raw_pname)),
                                "playType": pt, "isUlk": True, "assistedBy": assisted_by,
                            })
                        else:
                            # Missed FG by ULK
                            pbp_events_log.append({
                                "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                                "fbScore": cur_fb, "oppScore": cur_opp,
                                "fbPts": 0, "oppPts": 0,
                                "lineup": tuple(sorted(on_court)),
                                "actorId": pid, "actorName": player_meta.get(pid, {}).get("name", format_player_name(raw_pname)),
                                "playType": pt, "isUlk": True, "assistedBy": None,
                            })

                    elif pt in ("FTM", "FTA"):
                        cur_stint["tmFta"] += 1
                        if in_clutch:
                            game_clutch["fta"] += 1; macro_clutch[res_wl]["fta"] += 1
                        if pt == "FTM":
                            cur_stint["ptsFor"] += 1
                            if ato_active:
                                game_ato["pts"] += 1; macro_ato[res_wl]["pts"] += 1
                            if sc_active:
                                game_sc["pts"] += 1; macro_sc_pbp[res_wl]["pts"] += 1
                            if pot_active:
                                game_pot["pts"] += 1; macro_pot_pbp[res_wl]["pts"] += 1
                            if in_clutch:
                                game_clutch["ftm"] += 1; game_clutch["ptsFor"] += 1; game_clutch["plusMinus"] += 1
                                macro_clutch[res_wl]["ftm"] += 1; macro_clutch[res_wl]["ptsFor"] += 1; macro_clutch[res_wl]["plusMinus"] += 1
                            cur_fb += 1
                            pbp_events_log.append({
                                "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                                "fbScore": cur_fb, "oppScore": cur_opp,
                                "fbPts": 1, "oppPts": 0,
                                "lineup": tuple(sorted(on_court)),
                                "actorId": pid, "actorName": player_meta.get(pid, {}).get("name", format_player_name(raw_pname)),
                                "playType": pt, "isUlk": True, "assistedBy": None,
                            })
                            if is_last_ft_of_trip(i) and not is_retained_poss_ft(i):
                                end_ulk_poss()

                    elif pt == "AS":
                        if in_clutch:
                            game_clutch["ast"] += 1; macro_clutch[res_wl]["ast"] += 1

                    elif pt == "TO":
                        cur_stint["tmTov"] += 1
                        if ato_active:
                            game_ato["tov"] += 1; macro_ato[res_wl]["tov"] += 1
                        if sc_active:
                            game_sc["tov"] += 1; macro_sc_pbp[res_wl]["tov"] += 1
                        if pot_active:
                            game_pot["tov"] += 1; macro_pot_pbp[res_wl]["tov"] += 1
                        if in_clutch:
                            game_clutch["tov"] += 1; macro_clutch[res_wl]["tov"] += 1
                        pbp_events_log.append({
                            "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                            "fbScore": cur_fb, "oppScore": cur_opp,
                            "fbPts": 0, "oppPts": 0,
                            "lineup": tuple(sorted(on_court)),
                            "actorId": pid, "actorName": player_meta.get(pid, {}).get("name", format_player_name(raw_pname)),
                            "playType": "TO", "isUlk": True, "assistedBy": None,
                        })
                        end_ulk_poss()

                    elif pt == "O":
                        cur_stint["tmOrb"] += 1
                        sc_active = True; sc_counted = False

                    elif pt == "D":
                        cur_stint["tmDrb"] += 1
                        end_opp_poss()
                        start_ulk_poss(from_opp_tov=False)

                else:
                    # OPPONENT
                    if pt in ("2FGM", "2FGA", "3FGM", "3FGA"):
                        cur_stint["oppFga"] += 1
                        if pt in ("2FGM", "2FGA"):
                            cur_stint["opp2pa"] += 1
                        if pt in ("2FGM", "3FGM"):
                            cur_stint["oppFgm"] += 1
                            if pt == "3FGM":
                                cur_stint["opp3pm"] += 1
                            cur_stint["ptsAgainst"] += pts_scored
                            if in_clutch:
                                game_clutch["ptsAgainst"] += pts_scored; game_clutch["plusMinus"] -= pts_scored
                                macro_clutch[res_wl]["ptsAgainst"] += pts_scored; macro_clutch[res_wl]["plusMinus"] -= pts_scored
                            opp_and1 = False
                            for j in range(i + 1, min(len(evs), i + 7)):
                                if clocks[j] < clk:
                                    break
                                if (evs[j].get("CODETEAM") or "").strip() != TEAM_CODE and (evs[j].get("PLAYTYPE") or "").strip() in ("FTM", "FTA"):
                                    opp_and1 = True
                                    break
                            if not opp_and1:
                                end_opp_poss()
                                start_ulk_poss(from_opp_tov=False)
                            cur_opp += pts_scored
                            pbp_events_log.append({
                                "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                                "fbScore": cur_fb, "oppScore": cur_opp,
                                "fbPts": 0, "oppPts": pts_scored,
                                "lineup": tuple(sorted(on_court)),
                                "actorId": pid, "actorName": format_player_name(raw_pname),
                                "playType": pt, "isUlk": False, "assistedBy": None,
                            })

                    elif pt in ("FTM", "FTA"):
                        cur_stint["oppFta"] += 1
                        if pt == "FTM":
                            cur_stint["ptsAgainst"] += 1
                            if in_clutch:
                                game_clutch["ptsAgainst"] += 1; game_clutch["plusMinus"] -= 1
                                macro_clutch[res_wl]["ptsAgainst"] += 1; macro_clutch[res_wl]["plusMinus"] -= 1
                            cur_opp += 1
                            pbp_events_log.append({
                                "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                                "fbScore": cur_fb, "oppScore": cur_opp,
                                "fbPts": 0, "oppPts": 1,
                                "lineup": tuple(sorted(on_court)),
                                "actorId": pid, "actorName": format_player_name(raw_pname),
                                "playType": pt, "isUlk": False, "assistedBy": None,
                            })
                            if is_last_ft_of_trip(i) and not is_retained_poss_ft(i):
                                end_opp_poss()
                                start_ulk_poss(from_opp_tov=False)

                    elif pt == "TO":
                        cur_stint["oppTov"] += 1
                        end_opp_poss()
                        start_ulk_poss(from_opp_tov=True)

                    elif pt == "O":
                        cur_stint["oppOrb"] += 1
                        pbp_events_log.append({
                            "elapsedSec": elapsed_sec, "q": q_label, "clock": fmt_clock(clk),
                            "fbScore": cur_fb, "oppScore": cur_opp,
                            "fbPts": 0, "oppPts": 0,
                            "lineup": tuple(sorted(on_court)),
                            "actorId": pid, "actorName": format_player_name(raw_pname),
                            "playType": "O", "isUlk": False, "assistedBy": None,
                        })

                    elif pt == "D":
                        cur_stint["oppDrb"] += 1
                        end_ulk_poss()
                        poss_team = "OPP"

                # Update lead/deficit/lead changes after any score change
                if pts_scored > 0:
                    diff = cur_fb - cur_opp
                    if diff > max_lead["pts"]:
                        max_lead = {"pts": diff, "quarter": q_label, "clock": fmt_clock(clk), "fbScore": cur_fb, "oppScore": cur_opp, "elapsedSec": elapsed_sec}
                    if -diff > max_def["pts"]:
                        max_def = {"pts": -diff, "quarter": q_label, "clock": fmt_clock(clk), "fbScore": cur_fb, "oppScore": cur_opp, "elapsedSec": elapsed_sec}

                    cur_leader = 1 if diff > 0 else (-1 if diff < 0 else 0)
                    if cur_leader == 0 and prev_leader != 0:
                        times_tied += 1
                    if cur_leader != 0 and last_nonzero_leader != 0 and cur_leader != last_nonzero_leader:
                        lead_changes += 1
                    if cur_leader != 0:
                        last_nonzero_leader = cur_leader
                    prev_leader = cur_leader

            # End of quarter remaining clock
            if cur_clock > 0:
                dt = cur_clock
                cur_stint["sec"] += dt
                if cur_fb > cur_opp:
                    time_leading += dt
                elif cur_fb < cur_opp:
                    time_trailing += dt
                else:
                    time_tied += dt
                if abs(cur_fb - cur_opp) <= 5:
                    if q_label == "OT":
                        c_dt = dt
                    elif q_label == "Q4":
                        c_dt = min(cur_clock, 120)
                    else:
                        c_dt = 0
                    if c_dt > 0:
                        game_clutch["sec"] += c_dt
                        macro_clutch[res_wl]["sec"] += c_dt
                cur_clock = 0

            # End-of-quarter open possession
            if poss_team == "ULK":
                end_ulk_poss()
            elif poss_team == "OPP":
                end_opp_poss()
            flush_stint()

        # Verify PBP score matches official score
        assert cur_fb == gm["fbScore"] and cur_opp == gm["oppScore"], f"gc={gc}: PBP {cur_fb}-{cur_opp} != {gm['fbScore']}-{gm['oppScore']}"

        macro_box[res_wl]["fb_fgm_assisted"] += fb_fgm_assisted
        macro_box[res_wl]["fb_fgm_total"] += fb_fgm_total

        # Clutch game counter
        has_clutch = game_clutch["sec"] > 0 or game_clutch["fga"] > 0 or game_clutch["fta"] > 0 or game_clutch["ptsFor"] > 0 or game_clutch["ptsAgainst"] > 0
        if has_clutch:
            macro_clutch[res_wl]["games"] += 1

        # Flow stats
        total_sec = 2700 if gm["isOT"] else 2400
        macro_flow[res_wl]["leadSec"].append(time_leading)
        macro_flow[res_wl]["trailSec"].append(time_trailing)
        macro_flow[res_wl]["tiedSec"].append(time_tied)
        macro_flow[res_wl]["maxLead"].append(max_lead["pts"])
        macro_flow[res_wl]["maxDef"].append(max_def["pts"])
        macro_flow[res_wl]["lc"].append(lead_changes)
        macro_flow[res_wl]["tt"].append(times_tied)
        if res_wl == "W" and max_def["pts"] >= 8:
            macro_flow["W"]["comebacks"].append({"round": gm["round"], "opponent": gm["opponent"], "maxDeficit": max_def["pts"], "finalScore": f"{gm['fbScore']}-{gm['oppScore']}"})
        if res_wl == "L" and max_lead["pts"] >= 8:
            macro_flow["L"]["blown"].append({"round": gm["round"], "opponent": gm["opponent"], "maxLead": max_lead["pts"], "finalScore": f"{gm['fbScore']}-{gm['oppScore']}"})
        if res_wl == "W" and time_trailing <= 60:
            macro_flow["W"]["wireToWire"].append({"round": gm["round"], "opponent": gm["opponent"], "timeTrailingSec": time_trailing})

        # --- DECISIVE RUNS ---
        raw_fb_runs = find_decisive_runs(pbp_events_log, for_fb=True, top_k=3, max_dur_sec=360, min_net=7)
        if not raw_fb_runs:
            raw_fb_runs = find_decisive_runs(pbp_events_log, for_fb=True, top_k=2, max_dur_sec=420, min_net=5)
        raw_opp_runs = find_decisive_runs(pbp_events_log, for_fb=False, top_k=3, max_dur_sec=360, min_net=7)
        if not raw_opp_runs:
            raw_opp_runs = find_decisive_runs(pbp_events_log, for_fb=False, top_k=2, max_dur_sec=420, min_net=5)

        def build_run_obj(r, for_fb):
            i, j, fb_p, opp_p, net, dur, pre_fb, pre_opp = r
            ev_s = pbp_events_log[i]
            ev_e = pbp_events_log[j]
            # Primary FB 5-man lineup during run (by event frequency)
            lu_counts = defaultdict(int)
            contrib = defaultdict(lambda: {"pts": 0, "ast": 0})
            opp_scorers = defaultdict(int)
            breakdown = {"fbTov": 0, "fbMissedFg": 0, "oppFg3m": 0, "oppOrb": 0, "oppFtm": 0}
            for k in range(i, j + 1):
                e = pbp_events_log[k]
                if len(e["lineup"]) == 5:
                    lu_counts[e["lineup"]] += 1
                if e["isUlk"]:
                    if e["fbPts"] > 0 and e["actorId"]:
                        contrib[e["actorId"]]["pts"] += e["fbPts"]
                    if e["assistedBy"]:
                        contrib[e["assistedBy"]]["ast"] += 1
                    if e["playType"] == "TO":
                        breakdown["fbTov"] += 1
                    if e["playType"] in ("2FGA", "3FGA"):
                        breakdown["fbMissedFg"] += 1
                else:
                    if e["oppPts"] > 0 and e["actorName"]:
                        opp_scorers[e["actorName"]] += e["oppPts"]
                    if e["playType"] == "3FGM":
                        breakdown["oppFg3m"] += 1
                    if e["playType"] == "O":
                        breakdown["oppOrb"] += 1
                    if e["playType"] == "FTM":
                        breakdown["oppFtm"] += 1

            prim_lu = max(lu_counts.items(), key=lambda x: x[1])[0] if lu_counts else ()
            prim_lu_objs = [
                {"id": pid, "slug": player_meta[pid]["slug"], "name": player_meta[pid]["name"], "jersey": player_meta[pid]["jersey"]}
                for pid in prim_lu if pid in player_meta
            ]
            base = {
                "quarter": ev_s["q"],
                "endQuarter": ev_e["q"],
                "startClock": ev_s["clock"],
                "endClock": ev_e["clock"],
                "startElapsedMin": round(ev_s["elapsedSec"] / 60.0, 2),
                "endElapsedMin": round(ev_e["elapsedSec"] / 60.0, 2),
                "fbPts": fb_p,
                "oppPts": opp_p,
                "netMargin": net,
                "durationSec": dur,
                "startScore": f"{pre_fb}-{pre_opp}",
                "endScore": f"{ev_e['fbScore']}-{ev_e['oppScore']}",
            }
            if for_fb:
                key_c = sorted(
                    [
                        {"id": pid, "slug": player_meta[pid]["slug"], "name": player_meta[pid]["name"], "pts": v["pts"], "ast": v["ast"]}
                        for pid, v in contrib.items() if pid in player_meta and (v["pts"] > 0 or v["ast"] > 0)
                    ],
                    key=lambda x: (x["pts"], x["ast"]),
                    reverse=True,
                )[:4]
                base["primaryLineup"] = prim_lu_objs
                base["keyContributors"] = key_c
            else:
                opp_sc_list = sorted(
                    [{"name": nm, "pts": pts} for nm, pts in opp_scorers.items()],
                    key=lambda x: x["pts"],
                    reverse=True,
                )[:4]
                base["primaryFbLineup"] = prim_lu_objs
                base["breakdown"] = breakdown
                base["oppScorers"] = opp_sc_list
            return base

        best_fb_runs = [build_run_obj(r, True) for r in raw_fb_runs]
        worst_opp_runs = [build_run_obj(r, False) for r in raw_opp_runs]

        # --- COMPACT SCORE TIMELINE (~30-40 points) ---
        # Sample every ~75 seconds plus quarter ends, maxLead, maxDeficit, final
        scoring_evs = [e for e in pbp_events_log if e["fbPts"] > 0 or e["oppPts"] > 0]
        timeline = [{"t": 0.0, "q": "Q1", "clock": "10:00", "fb": 0, "opp": 0, "diff": 0}]
        key_times = set([600, 1200, 1800, 2400, max_lead["elapsedSec"], max_def["elapsedSec"]])
        if gm["isOT"]:
            key_times.add(2700)
        for r in raw_fb_runs + raw_opp_runs:
            key_times.add(pbp_events_log[r[0]]["elapsedSec"])
            key_times.add(pbp_events_log[r[1]]["elapsedSec"])

        last_t = 0
        for e in scoring_evs:
            et = e["elapsedSec"]
            if et - last_t >= 75 or et in key_times:
                if timeline[-1]["t"] == round(et / 60.0, 2):
                    timeline[-1] = {
                        "t": round(et / 60.0, 2), "q": e["q"], "clock": e["clock"],
                        "fb": e["fbScore"], "opp": e["oppScore"], "diff": e["fbScore"] - e["oppScore"],
                    }
                else:
                    timeline.append({
                        "t": round(et / 60.0, 2), "q": e["q"], "clock": e["clock"],
                        "fb": e["fbScore"], "opp": e["oppScore"], "diff": e["fbScore"] - e["oppScore"],
                    })
                last_t = et
        end_min = 45.0 if gm["isOT"] else 40.0
        end_q = "OT" if gm["isOT"] else "Q4"
        if timeline[-1]["t"] < end_min or timeline[-1]["fb"] != gm["fbScore"] or timeline[-1]["opp"] != gm["oppScore"]:
            timeline.append({"t": end_min, "q": end_q, "clock": "00:00", "fb": gm["fbScore"], "opp": gm["oppScore"], "diff": gm["margin"]})

        # --- GAME LINEUPS (BEST & WORST 5-MAN) ---
        g_lu_list = []
        for lu, b in game_lu5.items():
            if b["sec"] >= 90:  # >= 1.5 min
                s = summarize_bucket(b)
                g_lu_list.append({
                    "players": [
                        {"id": pid, "slug": player_meta[pid]["slug"], "name": player_meta[pid]["name"], "jersey": player_meta[pid]["jersey"]}
                        for pid in lu if pid in player_meta
                    ],
                    "min": s["min"],
                    "ptsFor": s["ptsFor"],
                    "ptsAgainst": s["ptsAgainst"],
                    "plusMinus": s["plusMinus"],
                    "ortg": s["ortg"],
                    "drtg": s["drtg"],
                    "netRtg": s["netRtg"],
                })
        best_lineups = sorted(g_lu_list, key=lambda x: (x["plusMinus"], x["netRtg"]), reverse=True)[:3]
        worst_lineups = sorted(g_lu_list, key=lambda x: (x["plusMinus"], x["netRtg"]))[:3]

        # --- TOP PERFORMERS & OPP THREATS ---
        top_fb = sorted(fb_players_game, key=lambda x: (x["pir"], x["pts"], x["plusMinus"]), reverse=True)[:3]
        top_opp = sorted(opp_players_game, key=lambda x: (x["pir"], x["pts"]), reverse=True)[:2]

        # --- GAME FOUR FACTORS & ZONES ---
        gs = summarize_bucket(game_bucket)
        fb_fga = fb_box_g["fg2a"] + fb_box_g["fg3a"]
        opp_fga = opp_box_g["fg2a"] + opp_box_g["fg3a"]
        total_zone_fga = sum(z["fga"] for z in game_zones.values())
        game_zones_out = {}
        for zname, zv in game_zones.items():
            game_zones_out[zname] = {
                "fgm": zv["fgm"],
                "fga": zv["fga"],
                "fgPct": safe_div(zv["fgm"], zv["fga"], 100.0),
                "sharePct": safe_div(zv["fga"], total_zone_fga, 100.0),
            }

        game_obj = {
            "gameCode": gc,
            "round": gm["round"],
            "date": gm["date"],
            "opponent": gm["opponent"],
            "opponentFullName": gm["opponentFullName"],
            "opponentCode": gm["opponentCode"],
            "opponentCrest": gm["opponentCrest"],
            "homeAway": gm["homeAway"],
            "venue": gm["venue"],
            "attendance": gm["attendance"],
            "gameUrl": gm["gameUrl"],
            "fbScore": gm["fbScore"],
            "oppScore": gm["oppScore"],
            "margin": gm["margin"],
            "result": res_wl,
            "isOT": gm["isOT"],
            "quarterScores": gm["quarterScores"],
            "gameFlow": {
                "timeLeadingSec": time_leading,
                "timeTrailingSec": time_trailing,
                "timeTiedSec": time_tied,
                "timeLeadingPct": safe_div(time_leading, total_sec, 100.0),
                "timeTrailingPct": safe_div(time_trailing, total_sec, 100.0),
                "leadChanges": lead_changes,
                "timesTied": times_tied,
                "maxLead": {k: v for k, v in max_lead.items() if k != "elapsedSec"},
                "maxDeficit": {k: v for k, v in max_def.items() if k != "elapsedSec"},
                "scoreTimeline": timeline,
            },
            "fourFactors": {
                "ortg": gs["ortg"],
                "drtg": gs["drtg"],
                "netRtg": gs["netRtg"],
                "pace": gs["pace"],
                "possOff": gs["possOff"],
                "possDef": gs["possDef"],
                "fb": {
                    **gs["teamFourFactors"],
                    "fg2m": fb_box_g["fg2m"], "fg2a": fb_box_g["fg2a"], "fg2Pct": safe_div(fb_box_g["fg2m"], fb_box_g["fg2a"], 100.0),
                    "fg3m": fb_box_g["fg3m"], "fg3a": fb_box_g["fg3a"], "fg3Pct": safe_div(fb_box_g["fg3m"], fb_box_g["fg3a"], 100.0),
                    "ftm": fb_box_g["ftm"], "fta": fb_box_g["fta"], "ftPct": safe_div(fb_box_g["ftm"], fb_box_g["fta"], 100.0),
                    "tsPct": safe_div(fb_box_g["pts"], 2.0 * (fb_fga + 0.44 * fb_box_g["fta"]), 100.0),
                    "ast": fb_box_g["ast"],
                    "assistedPct": safe_div(fb_fgm_assisted, fb_fgm_total, 100.0),
                    "tov": fb_box_g["tov"],
                    "orb": fb_box_g["orb"], "drb": fb_box_g["drb"], "reb": fb_box_g["reb"],
                    "stl": fb_box_g["stl"], "blk": fb_box_g["blk"],
                },
                "opp": {
                    **gs["oppFourFactors"],
                    "fg2m": opp_box_g["fg2m"], "fg2a": opp_box_g["fg2a"], "fg2Pct": safe_div(opp_box_g["fg2m"], opp_box_g["fg2a"], 100.0),
                    "fg3m": opp_box_g["fg3m"], "fg3a": opp_box_g["fg3a"], "fg3Pct": safe_div(opp_box_g["fg3m"], opp_box_g["fg3a"], 100.0),
                    "ftm": opp_box_g["ftm"], "fta": opp_box_g["fta"], "ftPct": safe_div(opp_box_g["ftm"], opp_box_g["fta"], 100.0),
                    "tsPct": safe_div(opp_box_g["pts"], 2.0 * (opp_fga + 0.44 * opp_box_g["fta"]), 100.0),
                    "ast": opp_box_g["ast"],
                    "tov": opp_box_g["tov"],
                    "orb": opp_box_g["orb"], "drb": opp_box_g["drb"], "reb": opp_box_g["reb"],
                    "stl": opp_box_g["stl"], "blk": opp_box_g["blk"],
                },
            },
            "shotZones": game_zones_out,
            "situational": {
                "ato": {
                    "poss": game_ato["poss"],
                    "pts": game_ato["pts"],
                    "ppp": safe_div(game_ato["pts"], game_ato["poss"], 1.0, 2),
                    "fgm": game_ato["fgm"],
                    "fga": game_ato["fga"],
                    "tov": game_ato["tov"],
                },
                "secondChancePts": game_tags["secondChancePts"],
                "secondChancePbp": {
                    "poss": game_sc["poss"],
                    "pts": game_sc["pts"],
                    "ppp": safe_div(game_sc["pts"], game_sc["poss"], 1.0, 2),
                },
                "potPts": game_tags["potPts"],
                "potPbp": {
                    "poss": game_pot["poss"],
                    "pts": game_pot["pts"],
                    "ppp": safe_div(game_pot["pts"], game_pot["poss"], 1.0, 2),
                },
                "fastbreakPts": game_tags["fastbreakPts"],
                "clutch": {
                    "hasClutch": has_clutch,
                    "sec": game_clutch["sec"],
                    "ptsFor": game_clutch["ptsFor"],
                    "ptsAgainst": game_clutch["ptsAgainst"],
                    "plusMinus": game_clutch["plusMinus"],
                    "fgm": game_clutch["fgm"],
                    "fga": game_clutch["fga"],
                    "fg3m": game_clutch["fg3m"],
                    "fg3a": game_clutch["fg3a"],
                    "ftm": game_clutch["ftm"],
                    "fta": game_clutch["fta"],
                    "tsPct": safe_div(game_clutch["ptsFor"], 2.0 * (game_clutch["fga"] + 0.44 * game_clutch["fta"]), 100.0),
                    "ast": game_clutch["ast"],
                    "tov": game_clutch["tov"],
                },
            },
            "bestFbRuns": best_fb_runs,
            "worstOppRuns": worst_opp_runs,
            "bestLineups": best_lineups,
            "worstLineups": worst_lineups,
            "topPerformers": top_fb,
            "oppTopThreats": top_opp,
            "narrative": {},
        }

        all_games_for_thresholds.append(game_obj)
        if res_wl == "W":
            wins_list.append(game_obj)
        else:
            losses_list.append(game_obj)

    # --- BUILD MACRO COMPARISON ---
    def build_macro_side(wl, n_games):
        s = summarize_bucket(macro_bucket[wl])
        bx = macro_box[wl]
        obx = macro_opp_box[wl]
        fb_fga = bx["fg2a"] + bx["fg3a"]
        opp_fga = obx["fg2a"] + obx["fg3a"]
        tot_z = sum(z["fga"] for z in macro_zones[wl].values())
        zones_out = {}
        for zname, zv in macro_zones[wl].items():
            zones_out[zname] = {
                "fgm": zv["fgm"],
                "fga": zv["fga"],
                "fgPct": safe_div(zv["fgm"], zv["fga"], 100.0),
                "fgaPg": safe_div(zv["fga"], n_games, 1.0, 1),
                "sharePct": safe_div(zv["fga"], tot_z, 100.0),
            }
        qs_out = {}
        for ql in ("Q1", "Q2", "Q3", "Q4", "OT"):
            qd = macro_quarters[wl].get(ql)
            if qd and qd["games"] > 0:
                qs_out[ql] = {
                    "games": qd["games"],
                    "fbPpg": safe_div(qd["fbPts"], qd["games"], 1.0, 1),
                    "oppPpg": safe_div(qd["oppPts"], qd["games"], 1.0, 1),
                    "avgPlusMinus": safe_div(qd["plusMinus"], qd["games"], 1.0, 1),
                    "totalPlusMinus": qd["plusMinus"],
                    "fbFgPct": safe_div(qd["fgm"], qd["fga"], 100.0),
                    "fbFg3Pct": safe_div(qd["fg3m"], qd["fg3a"], 100.0),
                }
        fl = macro_flow[wl]
        cl = macro_clutch[wl]
        ato = macro_ato[wl]
        sc_p = macro_sc_pbp[wl]
        pot_p = macro_pot_pbp[wl]
        tags = macro_tags[wl]
        avg_total_sec = sum((2700 if g["isOT"] else 2400) for g in (wins_list if wl == "W" else losses_list)) / n_games
        avg_lead = sum(fl["leadSec"]) / n_games
        avg_trail = sum(fl["trailSec"]) / n_games
        avg_tied = sum(fl["tiedSec"]) / n_games

        return {
            "games": n_games,
            "homeGames": fl["home"],
            "awayGames": fl["away"],
            "ppg": safe_div(s["ptsFor"], n_games, 1.0, 1),
            "oppPpg": safe_div(s["ptsAgainst"], n_games, 1.0, 1),
            "pointDiff": safe_div(s["plusMinus"], n_games, 1.0, 1),
            "ortg": s["ortg"],
            "drtg": s["drtg"],
            "netRtg": s["netRtg"],
            "pace": s["pace"],
            "teamFourFactors": s["teamFourFactors"],
            "oppFourFactors": s["oppFourFactors"],
            "shooting": {
                "fg2Pct": safe_div(bx["fg2m"], bx["fg2a"], 100.0),
                "fg3Pct": safe_div(bx["fg3m"], bx["fg3a"], 100.0),
                "fg3mPg": safe_div(bx["fg3m"], n_games, 1.0, 1),
                "fg3aPg": safe_div(bx["fg3a"], n_games, 1.0, 1),
                "ftPct": safe_div(bx["ftm"], bx["fta"], 100.0),
                "tsPct": safe_div(bx["pts"], 2.0 * (fb_fga + 0.44 * bx["fta"]), 100.0),
                "assistedPct": safe_div(bx["fb_fgm_assisted"], bx["fb_fgm_total"], 100.0),
            },
            "oppShooting": {
                "fg2Pct": safe_div(obx["fg2m"], obx["fg2a"], 100.0),
                "fg3Pct": safe_div(obx["fg3m"], obx["fg3a"], 100.0),
                "fg3mPg": safe_div(obx["fg3m"], n_games, 1.0, 1),
                "fg3aPg": safe_div(obx["fg3a"], n_games, 1.0, 1),
                "ftPct": safe_div(obx["ftm"], obx["fta"], 100.0),
                "tsPct": safe_div(obx["pts"], 2.0 * (opp_fga + 0.44 * obx["fta"]), 100.0),
            },
            "shotZones": zones_out,
            "situational": {
                "ato": {
                    "poss": ato["poss"],
                    "pts": ato["pts"],
                    "ppp": safe_div(ato["pts"], ato["poss"], 1.0, 2),
                    "fgPct": safe_div(ato["fgm"], ato["fga"], 100.0),
                    "tov": ato["tov"],
                },
                "secondChancePpg": safe_div(tags["secondChancePts"], n_games, 1.0, 1),
                "secondChancePbpPpp": safe_div(sc_p["pts"], sc_p["poss"], 1.0, 2),
                "potPpg": safe_div(tags["potPts"], n_games, 1.0, 1),
                "potPbpPpp": safe_div(pot_p["pts"], pot_p["poss"], 1.0, 2),
                "fastbreakPpg": safe_div(tags["fastbreakPts"], n_games, 1.0, 1),
                "clutch": {
                    "games": cl["games"],
                    "sec": cl["sec"],
                    "ptsFor": cl["ptsFor"],
                    "ptsAgainst": cl["ptsAgainst"],
                    "plusMinus": cl["plusMinus"],
                    "tsPct": safe_div(cl["ptsFor"], 2.0 * (cl["fga"] + 0.44 * cl["fta"]), 100.0),
                    "fgm": cl["fgm"], "fga": cl["fga"],
                    "fg3m": cl["fg3m"], "fg3a": cl["fg3a"],
                    "ftm": cl["ftm"], "fta": cl["fta"],
                    "ast": cl["ast"], "tov": cl["tov"],
                },
            },
            "quarters": qs_out,
            "gameFlow": {
                "avgTimeLeadingSec": round(avg_lead, 1),
                "avgTimeLeadingPct": safe_div(avg_lead, avg_total_sec, 100.0),
                "avgTimeTrailingSec": round(avg_trail, 1),
                "avgTimeTrailingPct": safe_div(avg_trail, avg_total_sec, 100.0),
                "avgTimeTiedSec": round(avg_tied, 1),
                "avgMaxLead": round(sum(fl["maxLead"]) / n_games, 1),
                "avgMaxDeficit": round(sum(fl["maxDef"]) / n_games, 1),
                "avgLeadChanges": round(sum(fl["lc"]) / n_games, 1),
                "avgTimesTied": round(sum(fl["tt"]) / n_games, 1),
                "comebackWinsCount": len(fl["comebacks"]),
                "comebackWins": fl["comebacks"],
                "blownLeadsCount": len(fl["blown"]),
                "blownLeads": fl["blown"],
                "wireToWireWinsCount": len(fl["wireToWire"]),
            },
        }

    mw = build_macro_side("W", len(wins_list))
    ml = build_macro_side("L", len(losses_list))

    def diff_num(a, b, nd=2):
        return round(a - b, nd)

    macro_delta = {
        "ppg": diff_num(mw["ppg"], ml["ppg"], 1),
        "oppPpg": diff_num(mw["oppPpg"], ml["oppPpg"], 1),
        "pointDiff": diff_num(mw["pointDiff"], ml["pointDiff"], 1),
        "ortg": diff_num(mw["ortg"], ml["ortg"], 2),
        "drtg": diff_num(mw["drtg"], ml["drtg"], 2),
        "netRtg": diff_num(mw["netRtg"], ml["netRtg"], 2),
        "pace": diff_num(mw["pace"], ml["pace"], 2),
        "teamFourFactors": {k: diff_num(mw["teamFourFactors"][k], ml["teamFourFactors"][k]) for k in mw["teamFourFactors"]},
        "oppFourFactors": {k: diff_num(mw["oppFourFactors"][k], ml["oppFourFactors"][k]) for k in mw["oppFourFactors"]},
        "shooting": {k: diff_num(mw["shooting"][k], ml["shooting"][k]) for k in mw["shooting"]},
        "oppShooting": {k: diff_num(mw["oppShooting"][k], ml["oppShooting"][k]) for k in mw["oppShooting"]},
        "situational": {
            "atoPpp": diff_num(mw["situational"]["ato"]["ppp"], ml["situational"]["ato"]["ppp"]),
            "secondChancePpg": diff_num(mw["situational"]["secondChancePpg"], ml["situational"]["secondChancePpg"], 1),
            "potPpg": diff_num(mw["situational"]["potPpg"], ml["situational"]["potPpg"], 1),
            "fastbreakPpg": diff_num(mw["situational"]["fastbreakPpg"], ml["situational"]["fastbreakPpg"], 1),
            "clutchTsPct": diff_num(mw["situational"]["clutch"]["tsPct"], ml["situational"]["clutch"]["tsPct"]),
        },
        "quartersAvgPlusMinus": {
            q: diff_num(mw["quarters"][q]["avgPlusMinus"], ml["quarters"][q]["avgPlusMinus"], 1)
            for q in ("Q1", "Q2", "Q3", "Q4")
        },
    }

    # Threshold splits
    def check_thresh(label, fn):
        ws = sum(1 for g in all_games_for_thresholds if fn(g) and g["result"] == "W")
        ls = sum(1 for g in all_games_for_thresholds if fn(g) and g["result"] == "L")
        return {"label": label, "wins": ws, "losses": ls, "winPct": safe_div(ws, ws + ls, 100.0, 1)}

    thresholds = [
        check_thresh("Ev sahibi (Ulker Arena)", lambda g: g["homeAway"] == "H"),
        check_thresh("Deplasman", lambda g: g["homeAway"] == "A"),
        check_thresh("Rakip 80 sayi alti", lambda g: g["oppScore"] < 80),
        check_thresh("Rakip 85+ sayi", lambda g: g["oppScore"] >= 85),
        check_thresh("Savunma Rating < 110", lambda g: g["fourFactors"]["drtg"] < 110.0),
        check_thresh("Savunma Rating >= 115", lambda g: g["fourFactors"]["drtg"] >= 115.0),
        check_thresh("Rakip eFG% < %50", lambda g: g["fourFactors"]["opp"]["efgPct"] < 50.0),
        check_thresh("Rakip eFG% >= %52", lambda g: g["fourFactors"]["opp"]["efgPct"] >= 52.0),
        check_thresh("FB eFG% >= %50", lambda g: g["fourFactors"]["fb"]["efgPct"] >= 50.0),
        check_thresh("3. ceyregi kazandiginda", lambda g: g["quarterScores"]["fb"][2] > g["quarterScores"]["opp"][2]),
        check_thresh("1. ceyregi kazandiginda", lambda g: g["quarterScores"]["fb"][0] > g["quarterScores"]["opp"][0]),
        check_thresh("FB 80+ sayi attiginda", lambda g: g["fbScore"] >= 80),
        check_thresh("FB 80 sayi altinda kaldiginda", lambda g: g["fbScore"] < 80),
    ]

    # --- PLAYER SPLITS ---
    player_splits = []
    for p in base_data["players"]:
        pid = p["id"]

        def build_pside(wl):
            d = p_bs[wl][pid]
            gp = d["gp"]
            on_s = summarize_bucket(p_on[wl][pid])
            off_s = summarize_bucket(p_off[wl][pid])
            fga = d["fg2a"] + d["fg3a"]
            fgm = d["fg2m"] + d["fg3m"]
            # USG% using on-court team FGA, FTA, TOV
            on_b = p_on[wl][pid]
            tm_used = on_b["tmFga"] + 0.44 * on_b["tmFta"] + on_b["tmTov"]
            pl_used = fga + 0.44 * d["fta"] + d["tov"]
            usg = safe_div(pl_used, tm_used, 100.0) if tm_used > 0 else 0.0
            return {
                "gp": gp,
                "gs": d["gs"],
                "mpg": safe_div(d["sec"], gp * 60.0, 1.0, 1) if gp else 0.0,
                "ppg": safe_div(d["pts"], gp, 1.0, 1) if gp else 0.0,
                "tsPct": safe_div(d["pts"], 2.0 * (fga + 0.44 * d["fta"]), 100.0) if gp else 0.0,
                "efgPct": safe_div(fgm + 0.5 * d["fg3m"], fga, 100.0) if gp else 0.0,
                "fg3Pct": safe_div(d["fg3m"], d["fg3a"], 100.0) if gp else 0.0,
                "fg3mPg": safe_div(d["fg3m"], gp, 1.0, 1) if gp else 0.0,
                "fg3aPg": safe_div(d["fg3a"], gp, 1.0, 1) if gp else 0.0,
                "usgPct": usg,
                "astPg": safe_div(d["ast"], gp, 1.0, 1) if gp else 0.0,
                "tovPg": safe_div(d["tov"], gp, 1.0, 1) if gp else 0.0,
                "rebPg": safe_div(d["reb"], gp, 1.0, 1) if gp else 0.0,
                "pirPg": safe_div(d["pir"], gp, 1.0, 1) if gp else 0.0,
                "plusMinusPg": safe_div(d["plusMinus"], gp, 1.0, 1) if gp else 0.0,
                "plusMinusTotal": d["plusMinus"],
                "onMin": on_s["min"],
                "onOrtg": on_s["ortg"],
                "onDrtg": on_s["drtg"],
                "onNetRtg": on_s["netRtg"],
                "offNetRtg": off_s["netRtg"],
                "onOffNetDiff": round(on_s["netRtg"] - off_s["netRtg"], 2) if gp else 0.0,
            }

        pw = build_pside("W")
        pl = build_pside("L")
        has_both = pw["gp"] > 0 and pl["gp"] > 0
        player_splits.append({
            "id": pid,
            "slug": p["slug"],
            "name": p["name"],
            "photo": p["photo"],
            "jersey": p["jersey"],
            "position": p["position"],
            "wins": pw,
            "losses": pl,
            "winMinusLoss": {
                "ppg": round(pw["ppg"] - pl["ppg"], 1) if has_both else 0.0,
                "tsPct": round(pw["tsPct"] - pl["tsPct"], 2) if has_both else 0.0,
                "efgPct": round(pw["efgPct"] - pl["efgPct"], 2) if has_both else 0.0,
                "fg3Pct": round(pw["fg3Pct"] - pl["fg3Pct"], 2) if has_both else 0.0,
                "usgPct": round(pw["usgPct"] - pl["usgPct"], 2) if has_both else 0.0,
                "pirPg": round(pw["pirPg"] - pl["pirPg"], 1) if has_both else 0.0,
                "plusMinusPg": round(pw["plusMinusPg"] - pl["plusMinusPg"], 1) if has_both else 0.0,
                "onNetRtg": round(pw["onNetRtg"] - pl["onNetRtg"], 2) if has_both else 0.0,
            },
        })

    # --- LINEUP SPLITS ---
    def format_lu_list(lu_dict, min_sec, reverse_sort=True, limit=15):
        out = []
        for lu, b in lu_dict.items():
            if b["sec"] < min_sec:
                continue
            s = summarize_bucket(b)
            out.append({
                "players": [
                    {"id": pid, "slug": player_meta[pid]["slug"], "name": player_meta[pid]["name"], "jersey": player_meta[pid]["jersey"]}
                    for pid in lu if pid in player_meta
                ],
                "min": s["min"],
                "possOff": s["possOff"],
                "possDef": s["possDef"],
                "ptsFor": s["ptsFor"],
                "ptsAgainst": s["ptsAgainst"],
                "plusMinus": s["plusMinus"],
                "ortg": s["ortg"],
                "drtg": s["drtg"],
                "netRtg": s["netRtg"],
                "pace": s["pace"],
                "teamEfgPct": s["teamFourFactors"]["efgPct"],
                "oppEfgPct": s["oppFourFactors"]["efgPct"],
            })
        out.sort(key=lambda x: (x["plusMinus"], x["netRtg"]), reverse=reverse_sort)
        return out[:limit]

    lineup_splits = {
        "wins": {
            "top5Man": format_lu_list(lu5["W"], min_sec=180, reverse_sort=True, limit=15),
            "top3Man": format_lu_list(lu3["W"], min_sec=900, reverse_sort=True, limit=15),
            "top2Man": format_lu_list(lu2["W"], min_sec=1500, reverse_sort=True, limit=15),
        },
        "losses": {
            "worst5Man": format_lu_list(lu5["L"], min_sec=120, reverse_sort=False, limit=15),
            "worst3Man": format_lu_list(lu3["L"], min_sec=480, reverse_sort=False, limit=15),
            "worst2Man": format_lu_list(lu2["L"], min_sec=720, reverse_sort=False, limit=15),
            "best5ManInLosses": format_lu_list(lu5["L"], min_sec=120, reverse_sort=True, limit=5),
        },
    }

    # Merge bespoke Turkish narratives if narratives.json exists
    key_drivers = {"winBlueprint": [], "lossAnatomy": []}
    narratives_json = find_narratives_json()
    if os.path.exists(narratives_json):
        narr = json.load(open(narratives_json))
        key_drivers = narr.get("keyDrivers", key_drivers)
        game_narr = narr.get("games", {})
        for g in wins_list + losses_list:
            key = str(g["gameCode"])
            if key in game_narr:
                g["narrative"] = game_narr[key]

    result = {
        "meta": {
            "team": "Fenerbahce Tarfin Istanbul",
            "teamCode": TEAM_CODE,
            "season": "2026-27",
            "seasonCode": "E2026",
            "generatedAt": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "gamesCount": len(wins_list) + len(losses_list),
            "record": {
                "wins": len(wins_list),
                "losses": len(losses_list),
                "homeWins": mw["homeGames"],
                "homeLosses": ml["homeGames"],
                "awayWins": mw["awayGames"],
                "awayLosses": ml["awayGames"],
            },
            "clutchDefinition": "Last 2:00 of Q4 + all OT, score margin <= 5 points",
        },
        "macroComparison": {
            "wins": mw,
            "losses": ml,
            "delta": macro_delta,
            "thresholds": thresholds,
        },
        "keyDrivers": key_drivers,
        "playerSplits": player_splits,
        "lineupSplits": lineup_splits,
        "wins": wins_list,
        "losses": losses_list,
    }

    # Write with allow_nan=False
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)

    print(f"WROTE {OUT_JSON} ({os.path.getsize(OUT_JSON)} bytes)")
    print(f"Wins: {len(wins_list)}, Losses: {len(losses_list)}")


if __name__ == "__main__":
    main()
