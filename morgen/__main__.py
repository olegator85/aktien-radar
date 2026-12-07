"""Kommandozeile der Morgenanalyse.

    python -m morgen kern --tage RKLB=RKLB_1d.csv [--stunden RKLB=RKLB_1h.csv] --usd-eur 0.86 [--aus kern.json]
    python -m morgen lauf --ausloeser auto|manuell [--symbole alle|RKLB,QBTS] [--anfrage X] [--daten .]
    python -m morgen schritt start|daten|rechnen|ki|speichern --ordner arbeit [--daten .] [--ausloeser …] […]

`kern` rechnet auf CSV-Kerzen: Die Kerzen werden ab dem Startdatum der Aktie und auf höchstens
`historie_jahre_max` Jahre zugeschnitten, Ausgabe ist der Block „kern“ als kanonisches JSON.
`lauf` führt die ganze Pipeline aus, `schritt` einen ihrer Schritte (so ruft sie die GitHub Action auf).
Schlüssel kommen aus Umgebungsvariablen (TWELVEDATA_KEY, FINNHUB_KEY, CLAUDE_CODE_OAUTH_TOKEN oder
ANTHROPIC_API_KEY, KI_WEG). Exit-Code 0, wenn das Ergebnis vermerkt ist, auch bei einem fehlgeschlagenen Lauf;
2 bei falschen Argumenten; 1 bei unerwarteten Ausnahmen.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from morgen.config import STANDARD_KONFIG, Konfig, lade_konfig
from morgen.kern.ergebnis import kanonisch, kern
from morgen.kerzen_csv import lies_csv, zuschneiden

SCHRITT_NAMEN = ("start", "daten", "rechnen", "ki", "speichern")


def jetzt() -> datetime:
    """Aktueller Zeitpunkt in UTC (eigene Funktion, damit Tests ihn festlegen können)."""
    return datetime.now(timezone.utc)


def umgebung_aus(daten: Path, env):
    """Umgebung der Pipeline aus den Umgebungsvariablen (eigene Funktion, damit Tests sie ersetzen können).

    Die Pipeline wird erst hier geladen: `kern` braucht die Pakete der KI-Schicht nicht.
    """
    from morgen.pipeline import umgebung_aus as aus_variablen
    return aus_variablen(daten, env)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m morgen", description="Morgenanalyse des Wellen-Radars")
    befehle = parser.add_subparsers(dest="befehl", required=True)
    k = befehle.add_parser("kern", help="Rechenkern auf CSV-Kerzen ausführen",
                           description="Rechenkern auf CSV-Kerzen ausführen und den Block „kern“ als JSON schreiben.")
    k.add_argument("--tage", action="append", required=True, metavar="SYMBOL=PFAD",
                   help="Tageskerzen als CSV (datum,o,h,l,c,v[,vorlaeufig]); einmal je Aktie")
    k.add_argument("--stunden", action="append", default=[], metavar="SYMBOL=PFAD",
                   help="Stundenkerzen als CSV, optional je Aktie")
    k.add_argument("--usd-eur", type=float, required=True, help="Wechselkurs: Wert von 1 USD in EUR")
    k.add_argument("--fx-datum", help="Datum des Wechselkurses (JJJJ-MM-TT); Standard: Tag der jüngsten Tageskerze")
    k.add_argument("--konfig", type=Path, default=STANDARD_KONFIG, help="Konfigurationsdatei")
    k.add_argument("--aus", type=Path, help="Ausgabedatei; ohne Angabe auf die Standardausgabe")

    def auswahl(p: argparse.ArgumentParser, ausloeser_pflicht: bool) -> None:
        p.add_argument("--ausloeser", choices=["auto", "manuell"], required=ausloeser_pflicht,
                       help="auto (Zeitplan) oder manuell (Knopf)")
        p.add_argument("--symbole", default="alle", help="„alle“ oder Symbole mit Komma, z. B. RKLB,QBTS")
        p.add_argument("--anfrage", default="", help="Kennung des Knopfdrucks, mit der das Dashboard den Lauf findet")
        p.add_argument("--daten", type=Path, default=Path("."), help="Ordner des Daten-Repos")

    lauf = befehle.add_parser("lauf", help="ganze Pipeline ausführen",
                              description="Daten laden, rechnen, KI-Einordnung, speichern: alles am Stück.")
    auswahl(lauf, True)
    schritt = befehle.add_parser("schritt", help="einen Schritt der Pipeline ausführen",
                                 description="Einen Schritt im Arbeitsordner ausführen (für die GitHub Action).")
    schritt.add_argument("name", choices=SCHRITT_NAMEN)
    schritt.add_argument("--ordner", type=Path, required=True, help="Arbeitsordner des Laufs")
    auswahl(schritt, False)
    return parser


def _paare(parser: argparse.ArgumentParser, art: str, werte: list[str]) -> dict[str, Path]:
    paare: dict[str, Path] = {}
    for wert in werte:
        symbol, trenner, pfad = wert.partition("=")
        if not (symbol and trenner and pfad):
            parser.error(f"--{art} erwartet SYMBOL=PFAD, nicht {wert!r}")
        if symbol in paare:
            parser.error(f"--{art} für {symbol} doppelt angegeben")
        paare[symbol] = Path(pfad)
    return paare


def _kern(parser: argparse.ArgumentParser, a: argparse.Namespace) -> bytes:
    konfig = lade_konfig(a.konfig)
    tage, stunden = _paare(parser, "tage", a.tage), _paare(parser, "stunden", a.stunden)
    watchlist = {x.symbol: x for x in konfig.watchlist}
    fremd = sorted((set(tage) | set(stunden)) - set(watchlist))
    if fremd:
        parser.error(f"nicht in der Watchlist: {', '.join(fremd)}")
    ohne_tage = sorted(set(stunden) - set(tage))
    if ohne_tage:
        parser.error(f"--stunden ohne --tage für {', '.join(ohne_tage)}")
    eingaben = {}
    for symbol, pfad in tage.items():
        aktie = watchlist[symbol]
        t = zuschneiden(lies_csv(pfad), aktie.ab_datum, konfig.historie_jahre_max)
        s = zuschneiden(lies_csv(stunden[symbol]), aktie.ab_datum, konfig.historie_jahre_max) \
            if symbol in stunden else None
        eingaben[symbol] = (t, s)
    fx_datum = a.fx_datum or max((t[-1].datum[:10] for t, _ in eingaben.values() if t), default=None)
    return kanonisch(kern(eingaben, a.usd_eur, fx_datum, konfig)) + b"\n"


def _symbole(parser: argparse.ArgumentParser, text: str, k: Konfig) -> list[str]:
    watchlist = [a.symbol for a in k.watchlist]
    if text.strip().lower() in ("", "alle"):
        return watchlist
    gewaehlt = [s.strip().upper() for s in text.split(",") if s.strip()]
    fremd = [s for s in gewaehlt if s not in watchlist]
    if fremd:
        parser.error(f"nicht in der Watchlist: {', '.join(fremd)}")
    return [s for s in watchlist if s in gewaehlt]


def _umgebung(parser: argparse.ArgumentParser, daten: Path):
    try:
        return umgebung_aus(daten, os.environ)
    except ValueError as fehler:
        parser.error(str(fehler))


def _github(text: str) -> str:
    """Text für eine Zeile `::notice …::` (GitHub-Workflow-Befehl); Zeilenumbrüche werden kodiert."""
    return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _ausgabe(**werte: str) -> None:
    """Ausgaben des Schritts für die GitHub Action (Datei aus $GITHUB_OUTPUT), sonst nichts."""
    pfad = os.environ.get("GITHUB_OUTPUT")
    if pfad:
        with open(pfad, "a", encoding="utf-8") as f:
            f.writelines(f"{k}={v}\n" for k, v in werte.items())


def _abgelehnt(grund: str) -> None:
    print(f"::notice title=Abgelehnt::{_github(grund)}")
    _ausgabe(lauf="nein")


def _melde(datei: dict) -> None:
    lauf = datei["lauf"]
    print(f"Lauf {lauf['id']}: {lauf['status']} ({', '.join(lauf['symbole'])})")
    for symbol, text in lauf["fehler"].items():
        print(f"::warning title={symbol}::{_github(text)}")
    for text in lauf["hinweise"]:
        print(f"::notice title=Hinweis::{_github(text)}")
    _ausgabe(id=lauf["id"], status=lauf["status"])


def _lauf(parser: argparse.ArgumentParser, a: argparse.Namespace) -> int:
    from morgen.pipeline import lauf_am_stueck
    u = _umgebung(parser, a.daten)
    symbole = _symbole(parser, a.symbole, u.konfig)
    with tempfile.TemporaryDirectory(prefix="morgenlauf-") as tmp:
        grund, datei = lauf_am_stueck(Path(tmp), u, a.ausloeser, symbole, jetzt(), a.anfrage)
    if grund is not None:
        _abgelehnt(grund)
    else:
        _melde(datei)
    return 0


def _schritt(parser: argparse.ArgumentParser, a: argparse.Namespace) -> int:
    from morgen import pipeline
    u = _umgebung(parser, a.daten)
    try:
        if a.name == "start":
            if not a.ausloeser:
                parser.error("schritt start braucht --ausloeser")
            grund = pipeline.starte(a.ordner, u, a.ausloeser, _symbole(parser, a.symbole, u.konfig), jetzt(),
                                    a.anfrage)
            if grund is not None:
                _abgelehnt(grund)
                return 0
            print(f"Lauf {json.loads((a.ordner / 'lauf.json').read_text(encoding='utf-8'))['id']} gestartet")
            _ausgabe(lauf="ja")
        elif a.name == "speichern":
            _melde(pipeline.speichere(a.ordner, u))
        else:
            {"daten": lambda: pipeline.lade_daten(a.ordner, u, jetzt()), "rechnen": lambda: pipeline.rechne(a.ordner, u),
             "ki": lambda: pipeline.bewerte_ki(a.ordner, u)}[a.name]()
            eintrag = next(s for s in json.loads((a.ordner / "lauf.json").read_text(encoding="utf-8"))["schritte"]
                           if s["name"] == a.name)
            print(f"Schritt {a.name}: {eintrag['status']} ({eintrag['sekunden']} s)")
    except pipeline.KeinLauf as fehler:
        parser.error(str(fehler))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    a = parser.parse_args(argv)
    if a.befehl == "lauf":
        return _lauf(parser, a)
    if a.befehl == "schritt":
        return _schritt(parser, a)
    try:
        daten = _kern(parser, a)
    except (OSError, ValueError) as fehler:
        parser.error(str(fehler))
    if a.aus:
        a.aus.write_bytes(daten)
    else:
        sys.stdout.buffer.write(daten)
    return 0


if __name__ == "__main__":
    sys.exit(main())
