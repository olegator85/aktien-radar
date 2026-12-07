"""Swings (ZigZag) und Fibonacci-Marken vom letzten relevanten Swing."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from morgen.kern.bars import Bar
from morgen.kern.indikatoren import atr

RETRACEMENTS = (0.236, 0.382, 0.5, 0.618, 0.786)
ERWEITERUNGEN = (1.272, 1.618)


@dataclass(frozen=True)
class Pivot:
    """Wendepunkt: Index, Datum, Preis (Hoch bei „H“, Tief bei „L“); der letzte ist vorläufig."""

    i: int
    datum: str
    preis: float
    typ: Literal["H", "L"]
    vorlaeufig: bool


def _pivot(bars: list[Bar], i: int, typ: str, vorlaeufig: bool = False) -> Pivot:
    b = bars[i]
    return Pivot(i, b.datum, b.h if typ == "H" else b.l, typ, vorlaeufig)


def zigzag(bars: list[Bar], pct: float) -> list[Pivot]:
    """Port von zigzag() aus engine.js: ein Wendepunkt zählt ab pct Gegenbewegung."""
    p: list[Pivot] = []
    richtung, hoch, tief, ext = 0, 0, 0, 0
    for i in range(1, len(bars)):
        x = bars[i]
        if richtung == 0:
            if x.h > bars[hoch].h:
                hoch = i
            if x.l < bars[tief].l:
                tief = i
            if bars[hoch].h / bars[tief].l - 1 >= pct:
                if hoch > tief:
                    p.append(_pivot(bars, tief, "L"))
                    richtung, ext = 1, hoch
                else:
                    p.append(_pivot(bars, hoch, "H"))
                    richtung, ext = -1, tief
        elif richtung == 1:
            if x.h >= bars[ext].h:
                ext = i
            elif x.l <= bars[ext].h * (1 - pct):
                p.append(_pivot(bars, ext, "H"))
                richtung, ext = -1, i
        else:
            if x.l <= bars[ext].l:
                ext = i
            elif x.h >= bars[ext].l * (1 + pct):
                p.append(_pivot(bars, ext, "L"))
                richtung, ext = 1, i
    if richtung != 0:
        p.append(_pivot(bars, ext, "H" if richtung == 1 else "L", vorlaeufig=True))
    return p


def swing_schwelle(bars: list[Bar]) -> float:
    """Mindestbewegung eines Swings: max(10 %, 2,5 × ATR14 / Schluss) wie der erste Versuch in analyze().

    analyze() teilt durch den letzten Stundenkurs; hier zählt der letzte Tagesschluss.
    """
    return max(0.10, 2.5 * atr(bars)[-1] / bars[-1].c)


def fib_aus(a: Pivot, b: Pivot) -> dict:
    """Fibonacci-Marken des Swings a → b wie fib() in engine.js."""
    r = b.preis - a.preis
    return {
        "von": {"datum": a.datum, "preis": a.preis},
        "bis": {"datum": b.datum, "preis": b.preis, "vorlaeufig": b.vorlaeufig},
        "richtung": "auf" if r > 0 else "ab",
        "retracements": [{"f": f, "preis": b.preis - r * f} for f in RETRACEMENTS],
        "erweiterungen": [{"f": f, "preis": a.preis + r * f} for f in ERWEITERUNGEN],
    }


def fibonacci(bars: list[Bar]) -> dict | None:
    """Fibonacci-Marken vom letzten Swing; None, solange es keine zwei Wendepunkte gibt."""
    if len(bars) < 2:
        return None
    p = zigzag(bars, swing_schwelle(bars))
    return fib_aus(p[-2], p[-1]) if len(p) >= 2 else None
