"""Kommandozeile der Morgenanalyse.

    python -m morgen kern --tage RKLB=RKLB_1d.csv [--stunden RKLB=RKLB_1h.csv] --usd-eur 0.86 [--aus kern.json]

Die Kerzen werden ab dem Startdatum der Aktie und auf höchstens `historie_jahre_max` Jahre zugeschnitten,
dann rechnet der Kern. Ausgabe ist der Block „kern“ als kanonisches JSON.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from morgen.config import lade_konfig
from morgen.kern.ergebnis import kanonisch, kern
from morgen.kerzen_csv import lies_csv, zuschneiden

STANDARD_KONFIG = Path(__file__).resolve().parent.parent / "config" / "morgen.json"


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


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    a = parser.parse_args(argv)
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
