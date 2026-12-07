"""Laufdatei-Teil „kern“: Ergebnis je Aktie, kanonisches JSON und Hashes.

Der Block hängt nur von den Eingaben ab: Kerzen, Wechselkurs, Konfiguration und KERN_VERSION.
Gleiche Eingaben liefern byte-gleiches JSON (siehe `kanonisch`).
"""
from __future__ import annotations

import hashlib
import json
import math

from morgen.config import Aktie, Konfig, konfig_hash
from morgen.elliott import elliott
from morgen.kern.ampel import ampel
from morgen.kern.backtest import backtest
from morgen.kern.bars import Bar, ist_iso_datum, pruefe, sprung_text, spruenge
from morgen.kern.indikatoren import atr, ema, rsi, sma, volumentrend
from morgen.kern.setup import merkmale
from morgen.kern.swings import fibonacci
from morgen.kern.wahrscheinlichkeit import wahrscheinlichkeiten

KERN_VERSION = "1.0.0"

#: Ein Kurssprung in den letzten so vielen Handelstagen verfälscht die heutigen Indikatoren und
#: Merkmale (SMA200, Trend). Er steht deshalb auch bei der Ampel, nicht nur in den Datenwarnungen.
SPRUNG_FENSTER = 250


def _gerundet(x):
    """Zahlen auf 10 signifikante Stellen, rekursiv. NaN und Unendlich sind Fehler."""
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if isinstance(x, float):
        if not math.isfinite(x):
            raise ValueError(f"Zahl ist nicht endlich: {x}")
        return float(f"{x:.10g}")
    if isinstance(x, dict):
        if not all(isinstance(s, str) for s in x):
            raise TypeError("Schlüssel müssen Texte sein")
        return {s: _gerundet(v) for s, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_gerundet(v) for v in x]
    raise TypeError(f"nicht als JSON darstellbar: {type(x).__name__}")


def _json(obj, allow_nan: bool = False) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=allow_nan).encode("utf-8")


def kanonisch(obj) -> bytes:
    """Kanonisches JSON in UTF-8: Schlüssel sortiert, ohne Leerzeichen, Zahlen auf 10 signifikante Stellen."""
    return _json(_gerundet(obj))


