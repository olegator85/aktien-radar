"""Backtest der Ampel-Signale: Walk-forward ohne Vorwissen, mit Gebühren und Slippage.

Ein Signal „gruen“ am Tag t heißt Kauf zur Eröffnung von t+1 und Verkauf zum Schluss von t+h.
Es gibt immer nur eine Position; ein neues Signal zählt, wenn keine Position offen ist oder
die offene am Schluss desselben Tages endet. Eine vorläufige Kerze ist nie Teil des Backtests.
"""
from __future__ import annotations

from morgen.config import Konfig, KostenKonfig
from morgen.kern.ampel import ampel
from morgen.kern.bars import Bar
from morgen.kern.wahrscheinlichkeit import letzter_endgueltiger, schaetze


def max_drawdown(kurve: list[float]) -> float:
    """Größter Rückgang von einem Höchststand, als Anteil (0,25 = 25 %)."""
    spitze, dd = None, 0.0
    for x in kurve:
        if spitze is None or x > spitze:
            spitze = x
        elif spitze > 0:
            dd = max(dd, (spitze - x) / spitze)
    return dd


def simuliere(bars: list[Bar], signale: list[str | None], h: int, kosten: KostenKonfig) -> dict:
    """Spielt die Signale durch. Kennzahlen über abgeschlossene Trades, Gewinne werden wieder angelegt.

    Die Rendite ergibt sich aus dem Kapital nach jedem Trade. Der Drawdown wird zu jedem Tagesschluss
    gemessen: während eines Trades zählt die Position zum Schlusskurs (Einstiegskosten schon abgezogen),
    dazwischen bleibt das Kapital stehen.
    """
    n = letzter_endgueltiger(bars) + 1
    s = kosten.slippage_je_seite
    gebuehren = 2 * kosten.gebuehr_eur_je_order / kosten.positionsgroesse_eur
    liste: list[dict] = []
    kapital, werte = 1.0, [1.0]
    frei_ab = 0
    for t in range(min(n, len(signale))):
        if signale[t] != "gruen" or t < frei_ab or t + h > n - 1:
            continue
        einstieg = bars[t + 1].o * (1 + s)
        ausstieg = bars[t + h].c * (1 - s)
        rendite = ausstieg / einstieg - 1 - gebuehren
        werte.extend(kapital * (bars[d].c / einstieg - gebuehren / 2) for d in range(t + 1, t + h))
        kapital *= 1 + rendite
        werte.append(kapital)
        liste.append({
            "signal_datum": bars[t].datum,
            "einstieg_datum": bars[t + 1].datum, "einstieg": einstieg,
            "ausstieg_datum": bars[t + h].datum, "ausstieg": ausstieg,
            "rendite": rendite,
        })
        frei_ab = t + h
    renditen = [x["rendite"] for x in liste]
    gewinne = [r for r in renditen if r > 0]
    verluste = [r for r in renditen if r <= 0]
    return {
        "trades": len(liste),
        "trefferquote": len(gewinne) / len(liste) if liste else None,
        "avg_gewinn": sum(gewinne) / len(gewinne) if gewinne else None,
        "avg_verlust": sum(verluste) / len(verluste) if verluste else None,
        "rendite": kapital - 1,
        "max_drawdown": max_drawdown(werte),
        "liste": liste,
    }


def _signale(bars: list[Bar], m: list[dict | None], k: Konfig, walk_forward: bool) -> list[str | None]:
    n = letzter_endgueltiger(bars) + 1
    h = k.ampel.horizont
    auf, ab = k.schwellen[h]
    start, schritt = k.backtest.aufwaermtage, k.backtest.schritt_tage
    signale: list[str | None] = [None] * len(bars)
    zwischenspeicher: dict = {}
    for t in range(start, n):
        if m[t] is None:
            continue
        # Walk-forward: geschätzt wird am Blockanfang, nur mit Fällen, deren Ergebnis dann feststand.
        bis = start + (t - start) // schritt * schritt if walk_forward else None
        schluessel = (bis, tuple(sorted(m[t].items())))
        if schluessel not in zwischenspeicher:
            w = schaetze(bars, m, m[t], h, auf, ab, k.min_n, bis=bis)
            zwischenspeicher[schluessel] = ampel(w, m[t]["trend"], k)["farbe"]
        signale[t] = zwischenspeicher[schluessel]
    return signale


def signale_walk_forward(bars: list[Bar], m: list[dict | None], k: Konfig) -> list[str | None]:
    """Ampelfarbe je Tag nach der Aufwärmzeit, alle `schritt_tage` neu geschätzt, ohne Vorwissen."""
    return _signale(bars, m, k, walk_forward=True)


def _kaufen_und_halten(bars: list[Bar], start: int, kosten: KostenKonfig) -> dict | None:
    if len(bars) < start + 2:
        return None
    s = kosten.slippage_je_seite
    einstieg = bars[start + 1].o * (1 + s)
    ausstieg = bars[-1].c * (1 - s)
    return {
        "einstieg_datum": bars[start + 1].datum,
        "ausstieg_datum": bars[-1].datum,
        "rendite": ausstieg / einstieg - 1 - 2 * kosten.gebuehr_eur_je_order / kosten.positionsgroesse_eur,
        "max_drawdown": max_drawdown([b.c / einstieg for b in bars[start + 1:]]),
    }


def backtest(bars: list[Bar], m: list[dict | None], k: Konfig) -> dict:
    """Walk-forward (out of sample) im Vergleich zum Rückblick mit Vorwissen und zu Kaufen und Halten."""
    n = letzter_endgueltiger(bars) + 1
    bars, m = bars[:n], m[:n]
    h, start = k.ampel.horizont, k.backtest.aufwaermtage
    return {
        "horizont": h,
        "von": bars[start].datum if n > start else None,
        "bis": bars[-1].datum if n > start else None,
        "oos": simuliere(bars, _signale(bars, m, k, walk_forward=True), h, k.kosten),
        "in_sample": simuliere(bars, _signale(bars, m, k, walk_forward=False), h, k.kosten),
        "kaufen_und_halten": _kaufen_und_halten(bars, start, k.kosten),
    }
