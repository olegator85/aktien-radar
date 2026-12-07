import dataclasses
from datetime import date, datetime, timedelta

from hilfen import UTC, bar
from morgen.daten.kalender import abgeschlossen_bis, lade_kalender, sitzung, us_markt_offen, vorlaeufige_kerze
from morgen.daten.twelvedata import Kurs
from morgen.kern.bars import Bar, pruefe

KAL = lade_kalender()


def zeit(text: str) -> datetime:
    """UTC-Zeitpunkt aus „JJJJ-MM-TT hh:mm“."""
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def _ostersonntag(j: int) -> date:
    """Gregorianisches Osterdatum (anonymer Algorithmus nach Meeus)."""
    a, b, c = j % 19, j // 100, j % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return date(j, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def _nter(j: int, monat: int, wochentag: int, n: int) -> date:
    """n-ter Wochentag (0 = Montag) im Monat; n = -1 ist der letzte."""
    if n > 0:
        d = date(j, monat, 1)
        return d + timedelta(days=(wochentag - d.weekday()) % 7 + 7 * (n - 1))
    d = date(j, monat + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - wochentag) % 7)


def _beobachtet(d: date, samstag_auf_freitag: bool = True) -> date | None:
    if d.weekday() == 5:
        return d - timedelta(days=1) if samstag_auf_freitag else None
    return d + timedelta(days=1) if d.weekday() == 6 else d


def test_feiertage_folgen_den_nyse_regeln():
    feiertage, frueh = set(), set()
    for j in (2026, 2027):
        tage = [_beobachtet(date(j, 1, 1), samstag_auf_freitag=False),  # Neujahr am Samstag: kein Ersatz (Jahresende)
                _nter(j, 1, 0, 3), _nter(j, 2, 0, 3), _ostersonntag(j) - timedelta(days=2), _nter(j, 5, 0, -1),
                _beobachtet(date(j, 6, 19)), _beobachtet(date(j, 7, 4)), _nter(j, 9, 0, 1), _nter(j, 11, 3, 4),
                _beobachtet(date(j, 12, 25))]
        feiertage |= {d.isoformat() for d in tage if d}
        frueh.add((_nter(j, 11, 3, 4) + timedelta(days=1)).isoformat())
        heiligabend = date(j, 12, 24)
        if heiligabend.weekday() < 5 and heiligabend.isoformat() not in feiertage:
            frueh.add(heiligabend.isoformat())
        if date(j, 7, 3).weekday() < 4:  # 4. Juli Di–Fr: Frühschluss am Vortag
            frueh.add(date(j, 7, 3).isoformat())
    assert KAL.feiertage == frozenset(feiertage)
    assert KAL.fruehschluss == frozenset(frueh)
    assert KAL.gepflegt_bis == "2027-12-31"


def test_winter():
    assert not us_markt_offen(zeit("2026-12-07 14:29"), KAL)
    assert us_markt_offen(zeit("2026-12-07 14:30"), KAL)
    assert us_markt_offen(zeit("2026-12-07 20:59"), KAL)
    assert not us_markt_offen(zeit("2026-12-07 21:00"), KAL)


def test_us_sommerzeit_vor_der_eu():
    assert us_markt_offen(zeit("2026-03-10 13:30"), KAL) and not us_markt_offen(zeit("2026-03-10 13:29"), KAL)


def test_eu_winterzeit_vor_den_usa():
    assert us_markt_offen(zeit("2026-10-27 13:30"), KAL) and not us_markt_offen(zeit("2026-10-27 13:29"), KAL)


def test_thanksgiving_und_fruehschluss():
    assert not us_markt_offen(zeit("2026-11-26 15:00"), KAL)
    assert us_markt_offen(zeit("2026-11-27 17:59"), KAL)
    assert not us_markt_offen(zeit("2026-11-27 18:00"), KAL)


def test_wochenende():
    assert not us_markt_offen(zeit("2026-12-05 15:00"), KAL)
    assert sitzung(date(2026, 12, 5), KAL) is None


def test_abgeschlossen_bis():
    assert abgeschlossen_bis(zeit("2026-12-08 04:17"), KAL) == "2026-12-07"  # Morgenlauf in Berlin
    assert abgeschlossen_bis(zeit("2026-12-07 12:00"), KAL) == "2026-12-06"  # vor der Eröffnung
    assert abgeschlossen_bis(zeit("2026-12-07 20:00"), KAL) == "2026-12-06"  # Markt offen
    assert abgeschlossen_bis(zeit("2026-12-07 21:00"), KAL) == "2026-12-07"  # Schluss erreicht
    assert abgeschlossen_bis(zeit("2026-12-05 12:00"), KAL) == "2026-12-05"  # Samstag


def test_vorlaeufige_kerze_besteht_pruefe():
    kurs = Kurs("2026-12-07", o=50.0, h=50.5, l=50.2, c=51.0, v=1000.0, markt_offen=True)
    kerze = vorlaeufige_kerze(kurs, zeit("2026-12-07 17:45"), KAL)  # 12:45 New York: halbe Sitzung
    assert kerze == Bar("2026-12-07", 50.0, 51.0, 50.0, 51.0, 2000.0, True)
    pruefe([bar("2026-12-04", 50.0), kerze])


def test_volumen_hochrechnung_mit_untergrenze():
    kurs = Kurs("2026-12-07", 50.0, 51.0, 49.0, 50.5, 1000.0, True)
    assert vorlaeufige_kerze(kurs, zeit("2026-12-07 14:31"), KAL).v == 10000.0


def test_keine_vorlaeufige_kerze_bei_geschlossenem_markt_oder_altem_kurs():
    kurs = Kurs("2026-12-07", 50.0, 51.0, 49.0, 50.5, 1000.0, True)
    assert vorlaeufige_kerze(kurs, zeit("2026-12-07 21:00"), KAL) is None
    assert vorlaeufige_kerze(dataclasses.replace(kurs, datum="2026-12-04"), zeit("2026-12-07 15:00"), KAL) is None