def _sha256(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


def _letzter(werte: list):
    return werte[-1] if werte else None


def _vorgeschichte(tage: list[Bar], ab_datum: str) -> list[str]:
    """Warnung, wenn Kerzen vor dem Startdatum der Aktie liegen (z. B. SPAC-Vorgeschichte).

    Abgeschnitten wird beim Laden; der Kern rechnet mit dem, was er bekommt, und meldet es.
    """
    vor = sum(1 for b in tage if b.datum < ab_datum)
    if not vor:
        return []
    return [f"{vor} Kerze{'n' if vor != 1 else ''} vor dem Startdatum {ab_datum}: "
            "die Vorgeschichte (z. B. SPAC) wird mitgerechnet"]


def analysiere_aktie(aktie: Aktie, tage: list[Bar], stunden: list[Bar] | None, usd_eur: float, k: Konfig) -> dict:
    """Ergebnis für eine Aktie. Datenfehler in den Tageskerzen lösen ValueError aus."""
    if not tage:
        raise ValueError("Keine Tageskerzen")
    warnungen = pruefe(tage) + _vorgeschichte(tage, aktie.ab_datum)
    schluss = [b.c for b in tage]
    letzte = tage[-1]
    m = merkmale(tage)
    heute = m[-1]
    w = wahrscheinlichkeiten(tage, m, heute, k)
    w_ampel = next(x for x in w if x["horizont"] == k.ampel.horizont)
    atr14 = atr(tage)[-1]
    elliott_ergebnis, hinweis = elliott(tage, stunden)
    ampel_ergebnis = ampel(w_ampel, heute["trend"] if heute else None, k)
    ampel_ergebnis["gruende"] += [f"Datenwarnung: {sprung_text(tage[i].datum, aenderung)}"
                                  for i, aenderung in spruenge(tage) if i >= len(tage) - SPRUNG_FENSTER]
    return {
        "name": aktie.name,
        "daten": {"von": tage[0].datum, "bis": letzte.datum, "kerzen": len(tage), "stunden": len(stunden or []),
                  "vorlaeufig": letzte.vorlaeufig, "warnungen": warnungen},
        "kurs": {"usd": letzte.c, "eur": letzte.c * usd_eur, "datum": letzte.datum, "vorlaeufig": letzte.vorlaeufig},
        "indikatoren": {
            "sma20": _letzter(sma(schluss, 20)), "sma50": _letzter(sma(schluss, 50)),
            "sma200": _letzter(sma(schluss, 200)),
            "ema20": _letzter(ema(schluss, 20)), "ema50": _letzter(ema(schluss, 50)),
            "ema200": _letzter(ema(schluss, 200)),
            "rsi14": _letzter(rsi(schluss, 14)), "atr14": atr14, "atr14_pct": atr14 / letzte.c,
            "volumentrend": _letzter(volumentrend(tage)),
        },
        "fibonacci": fibonacci(tage),
        "setup": heute,
        "wahrscheinlichkeiten": w,
        "backtest": backtest(tage, m, k),
        "elliott": elliott_ergebnis,
        "ampel": ampel_ergebnis,
        "hinweise": [hinweis] if hinweis else [],
    }


def _kerzen(bars: list[Bar] | None) -> list | None:
    """Kerzen für den Eingabe-Hash; Zahlen immer als Kommazahl, damit 1000 und 1000.0 gleich zählen."""
    if bars is None:
        return None
    return [[b.datum, *(float(x) for x in (b.o, b.h, b.l, b.c, b.v)), bool(b.vorlaeufig)] for b in bars]


def kern(eingaben: dict[str, tuple[list[Bar], list[Bar] | None]], usd_eur: float, fx_datum: str, k: Konfig) -> dict:
    """Block „kern“ der Laufdatei für die übergebenen Aktien, in kanonischer Form.

    `eingabe_hash` ist der SHA-256 der exakten Eingaben (Kerzen, Wechselkurs, Konfiguration, KERN_VERSION),
    `kern_hash` der SHA-256 des kanonischen Blocks ohne `kern_hash`. Eine Aktie mit Datenfehler bekommt
    statt des Ergebnisses den Eintrag „fehler“; die anderen werden trotzdem berechnet.
    """
    if isinstance(usd_eur, bool) or not isinstance(usd_eur, (int, float)) or not math.isfinite(usd_eur) or usd_eur <= 0:
        raise ValueError(f"Wechselkurs USD/EUR muss eine positive Zahl sein, nicht {usd_eur!r}")
    if not ist_iso_datum(fx_datum):
        raise ValueError(f"Datum des Wechselkurses nicht im Format JJJJ-MM-TT: {fx_datum!r}")
    watchlist = {a.symbol: a for a in k.watchlist}
    fremd = sorted(set(eingaben) - set(watchlist))
    if fremd:
        raise ValueError(f"Nicht in der Watchlist: {', '.join(fremd)}")
    kopf = {"kern_version": KERN_VERSION, "konfig_hash": konfig_hash(k), "fx": {"usd_eur": usd_eur, "datum": fx_datum}}
    eingabe = {**kopf, "kerzen": {s: {"tage": _kerzen(t), "stunden": _kerzen(st)} for s, (t, st) in eingaben.items()}}
    aktien = {}
    for symbol in sorted(eingaben):
        tage, stunden = eingaben[symbol]
        try:
            aktien[symbol] = analysiere_aktie(watchlist[symbol], tage, stunden, usd_eur, k)
        except ValueError as fehler:
            aktien[symbol] = {"name": watchlist[symbol].name, "fehler": str(fehler)}
    # Der Fingerabdruck der Eingaben lässt NaN zu: kaputte Kerzen landen als Fehler bei ihrer Aktie.
    ergebnis = json.loads(kanonisch({**kopf, "eingabe_hash": _sha256(_json(eingabe, allow_nan=True)),
                                     "aktien": aktien}))
    ergebnis["kern_hash"] = _sha256(kanonisch(ergebnis))
    return ergebnis
