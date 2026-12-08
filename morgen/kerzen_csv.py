"""Kerzen als CSV lesen und schreiben und auf den Auswertungszeitraum zuschneiden.

Format: Kopfzeile `datum,o,h,l,c,v,vorlaeufig`; die Spalte `vorlaeufig` (1/0) ist beim Lesen optional.
Zahlen werden mit voller Genauigkeit geschrieben, Lesen und Schreiben ergeben also dieselben Kerzen.
"""
from __future__ import annotations

import csv
import os
from datetime import date
from pathlib import Path

from morgen.kern.bars import Bar

SPALTEN = ("datum", "o", "h", "l", "c", "v")
_JA_NEIN = {"1": True, "true": True, "ja": True, "0": False, "false": False, "nein": False, "": False}


def lies_csv(pfad: Path | str) -> list[Bar]:
    """Kerzen aus einer CSV-Datei. Fehlende Spalten oder unlesbare Zeilen lösen ValueError aus."""
    with open(pfad, newline="", encoding="utf-8") as f:
        leser = csv.DictReader(f)
        fehlend = [s for s in SPALTEN if s not in (leser.fieldnames or [])]
        if fehlend:
            mehrere = len(fehlend) > 1
            raise ValueError(f"{pfad}: Spalte{'n' if mehrere else ''} {', '.join(fehlend)} "
                             f"fehl{'en' if mehrere else 't'}")
        bars = []
        for nr, zeile in enumerate(leser, start=2):
            try:
                vorlaeufig = _JA_NEIN[(zeile.get("vorlaeufig") or "").strip().lower()]
                bars.append(Bar(zeile["datum"].strip(), *(float(zeile[s]) for s in SPALTEN[1:]), vorlaeufig))
            except (AttributeError, KeyError, TypeError, ValueError) as fehler:
                raise ValueError(f"{pfad}, Zeile {nr}: keine gültige Kerze") from fehler
    return bars


def schreibe_csv(pfad: Path | str, bars: list[Bar]) -> None:
    """Kerzen als CSV mit voller Genauigkeit (repr der Zahlen).

    Erst in `<datei>.neu`, dann umbenennen: ein Abbruch hinterlässt nie eine halbe Datei, die alte bleibt heil.
    """
    pfad = Path(pfad)
    neu = pfad.with_name(pfad.name + ".neu")
    try:
        with open(neu, "w", newline="", encoding="utf-8") as f:
            schreiber = csv.writer(f, lineterminator="\n")
            schreiber.writerow((*SPALTEN, "vorlaeufig"))
            for b in bars:
                schreiber.writerow((b.datum, *(repr(float(x)) for x in (b.o, b.h, b.l, b.c, b.v)),
                                    "1" if b.vorlaeufig else "0"))
        os.replace(neu, pfad)
    except BaseException:
        neu.unlink(missing_ok=True)
        raise


def zuschneiden(bars: list[Bar], ab_datum: str, jahre: int) -> list[Bar]:
    """Nur Kerzen ab dem Startdatum der Aktie und höchstens `jahre` Jahre vor der jüngsten Kerze.

    Verglichen wird der Tag (die ersten zehn Zeichen von `datum`), das gilt auch für Stundenkerzen.
    """
    if not bars:
        return []
    juengster = date.fromisoformat(max(b.datum[:10] for b in bars))
    try:
        grenze = juengster.replace(year=juengster.year - jahre)
    except ValueError:  # 29. Februar
        grenze = juengster.replace(year=juengster.year - jahre, day=28)
    ab = max(ab_datum, grenze.isoformat())
    return [b for b in bars if b.datum[:10] >= ab]
