"""Bilanz der Empfehlungen: Was wurde aus den Ampeln der vergangenen Läufe?

Je Ampelfarbe: wie viele Empfehlungen ausgewertet sind (`n`) und wie viele noch laufen (`offen`), die
mittlere Rendite nach h Handelstagen (Schluss zu Schluss) und wie oft sie über +Schwelle bzw. unter
−Schwelle lag, neben den vorhergesagten Häufigkeiten. Es zählen nur Empfehlungen mit endgültigem Kurs und
demselben Horizont, je Aktie und Tag nur die letzte.
"""
from __future__ import annotations

from morgen.config import Konfig
from morgen.kern.bars import Bar

FARBEN = ("gruen", "gelb", "rot")


def _mittel(werte: list) -> float | None:
    return sum(werte) / len(werte) if werte else None


def bilanz(historie: list[dict], kurse: dict[str, list[Bar]], k: Konfig) -> dict:
    """Bilanz über die Historie (Zeilen aus historie/empfehlungen.jsonl) mit den endgültigen Tageskerzen je Aktie.

    Eine Empfehlung ist `offen`, solange h Handelstage nach ihrem Tag fehlen (auch ohne Kerzen der Aktie).
    Liegt ihr Tag vor der ersten Kerze (Historie gekürzt), zählt sie nicht.
    """
    h = k.ampel.horizont
    schwelle_auf, schwelle_ab = k.schwellen[h]
    letzte: dict[tuple[str, str], dict] = {}
    for e in historie:
        if e.get("vorlaeufig") is False and e.get("horizont") == h and e.get("ampel") in FARBEN:
            letzte[(e.get("symbol"), e.get("datum"))] = e  # spätere Zeilen ersetzen frühere
    index = {s: {b.datum: i for i, b in enumerate(bars)} for s, bars in kurse.items()}
    faelle = {f: {"renditen": [], "p_auf": [], "p_ab": [], "offen": 0} for f in FARBEN}
    for (symbol, datum), e in letzte.items():
        fall, bars = faelle[e["ampel"]], kurse.get(symbol) or []
        i = index.get(symbol, {}).get(datum)
        if i is None:
            if not bars or str(datum) > bars[-1].datum:
                fall["offen"] += 1
            continue
        if i + h >= len(bars):
            fall["offen"] += 1
            continue
        fall["renditen"].append(bars[i + h].c / bars[i].c - 1)
        for art in ("p_auf", "p_ab"):
            if isinstance(e.get(art), (int, float)):
                fall[art].append(e[art])
    farben = {}
    for farbe, fall in faelle.items():
        r = fall["renditen"]
        farben[farbe] = {"n": len(r), "offen": fall["offen"], "rendite_mittel": _mittel(r),
                         "anteil_auf": _mittel([x > schwelle_auf for x in r]),
                         "anteil_ab": _mittel([x < -schwelle_ab for x in r]),
                         "p_auf_mittel": _mittel(fall["p_auf"]), "p_ab_mittel": _mittel(fall["p_ab"])}
    return {"horizont": h, "schwelle_auf": schwelle_auf, "schwelle_ab": schwelle_ab,
            "stand": max((bars[-1].datum for bars in kurse.values() if bars), default=None), "farben": farben}
