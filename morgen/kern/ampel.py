"""Ampel per fester Regel (E4) für den Ampel-Horizont, mit Begründung in Worten.

Grün:  n ≥ min_n, p_auf − p_ab ≥ Mindestvorsprung, p_auf − Basis ≥ Mindestabstand, Trend nicht „ab“.
Rot:   n ≥ min_n, p_ab − p_auf ≥ Mindestvorsprung, p_ab − Basis ≥ Mindestabstand.
Gelb:  sonst; bei n < min_n mit dem Grund „zu wenig vergleichbare Fälle“.
"""
from __future__ import annotations

from morgen.config import Konfig

#: Toleranz für Rundungsrauschen: 0,3 − 0,2 ergibt 0,0999…, gemeint sind genau 10 Prozentpunkte.
EPS = 1e-9


def _zahl(anteil: float) -> str:
    return f"{anteil * 100:g}".replace(".", ",")


def _prozent(anteil: float) -> str:
    return f"{anteil * 100:.1f}".replace(".", ",") + " %"


def _pp(anteil: float) -> str:
    return f"{anteil * 100:.1f}".replace(".", ",") + " Prozentpunkte"


def ampel(w: dict, trend: str, k: Konfig) -> dict:
    """Ampelfarbe aus dem Hauptwert `w` des Ampel-Horizonts und dem heutigen Trend."""
    a = k.ampel
    n = w["n"]
    if n < k.min_n:
        return {"farbe": "gelb", "gruende": [f"zu wenig vergleichbare Fälle (n = {n}, nötig {k.min_n})"]}
    p_auf, p_ab = w["p_auf"], w["p_ab"]
    gruende = [f"Nach {w['horizont']} Tagen: über +{_zahl(w['schwelle_auf'])} % in {_prozent(p_auf)} der Fälle, "
               f"unter -{_zahl(w['schwelle_ab'])} % in {_prozent(p_ab)} (n = {n})"]
    vorsprung = p_auf - p_ab
    if abs(vorsprung) < a.mindestvorsprung - EPS:
        gruende.append(f"kein klarer Vorsprung ({_pp(abs(vorsprung))}, nötig {_zahl(a.mindestvorsprung)})")
        return {"farbe": "gelb", "gruende": gruende}
    anstieg = vorsprung > 0
    wort = "Anstieg" if anstieg else "Rückgang"
    ueber_basis = p_auf - w["basis"]["p_auf"] if anstieg else p_ab - w["basis"]["p_ab"]
    gruende.append(f"Vorsprung für {wort} {_pp(abs(vorsprung))} (nötig {_zahl(a.mindestvorsprung)})")
    if ueber_basis < a.mindest_ueber_basis - EPS:
        gruende.append(f"{wort} nur {_pp(ueber_basis)} über der Basisrate (nötig {_zahl(a.mindest_ueber_basis)})")
        return {"farbe": "gelb", "gruende": gruende}
    gruende.append(f"{wort} {_pp(ueber_basis)} über der Basisrate (nötig {_zahl(a.mindest_ueber_basis)})")
    if not anstieg:
        return {"farbe": "rot", "gruende": gruende}
    if trend == "ab":
        gruende.append("Abwärtstrend verhindert Grün")
        return {"farbe": "gelb", "gruende": gruende}
    return {"farbe": "gruen", "gruende": gruende}
