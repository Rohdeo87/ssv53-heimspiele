# SSV53 Handball und Mixed

Der Workflow [club-results.yml](../.github/workflows/club-results.yml) läuft stündlich zur Minute 43 UTC, nach Änderungen in diesem Bereich und manuell auf main. Er veröffentlicht ausschließlich die beiden JSON-Dateien in `club-results/` auf dem separaten Branch `ssv53-results-data`. Die Appack-Seite vergleicht diese mit dem bestehenden Ergebnisdienst und ihrem letzten bestätigten Stand.

- Handball kommt direkt aus der Vereinsübersicht, den Staffeln und dem Vereinsspielplan des HV Brandenburg bei nuLiga. Die zurückgezogene Meldung 507794 ist ausgeschlossen. Die fünf Termine der F/Mini-Staffel bleiben Spieltage.
- Für Volleyball wird der Spielplan der 2. Kreisklasse Mixed KSV Oranienburg bei SportsEvents24 mit deren Tabelle verglichen. Die Seite dient als Ergänzung zur BVV-Quelle. Die Ausgabe berechnet keine Verbandspunkte und keine einzelnen Satzergebnisse. Der Abgleich setzt eine Liga mit Hin- und Rückspiel voraus. Saison, Wettbewerb und Heim-/Gastnamen müssen eindeutig sein.
- Der Abruf beachtet robots.txt, Wartezeiten, Antwortgrößen und Sperren. Pro Sport und Team bleibt die letzte erfolgreiche Abrufzeit erhalten, wenn eine Quelle nicht aktualisiert werden kann. `lastAttemptAt` ist kein Nachweis aktueller Ergebnisse. Bei `stale` oder veralteten Zeitstempeln die beiden Feeds und den letzten Actions-Lauf prüfen. Erst nach Ablauf von `nextAttemptAt` erneut abrufen.
- Der Workflow verwendet ausschließlich das temporäre GitHub-Token des Checkouts für den Datenbranch. Er veröffentlicht weder Quell-HTML noch persönliche Kontaktlisten. Der Fußball-Workflow und Azure bleiben unabhängig.

Jeder Actions-Lauf prüft vor der Veröffentlichung, ob die erwarteten Wettbewerbe vorhanden sind und die Mini-Termine als Spieltage geführt werden. Seine Zusammenfassung nennt pro Sport den ältesten Teamstand, den letzten Versuch und eine eventuelle Abrufpause in Berliner Zeit. Eine Abrufpause einer Quelle verhindert die Aktualisierung der anderen Sportart nicht.

## Lokal prüfen

Mit Python 3.12 im Repository-Stamm ausführen.

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q club_results
```

Der optionale Live-Test `python -m club_results /tmp/ssv53-ergebnisse` schreibt nur in das angegebene Verzeichnis. Ein wiederholter Aufruf verwendet den vorhandenen Datenstand und die gespeicherten Wartezeiten. Der Datenbranch enthält keine ausführbare Eingabe für den Abruf.
