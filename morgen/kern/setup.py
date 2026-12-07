"""Setup-Merkmale je Tag und Lockerungsstufen (Abschnitt 6 des Plans).

Jedes Merkmal eines Tages nutzt nur Kerzen bis einschließlich dieses Tages.
"""
from __future__ import annotations

from morgen.kern.bars import Bar
from morgen.kern.indikatoren import atr, rsi, sma, volumentrend

#: Von genau nach grob; die leere Stufe ist die Basisrate über alle Tage.
STUFEN: list[tuple[str, ...]] = [
    ("trend", "rsi", "abstand", "volumen"),
    ("trend", "rsi", "abstand"),
    ("trend", "rsi"),
    ("trend",),
    (),
]

#: Der Trend vergleicht die SMA50 mit ihrem Wert von vor so vielen Handelstagen.
TREND_RUECKBLICK = 20


def rsi_zone(wert: float) -> str:
    """„tief“ unter 35, „hoch“ über 65, sonst „mitte“."""
    return "tief" if wert < 35 else "hoch" if wert > 65 else "mitte"


def abstand_zone(wert: float) -> str:
    """Abstand (Schluss − SMA20) / ATR14: „unter“ unter −1, „ueber“ über +1, sonst „nah“."""
    return "unter" if wert < -1 else "ueber" if wert > 1 else "nah"


def volumen_zone(wert: float) -> str:
    """Volumentrend: „fallend“ unter 0,8, „steigend“ über 1,2, sonst „normal“."""
    return "fallend" if wert < 0.8 else "steigend" if wert > 1.2 else "normal"


def _trend(schluss: float, sma50: float, sma50_vorher: float) -> str:
    if schluss > sma50 and sma50 > sma50_vorher:
        return "auf"
    if schluss < sma50 and sma50 < sma50_vorher:
        return "ab"
    return "gemischt"


def merkmale(bars: list[Bar]) -> list[dict[str, str] | None]:
    """Merkmale trend, rsi, abstand und volumen je Tag; None, solange eine Eingabe fehlt (bis Index 68)."""
    schluss = [b.c for b in bars]
    s20, s50, r14, a14, vt = sma(schluss, 20), sma(schluss, 50), rsi(schluss), atr(bars), volumentrend(bars)
    aus: list[dict[str, str] | None] = []
    for t, c in enumerate(schluss):
        vorher = s50[t - TREND_RUECKBLICK] if t >= TREND_RUECKBLICK else None
        if s20[t] is None or s50[t] is None or vorher is None or r14[t] is None or vt[t] is None:
            aus.append(None)
            continue
        # ATR 0 gibt es nur bei völlig gleichen Kursen; dann ist auch der Abstand 0.
        abstand = 0.0 if a14[t] == 0 else (c - s20[t]) / a14[t]
        aus.append({
            "trend": _trend(c, s50[t], vorher),
            "rsi": rsi_zone(r14[t]),
            "abstand": abstand_zone(abstand),
            "volumen": volumen_zone(vt[t]),
        })
    return aus
