"""Indikatoren mit exakt denselben Formeln wie engine.js (Kreuztest prüft bitgenau).

Summen werden je Fenster neu gebildet, in derselben Reihenfolge wie in engine.js;
eine gleitende Summe gäbe andere Rundungsfehler und damit keine Bitgleichheit.
"""
from __future__ import annotations

from morgen.kern.bars import Bar


def sma(werte: list[float], n: int) -> list[float | None]:
    """Einfacher gleitender Durchschnitt; None, solange weniger als n Werte vorliegen."""
    aus: list[float | None] = []
    for i in range(len(werte)):
        if i < n - 1:
            aus.append(None)
            continue
        s = 0
        for j in range(i - n + 1, i + 1):
            s += werte[j]
        aus.append(s / n)
    return aus


def ema(werte: list[float], n: int) -> list[float | None]:
    """Exponentieller Durchschnitt, gestartet mit dem ersten Wert; None für die ersten n-1 Tage."""
    k = 2 / (n + 1)
    e = None
    aus: list[float | None] = []
    for i, v in enumerate(werte):
        e = v if e is None else v * k + e * (1 - k)
        aus.append(None if i < n - 1 else e)
    return aus


def rsi(schluss: list[float], n: int = 14) -> list[float | None]:
    """RSI mit Wilder-Glättung; erster Wert bei Index n, 100 wenn es keine Verluste gab."""
    r: list[float | None] = [None] * len(schluss)
    g = 0
    l = 0
    for i in range(1, len(schluss)):
        d = schluss[i] - schluss[i - 1]
        auf = max(d, 0)
        ab = max(-d, 0)
        if i <= n:
            g += auf
            l += ab
            if i == n:
                g /= n
                l /= n
                r[i] = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
        else:
            g = (g * (n - 1) + auf) / n
            l = (l * (n - 1) + ab) / n
            r[i] = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    return r


def atr(bars: list[Bar], n: int = 14) -> list[float]:
    """Average True Range mit Wilder-Glättung; die erste Kerze zählt mit Hoch minus Tief."""
    a = None
    aus: list[float] = []
    for i, x in enumerate(bars):
        if i:
            vorher = bars[i - 1].c
            tr = max(x.h - x.l, abs(x.h - vorher), abs(x.l - vorher))
        else:
            tr = x.h - x.l
        a = tr if a is None else (a * (n - 1) + tr) / n
        aus.append(a)
    return aus


def volumentrend(bars: list[Bar], kurz: int = 20, lang: int = 60) -> list[float | None]:
    """Ø Volumen der letzten `kurz` Tage geteilt durch Ø der letzten `lang` Tage."""
    v = [b.v for b in bars]
    k, g = sma(v, kurz), sma(v, lang)
    return [None if a is None or b is None or b == 0 else a / b for a, b in zip(k, g)]
