"""Kerzen-Typ und Prüfung einer Kerzenreihe."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date

#: Ab dieser Tagesänderung des Schlusskurses (Betrag) gibt es eine Warnung.
SPRUNG_GRENZE = 0.60

_ISO_DATUM = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Bar:
    """Eine Tageskerze (OHLCV). `vorlaeufig` kennzeichnet den laufenden Handelstag."""

    datum: str
    o: float
    h: float
    l: float
    c: float
    v: float
    vorlaeufig: bool = False


def ist_iso_datum(datum: object) -> bool:
    """Wahr, wenn `datum` ein gültiges Tagesdatum im Format JJJJ-MM-TT ist."""
    if not isinstance(datum, str) or not _ISO_DATUM.fullmatch(datum):
        return False
    try:
        date.fromisoformat(datum)
    except ValueError:
        return False
    return True


def _prozent(anteil: float) -> str:
    return f"{anteil * 100:+.1f}".replace(".", ",") + " %"


def pruefe(bars: list[Bar]) -> list[str]:
    """Prüft eine Kerzenreihe.

    Harte Fehler (falsches Datum, doppelte oder ungeordnete Tage, vorläufige Kerze
    nicht am Ende, unmögliche Kurse) werfen ValueError. Auffälligkeiten wie ein
    möglicher Split kommen als Warnungen zurück, damit sie nicht still verrechnet werden.
    """
    warnungen: list[str] = []
    for i, b in enumerate(bars):
        if not ist_iso_datum(b.datum):
            raise ValueError(f"Datum {b.datum!r} ist nicht im Format JJJJ-MM-TT")
        if b.vorlaeufig and i != len(bars) - 1:
            raise ValueError(f"Die vorläufige Kerze vom {b.datum} ist nicht die letzte")
        if not all(math.isfinite(x) and x > 0 for x in (b.o, b.h, b.l, b.c)):
            raise ValueError(f"Kurse am {b.datum} müssen positiv und endlich sein")
        if not (math.isfinite(b.v) and b.v >= 0):
            raise ValueError(f"Volumen am {b.datum} muss endlich und nicht negativ sein")
        if b.h < max(b.o, b.c, b.l):
            raise ValueError(f"Hoch am {b.datum} liegt unter Eröffnung, Schluss oder Tief")
        if b.l > min(b.o, b.c):
            raise ValueError(f"Tief am {b.datum} liegt über Eröffnung oder Schluss")
        if i:
            vorher = bars[i - 1]
            if b.datum == vorher.datum:
                raise ValueError(f"Der Tag {b.datum} ist doppelt")
            if b.datum < vorher.datum:
                raise ValueError(f"Tage nicht aufsteigend: {b.datum} nach {vorher.datum}")
            sprung = b.c / vorher.c - 1
            if abs(sprung) > SPRUNG_GRENZE:
                warnungen.append(f"Kurssprung {_prozent(sprung)} am {b.datum}: möglicher Split oder Datenfehler")
    return warnungen
