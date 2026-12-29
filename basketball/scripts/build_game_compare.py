#!/usr/bin/env python3
"""
Compare one Fenerbahce Tarfin EuroLeague game against the previous games of the season.

Reads official boxscore, play-by-play, and shot files from basketball/raw/.
Fetches any missing payload. Works on live (partial) and final boxscores.

Usage:
  python3 build_game_compare.py --gamecode 193
  python3 build_game_compare.py --gamecode 193 --refresh
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

import requests

SEASON_CODE = "E2026"
TEAM_CODE = "ULK"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
RAW_DIR = os.path.join(BASE_DIR, "raw")
GAMES_DIR = os.path.join(BASE_DIR, "games")

GAMES_URL = (
    f"https://api-live.euroleague.net/v2/competitions/E/seasons/{SEASON_CODE}/games"
    f"?teamCode={TEAM_CODE}"
)
PEOPLE_URL = (
    f"https://api-live.euroleague.net/v2/competitions/E/seasons/{SEASON_CODE}"
    f"/clubs/{TEAM_CODE}/people"
)
BOXSCORE_URL = "https://live.euroleague.net/api/Boxscore?gamecode={gc}&seasoncode=" + SEASON_CODE
PBP_URL = "https://live.euroleague.net/api/PlaybyPlay?gamecode={gc}&seasoncode=" + SEASON_CODE
POINTS_URL = "https://live.euroleague.net/api/Points?gamecode={gc}&seasoncode=" + SEASON_CODE

QUARTER_KEYS = [
    ("FirstQuarter", "Q1", 600, 1),
    ("SecondQuarter", "Q2", 600, 2),
    ("ThirdQuarter", "Q3", 600, 3),
    ("ForthQuarter", "Q4", 600, 4),
]
ZONE_KEYS = ("rim", "paint", "midRange", "three")
ZONE_TR = {"rim": "Rim", "paint": "Paint", "midRange": "Mid-Range", "three": "3P"}
MONTHS_TR = {
    1: "Ocak",
    2: "Şubat",
    3: "Mart",
    4: "Nisan",
    5: "Mayıs",
    6: "Haziran",
    7: "Temmuz",
    8: "Ağustos",
    9: "Eylül",
    10: "Ekim",
    11: "Kasım",
    12: "Aralık",
}

# Direction: higher, lower, or context. Used for rank and delta coloring.
METRIC_DIR = {
    "pts": "higher",
    "oppPts": "lower",
    "margin": "higher",
    "ortg": "higher",
    "drtg": "lower",
    "netRtg": "higher",
    "pace": "context",
    "efgPct": "higher",
    "tsPct": "higher",
    "tovPct": "lower",
    "orbPct": "higher",
    "ftr": "higher",
    "threePar": "context",
    "astRate": "higher",
    "oppEfgPct": "lower",
    "oppTovPct": "higher",
    "oppOrbPct": "lower",
    "oppFtr": "lower",
    "oppTsPct": "lower",
    "q1Pts": "higher",
    "q2Pts": "higher",
    "q3Pts": "higher",
    "q4Pts": "higher",
    "oppQ1Pts": "lower",
    "oppQ2Pts": "lower",
    "oppQ3Pts": "lower",
    "oppQ4Pts": "lower",
    "starterPts": "higher",
    "benchPts": "higher",
    "starterPm": "higher",
    "benchPm": "higher",
    "starterMin": "context",
    "benchMin": "context",
}


def safe_div(num, den, mult=1.0, ndigits=2):
    if den is None or den == 0:
        return 0.0
    val = (num / den) * mult
    if not math.isfinite(val):
        return 0.0
    return round(val, ndigits)


def clean_float(val, ndigits=2):
    if val is None or not math.isfinite(float(val)):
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


def slugify(text):
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def parse_clock(mt):
    if not mt or ":" not in str(mt):
        return None
    try:
        m, s = str(mt).strip().split(":")
        return int(m) * 60 + int(s)
    except Exception:
        return None


def parse_bs_min(ms):
    if not ms or ms == "DNP" or ":" not in str(ms):
        return 0
    m, s = str(ms).strip().split(":")
    return int(m) * 60 + int(s)


def minutes_label(seconds):
    seconds = int(round(seconds or 0))
    return f"{seconds // 60}:{seconds % 60:02d}"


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


def strip_dashes(text):
    if text is None:
        return ""
    return str(text).replace("\u2014", ", ").replace("\u2013", "-")


def session():
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})
    return sess


def fetch_json(sess, url, path, refresh=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if refresh or not os.path.exists(path) or os.path.getsize(path) == 0:
        r = sess.get(url, timeout=25)
        r.raise_for_status()
        with open(path, "w") as f:
            f.write(r.text)
    with open(path) as f:
        return json.load(f)


def load_json(path):
    with open(path) as f:
        return json.load(f)


def dump_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def team_code_of_box_team(team_block):
    players = team_block.get("PlayersStats") or []
    for ps in players:
        code = (ps.get("Team") or "").strip()
        if code:
            return code
    tmr = team_block.get("tmr") or {}
    return (tmr.get("Team") or "").strip()


def split_box_teams(bs):
    ulk = None
    opp = None
    for st in bs.get("Stats") or []:
        code = team_code_of_box_team(st)
        if code == TEAM_CODE:
            ulk = st
        else:
            opp = st
    if ulk is None or opp is None:
        raise RuntimeError("Boxscore içinde ULK ve rakip takım bulunamadı")
    return ulk, opp


def quarter_scores_from_box(bs, ulk_name_hint=None):
    rows = bs.get("ByQuarter") or []
    fb = {"Q1": 0, "Q2": 0, "Q3": 0, "Q4": 0}
    opp = {"Q1": 0, "Q2": 0, "Q3": 0, "Q4": 0}
    for row in rows:
        name = (row.get("Team") or "").upper()
        target = fb if "FENER" in name or "ULK" in name else opp
        target["Q1"] = int(row.get("Quarter1") or 0)
        target["Q2"] = int(row.get("Quarter2") or 0)
        target["Q3"] = int(row.get("Quarter3") or 0)
        target["Q4"] = int(row.get("Quarter4") or 0)
    return fb, opp


def play_types(events):
    return [(ev.get("PLAYTYPE") or "").strip() for ev in (events or [])]


def period_has_end(events):
    types = play_types(events)
    return "EG" in types or "EP" in types


def last_period_clock(events):
    clocks = []
    for ev in events or []:
        pt = (ev.get("PLAYTYPE") or "").strip()
        if pt in ("EG", "EP"):
            clocks.append(0)
            continue
        clk = parse_clock(ev.get("MARKERTIME"))
        if clk is not None:
            clocks.append(clk)
    return min(clocks) if clocks else None


def game_clock_finished(bs, pbp):
    """True when regulation or the last overtime has ended, even if Live lags."""
    extra = pbp.get("ExtraTime") or []
    q4 = pbp.get("ForthQuarter") or []
    fb_q, opp_q = quarter_scores_from_box(bs)
    if extra:
        if period_has_end(extra):
            return True
        clock = last_period_clock(extra)
        return clock is not None and clock <= 1
    if any(pt == "EG" for pt in play_types(q4)):
        return True
    if period_has_end(q4) and not extra:
        # EP alone can appear before OT is appended; require a decided score or a late clock.
        clock = last_period_clock(q4)
        tied = (fb_q["Q1"] + fb_q["Q2"] + fb_q["Q3"] + fb_q["Q4"]) == (
            opp_q["Q1"] + opp_q["Q2"] + opp_q["Q3"] + opp_q["Q4"]
        )
        if not tied:
            return True
        return clock is not None and clock <= 1 and not tied
    clock = last_period_clock(q4)
    scored = (fb_q["Q4"] + opp_q["Q4"]) > 0 or bool(q4)
    if scored and clock is not None and clock <= 1:
        total_fb = fb_q["Q1"] + fb_q["Q2"] + fb_q["Q3"] + fb_q["Q4"]
        total_opp = opp_q["Q1"] + opp_q["Q2"] + opp_q["Q3"] + opp_q["Q4"]
        if total_fb != total_opp:
            return True
    return False


def detect_status(bs, pbp):
    live_flag = bool(bs.get("Live"))
    finished = (not live_flag) or game_clock_finished(bs, pbp)
    fb_q, opp_q = quarter_scores_from_box(bs)
    q3_events = pbp.get("ThirdQuarter") or []
    q4_events = pbp.get("ForthQuarter") or []
    q3_started = any((ev.get("PLAYTYPE") or "").strip() not in ("", "BP") for ev in q3_events)
    q2_done = bool(pbp.get("SecondQuarter")) and any(
        (ev.get("PLAYTYPE") or "").strip() == "EP" for ev in (pbp.get("SecondQuarter") or [])
    )
    actual_q = int(pbp.get("ActualQuarter") or 0)

    if finished:
        return {
            "live": False,
            "code": "final",
            "badge": "Maç sonu",
            "window": "full",
            "completedQuarters": 4 if (fb_q["Q4"] or opp_q["Q4"] or q4_events) else max(
                1, actual_q or 4
            ),
            "liveFlag": live_flag,
        }

    halftime = (
        q2_done
        and fb_q["Q3"] == 0
        and opp_q["Q3"] == 0
        and fb_q["Q4"] == 0
        and opp_q["Q4"] == 0
        and not q3_started
        and (fb_q["Q1"] + fb_q["Q2"] + opp_q["Q1"] + opp_q["Q2"] > 0)
    )
    if halftime:
        return {
            "live": True,
            "code": "halftime",
            "badge": "Devre arası verisi",
            "window": "firstHalf",
            "completedQuarters": 2,
        }

    completed = 0
    if fb_q["Q1"] or opp_q["Q1"] or (pbp.get("FirstQuarter") or []):
        completed = 1
    if q2_done or fb_q["Q2"] or opp_q["Q2"]:
        completed = 2 if q2_done else 1
    if q3_events and any((ev.get("PLAYTYPE") or "").strip() == "EP" for ev in q3_events):
        completed = 3
    if q4_events and any((ev.get("PLAYTYPE") or "").strip() == "EP" for ev in q4_events):
        completed = 4
    return {
        "live": True,
        "code": "live",
        "badge": "Canlı veri",
        "window": "live",
        "completedQuarters": completed,
        "liveFlag": True,
    }


def empty_player():
    return {
        "sec": 0,
        "pts": 0,
        "fg2m": 0,
        "fg2a": 0,
        "fg3m": 0,
        "fg3a": 0,
        "ftm": 0,
        "fta": 0,
        "orb": 0,
        "drb": 0,
        "ast": 0,
        "stl": 0,
        "tov": 0,
        "blk": 0,
        "pf": 0,
        "plusMinus": 0,
        "starter": False,
        "dnp": False,
        "rawName": "",
        "dorsal": "",
    }


def empty_team():
    return {
        "pts": 0,
        "fg2m": 0,
        "fg2a": 0,
        "fg3m": 0,
        "fg3a": 0,
        "ftm": 0,
        "fta": 0,
        "orb": 0,
        "drb": 0,
        "ast": 0,
        "stl": 0,
        "tov": 0,
        "blk": 0,
        "pf": 0,
        "sec": 0,
    }


def add_box_player(dst, ps):
    dst["rawName"] = ps.get("Player") or dst["rawName"]
    dst["dorsal"] = str(ps.get("Dorsal") or dst["dorsal"]).strip()
    minutes = ps.get("Minutes")
    dst["dnp"] = minutes == "DNP" or minutes is None
    dst["sec"] = parse_bs_min(minutes)
    dst["pts"] = int(ps.get("Points") or 0)
    dst["fg2m"] = int(ps.get("FieldGoalsMade2") or 0)
    dst["fg2a"] = int(ps.get("FieldGoalsAttempted2") or 0)
    dst["fg3m"] = int(ps.get("FieldGoalsMade3") or 0)
    dst["fg3a"] = int(ps.get("FieldGoalsAttempted3") or 0)
    dst["ftm"] = int(ps.get("FreeThrowsMade") or 0)
    dst["fta"] = int(ps.get("FreeThrowsAttempted") or 0)
    dst["orb"] = int(ps.get("OffensiveRebounds") or 0)
    dst["drb"] = int(ps.get("DefensiveRebounds") or 0)
    dst["ast"] = int(ps.get("Assistances") or 0)
    dst["stl"] = int(ps.get("Steals") or 0)
    dst["tov"] = int(ps.get("Turnovers") or 0)
    dst["blk"] = int(ps.get("BlocksFavour") or 0)
    dst["pf"] = int(ps.get("FoulsCommited") or 0)
    dst["plusMinus"] = int(ps.get("Plusminus") or 0)
    dst["starter"] = ps.get("IsStarter") == 1


def add_box_team(dst, tot, minutes_sec):
    dst["pts"] = int(tot.get("Points") or 0)
    dst["fg2m"] = int(tot.get("FieldGoalsMade2") or 0)
    dst["fg2a"] = int(tot.get("FieldGoalsAttempted2") or 0)
    dst["fg3m"] = int(tot.get("FieldGoalsMade3") or 0)
    dst["fg3a"] = int(tot.get("FieldGoalsAttempted3") or 0)
    dst["ftm"] = int(tot.get("FreeThrowsMade") or 0)
    dst["fta"] = int(tot.get("FreeThrowsAttempted") or 0)
    dst["orb"] = int(tot.get("OffensiveRebounds") or 0)
    dst["drb"] = int(tot.get("DefensiveRebounds") or 0)
    dst["ast"] = int(tot.get("Assistances") or 0)
    dst["stl"] = int(tot.get("Steals") or 0)
    dst["tov"] = int(tot.get("Turnovers") or 0)
    dst["blk"] = int(tot.get("BlocksFavour") or 0)
    dst["pf"] = int(tot.get("FoulsCommited") or 0)
    dst["sec"] = minutes_sec


def possessions(team):
    fga = team["fg2a"] + team["fg3a"]
    return fga - team["orb"] + team["tov"] + 0.44 * team["fta"]


def team_rates(team, opp, minutes):
    fgm = team["fg2m"] + team["fg3m"]
    fga = team["fg2a"] + team["fg3a"]
    opp_fgm = opp["fg2m"] + opp["fg3m"]
    opp_fga = opp["fg2a"] + opp["fg3a"]
    poss = possessions(team)
    opp_poss = possessions(opp)
    avg_poss = 0.5 * (poss + opp_poss)
    mins = minutes / 60.0 if minutes else 0.0
    ortg = safe_div(team["pts"], poss, 100.0)
    drtg = safe_div(opp["pts"], opp_poss, 100.0)
    return {
        "pts": team["pts"],
        "oppPts": opp["pts"],
        "margin": team["pts"] - opp["pts"],
        "min": round(mins, 2),
        "poss": round(poss, 2),
        "oppPoss": round(opp_poss, 2),
        "ortg": ortg,
        "drtg": drtg,
        "netRtg": round(ortg - drtg, 2),
        "pace": safe_div(avg_poss, mins, 40.0) if mins else 0.0,
        "efgPct": safe_div(fgm + 0.5 * team["fg3m"], fga, 100.0),
        "tsPct": safe_div(team["pts"], 2 * (fga + 0.44 * team["fta"]), 100.0),
        "tovPct": safe_div(team["tov"], poss, 100.0),
        "orbPct": safe_div(team["orb"], team["orb"] + opp["drb"], 100.0),
        "ftr": safe_div(team["fta"], fga, 100.0),
        "threePar": safe_div(team["fg3a"], fga, 100.0),
        "astRate": safe_div(team["ast"], fgm, 100.0),
        "fgPct": safe_div(fgm, fga, 100.0),
        "fg3Pct": safe_div(team["fg3m"], team["fg3a"], 100.0),
        "ftPct": safe_div(team["ftm"], team["fta"], 100.0),
        "oppEfgPct": safe_div(opp_fgm + 0.5 * opp["fg3m"], opp_fga, 100.0),
        "oppTsPct": safe_div(opp["pts"], 2 * (opp_fga + 0.44 * opp["fta"]), 100.0),
        "oppTovPct": safe_div(opp["tov"], opp_poss, 100.0),
        "oppOrbPct": safe_div(opp["orb"], opp["orb"] + team["drb"], 100.0),
        "oppFtr": safe_div(opp["fta"], opp_fga, 100.0),
        "oppThreePar": safe_div(opp["fg3a"], opp_fga, 100.0),
        "oppAstRate": safe_div(opp["ast"], opp_fgm, 100.0),
        "fgm": fgm,
        "fga": fga,
        "fg3m": team["fg3m"],
        "fg3a": team["fg3a"],
        "ftm": team["ftm"],
        "fta": team["fta"],
        "ast": team["ast"],
        "tov": team["tov"],
        "orb": team["orb"],
        "drb": team["drb"],
    }


def player_rates(p, team):
    fgm = p["fg2m"] + p["fg3m"]
    fga = p["fg2a"] + p["fg3a"]
    used = fga + 0.44 * p["fta"] + p["tov"]
    team_fga = team["fg2a"] + team["fg3a"]
    team_used = team_fga + 0.44 * team["fta"] + team["tov"]
    team_min = team["sec"] / 60.0 if team["sec"] else 0.0
    p_min = p["sec"] / 60.0
    usg = 0.0
    if p_min > 0 and team_min > 0:
        usg = safe_div(used * (team_min / 5.0), p_min * team_used, 100.0)
    return {
        "min": round(p_min, 2),
        "minLabel": minutes_label(p["sec"]),
        "pts": p["pts"],
        "tsPct": safe_div(p["pts"], 2 * (fga + 0.44 * p["fta"]), 100.0),
        "usgPct": usg,
        "plusMinus": p["plusMinus"],
        "fgm": fgm,
        "fga": fga,
        "fg3m": p["fg3m"],
        "fg3a": p["fg3a"],
        "ftm": p["ftm"],
        "fta": p["fta"],
        "ast": p["ast"],
        "tov": p["tov"],
        "reb": p["orb"] + p["drb"],
        "starter": p["starter"],
        "dnp": p["dnp"] or p["sec"] == 0,
    }


def group_split(players, starter_flag):
    rows = [p for p in players.values() if p["starter"] is starter_flag and p["sec"] > 0]
    if starter_flag:
        rows = [p for p in players.values() if p["starter"]]
    sec = sum(p["sec"] for p in rows)
    pts = sum(p["pts"] for p in rows)
    # Group +/- : average of player plus-minus values among those who played.
    played = [p for p in rows if p["sec"] > 0]
    pm = safe_div(sum(p["plusMinus"] for p in played), len(played), 1.0, 2) if played else 0.0
    return {
        "min": round(sec / 60.0, 2),
        "pts": pts,
        "plusMinus": pm,
        "players": len(played),
    }


def pbp_quarters(pbp, max_quarter=None):
    out = []
    for qk, label, qlen, num in QUARTER_KEYS:
        if max_quarter is not None and num > max_quarter:
            break
        evs = pbp.get(qk) or []
        if evs:
            out.append((qk, label, qlen, num, evs))
    extra = pbp.get("ExtraTime") or []
    if extra and (max_quarter is None or max_quarter >= 5):
        out.append(("ExtraTime", "OT", 300, 5, extra))
    return out


def reconstruct_window(pbp, ulk_starters, max_quarter):
    """Rebuild team and player counting stats from play-by-play up to max_quarter."""
    team = empty_team()
    opp = empty_team()
    players = defaultdict(empty_player)
    for pid in ulk_starters:
        players[pid]["starter"] = True
    on_court = set(ulk_starters)
    ulk_is_a = (pbp.get("CodeTeamA") or "").strip() == TEAM_CODE
    timeline = []
    last_fb = 0
    last_opp = 0
    elapsed = 0

    def score_pair(ev):
        a = ev.get("POINTS_A")
        b = ev.get("POINTS_B")
        if a is None and b is None:
            return None
        a = last_fb if a is None else int(a)
        b = last_opp if b is None else int(b)
        if ulk_is_a:
            return a, b
        return b, a

    for qk, label, qlen, num, evs in pbp_quarters(pbp, max_quarter):
        cur_clock = qlen
        for ev in evs:
            pt = (ev.get("PLAYTYPE") or "").strip()
            tm = (ev.get("CODETEAM") or "").strip()
            pid = (ev.get("PLAYER_ID") or "").strip()
            clk = parse_clock(ev.get("MARKERTIME"))
            if pt in ("EP",):
                clk = 0
            elif pt == "BP":
                clk = qlen
            if clk is None:
                clk = cur_clock
            if clk < cur_clock:
                dt = cur_clock - clk
                team["sec"] += dt * 5
                opp["sec"] += dt * 5
                for p in on_court:
                    players[p]["sec"] += dt
                elapsed += dt
                cur_clock = clk
            is_ulk = tm == TEAM_CODE
            side = team if is_ulk else opp
            if is_ulk and pt in ("IN", "OUT") and pid:
                if pt == "IN":
                    on_court.add(pid)
                else:
                    on_court.discard(pid)
            if pt == "2FGM":
                side["fg2m"] += 1
                side["fg2a"] += 1
                side["pts"] += 2
                if is_ulk and pid:
                    players[pid]["fg2m"] += 1
                    players[pid]["fg2a"] += 1
                    players[pid]["pts"] += 2
            elif pt == "2FGA":
                side["fg2a"] += 1
                if is_ulk and pid:
                    players[pid]["fg2a"] += 1
            elif pt == "3FGM":
                side["fg3m"] += 1
                side["fg3a"] += 1
                side["pts"] += 3
                if is_ulk and pid:
                    players[pid]["fg3m"] += 1
                    players[pid]["fg3a"] += 1
                    players[pid]["pts"] += 3
            elif pt == "3FGA":
                side["fg3a"] += 1
                if is_ulk and pid:
                    players[pid]["fg3a"] += 1
            elif pt == "FTM":
                side["ftm"] += 1
                side["fta"] += 1
                side["pts"] += 1
                if is_ulk and pid:
                    players[pid]["ftm"] += 1
                    players[pid]["fta"] += 1
                    players[pid]["pts"] += 1
            elif pt == "FTA":
                side["fta"] += 1
                if is_ulk and pid:
                    players[pid]["fta"] += 1
            elif pt == "O":
                side["orb"] += 1
                if is_ulk and pid:
                    players[pid]["orb"] += 1
            elif pt == "D":
                side["drb"] += 1
                if is_ulk and pid:
                    players[pid]["drb"] += 1
            elif pt == "AS":
                side["ast"] += 1
                if is_ulk and pid:
                    players[pid]["ast"] += 1
            elif pt == "ST":
                side["stl"] += 1
                if is_ulk and pid:
                    players[pid]["stl"] += 1
            elif pt == "TO":
                side["tov"] += 1
                if is_ulk and pid:
                    players[pid]["tov"] += 1
            elif pt == "FV":
                side["blk"] += 1
                if is_ulk and pid:
                    players[pid]["blk"] += 1
            elif pt in ("CM", "CMT", "OF"):
                side["pf"] += 1
                if is_ulk and pid:
                    players[pid]["pf"] += 1

            scored = score_pair(ev)
            if scored:
                fb, op = scored
                if fb != last_fb or op != last_opp:
                    for p in on_court:
                        players[p]["plusMinus"] += (fb - last_fb) - (op - last_opp)
                    last_fb, last_opp = fb, op
                    timeline.append(
                        {
                            "t": elapsed,
                            "q": label,
                            "clock": ev.get("MARKERTIME") or "",
                            "fb": fb,
                            "opp": op,
                            "margin": fb - op,
                        }
                    )
        # close remaining quarter time if period ended
        if any((ev.get("PLAYTYPE") or "").strip() == "EP" for ev in evs) and cur_clock > 0:
            dt = cur_clock
            team["sec"] += dt * 5
            opp["sec"] += dt * 5
            for p in on_court:
                players[p]["sec"] += dt
            elapsed += dt

    return {
        "team": team,
        "opp": opp,
        "players": players,
        "timeline": timeline,
        "elapsed": elapsed,
        "score": (last_fb, last_opp),
    }


def extract_starters(bs_team):
    starters = []
    for ps in bs_team.get("PlayersStats") or []:
        if ps.get("IsStarter") == 1:
            pid = (ps.get("Player_ID") or "").strip()
            starters.append(
                {
                    "id": pid,
                    "name": format_player_name(ps.get("Player")),
                    "rawName": ps.get("Player"),
                    "slug": slugify(format_player_name(ps.get("Player"))),
                    "dorsal": str(ps.get("Dorsal") or "").strip(),
                }
            )
    return starters


def extract_roster(bs_team):
    roster = []
    for ps in bs_team.get("PlayersStats") or []:
        pid = (ps.get("Player_ID") or "").strip()
        name = format_player_name(ps.get("Player"))
        minutes = ps.get("Minutes")
        roster.append(
            {
                "id": pid,
                "name": name,
                "slug": slugify(name),
                "dorsal": str(ps.get("Dorsal") or "").strip(),
                "starter": ps.get("IsStarter") == 1,
                "dnp": minutes == "DNP" or (parse_bs_min(minutes) == 0 and minutes == "DNP"),
                "minutes": minutes,
            }
        )
    return roster


def shots_from_points(points, team_only=True, max_minute=None):
    shots = []
    zones = {z: {"fgm": 0, "fga": 0} for z in ZONE_KEYS}
    for row in points.get("Rows") or []:
        team = (row.get("TEAM") or "").strip()
        if team_only and team != TEAM_CODE:
            continue
        act = (row.get("ID_ACTION") or "").strip()
        if act not in ("2FGM", "2FGA", "3FGM", "3FGA"):
            continue
        minute_num = int(row.get("MINUTE") or 1)
        if max_minute is not None and minute_num > max_minute:
            continue
        x = row.get("COORD_X")
        y = row.get("COORD_Y")
        is_three = act.startswith("3")
        made = act.endswith("M")
        zone = classify_shot_zone(x, y, is_three)
        zones[zone]["fga"] += 1
        if made:
            zones[zone]["fgm"] += 1
        shots.append(
            {
                "x": x,
                "y": y,
                "made": made,
                "pts": 3 if is_three else 2,
                "zone": zone,
                "player": format_player_name(row.get("PLAYER")),
                "playerId": (row.get("ID_PLAYER") or "").strip(),
                "minute": minute_num,
            }
        )
    zone_out = {}
    for z in ZONE_KEYS:
        zone_out[z] = {
            "fgm": zones[z]["fgm"],
            "fga": zones[z]["fga"],
            "fgPct": safe_div(zones[z]["fgm"], zones[z]["fga"], 100.0),
            "freqPct": safe_div(zones[z]["fga"], sum(zones[k]["fga"] for k in ZONE_KEYS), 100.0),
        }
    return shots, zone_out


def scoring_runs(timeline, min_run=6):
    if not timeline:
        return []
    runs = []
    start = timeline[0]
    prev = {"fb": 0, "opp": 0, "t": 0, "q": "Q1", "clock": "10:00"}
    run_team = None
    run_pts = 0
    run_start = prev
    for pt in timeline:
        dfb = pt["fb"] - prev["fb"]
        dop = pt["opp"] - prev["opp"]
        if dfb > 0 and dop == 0:
            if run_team == "ULK":
                run_pts += dfb
            else:
                if run_team and run_pts >= min_run:
                    runs.append(_run_obj(run_team, run_pts, run_start, prev))
                run_team = "ULK"
                run_pts = dfb
                run_start = prev
        elif dop > 0 and dfb == 0:
            if run_team == "OPP":
                run_pts += dop
            else:
                if run_team and run_pts >= min_run:
                    runs.append(_run_obj(run_team, run_pts, run_start, prev))
                run_team = "OPP"
                run_pts = dop
                run_start = prev
        prev = pt
    if run_team and run_pts >= min_run:
        runs.append(_run_obj(run_team, run_pts, run_start, prev))
    runs.sort(key=lambda r: (-r["pts"], r["t"]))
    return runs


def _run_obj(team, pts, start, end):
    return {
        "team": "Fenerbahçe" if team == "ULK" else "Rakip",
        "side": team,
        "pts": pts,
        "fromScore": f"{start.get('fb', 0)}-{start.get('opp', 0)}",
        "toScore": f"{end.get('fb', 0)}-{end.get('opp', 0)}",
        "q": end.get("q"),
        "clock": end.get("clock"),
        "t": end.get("t", 0),
    }


def box_from_full(bs):
    ulk, opp = split_box_teams(bs)
    ulk_players = {}
    opp_players = {}
    for ps in ulk.get("PlayersStats") or []:
        pid = (ps.get("Player_ID") or "").strip()
        row = empty_player()
        add_box_player(row, ps)
        ulk_players[pid] = row
    for ps in opp.get("PlayersStats") or []:
        pid = (ps.get("Player_ID") or "").strip()
        row = empty_player()
        add_box_player(row, ps)
        opp_players[pid] = row
    ulk_team = empty_team()
    opp_team = empty_team()
    ulk_sec = sum(p["sec"] for p in ulk_players.values())
    opp_sec = sum(p["sec"] for p in opp_players.values())
    add_box_team(ulk_team, ulk.get("totr") or {}, ulk_sec)
    add_box_team(opp_team, opp.get("totr") or {}, opp_sec)
    # Team offensive rebounds in totr can miss team boards; keep player sums if larger.
    ulk_team["orb"] = max(ulk_team["orb"], sum(p["orb"] for p in ulk_players.values()))
    opp_team["orb"] = max(opp_team["orb"], sum(p["orb"] for p in opp_players.values()))
    return ulk, opp, ulk_team, opp_team, ulk_players, opp_players


def game_meta(games_data, gc):
    for g in games_data.get("data") or []:
        if int(g.get("gameCode")) == int(gc):
            return g
    return None


def format_date_tr(iso):
    if not iso:
        return ""
    day = iso[:10]
    try:
        dt = datetime.strptime(day, "%Y-%m-%d")
        return f"{dt.day} {MONTHS_TR[dt.month]} {dt.year}"
    except Exception:
        return day


def opponent_short(name):
    name = name or ""
    cleaned = re.sub(r"\s+", " ", name).strip()
    for token in ("AKTOR", "Tarfin", "Istanbul", "Athens", "Bologna", "Istanbul"):
        cleaned = cleaned.replace(token, "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    return cleaned or name


def page_slug(round_no, opp_name, opp_code):
    short = slugify(opponent_short(opp_name) or opp_code or "rakip")
    if "panathinaikos" in short:
        short = "panathinaikos"
    return f"r{round_no}-{short}"


def mean(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return 0.0
    return round(sum(vals) / len(vals), 2)


def rank_among(values, current, direction):
    """Rank 1 is best. Ties share the better rank. Percentile is share of games strictly worse."""
    series = list(values) + [current]
    n = len(series)
    if direction == "lower":
        better = sum(1 for v in series if v < current)
        worse = sum(1 for v in series if v > current)
    else:
        # Higher and context metrics: rank 1 is the highest value in the sample.
        better = sum(1 for v in series if v > current)
        worse = sum(1 for v in series if v < current)
    rank = better + 1
    percentile = round(100.0 * worse / max(1, n - 1), 1)
    return {"rank": rank, "of": n, "percentile": percentile}


def compare_metric(key, game_val, season_vals, label, digits=2, suffix=""):
    season_avg = mean(season_vals)
    delta = round(game_val - season_avg, digits)
    direction = METRIC_DIR.get(key, "context")
    ranked = rank_among(season_vals, game_val, direction)
    return {
        "key": key,
        "label": label,
        "game": round(game_val, digits) if isinstance(game_val, float) else game_val,
        "season": season_avg,
        "delta": delta,
        "digits": digits,
        "suffix": suffix,
        "direction": direction,
        "rank": ranked["rank"],
        "of": ranked["of"],
        "percentile": ranked["percentile"],
    }


def fmt_num(val, digits=1):
    txt = f"{val:.{digits}f}"
    return txt.replace(".", ",")


def signed_tr(val, digits=1):
    num = float(val)
    body = fmt_num(abs(num), digits)
    if num > 0:
        return "+" + body
    if num < 0:
        return "-" + body
    return body


def build_insights(game_rates, season_avgs, quarters, splits, status):
    """Facts only. Ranked by absolute standardized deviation vs the 19-game sample."""
    candidates = []

    def add(key, game_val, season_val, text, weight=1.0):
        delta = game_val - season_val
        scale = abs(season_val) if abs(season_val) > 1e-6 else 1.0
        score = abs(delta) / scale * weight
        candidates.append((score, abs(delta), strip_dashes(text), key, delta))

    window_note = ""
    if status["window"] == "firstHalf":
        window_note = " İlk yarı karşılaştırması, önceki 19 maçın ilk yarı ortalamasına göredir."
    elif status["live"]:
        window_note = " Canlı kesit, önceki maçların aynı çeyrek penceresiyle karşılaştırılır."

    pairs = [
        ("pace", game_rates["pace"], season_avgs["pace"], 1, "", "Tempo"),
        ("ortg", game_rates["ortg"], season_avgs["ortg"], 1, "", "ORtg"),
        ("drtg", game_rates["drtg"], season_avgs["drtg"], 1, "", "DRtg"),
        ("efgPct", game_rates["efgPct"], season_avgs["efgPct"], 1, "%", "eFG%"),
        ("tsPct", game_rates["tsPct"], season_avgs["tsPct"], 1, "%", "TS%"),
        ("threePar", game_rates["threePar"], season_avgs["threePar"], 1, "%", "3PAr"),
        ("ftr", game_rates["ftr"], season_avgs["ftr"], 1, "%", "FTr"),
        ("tovPct", game_rates["tovPct"], season_avgs["tovPct"], 1, "%", "TOV%"),
        ("orbPct", game_rates["orbPct"], season_avgs["orbPct"], 1, "%", "ORB%"),
        ("astRate", game_rates["astRate"], season_avgs["astRate"], 1, "%", "Asist oranı"),
        ("oppQ2Pts", quarters["opp"].get("Q2", 0), season_avgs.get("oppQ2Pts", 0), 1, "", "Rakip Q2 sayısı"),
        ("q2Pts", quarters["fb"].get("Q2", 0), season_avgs.get("q2Pts", 0), 1, "", "Q2 sayısı"),
        ("q3Pts", quarters["fb"].get("Q3", 0), season_avgs.get("q3Pts", 0), 1, "", "Q3 sayısı"),
        ("q4Pts", quarters["fb"].get("Q4", 0), season_avgs.get("q4Pts", 0), 1, "", "Q4 sayısı"),
        ("oppQ3Pts", quarters["opp"].get("Q3", 0), season_avgs.get("oppQ3Pts", 0), 1, "", "Rakip Q3 sayısı"),
        ("oppQ4Pts", quarters["opp"].get("Q4", 0), season_avgs.get("oppQ4Pts", 0), 1, "", "Rakip Q4 sayısı"),
        ("pts", game_rates["pts"], season_avgs.get("pts", 0), 1, "", "Sayı"),
        ("margin", game_rates["margin"], season_avgs.get("margin", 0), 1, "", "Maç farkı"),
        ("oppEfgPct", game_rates["oppEfgPct"], season_avgs["oppEfgPct"], 1, "%", "Rakip eFG%"),
        ("benchPts", splits["bench"]["pts"], season_avgs["benchPts"], 1, "", "Yedek sayısı"),
        ("starterPts", splits["starters"]["pts"], season_avgs["starterPts"], 1, "", "İlk beş sayısı"),
        ("benchPm", splits["bench"]["plusMinus"], season_avgs["benchPm"], 1, "", "Yedek +/-"),
        ("starterPm", splits["starters"]["plusMinus"], season_avgs["starterPm"], 1, "", "İlk beş +/-"),
    ]
    for key, gval, sval, digits, suffix, label in pairs:
        if status["window"] == "firstHalf" and key in ("q3Pts", "q4Pts", "oppQ3Pts", "oppQ4Pts"):
            continue
        if status.get("live") and status.get("completedQuarters", 4) < 3 and key in ("q3Pts", "oppQ3Pts"):
            continue
        if status.get("live") and status.get("completedQuarters", 4) < 4 and key in ("q4Pts", "oppQ4Pts"):
            continue
        direction = "yüksek" if gval > sval else "düşük"
        text = (
            f"{label} {fmt_num(gval, digits)}{suffix}, 19 maç ortalaması "
            f"{fmt_num(sval, digits)}{suffix} ({signed_tr(gval - sval, digits)}{suffix}, daha {direction})."
        )
        add(key, gval, sval, text, weight=1.15 if key in ("ortg", "drtg", "pace", "efgPct", "oppQ2Pts") else 1.0)

    candidates.sort(key=lambda x: (-x[0], -x[1]))
    bullets = []
    seen = set()
    for score, absd, text, key, delta in candidates:
        if key in seen:
            continue
        if absd < 0.15 and key not in ("pace",):
            continue
        bullets.append(text)
        seen.add(key)
        if len(bullets) >= 8:
            break
    if window_note and bullets:
        bullets.append(window_note.strip())
    return [strip_dashes(b) for b in bullets]


def season_people_players(people):
    items = people["data"] if isinstance(people, dict) and "data" in people else people
    out = []
    for p in items:
        if (p.get("typeName") or "") != "Player":
            continue
        if p.get("active") is False:
            continue
        name = format_player_name((p.get("person") or {}).get("name"))
        code = str((p.get("person") or {}).get("code") or "").strip()
        pid = "P" + code if code and not code.startswith("P") else code
        out.append({"id": pid, "name": name, "slug": slugify(name), "dorsal": str(p.get("dorsal") or "")})
    return out


def ensure_raw(sess, gc, refresh=False):
    fetch_json(sess, BOXSCORE_URL.format(gc=gc), os.path.join(RAW_DIR, f"game_{gc}_boxscore.json"), refresh)
    fetch_json(sess, PBP_URL.format(gc=gc), os.path.join(RAW_DIR, f"game_{gc}_pbp.json"), refresh)
    fetch_json(sess, POINTS_URL.format(gc=gc), os.path.join(RAW_DIR, f"game_{gc}_points.json"), refresh)


def refresh_until_final(sess, gc, attempts=15, wait_s=60):
    """Re-fetch a live game until Live flips or the last period has ended."""
    import time

    ensure_raw(sess, gc, refresh=True)
    for i in range(attempts):
        bs = load_json(os.path.join(RAW_DIR, f"game_{gc}_boxscore.json"))
        pbp = load_json(os.path.join(RAW_DIR, f"game_{gc}_pbp.json"))
        if (not bs.get("Live")) or game_clock_finished(bs, pbp):
            return bs, pbp
        if i == attempts - 1:
            break
        print(f"Live flag still true and game clock not finished; retry {i + 1}/{attempts - 1}")
        time.sleep(wait_s)
        ensure_raw(sess, gc, refresh=True)
    return (
        load_json(os.path.join(RAW_DIR, f"game_{gc}_boxscore.json")),
        load_json(os.path.join(RAW_DIR, f"game_{gc}_pbp.json")),
    )


def analyze_one(gc, games_data, window, max_quarter=None, max_minute=None):
    meta = game_meta(games_data, gc) or {}
    bs = load_json(os.path.join(RAW_DIR, f"game_{gc}_boxscore.json"))
    pbp = load_json(os.path.join(RAW_DIR, f"game_{gc}_pbp.json"))
    points = load_json(os.path.join(RAW_DIR, f"game_{gc}_points.json"))
    ulk_bs, opp_bs, ulk_team, opp_team, ulk_players, opp_players = box_from_full(bs)
    starters = extract_starters(ulk_bs)
    starter_ids = {s["id"] for s in starters}
    fb_q, opp_q = quarter_scores_from_box(bs)

    use_pbp_window = window in ("firstHalf", "live") and max_quarter is not None
    timeline_src = reconstruct_window(pbp, starter_ids, None)
    if use_pbp_window:
        recon = reconstruct_window(pbp, starter_ids, max_quarter)
        ulk_team = recon["team"]
        opp_team = recon["opp"]
        # Keep DNP / starter flags from the boxscore roster.
        merged = {}
        for pid, boxp in ulk_players.items():
            row = empty_player()
            src = recon["players"].get(pid) or empty_player()
            row.update(src)
            row["starter"] = boxp["starter"]
            row["rawName"] = boxp["rawName"]
            row["dorsal"] = boxp["dorsal"]
            row["dnp"] = boxp["dnp"] and src["sec"] == 0
            merged[pid] = row
        ulk_players = merged
        game_minutes_sec = recon["elapsed"]
        shots, zones = shots_from_points(points, True, max_minute=max_minute or (max_quarter * 10))
        timeline = recon["timeline"]
        score_fb, score_opp = recon["score"]
        if score_fb == 0 and score_opp == 0:
            score_fb = ulk_team["pts"]
            score_opp = opp_team["pts"]
    else:
        game_minutes_sec = int(round((ulk_team["sec"] or 0) / 5.0)) or 40 * 60
        shots, zones = shots_from_points(points, True, None)
        timeline = timeline_src["timeline"]
        score_fb = ulk_team["pts"]
        score_opp = opp_team["pts"]

    rates = team_rates(ulk_team, opp_team, game_minutes_sec)
    rates["pts"] = score_fb
    rates["oppPts"] = score_opp
    rates["margin"] = score_fb - score_opp
    player_rows = []
    for pid, p in ulk_players.items():
        pr = player_rates(p, ulk_team)
        name = format_player_name(p["rawName"])
        player_rows.append(
            {
                "id": pid,
                "name": name,
                "slug": slugify(name),
                "dorsal": p["dorsal"],
                **pr,
            }
        )
    player_rows.sort(key=lambda r: (-int(r["starter"]), -r["min"], r["name"]))
    splits = {
        "starters": group_split(ulk_players, True),
        "bench": group_split(ulk_players, False),
    }
    is_home = ((meta.get("local") or {}).get("club") or {}).get("code") == TEAM_CODE
    opp_side = (meta.get("road") if is_home else meta.get("local")) or {}
    opp_club = opp_side.get("club") or {}
    return {
        "gameCode": gc,
        "round": meta.get("round"),
        "date": (meta.get("date") or "")[:10],
        "homeAway": "H" if is_home else "A",
        "opponent": opp_club.get("name") or opp_bs.get("Team"),
        "opponentCode": (opp_club.get("code") or team_code_of_box_team(opp_bs) or "").strip(),
        "scoreFb": score_fb,
        "scoreOpp": score_opp,
        "quarters": {"fb": fb_q, "opp": opp_q},
        "rates": rates,
        "players": player_rows,
        "starters": starters,
        "roster": extract_roster(ulk_bs),
        "splits": splits,
        "shots": shots,
        "zones": zones,
        "timeline": timeline,
        "runs": scoring_runs(timeline),
        "live": bool(bs.get("Live")),
        "minutes": round(game_minutes_sec / 60.0, 2),
        "ulkTeamName": ulk_bs.get("Team"),
        "oppTeamName": opp_bs.get("Team"),
        "attendance": bs.get("Attendance"),
    }


def previous_game_codes(games_data, target_gc, target_round):
    codes = []
    for g in games_data.get("data") or []:
        gc = int(g.get("gameCode"))
        rnd = int(g.get("round") or 0)
        if gc == int(target_gc):
            continue
        if g.get("played") is True and rnd < int(target_round):
            codes.append((rnd, gc))
    codes.sort()
    return [gc for _, gc in codes]


def _avg_player(hist):
    return {
        "gp": len(hist),
        "min": mean([p["min"] for p in hist]) if hist else 0.0,
        "pts": mean([p["pts"] for p in hist]) if hist else 0.0,
        "tsPct": mean([p["tsPct"] for p in hist]) if hist else 0.0,
        "usgPct": mean([p["usgPct"] for p in hist]) if hist else 0.0,
        "plusMinus": mean([p["plusMinus"] for p in hist]) if hist else 0.0,
    }


def player_season_table(prev_full_games, prev_window_games, current_players, live_window):
    full_by_id = defaultdict(list)
    window_by_id = defaultdict(list)
    for g in prev_full_games:
        for p in g["players"]:
            if p["dnp"] and p["min"] == 0:
                continue
            full_by_id[p["id"]].append(p)
    for g in prev_window_games:
        for p in g["players"]:
            if p["dnp"] and p["min"] == 0:
                continue
            window_by_id[p["id"]].append(p)
    rows = []
    for cur in current_players:
        hist = full_by_id.get(cur["id"]) or []
        whist = window_by_id.get(cur["id"]) or []
        season = _avg_player(hist)
        window_season = _avg_player(whist)
        baseline = window_season if live_window else season
        game = {
            "min": cur["min"],
            "minLabel": cur["minLabel"],
            "pts": cur["pts"],
            "tsPct": cur["tsPct"],
            "usgPct": cur["usgPct"],
            "plusMinus": cur["plusMinus"],
            "dnp": bool(cur["dnp"]),
            "starter": bool(cur["starter"]),
            "onRoster": True,
        }
        rows.append(
            {
                "id": cur["id"],
                "name": cur["name"],
                "slug": cur["slug"],
                "game": game,
                "season": season,
                "windowSeason": window_season,
                "delta": {
                    "min": round(game["min"] - baseline["min"], 2),
                    "pts": round(game["pts"] - baseline["pts"], 2),
                    "tsPct": round(game["tsPct"] - season["tsPct"], 2),
                    "usgPct": round(game["usgPct"] - season["usgPct"], 2),
                    "plusMinus": round(game["plusMinus"] - baseline["plusMinus"], 2),
                },
            }
        )
    rows.sort(key=lambda r: (not r["game"]["starter"], r["game"]["dnp"], -r["game"]["min"], r["name"]))
    return rows


def lineup_key(starters):
    return tuple(sorted(s["name"] for s in starters))


def build_payload(gamecode, refresh=False, out_dir=None):
    sess = session()
    os.makedirs(RAW_DIR, exist_ok=True)
    games_data = fetch_json(sess, GAMES_URL, os.path.join(RAW_DIR, "games.json"), refresh=False)
    people = fetch_json(sess, PEOPLE_URL, os.path.join(RAW_DIR, "people.json"), refresh=False)
    # Always refresh the target game when asked; otherwise fetch if missing.
    if refresh:
        refresh_until_final(sess, gamecode)
        # Keep schedule current so a just-finished game can be marked played later.
        games_data = fetch_json(sess, GAMES_URL, os.path.join(RAW_DIR, "games.json"), refresh=True)
    else:
        ensure_raw(sess, gamecode, refresh=False)

    meta = game_meta(games_data, gamecode)
    if not meta:
        raise SystemExit(f"Gamecode {gamecode} fikstürde yok")
    target_round = int(meta["round"])
    prev_codes = previous_game_codes(games_data, gamecode, target_round)
    for gc in prev_codes:
        ensure_raw(sess, gc, refresh=False)

    bs = load_json(os.path.join(RAW_DIR, f"game_{gamecode}_boxscore.json"))
    pbp = load_json(os.path.join(RAW_DIR, f"game_{gamecode}_pbp.json"))
    status = detect_status(bs, pbp)

    if status["window"] == "firstHalf":
        max_q, max_min = 2, 20
        prev_window = "firstHalf"
    elif status["window"] == "live":
        max_q = max(1, status["completedQuarters"] or 1)
        max_min = max_q * 10
        prev_window = "firstHalf" if max_q <= 2 else "full"
        if max_q >= 4:
            prev_window = "full"
            max_q = None
            max_min = None
    else:
        max_q, max_min = None, None
        prev_window = "full"

    # Current live or final snapshot: official boxscore is the source of truth.
    current = analyze_one(gamecode, games_data, window="full")
    if status["window"] == "firstHalf":
        current["shots"], current_zones = shots_from_points(
            load_json(os.path.join(RAW_DIR, f"game_{gamecode}_points.json")), True, max_minute=20
        )
        current["zones"] = current_zones
        recon = reconstruct_window(
            load_json(os.path.join(RAW_DIR, f"game_{gamecode}_pbp.json")),
            {s["id"] for s in current["starters"]},
            2,
        )
        current["timeline"] = recon["timeline"]
        current["runs"] = scoring_runs(recon["timeline"])

    prev = []
    prev_full = []
    for gc in prev_codes:
        full = analyze_one(gc, games_data, window="full")
        prev_full.append(full)
        if prev_window == "firstHalf":
            windowed = analyze_one(gc, games_data, window="firstHalf", max_quarter=2, max_minute=20)
        else:
            windowed = full
        windowed["startersFull"] = full["starters"]
        windowed["fullScore"] = (full["scoreFb"], full["scoreOpp"])
        prev.append(windowed)

    # Season averages for comparison metrics
    def series(getter):
        return [getter(g) for g in prev]

    season_avgs = {
        "pace": mean(series(lambda g: g["rates"]["pace"])),
        "ortg": mean(series(lambda g: g["rates"]["ortg"])),
        "drtg": mean(series(lambda g: g["rates"]["drtg"])),
        "netRtg": mean(series(lambda g: g["rates"]["netRtg"])),
        "efgPct": mean(series(lambda g: g["rates"]["efgPct"])),
        "tsPct": mean(series(lambda g: g["rates"]["tsPct"])),
        "tovPct": mean(series(lambda g: g["rates"]["tovPct"])),
        "orbPct": mean(series(lambda g: g["rates"]["orbPct"])),
        "ftr": mean(series(lambda g: g["rates"]["ftr"])),
        "threePar": mean(series(lambda g: g["rates"]["threePar"])),
        "astRate": mean(series(lambda g: g["rates"]["astRate"])),
        "oppEfgPct": mean(series(lambda g: g["rates"]["oppEfgPct"])),
        "oppTovPct": mean(series(lambda g: g["rates"]["oppTovPct"])),
        "oppOrbPct": mean(series(lambda g: g["rates"]["oppOrbPct"])),
        "oppFtr": mean(series(lambda g: g["rates"]["oppFtr"])),
        "oppTsPct": mean(series(lambda g: g["rates"]["oppTsPct"])),
        "pts": mean(series(lambda g: g["rates"]["pts"])),
        "oppPts": mean(series(lambda g: g["rates"]["oppPts"])),
        "margin": mean(series(lambda g: g["rates"]["margin"])),
        "q1Pts": mean(series(lambda g: g["quarters"]["fb"]["Q1"])),
        "q2Pts": mean(series(lambda g: g["quarters"]["fb"]["Q2"])),
        "q3Pts": mean(series(lambda g: g["quarters"]["fb"]["Q3"])),
        "q4Pts": mean(series(lambda g: g["quarters"]["fb"]["Q4"])),
        "oppQ1Pts": mean(series(lambda g: g["quarters"]["opp"]["Q1"])),
        "oppQ2Pts": mean(series(lambda g: g["quarters"]["opp"]["Q2"])),
        "oppQ3Pts": mean(series(lambda g: g["quarters"]["opp"]["Q3"])),
        "oppQ4Pts": mean(series(lambda g: g["quarters"]["opp"]["Q4"])),
        "starterPts": mean(series(lambda g: g["splits"]["starters"]["pts"])),
        "benchPts": mean(series(lambda g: g["splits"]["bench"]["pts"])),
        "starterPm": mean(series(lambda g: g["splits"]["starters"]["plusMinus"])),
        "benchPm": mean(series(lambda g: g["splits"]["bench"]["plusMinus"])),
        "starterMin": mean(series(lambda g: g["splits"]["starters"]["min"])),
        "benchMin": mean(series(lambda g: g["splits"]["bench"]["min"])),
    }

    comparisons = [
        compare_metric("pts", current["rates"]["pts"], series(lambda g: g["rates"]["pts"]), "Sayı", 1),
        compare_metric("oppPts", current["rates"]["oppPts"], series(lambda g: g["rates"]["oppPts"]), "Yenilen sayı", 1),
        compare_metric("margin", current["rates"]["margin"], series(lambda g: g["rates"]["margin"]), "Maç farkı", 1),
        compare_metric("ortg", current["rates"]["ortg"], series(lambda g: g["rates"]["ortg"]), "ORtg", 2),
        compare_metric("drtg", current["rates"]["drtg"], series(lambda g: g["rates"]["drtg"]), "DRtg", 2),
        compare_metric("netRtg", current["rates"]["netRtg"], series(lambda g: g["rates"]["netRtg"]), "Net Rating", 2),
        compare_metric("pace", current["rates"]["pace"], series(lambda g: g["rates"]["pace"]), "Pace", 2),
        compare_metric("efgPct", current["rates"]["efgPct"], series(lambda g: g["rates"]["efgPct"]), "eFG%", 1, "%"),
        compare_metric("tsPct", current["rates"]["tsPct"], series(lambda g: g["rates"]["tsPct"]), "TS%", 1, "%"),
        compare_metric("threePar", current["rates"]["threePar"], series(lambda g: g["rates"]["threePar"]), "3PAr", 1, "%"),
        compare_metric("ftr", current["rates"]["ftr"], series(lambda g: g["rates"]["ftr"]), "FTr", 1, "%"),
        compare_metric("tovPct", current["rates"]["tovPct"], series(lambda g: g["rates"]["tovPct"]), "TOV%", 1, "%"),
        compare_metric("orbPct", current["rates"]["orbPct"], series(lambda g: g["rates"]["orbPct"]), "ORB%", 1, "%"),
        compare_metric("astRate", current["rates"]["astRate"], series(lambda g: g["rates"]["astRate"]), "Asist oranı", 1, "%"),
        compare_metric("oppEfgPct", current["rates"]["oppEfgPct"], series(lambda g: g["rates"]["oppEfgPct"]), "Rakip eFG%", 1, "%"),
        compare_metric("oppTovPct", current["rates"]["oppTovPct"], series(lambda g: g["rates"]["oppTovPct"]), "Rakip TOV%", 1, "%"),
        compare_metric("oppOrbPct", current["rates"]["oppOrbPct"], series(lambda g: g["rates"]["oppOrbPct"]), "Rakip ORB%", 1, "%"),
        compare_metric("oppFtr", current["rates"]["oppFtr"], series(lambda g: g["rates"]["oppFtr"]), "Rakip FTr", 1, "%"),
    ]

    four_factors = {
        "team": [
            compare_metric("efgPct", current["rates"]["efgPct"], series(lambda g: g["rates"]["efgPct"]), "eFG%", 1, "%"),
            compare_metric("tovPct", current["rates"]["tovPct"], series(lambda g: g["rates"]["tovPct"]), "TOV%", 1, "%"),
            compare_metric("orbPct", current["rates"]["orbPct"], series(lambda g: g["rates"]["orbPct"]), "ORB%", 1, "%"),
            compare_metric("ftr", current["rates"]["ftr"], series(lambda g: g["rates"]["ftr"]), "FTr", 1, "%"),
        ],
        "opp": [
            compare_metric("oppEfgPct", current["rates"]["oppEfgPct"], series(lambda g: g["rates"]["oppEfgPct"]), "eFG%", 1, "%"),
            compare_metric("oppTovPct", current["rates"]["oppTovPct"], series(lambda g: g["rates"]["oppTovPct"]), "TOV%", 1, "%"),
            compare_metric("oppOrbPct", current["rates"]["oppOrbPct"], series(lambda g: g["rates"]["oppOrbPct"]), "ORB%", 1, "%"),
            compare_metric("oppFtr", current["rates"]["oppFtr"], series(lambda g: g["rates"]["oppFtr"]), "FTr", 1, "%"),
        ],
    }

    splits_cmp = {
        "starters": {
            "game": current["splits"]["starters"],
            "season": {
                "min": season_avgs["starterMin"],
                "pts": season_avgs["starterPts"],
                "plusMinus": season_avgs["starterPm"],
            },
            "delta": {
                "min": round(current["splits"]["starters"]["min"] - season_avgs["starterMin"], 2),
                "pts": round(current["splits"]["starters"]["pts"] - season_avgs["starterPts"], 2),
                "plusMinus": round(current["splits"]["starters"]["plusMinus"] - season_avgs["starterPm"], 2),
            },
            "rankPts": rank_among(series(lambda g: g["splits"]["starters"]["pts"]), current["splits"]["starters"]["pts"], "higher"),
        },
        "bench": {
            "game": current["splits"]["bench"],
            "season": {
                "min": season_avgs["benchMin"],
                "pts": season_avgs["benchPts"],
                "plusMinus": season_avgs["benchPm"],
            },
            "delta": {
                "min": round(current["splits"]["bench"]["min"] - season_avgs["benchMin"], 2),
                "pts": round(current["splits"]["bench"]["pts"] - season_avgs["benchPts"], 2),
                "plusMinus": round(current["splits"]["bench"]["plusMinus"] - season_avgs["benchPm"], 2),
            },
            "rankPts": rank_among(series(lambda g: g["splits"]["bench"]["pts"]), current["splits"]["bench"]["pts"], "higher"),
        },
    }

    quarter_rows = []
    played_q = status["completedQuarters"] if status["live"] else 4
    if status["code"] == "live" and status["completedQuarters"] < 4:
        played_q = max(played_q, 1)
        # include in-progress quarter
        actual = int(pbp.get("ActualQuarter") or played_q)
        played_q = max(played_q, min(4, actual))
    for q in ("Q1", "Q2", "Q3", "Q4"):
        qn = int(q[1])
        played = (not status["live"]) or qn <= played_q or (current["quarters"]["fb"][q] + current["quarters"]["opp"][q] > 0)
        if status["code"] == "halftime" and qn > 2:
            played = False
        fb_pts = current["quarters"]["fb"][q]
        opp_pts = current["quarters"]["opp"][q]
        quarter_rows.append(
            {
                "q": q,
                "played": played,
                "fb": fb_pts if played else None,
                "opp": opp_pts if played else None,
                "margin": (fb_pts - opp_pts) if played else None,
                "seasonFb": season_avgs[f"q{qn}Pts"],
                "seasonOpp": season_avgs[f"oppQ{qn}Pts"],
                "deltaFb": round(fb_pts - season_avgs[f"q{qn}Pts"], 2) if played else None,
                "deltaOpp": round(opp_pts - season_avgs[f"oppQ{qn}Pts"], 2) if played else None,
                "rankFb": rank_among(series(lambda g, qq=q: g["quarters"]["fb"][qq]), fb_pts, "higher") if played else None,
                "rankOpp": rank_among(series(lambda g, qq=q: g["quarters"]["opp"][qq]), opp_pts, "lower") if played else None,
            }
        )

    # Shot zones vs season full or first-half distribution
    season_zones = {z: {"fgm": 0, "fga": 0} for z in ZONE_KEYS}
    for g in prev:
        for z in ZONE_KEYS:
            season_zones[z]["fgm"] += g["zones"][z]["fgm"]
            season_zones[z]["fga"] += g["zones"][z]["fga"]
    zone_rows = []
    for z in ZONE_KEYS:
        season_fg = safe_div(season_zones[z]["fgm"], season_zones[z]["fga"], 100.0)
        game_fg = current["zones"][z]["fgPct"]
        zone_rows.append(
            {
                "zone": z,
                "label": ZONE_TR[z],
                "game": current["zones"][z],
                "season": {
                    "fgm": season_zones[z]["fgm"],
                    "fga": season_zones[z]["fga"],
                    "fgPct": season_fg,
                    "freqPct": safe_div(
                        season_zones[z]["fga"],
                        sum(season_zones[k]["fga"] for k in ZONE_KEYS),
                        100.0,
                    ),
                },
                "deltaFgPct": round(game_fg - season_fg, 2),
            }
        )

    # Lineups across 20 games. Previous games use full starting fives.
    current_starters = current["starters"]
    lineup_games = []
    counts = defaultdict(lambda: {"count": 0, "starters": None})
    for g in prev:
        starters = g.get("startersFull") or g["starters"]
        key = lineup_key(starters)
        counts[key]["count"] += 1
        counts[key]["starters"] = starters
        lineup_games.append(
            {
                "round": g["round"],
                "gameCode": g["gameCode"],
                "opponent": g["opponent"],
                "homeAway": g["homeAway"],
                "score": f"{g['fullScore'][0]}-{g['fullScore'][1]}",
                "starters": starters,
                "sameAsToday": lineup_key(starters) == lineup_key(current_starters),
                "current": False,
            }
        )
    key_today = lineup_key(current_starters)
    counts[key_today]["count"] += 1
    counts[key_today]["starters"] = current_starters
    lineup_games.append(
        {
            "round": current["round"],
            "gameCode": current["gameCode"],
            "opponent": current["opponent"],
            "homeAway": current["homeAway"],
            "score": f"{current['scoreFb']}-{current['scoreOpp']}",
            "starters": current_starters,
            "sameAsToday": True,
            "current": True,
        }
    )
    lineup_games.sort(key=lambda r: r["round"] or 0)
    lineup_freq = []
    for key, info in counts.items():
        lineup_freq.append(
            {
                "starters": info["starters"],
                "names": [s["name"] for s in info["starters"]],
                "count": info["count"],
                "sameAsToday": key == key_today,
            }
        )
    lineup_freq.sort(key=lambda r: (-r["count"], r["names"]))

    roster_ids = {p["id"] for p in current["roster"]}
    season_players = season_people_players(people)
    absences = []
    for p in season_players:
        if p["id"] not in roster_ids:
            absences.append(
                {
                    "id": p["id"],
                    "name": p["name"],
                    "slug": p["slug"],
                    "status": "kadroda yok",
                }
            )
    dnp = []
    for p in current["roster"]:
        if p["dnp"]:
            dnp.append(
                {
                    "id": p["id"],
                    "name": p["name"],
                    "slug": p["slug"],
                    "status": "DNP",
                }
            )

    insights = build_insights(current["rates"], season_avgs, current["quarters"], current["splits"], status)
    players_table = player_season_table(
        prev_full, prev, current["players"], live_window=(prev_window == "firstHalf")
    )

    prev_wins = sum(1 for g in prev_full if g["scoreFb"] > g["scoreOpp"])
    prev_losses = len(prev_full) - prev_wins
    record_wins = prev_wins
    record_losses = prev_losses
    result = None
    if status["code"] == "final":
        if current["scoreFb"] > current["scoreOpp"]:
            record_wins += 1
            result = "W"
        elif current["scoreFb"] < current["scoreOpp"]:
            record_losses += 1
            result = "L"

    is_home = current["homeAway"] == "H"
    opp_name = current["opponent"]
    slug = page_slug(target_round, opp_name, current["opponentCode"])
    if out_dir:
        slug = os.path.basename(os.path.normpath(out_dir))

    payload = {
        "meta": {
            "gameCode": gamecode,
            "seasonCode": SEASON_CODE,
            "round": target_round,
            "date": current["date"],
            "dateLabel": format_date_tr(current["date"]),
            "homeAway": current["homeAway"],
            "venueLabel": "İç saha" if is_home else "Deplasman",
            "opponent": opp_name,
            "opponentShort": opponent_short(opp_name),
            "opponentCode": current["opponentCode"],
            "team": "Fenerbahçe Tarfin",
            "scoreFb": current["scoreFb"],
            "scoreOpp": current["scoreOpp"],
            "result": result,
            "record": {
                "wins": record_wins,
                "losses": record_losses,
                "label": f"{record_wins}-{record_losses}",
                "before": f"{prev_wins}-{prev_losses}",
            },
            "status": status,
            "previousGames": len(prev),
            "sampleGames": len(prev) + 1,
            "window": status["window"] if status["code"] != "live" else prev_window,
            "generatedAt": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "slug": slug,
            "attendance": current["attendance"],
        },
        "insights": insights,
        "comparisons": comparisons,
        "fourFactors": four_factors,
        "splits": splits_cmp,
        "quarters": quarter_rows,
        "players": players_table,
        "starters": current_starters,
        "lineups": lineup_games,
        "lineupFrequency": lineup_freq,
        "roster": {
            "today": current["roster"],
            "absent": absences,
            "dnp": dnp,
        },
        "shots": current["shots"],
        "zones": zone_rows,
        "timeline": current["timeline"],
        "runs": current["runs"][:8],
        "rates": current["rates"],
        "seasonAverages": season_avgs,
    }
    return payload, slug


def main():
    parser = argparse.ArgumentParser(description="Build one-game vs season comparison JSON")
    parser.add_argument("--gamecode", type=int, required=True)
    parser.add_argument("--refresh", action="store_true", help="Re-fetch the target game payloads")
    parser.add_argument("--out", default="", help="Output directory or data.json path")
    args = parser.parse_args()

    payload, slug = build_payload(args.gamecode, refresh=args.refresh, out_dir=args.out or None)
    if args.out:
        out_path = args.out
        if out_path.endswith(".json"):
            dest = out_path
        else:
            dest = os.path.join(out_path, "data.json")
    else:
        dest = os.path.join(GAMES_DIR, slug, "data.json")
    dump_json(dest, payload)
    status = payload["meta"]["status"]["badge"]
    print(
        f"Wrote {dest} | {payload['meta']['scoreFb']}-{payload['meta']['scoreOpp']} | {status} | "
        f"{payload['meta']['previousGames']} önceki maç"
    )


if __name__ == "__main__":
    main()
