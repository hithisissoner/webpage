#!/usr/bin/env python3
"""
Write a lightweight round snapshot from basketball/data.json.

Usage:
  python3 build_snapshot.py
  python3 build_snapshot.py --round 20
"""

import argparse
import json
import os
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
DATA_JSON = os.path.join(BASE_DIR, "data.json")
HISTORY_DIR = os.path.join(BASE_DIR, "history")


def player_row(player):
    traditional = player["traditional"]
    efficiency = player["efficiency"]
    playmaking = player["playmaking"]
    on_off = player["onOff"]
    composite = player["composite"]
    return {
        "slug": player["slug"],
        "name": player["name"],
        "gp": traditional["gp"],
        "min": traditional["min"],
        "ppg": traditional["ppg"],
        "tsPct": efficiency["tsPct"],
        "efgPct": efficiency["efgPct"],
        "usgPct": efficiency["usgPct"],
        "astPct": playmaking["astPct"],
        "tovPct": playmaking["tovPct"],
        "onNetRtg": on_off["on"]["netRtg"],
        "offNetRtg": on_off["off"]["netRtg"],
        "onOffNetRtg": on_off["diff"]["netRtg"],
        "pie": composite["pie"],
        "rapm": composite["totalRapm"],
    }


def build_snapshot(data, round_number):
    summary = data["team"]["summary"]
    return {
        "meta": {
            "label": f"after-r{round_number}",
            "round": round_number,
            "team": data["meta"]["team"],
            "teamCode": data["meta"]["teamCode"],
            "season": data["meta"]["season"],
            "seasonCode": data["meta"]["seasonCode"],
            "gamesCount": data["meta"]["gamesCount"],
            "sourceGeneratedAt": data["meta"].get("generatedAt"),
            "snapshotGeneratedAt": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "clutchDefinition": data["meta"].get("clutchDefinition"),
        },
        "team": {
            "record": data["meta"]["record"],
            "ortg": summary["ortg"],
            "drtg": summary["drtg"],
            "netRtg": summary["netRtg"],
            "pace": summary["pace"],
            "fourFactors": {
                "team": summary["teamFourFactors"],
                "opp": summary["oppFourFactors"],
            },
            "clutch": data["team"]["clutch"],
        },
        "players": [player_row(player) for player in data["players"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, default=None)
    parser.add_argument("--data", default=DATA_JSON)
    args = parser.parse_args()

    with open(args.data, encoding="utf-8") as handle:
        data = json.load(handle)

    round_number = args.round if args.round is not None else int(data["meta"]["gamesCount"])
    snapshot = build_snapshot(data, round_number)
    os.makedirs(HISTORY_DIR, exist_ok=True)
    out_path = os.path.join(HISTORY_DIR, f"after-r{round_number}.json")
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"WROTE {out_path}")


if __name__ == "__main__":
    main()
