from datetime import datetime, timezone

import pytest

from .collector import collect, published_team, check_loss
from .mixed import schedule, standings
from .parsers import ParseError

URL = "https://sportsevents24.com/tournament/123/volleyball-germany-bbvv-2-kreisklasse-mixed-ksv-oranienburg-2026-2027"
TITLE = "<title>BBVV 2. Kreisklasse Mixed | KSV Oranienburg 2026/2027</title>"
TABLE = [
    ["1", "Schönwalde", "", "", "", "3 : 1", "1", "0", "0", "1"],
    ["2", "B", "", "", "", "0 : 0", "0", "0", "0", "0"],
    ["3", "C", "", "", "", "1 : 3", "0", "1", "0", "1"]
]
GAMES = [
    ["09.09.2026 20:00", "Schönwalde", "C", "1234 / Halle (Ort)", "3-1", ""],
    ["10.10.2026 20:00", "B", "Schönwalde", "-", "-", ""],
    ["10.11.2026 20:00", "C", "Schönwalde", "-", "-", ""],
    ["10.12.2026 20:00", "Schönwalde", "B", "-", "-", ""],
]


def html(css, rows):
    return TITLE + f'<table class="{css}"><tbody>' + "".join(
        "<tr>" + "".join("<td>" + v + "</td>" for v in row) + "</tr>" for row in rows
    ) + "</tbody></table>"


def test_filters_registration_only():
    assert not published_team({"id": "hb-507794"})
    assert not published_team({"groupId": 507794})
    assert published_team({"id": "hb-999999", "label": "weibliche Jugend C"})


def test_no_resurrection_on_exception():
    class Failed:
        def html(self, url):
            raise ParseError("timeout")
    old = {"teams": [{"id": "hb-507794"}, {"id": "hb-999999"}]}
    assert [t["id"] for t in collect("handball", Failed(), old)["teams"]] == ["hb-999999"]


def test_secondary_does_not_infer_points():
    class Fixture:
        def html(self, url):
            if url == URL:
                return html("event-table-tournament", GAMES)
            if url == URL + "?view=table":
                return html("standings-table", TABLE)
            return f'<a href="{URL}">Mixed</a>'

    now = datetime(2026, 9, 18, tzinfo=timezone.utc)
    team = collect("volleyball", Fixture(), now=now)["teams"][0]
    assert team["standings"]["rows"][0]["points"] is None
    assert team["matches"][0]["score"] == [3, 1]
    assert team["matches"][1]["score"] is None
    assert team["matches"][0]["venue"]["label"] == "1234 / Halle"


@pytest.mark.parametrize("old,new", [("3-1", "1-3"), ("3-1", "1-1"), ("2026/2027", "2024/2025")])
def test_bad_result_or_season(old, new):
    table = standings(html("standings-table", TABLE), 2026)
    with pytest.raises(ParseError):
        schedule(html("event-table-tournament", GAMES).replace(old, new), 2026, table, URL)


def test_no_silent_result_loss():
    with pytest.raises(ParseError):
        check_loss({"matches": [{"state": "result"}]}, {"matches": [{"state": "scheduled"}]})
