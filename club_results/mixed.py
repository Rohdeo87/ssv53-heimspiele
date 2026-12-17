"""Public, secondary mixed results. No extrapolation of BVV points or set details."""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from .parsers import ParseError, VB_MAIN, date_fields, pair, season_guard, text

CLUB = "Schönwalde"
LEAGUE = "2. Kreisklasse Mixed"
SLUG = "volleyball-germany-bbvv-2-kreisklasse-mixed-ksv-oranienburg"


def tournament(fetcher, year, previous):
    pattern = re.compile(rf"/tournament/[0-9]+/{SLUG}-{year}-{year+1}")
    cached = (previous or {}).get("teams", [])
    for team in cached:
        path = team.get("sourceUrl", "").removeprefix("https://sportsevents24.com")
        if pattern.fullmatch(path):
            return urljoin(VB_MAIN, path)
    page = BeautifulSoup(fetcher.html(VB_MAIN), "html.parser")
    paths = (a["href"].removeprefix("https://sportsevents24.com") for a in page.select("a[href]"))
    links = {path for path in paths if pattern.fullmatch(path)}
    if len(links) != 1:
        raise ParseError("Mixed-Staffel nicht eindeutig.")
    return urljoin(VB_MAIN, links.pop())


def table_rows(html, css, year):
    doc = BeautifulSoup(html, "html.parser")
    if f"BBVV {LEAGUE} | KSV Oranienburg {year}/{year+1}" not in text(doc.title):
        raise ParseError("Wettbewerb oder Saison abweichend.")
    tables = doc.select(css)
    if len(tables) != 1:
        raise ParseError("Tabelle fehlt oder ist mehrdeutig.")
    return [[text(c) for c in r.select("td")] for r in tables[0].select("tbody tr")]


def standings(html, year):
    output = []
    for pos, cells in enumerate(table_rows(html, "table.standings-table", year), 1):
        if len(cells) < 9 or cells[0] != str(pos) or not cells[1] or len(cells[1]) > 90:
            raise ParseError("Unklare Tabellenzeile.")
        sets = pair(cells[-5])
        if not sets or not all(v.isdigit() for v in cells[-4:]):
            raise ParseError("Ungültige Tabellenwerte.")
        won, lost, drawn, played = map(int, cells[-4:])
        if won + lost != played or drawn or sum(sets) > 5 * played or sum(sets) < 3 * played:
            raise ParseError("Satzbilanz nicht plausibel.")
        output.append(dict(rank=pos, name=cells[1], isSSV=cells[1] == CLUB, won=won,
                           played=played, sets=sets, points=None))
    names = {r["name"] for r in output}
    if CLUB not in names or not 3 <= len(names) == len(output) <= 24:
        raise ParseError("Keine eindeutige SSV-Tabelle.")
    return output


def schedule(html, year, table, url):
    names = {r["name"] for r in table}
    matches, seen = [], set()
    played, won = Counter(), Counter()
    for row in table_rows(html, "table.event-table-tournament", year):
        if len(row) != 6:
            raise ParseError("Unbekannter Spielplan.")
        when, home, away, hall, result, _ = row
        if home not in names or away not in names or home == away or (home, away) in seen:
            raise ParseError("Begegnung nicht eindeutig.")
        seen.add((home, away))
        score = None
        if result not in {"-", "–", "—", ""}:
            if not re.fullmatch(r"3-[012]|[012]-3", result):
                raise ParseError("Kein bestätigter Satzendstand.")
            score = list(map(int, result.split("-")))
            played.update((home, away))
            won[home if score[0] == 3 else away] += 1
        if CLUB not in (home, away):
            continue
        fields = date_fields(when)
        if not fields["startsAt"]:
            raise ParseError("Termin unvollständig.")
        label = hall.split(" (")[0]
        venue = {"label": label} if re.fullmatch(r"\d{3,5} / .{1,100}", label) else None
        key = hashlib.sha256(f"{year}|{home}|{away}".encode()).hexdigest()[:14]
        matches.append(dict(id="mixed-"+key, home=home, away=away, isHome=home == CLUB,
                            score=score, state="result" if score else "scheduled",
                            sourceUrl=url, sets=[], note="", venue=venue, **fields))
    if len(matches) != 2 * (len(names)-1):
        raise ParseError("Mixed-Spielplan unvollständig.")
    if any(played[r["name"]] != r["played"] or won[r["name"]] != r["won"] for r in table):
        raise ParseError("Spielplan und Tabelle widersprechen sich.")
    season_guard(matches, year)
    return sorted(matches, key=lambda x: x["startsAt"])


def collect_volleyball(fetcher, season_start, now, previous):
    url = tournament(fetcher, season_start, previous)
    games = fetcher.html(url)
    rows = standings(fetcher.html(url + "?view=table"), season_start)
    matches = schedule(games, season_start, rows, url)
    old = next(iter((previous or {}).get("teams", [])), {})
    season = f"{season_start}/{str(season_start + 1)[-2:]}"
    if old.get("season") == season:
        completed = {m["id"] for m in matches if m["score"]}
        if any(m["score"] and m["id"] not in completed for m in old["matches"]):
            raise ParseError("Bereits gemeldetes Mixed-Ergebnis fehlt.")
    return [dict(id="vb-mixed-2", label="Mixed", league=LEAGUE + " · KSV Oranienburg",
                 season=season, sourceUrl=url, fetchedAt=now, stale=False, teamStatus="active",
                 matches=matches, standings=dict(kind="table", rows=rows))]
