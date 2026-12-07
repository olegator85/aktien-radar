"""Zahlen-Wächter: findet Zahlen im KI-Text, die sich nicht auf die Eingaben zurückführen lassen.

Belegt ist eine Zahl, wenn eine Eingabezahl auf die geschriebenen Stellen gerundet gleich ist, direkt oder
als Prozent eines Anteils (0.38 ↔ „38 %“). Datumsangaben, Uhrzeiten, Indikator-Perioden (SMA200), Jahre
und ganze Zahlen bis 31 (Wellen, Tage, Horizonte) zählen nicht. Die Antwort wird nicht verworfen.
"""
from __future__ import annotations

import re

_NICHT_ZAEHLEN = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b"                      # ISO-Datum
    r"|\b\d{1,2}\.\d{1,2}\.(?:\d{4}|\d{2})?(?!\d)"  # deutsches Datum: 4.12. oder 04.12.2026
    r"|\b\d{1,2}:\d{2}\b"                          # Uhrzeit
    r"|\b(?:SMA|EMA|RSI|ATR)[ -]?\d+(?:/\d+)*",     # Indikator-Perioden
    re.IGNORECASE)
_ZAHL = re.compile(r"\d+(?:[.,]\d+)*")


def _deutungen(zeichen: str) -> list[tuple[float, int]]:
    """Mögliche Werte einer geschriebenen Zahl als (Wert, Nachkommastellen); Komma und Punkt sind mehrdeutig."""
    try:
        if "." in zeichen and "," in zeichen:
            dezimal, tausender = ("," , ".") if zeichen.rfind(",") > zeichen.rfind(".") else (".", ",")
            ganz, _, nach = zeichen.replace(tausender, "").partition(dezimal)
            return [(float(f"{ganz}.{nach}"), len(nach))]
        trenner = "." if "." in zeichen else "," if "," in zeichen else None
        if trenner is None:
            return [(float(zeichen), 0)]
        teile = zeichen.split(trenner)
        aus = []
        if len(teile) == 2:
            aus.append((float(f"{teile[0]}.{teile[1]}"), len(teile[1])))
        if len(teile[0]) <= 3 and all(len(t) == 3 for t in teile[1:]):
            aus.append((float("".join(teile)), 0))
        return aus
    except ValueError:
        return []


def _zahlen_aus_text(text: str) -> list[str]:
    return _ZAHL.findall(_NICHT_ZAEHLEN.sub(" ", text))


def _belege(x, aus: list[float]) -> None:
    if isinstance(x, bool) or x is None:
        return
    if isinstance(x, (int, float)):
        aus.append(abs(float(x)))
    elif isinstance(x, str):
        for zeichen in _zahlen_aus_text(x):
            aus.extend(w for w, _ in _deutungen(zeichen))
    elif isinstance(x, dict):
        for v in x.values():
            _belege(v, aus)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _belege(v, aus)


def _texte(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [t for v in x.values() for t in _texte(v)]
    if isinstance(x, (list, tuple)):
        return [t for v in x for t in _texte(v)]
    return []


def _belegt(wert: float, stellen: int, belege: list[float]) -> bool:
    toleranz = 0.5 * 10 ** -stellen + 1e-9
    return any(abs(wert - y) <= toleranz or abs(wert - 100 * y) <= toleranz for y in belege)


def ungepruefte_zahlen(bewertung: dict, eingaben: dict) -> list[str]:
    """Zahlen aus den Texten der Bewertung ohne Beleg in den Eingaben, wie geschrieben, ohne Wiederholung."""
    belege: list[float] = []
    _belege(eingaben, belege)
    aus: list[str] = []
    for text in _texte(bewertung):
        for zeichen in _zahlen_aus_text(text):
            deutungen = _deutungen(zeichen)
            if not deutungen or any(s == 0 and (w <= 31 or 1900 <= w <= 2100) for w, s in deutungen):
                continue
            if not any(_belegt(w, s, belege) for w, s in deutungen) and zeichen not in aus:
                aus.append(zeichen)
    return aus
