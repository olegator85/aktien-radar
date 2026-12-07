"""US-Börsenzeiten (NYSE und Nasdaq) und die vorläufige Tageskerze.

Gerechnet wird in New Yorker Zeit; `zoneinfo` kennt die Zeitumstellung. Feiertage und Frühschluss-Tage
stehen in `config/boersenfeiertage.json` und müssen jährlich nachgetragen werden (`gepflegt_bis`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from morgen.daten.twelvedata import Kurs
from morgen.kern.bars import Bar, ist_iso_datum

NEW_YORK = ZoneInfo("America/New_York")
BERLIN = ZoneInfo("Europe/Berlin")
STANDARD_KALENDER = Path(__file__).resolve().parent.parent.parent / "config" / "boersenfeiertage.json"

EROEFFNUNG, SCHLUSS, FRUEHSCHLUSS = time(9, 30), time(16, 0), time(13, 0)
MIN_ANTEIL = 0.1  #: Volumen der vorläufigen Kerze höchstens verzehnfachen


@dataclass(frozen=True)
class Kalender:
    feiertage: frozenset[str]
    fruehschluss: frozenset[str]
    gepflegt_bis: str


def lade_kalender(pfad: Path = STANDARD_KALENDER) -> Kalender:
    """Kalender laden und prüfen. Fehlende oder unbekannte Schlüssel und falsche Daten lösen ValueError aus."""
    roh = json.loads(Path(pfad).read_text(encoding="utf-8"))
    schluessel = {"feiertage", "fruehschluss", "gepflegt_bis"}
    if not isinstance(roh, dict) or set(roh) != schluessel:
        raise ValueError(f"{pfad}: genau die Schlüssel {sorted(schluessel)} erwartet")
    tage = [*roh["feiertage"], *roh["fruehschluss"], roh["gepflegt_bis"]]
    falsch = [t for t in tage if not ist_iso_datum(t)]
    if falsch:
        raise ValueError(f"{pfad}: kein Datum im Format JJJJ-MM-TT: {falsch}")
    return Kalender(frozenset(roh["feiertage"]), frozenset(roh["fruehschluss"]), roh["gepflegt_bis"])


def _in_new_york(jetzt: datetime) -> datetime:
    if jetzt.tzinfo is None:
        raise ValueError("Zeitpunkt ohne Zeitzone")
    return jetzt.astimezone(NEW_YORK)


def sitzung(tag: date, kal: Kalender) -> tuple[datetime, datetime] | None:
    """(Eröffnung, Schluss) des Handelstags in New Yorker Zeit; None an Wochenenden und Feiertagen."""
    if tag.weekday() >= 5 or tag.isoformat() in kal.feiertage:
        return None
    schluss = FRUEHSCHLUSS if tag.isoformat() in kal.fruehschluss else SCHLUSS
    return datetime.combine(tag, EROEFFNUNG, NEW_YORK), datetime.combine(tag, schluss, NEW_YORK)


def us_markt_offen(jetzt: datetime, kal: Kalender) -> bool:
    """Wahr während der regulären Handelszeit (Eröffnung ≤ jetzt < Schluss)."""
    s = sitzung(_in_new_york(jetzt).date(), kal)
    return s is not None and s[0] <= jetzt < s[1]


def abgeschlossen_bis(jetzt: datetime, kal: Kalender) -> str:
    """New Yorker Datum, bis zu dem die Tageskerzen fertig sind: vor dem heutigen Schluss der Vortag, sonst heute."""
    heute = _in_new_york(jetzt).date()
    s = sitzung(heute, kal)
    if s is not None and jetzt < s[1]:
        return (heute - timedelta(days=1)).isoformat()
    return heute.isoformat()


def vorlaeufige_kerze(kurs: Kurs, jetzt: datetime, kal: Kalender) -> Bar | None:
    """Vorläufige Tageskerze aus dem aktuellen Kurs, nur bei offenem Markt und einem Kurs von heute.

    Hoch und Tief schließen Eröffnung und Schluss ein, damit `pruefe` die Kerze annimmt. Das Teilvolumen
    wird auf den ganzen Tag hochgerechnet (geteilt durch den vergangenen Anteil der Sitzung, mindestens 0,1),
    sonst zöge es den Volumentrend nach unten.
    """
    heute = _in_new_york(jetzt).date()
    s = sitzung(heute, kal)
    if s is None or not (s[0] <= jetzt < s[1]) or kurs.datum != heute.isoformat():
        return None
    anteil = max(MIN_ANTEIL, (jetzt - s[0]) / (s[1] - s[0]))
    return Bar(kurs.datum, kurs.o, max(kurs.h, kurs.o, kurs.c), min(kurs.l, kurs.o, kurs.c), kurs.c,
               kurs.v / anteil, True)
