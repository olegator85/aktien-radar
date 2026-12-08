"""Tageskerzen-Cache je Aktie: nur neue Tage nachladen, rückwirkende Änderungen erkennen.

Gespeichert werden nur fertige Tage (bis einschließlich `bis`), nie die laufende oder eine vorläufige Kerze.
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from morgen.config import Aktie
from morgen.daten.twelvedata import DatenFehler
from morgen.kern.bars import Bar, pruefe
from morgen.kerzen_csv import lies_csv, schreibe_csv, zuschneiden

UEBERLAPPUNG = 5        #: so viele Tage werden erneut geladen, um Korrekturen zu übernehmen
MAX_ABWEICHUNG = 0.02   #: größere Abweichung an einem Überlappungstag → ganze Historie neu laden


def cache_pfad(ordner: Path, symbol: str) -> Path:
    return Path(ordner) / f"{symbol}_1d.csv"


def _jahre_vorher(datum: str, jahre: int) -> str:
    d = date.fromisoformat(datum)
    try:
        return d.replace(year=d.year - jahre).isoformat()
    except ValueError:  # 29. Februar
        return d.replace(year=d.year - jahre, day=28).isoformat()


def _abweichung(alt: Bar, neu: Bar) -> float:
    return max(abs(neu.o / alt.o - 1), abs(neu.c / alt.c - 1))


def aktualisiere(aktie: Aktie, ordner: Path, quelle, bis: str, jahre: int) -> tuple[list[Bar], list[str]]:
    """Tageskerzen bis einschließlich `bis` aus dem Cache plus Nachladen; gibt (Kerzen, Warnungen) zurück.

    Harte Datenfehler lösen ValueError aus; der Cache bleibt dann unverändert. Ein unlesbarer Cache wird mit
    Warnung neu geladen.
    """
    pfad = cache_pfad(ordner, aktie.symbol)
    warnungen: list[str] = []
    try:
        alt = lies_csv(pfad) if pfad.exists() else []
    except (OSError, ValueError, csv.Error):  # ein Cache ist entbehrlich: neu laden statt dauerhaft ausfallen
        alt = []
        warnungen.append("Cache der Tageskerzen war unlesbar: Historie neu geladen")
    start = max(aktie.ab_datum, _jahre_vorher(bis, jahre))

    def lade(ab: str) -> list[Bar]:
        return [b for b in quelle.tageskerzen(aktie.symbol, ab) if b.datum <= bis]

    if len(alt) < UEBERLAPPUNG:
        kerzen = lade(start)
    else:
        neu = lade(alt[-UEBERLAPPUNG].datum)
        alt_je_tag = {b.datum: b for b in alt}
        abweichungen = [_abweichung(alt_je_tag[b.datum], b) for b in neu if b.datum in alt_je_tag]
        if not neu:
            kerzen = alt
        elif not abweichungen:
            warnungen.append("Neue Kurse überlappen nicht mit dem Cache: Historie neu geladen")
            kerzen = lade(start)
        elif max(abweichungen) > MAX_ABWEICHUNG:
            prozent = f"{max(abweichungen) * 100:.1f}".replace(".", ",")
            warnungen.append(f"Kurse im Cache weichen um bis zu {prozent} % ab: Historie neu geladen "
                             "(z. B. Split rückwirkend angepasst)")
            kerzen = lade(start)
        else:
            kerzen = [b for b in alt if b.datum < neu[0].datum] + neu
    kerzen = zuschneiden([b for b in kerzen if b.datum <= bis], aktie.ab_datum, jahre)
    if not kerzen:
        raise DatenFehler(f"{aktie.symbol}: keine Tageskerzen von Twelve Data")
    if any(b.vorlaeufig for b in kerzen):
        raise ValueError(f"{aktie.symbol}: vorläufige Kerze gehört nicht in den Cache")
    pruefe(kerzen)
    Path(ordner).mkdir(parents=True, exist_ok=True)
    schreibe_csv(pfad, kerzen)
    return kerzen, warnungen
