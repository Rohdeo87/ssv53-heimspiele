"""Verify what was published, separately from whether the job completed."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .collector import SPORTS, published_team
from .parsers import BERLIN


def stamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt


def local(dt):
    return dt.astimezone(BERLIN).strftime("%d.%m.%Y %H:%M") if dt else "–"


def inspect(feed, sport, now):
    teams = feed["teams"]
    if feed["sport"] != sport or feed["schemaVersion"] != 1 or not teams:
        raise ValueError("Feed missing")
    if len({t["id"] for t in teams}) != len(teams):
        raise ValueError("Duplicate registration")
    if sport == "handball":
        if not all(published_team(t) for t in teams):
            raise ValueError("Withdrawn registration")
        if all(t["season"] == "2026/27" for t in teams):
            expected = {"hb-506934", "hb-507758", "hb-507445", "hb-507465", "hb-517450", "hb-507452"}
            if not expected.issubset({t["id"] for t in teams}):
                raise ValueError("Missing competition")
            mini = next(t for t in teams if t["id"] == "hb-507465")
            if not mini["matches"] or not all(m.get("kind") == "festival" for m in mini["matches"]):
                raise ValueError("Missing festival data")
    elif not any(t["id"] == "vb-mixed-2" and t["matches"] for t in teams):
        raise ValueError("Mixed missing")
    retry = stamp(feed["nextAttemptAt"]) if feed.get("nextAttemptAt") else None
    dates = [stamp(t["fetchedAt"]) for t in teams if t.get("fetchedAt")]
    if not dates or max(dates) > now + timedelta(minutes=5):
        raise ValueError("Invalid date")
    checked = min(dates) if len(dates) == len(teams) else None
    delayed = (feed["stale"] or any(t.get("stale") for t in teams) or not checked
               or now - checked > timedelta(hours=2))
    state = "Abrufpause" if retry and retry > now else "Verzögert" if delayed else "Aktuell"
    return (state, len(teams), sum(len(t.get("matches", [])) for t in teams),
            local(checked), local(stamp(feed["lastAttemptAt"])), local(retry))


def report(folder):
    now = datetime.now(timezone.utc)
    rows = ["### SSV53 · Datenprüfung (Europe/Berlin)", "",
            "| Sport | Quelle | Wettbewerbe | Termine | Ältester Teamstand | Versuch | Frühestens wieder |",
            "| --- | --- | ---: | ---: | --- | --- | --- |"]
    for sport in SPORTS:
        result = inspect(json.loads((folder / (sport + ".json")).read_text("utf-8")), sport, now)
        line = "| " + " | ".join(map(str, (sport, *result))) + " |"
        rows.append(line)
        print(line)
        if result[0] != "Aktuell":
            print(f"::warning::{sport}: {result[0]}, ältester Teamstand {result[3]} (Berlin)")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write("\n".join(rows) + "\n")


if __name__ == "__main__":
    report(Path(sys.argv[1]))
