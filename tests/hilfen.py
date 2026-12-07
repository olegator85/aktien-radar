"""Testhilfen für den Rechenkern der Morgenanalyse."""
from __future__ import annotations

import dataclasses
from datetime import date, timedelta
from pathlib import Path

from morgen.config import lade_konfig
from morgen.kern.bars import Bar

KONFIG = lade_konfig(Path("config/morgen.json"))


def bar(datum, c, o=None, h=None, l=None, v=1000, vorlaeufig=False) -> Bar:
    """Eine Kerze; fehlende Eröffnung, Hoch und Tief sind gleich dem Schluss."""
    return Bar(datum, c if o is None else o, c if h is None else h, c if l is None else l, c, v, vorlaeufig)


def handelstage(n: int, start: str = "2020-01-02") -> list[str]:
    """n Werktage ab start (Feiertage spielen für Testreihen keine Rolle)."""
    tage, d = [], date.fromisoformat(start)
    while len(tage) < n:
        if d.weekday() < 5:
            tage.append(d.isoformat())
        d += timedelta(days=1)
    return tage


def _zufall(seed: int):
    """Lineare Kongruenz (Knuth MMIX): gleiche Folge auf jedem Rechner."""
    x = seed
    while True:
        x = (6364136223846793005 * x + 1442695040888963407) % 2**64
        yield (x >> 11) / 2**53


def reihe(n: int, seed: int) -> list[Bar]:
    """Deterministische Testreihe: Zufallsweg mit wechselnder Drift und Volumenphasen."""
    z = _zufall(seed)
    schluss, drift, out = 50.0, 0.0, []
    for i, datum in enumerate(handelstage(n)):
        if i % 60 == 0:
            drift = (next(z) - 0.5) * 0.012
        o = schluss * (1 + (next(z) - 0.5) * 0.02)
        c = o * (1 + drift + (next(z) - 0.5) * 0.06)
        h = max(o, c) * (1 + next(z) * 0.02)
        l = min(o, c) * (1 - next(z) * 0.02)
        v = 1e6 * (0.5 + next(z)) * (2.0 if i % 90 < 30 else 1.0)
        out.append(Bar(datum, o, h, l, c, v))
        schluss = c
    return out


def steigende_reihe(n: int) -> list[Bar]:
    """Schluss steigt jeden Tag um 1 %."""
    return [bar(d, 100 * 1.01**i) for i, d in enumerate(handelstage(n))]


def flach(preis: float, n: int = 200) -> list[Bar]:
    """Alle Kurse gleich."""
    return [bar(d, preis) for d in handelstage(n)]


def verfaelscht(b: Bar) -> Bar:
    """Alle Preise × 1,5: simuliert andere Zukunftsdaten."""
    return dataclasses.replace(b, o=b.o * 1.5, h=b.h * 1.5, l=b.l * 1.5, c=b.c * 1.5)


def signale_an(n: int, *tage: int) -> list[str | None]:
    """„gruen“ an den genannten Tagen, sonst None."""
    s: list[str | None] = [None] * n
    for t in tage:
        s[t] = "gruen"
    return s
