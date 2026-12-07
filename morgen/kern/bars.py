"""Kerzen-Typ und Prüfung einer Kerzenreihe."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date

#: Kurssprung, wenn Eröffnung oder Schluss unter dem 0,6-Fachen oder über dem 1/0,6-Fachen des
#: Vortagesschlusses liegt (−40 % / +66,7 %). Das fängt Splits ab 2:1 und Umkehrsplits ab 1:2.
SPRUNG_FAKTOR = 0.60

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


def sprung_text(datum: str, aenderung: float) -> str:
    """Warnung zu einem Kurssprung, z. B. „Kurssprung -50,0 % am 2024-01-03: …“."""
    return f"Kurssprung {_prozent(aenderung)} am {datum}: möglicher Split oder Datenfehler"


def spruenge(bars: list[Bar]) -> list[tuple[int, float]]:
    """(Index, Änderung) für jeden Tag mit Kurssprung gegenüber dem Vortagesschluss.

    Verglichen werden Eröffnung und Schluss; gemeldet wird die stärkere Abweichung im Verhältnis.
    Setzt positive Kurse voraus (siehe `pruefe`).
    """
    grenze = -math.log(SPRUNG_FAKTOR)
    aus = []
    for i in range(1, len(bars)):
        vorher = bars[i - 1].c
        verhaeltnis = max(bars[i].o / vorher, bars[i].c / vorher, key=lambda x: abs(math.log(x)))
        if abs(math.log(verhaeltnis)) > grenze:
            aus.append((i, verhaeltnis - 1))
    return aus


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
    warnungen.extend(sprung_text(bars[i].datum, aenderung) for i, aenderung in spruenge(bars))
    return warnungen
