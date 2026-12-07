"""Bedingte Wahrscheinlichkeiten: Wie oft lag bei Setups wie dem heutigen die Rendite
nach h Handelstagen über +X % bzw. unter −Y %? Mit Basisrate und 95-%-Bereich (Wilson).
"""
from __future__ import annotations

import math

from morgen.config import Konfig
from morgen.kern.bars import Bar
from morgen.kern.setup import STUFEN

#: z-Wert für den zweiseitigen 95-%-Bereich.
Z = 1.959963984540054

_HAUPTFELDER = ("stufe", "n", "n_tage", "p_auf", "p_auf_bereich", "p_ab", "p_ab_bereich")


def wilson(k: int, n: int) -> tuple[float, float]:
    """Wilson-Intervall für k Treffer in n Fällen; ohne Fälle (0,0; 1,0)."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    z2 = Z * Z
    nenner = 1 + z2 / n
    mitte = (p + z2 / (2 * n)) / nenner
    breite = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / nenner
    return (max(0.0, mitte - breite), min(1.0, mitte + breite))


def faelle(m: list[dict | None], heute: dict | None, stufe: tuple[str, ...], h: int, bis: int) -> tuple[list[int], int]:
    """Passende Tage der Stufe, deren Ergebnis bis zum Index `bis` feststeht (t + h ≤ bis).

    Nach einem gezählten Tag werden die nächsten h−1 Tage übersprungen, damit sich
    überlappende Renditen nicht mehrfach zählen. Rückgabe: (unabhängige Indizes, alle passenden Tage).
    Die leere Stufe ist die Basis: alle Tage mit Merkmalen.
    """
    if heute is None and stufe:
        return [], 0
    idx: list[int] = []
    n_tage, frei_ab = 0, 0
    for t in range(0, min(len(m), bis - h + 1)):
        x = m[t]
        if x is None or any(x[s] != heute[s] for s in stufe):
            continue
        n_tage += 1
        if t >= frei_ab:
            idx.append(t)
            frei_ab = t + h
    return idx, n_tage


def letzter_endgueltiger(bars: list[Bar]) -> int:
    """Index der letzten endgültigen Kerze; eine vorläufige Kerze am Ende zählt nicht."""
    return len(bars) - 2 if bars and bars[-1].vorlaeufig else len(bars) - 1


def _zeile(bars: list[Bar], stufe: tuple[str, ...], idx: list[int], n_tage: int, h: int, auf: float, ab: float) -> dict:
    renditen = [bars[t + h].c / bars[t].c - 1 for t in idx]
    n = len(idx)
    k_auf = sum(1 for r in renditen if r > auf)
    k_ab = sum(1 for r in renditen if r < -ab)
    return {
        "stufe": list(stufe), "n": n, "n_tage": n_tage,
        "p_auf": k_auf / n if n else None, "p_auf_bereich": list(wilson(k_auf, n)),
        "p_ab": k_ab / n if n else None, "p_ab_bereich": list(wilson(k_ab, n)),
    }


def schaetze(bars: list[Bar], m: list[dict | None], heute: dict | None, h: int, auf: float, ab: float,
             min_n: int, bis: int | None = None) -> dict:
    """Schätzung für einen Horizont: Hauptwert ist die genaueste Stufe mit n ≥ min_n.

    Reicht keine Stufe, zählt die Stufe (Trend) mit Warnhinweis. Alle Stufen stehen unter „stufen“.
    `bis` begrenzt die Fälle auf Ergebnisse bis zu diesem Index; ohne Angabe gilt die letzte
    endgültige Kerze, eine vorläufige Kerze ist also nie Teil eines Falls.
    """
    grenze = letzter_endgueltiger(bars)
    bis = grenze if bis is None else min(bis, grenze)
    stufen = [_zeile(bars, s, *faelle(m, heute, s, h, bis), h, auf, ab) for s in STUFEN]
    haupt = next((z for z in stufen[:-1] if z["n"] >= min_n), stufen[-2])
    basis = stufen[-1]
    return {
        "horizont": h, "schwelle_auf": auf, "schwelle_ab": ab,
        **{f: haupt[f] for f in _HAUPTFELDER},
        "basis": {"n": basis["n"], "p_auf": basis["p_auf"], "p_ab": basis["p_ab"]},
        "warnung": None if haupt["n"] >= min_n else f"Weniger als {min_n} unabhängige Fälle – Ergebnis unsicher",
        "stufen": stufen,
    }


def wahrscheinlichkeiten(bars: list[Bar], m: list[dict | None], heute: dict | None, k: Konfig) -> list[dict]:
    """Eine Schätzung je Horizont der Konfiguration."""
    return [schaetze(bars, m, heute, h, *k.schwellen[h], k.min_n) for h in k.horizonte]
