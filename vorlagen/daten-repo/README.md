# Daten der Morgenanalyse

Privates Daten-Repo des Wellen-Radars. Die GitHub Action „Morgenanalyse“ holt werktags früh die Kurse, rechnet, lässt Claude einordnen und legt jeden Lauf hier ab. Du kannst sie auch von Hand starten.

## Einrichtung

1. **Repo anlegen:** Lege das private Repo `aktien-radar-daten` an. Kopiere den Inhalt von `vorlagen/daten-repo/` aus dem App-Repo hinein, also diese drei Dateien mit ihren Pfaden:
   - `.github/workflows/morgenanalyse.yml`
   - `.gitignore`
   - `README.md`

   Am Handy geht das im Browser: „Add file“ → „Create new file“, den Pfad als Dateinamen eintippen und den Inhalt einfügen. Den Inhalt kopierst du im App-Repo über „Copy raw file“.
2. **Secrets eintragen:** Settings → Secrets and variables → Actions → „New repository secret“:
   - `TWELVEDATA_KEY`: dein Twelve-Data-Schlüssel
   - `FINNHUB_KEY`: dein Finnhub-Schlüssel
   - `CLAUDE_CODE_OAUTH_TOKEN`: das Token für dein Claude-Abo. Du erzeugst es auf einem Rechner mit Claude Code: `claude setup-token` ausführen und mit deinem Abo anmelden. Das Token gilt ein Jahr.

   Schlüssel und Token gehören nur dorthin, nie in eine Datei, ein Issue oder einen Chat.
3. **App-Stand wählen:** Solange der Zweig `morgenanalyse` nicht in `main` gemergt ist, legst du unter Settings → Secrets and variables → Actions → „Variables“ die Variable `APP_REF` mit dem Wert `morgenanalyse` an. Nach dem Merge löschst du sie wieder.
4. **Probelauf:** Actions → Morgenanalyse → „Run workflow“. Bei `symbole` trägst du `RKLB` ein. Nach einigen Minuten liegt der Lauf unter `laeufe/`.

## Was hier entsteht

| Pfad | Inhalt |
|---|---|
| `laeufe/JJJJ/MM/<id>.json` | jeder Lauf vollständig: Zahlen, Ampel, KI-Einordnung, Fehler und Hinweise |
| `aktuell.json` | der letzte gültige Stand je Aktie; ein Fehlversuch steht daneben als `letzter_versuch` |
| `historie/empfehlungen.jsonl` | eine Zeile je Aktie und Lauf mit Ergebnis |
| `bilanz.json` | wie sich die Ampel-Farben bisher bewährt haben |
| `cache/`, `ki_cache/` | Kurse und KI-Antworten, damit nichts doppelt abgerufen wird |

## Gut zu wissen

- **Zeitplan:** GitHub rechnet in UTC. Die Termine 04:17 und 05:17 UTC sind im Winter 05:17 und 06:17 Uhr, im Sommer 06:17 und 07:17 Uhr Berliner Zeit. Nach einem vollständigen Lauf endet der zweite Termin sofort mit „Heute schon gelaufen“. Er springt nur ein, wenn der erste ausfiel oder nur teilweise gelang. GitHub startet Zeitpläne oft einige Minuten später.
- **Nie zwei Läufe gleichzeitig:** Ein weiterer Start wartet, bis der laufende fertig ist. Kommt in der Zeit noch ein Start dazu, ersetzt er den wartenden.
- **Abklingzeit:** Dieselbe Aktie lässt sich von Hand frühestens zehn Minuten nach ihrem letzten Lauf neu analysieren.
- **Ohne Abo-Token** läuft die Analyse ohne KI-Einordnung (Status „teilweise“). Statt des Abos geht auch die API: das Secret `ANTHROPIC_API_KEY` und die Variable `KI_WEG` mit dem Wert `api` (das kostet API-Guthaben). `KI_WEG` mit dem Wert `aus` schaltet die KI ab.
- **Modell:** Die KI nutzt Opus. Enthält dein Abo Opus in Claude Code nicht (die KI-Einordnung fehlt dann in jedem Lauf mit einer Fehlermeldung von Claude Code), legst du die Variable `KI_MODELL` mit dem Wert `sonnet` an.
- **Abschalten:** Actions → Morgenanalyse → „…“ → „Disable workflow“.
