"""Write the checked team feeds only. Do not retain source HTML or profiles."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from .collector import SPORTS, Fetcher, collect


def refresh(folder, sport):
    path = folder / (sport + ".json")
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if old:
        if old.get("schemaVersion") != 1 or old["sport"] != sport:
            raise ValueError("Invalid previous feed")
        retry = old.get("nextAttemptAt")
        if retry and datetime.fromisoformat(retry) > datetime.now(timezone.utc):
            print(sport, "Retry-After aktiv")
            return False
    fetcher = Fetcher()
    try:
        feed = collect(sport, fetcher, old)
    finally:
        fetcher.close()
    if not feed["teams"] or not any(team.get("fetchedAt") for team in feed["teams"]):
        raise ValueError("Initial import incomplete")
    body = json.dumps(feed, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
    if len(body.encode()) > 1_000_000:
        raise ValueError("Feed too large")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)
    print(sport, "teams", len(feed["teams"]), "requests", fetcher.request_count,
          "lastSuccessAt", feed["lastSuccessAt"], "stale", feed["stale"], flush=True)
    return not feed["stale"]


def main():
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for sport in SPORTS:
        try:
            if not refresh(folder, sport):
                print("::warning::" + sport + " – letzter bestätigter Stand bleibt erhalten.")
        except Exception as exc:
            print("::warning::" + sport + " – Abruf fehlgeschlagen: " + type(exc).__name__)
    if any(not (folder / (sport + ".json")).is_file() for sport in SPORTS):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
