"""Testhilfen für den Rechenkern der Morgenanalyse."""
from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from morgen.config import lade_konfig
from morgen.kern.bars import Bar

WURZEL = Path(__file__).resolve().parent.parent
KONFIG = lade_konfig(WURZEL / "config" / "morgen.json")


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


def node_pflicht() -> None:
    """Ohne Node wird der Test lokal übersprungen; in CI (Umgebungsvariable CI) ist Node Pflicht."""
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("Node fehlt, in CI sind diese Tests Pflicht")
        pytest.skip("Node fehlt")


def stunden_aus(tage: list[Bar]) -> list[Bar]:
    """Sieben Stundenkerzen je Tageskerze (14:30–20:30 UTC), gleichmäßig von Eröffnung zu Schluss."""
    aus = []
    for b in tage:
        punkte = [b.o + (b.c - b.o) * k / 7 for k in range(8)]
        for k in range(7):
            o, c = punkte[k], punkte[k + 1]
            h = b.h if k == 2 else max(o, c)
            l = b.l if k == 4 else min(o, c)
            aus.append(Bar(f"{b.datum}T{14 + k}:30:00Z", o, h, l, c, b.v / 7))
    return aus


def engine(aufgabe: str, **daten) -> dict:
    """Ruft tools/engine_lauf.mjs auf (engine.js über Node).

    Ohne Node wird der Test lokal übersprungen; in CI (Umgebungsvariable CI) ist Node Pflicht.
    """
    node_pflicht()
    eingabe = json.dumps({"aufgabe": aufgabe, **daten}, default=dataclasses.asdict)
    lauf = subprocess.run(["node", str(WURZEL / "tools" / "engine_lauf.mjs")], input=eingabe,
                          capture_output=True, text=True, timeout=120)
    if lauf.returncode:
        raise RuntimeError(f"engine_lauf.mjs: {lauf.stderr.strip()}")
    return json.loads(lauf.stdout)


def engine_pivots(bars, pct) -> list[tuple[int, str, float, bool]]:
    """ZigZag-Wendepunkte aus engine.js als (Index, Typ, Preis, vorläufig)."""
    return [tuple(p) for p in engine("zigzag", bars=bars, pct=pct)["pivots"]]


# ---------- Phase 2: Datenquellen ohne Netz ----------

UTC = timezone.utc


def td_json(bars: list[Bar], intervall: str = "1day") -> bytes:
    """Antwort von Twelve Data `time_series`: Zahlen als Text, aufsteigend, Stunden als `JJJJ-MM-TT hh:mm:ss`."""
    def zeit(datum: str) -> str:
        return datum if intervall == "1day" else datum.replace("T", " ").rstrip("Z")
    werte = [{"datetime": zeit(b.datum), "open": repr(b.o), "high": repr(b.h), "low": repr(b.l),
              "close": repr(b.c), "volume": repr(b.v)} for b in bars]
    meta = {"symbol": "TEST", "interval": intervall, "currency": "USD", "exchange_timezone": "America/New_York",
            "exchange": "NASDAQ", "mic_code": "XNGS", "type": "Common Stock"}
    return json.dumps({"meta": meta, "values": werte, "status": "ok"}).encode("utf-8")


class FalschesNetz:
    """Ersatz für `hole`: gibt die Antworten der Reihe nach zurück, die letzte immer wieder.

    Eine Antwort ist `(status, inhalt)` oder eine Ausnahme, die geworfen wird. `urls` und `koepfe` merken sich die Anfragen.
    """

    def __init__(self, *antworten):
        self.antworten, self.urls, self.koepfe = list(antworten), [], []

    def __call__(self, url, kopf=None, zeitlimit=30):
        self.urls.append(url)
        self.koepfe.append(kopf or {})
        antwort = self.antworten.pop(0) if len(self.antworten) > 1 else self.antworten[0]
        if isinstance(antwort, Exception):
            raise antwort
        return antwort


class FalscheKurse:
    """Ersatz für TwelveData ohne Netz. `fehler` ordnet einem Symbol (oder „*“ für alle) eine Ausnahme zu."""

    def __init__(self, tage, stunden=None, kurse=None, usd_eur=0.86, fehler=None, fx_datum=None):
        self.tage, self.stunden, self.kurse = tage, stunden or {}, kurse or {}
        self.usd_eur, self.fehler, self.aufrufe = usd_eur, fehler or {}, []
        self.fx_datum = fx_datum or max((b[-1].datum for b in tage.values() if b), default="2026-12-07")

    def _abruf(self, art, symbol, *rest):
        self.aufrufe.append((art, symbol, *rest))
        fehler = self.fehler.get(symbol, self.fehler.get("*"))
        if fehler is not None:
            raise fehler

    def tageskerzen(self, symbol, ab):
        self._abruf("tageskerzen", symbol, ab)
        return [b for b in self.tage.get(symbol, []) if b.datum >= ab]

    def stundenkerzen(self, symbol, anzahl=1000):
        self._abruf("stundenkerzen", symbol)
        return list(self.stunden.get(symbol, []))[-anzahl:]

    def kurs(self, symbol):
        from morgen.daten.twelvedata import DatenFehler
        self._abruf("kurs", symbol)
        if symbol not in self.kurse:
            raise DatenFehler(f"{symbol}: kein Kurs")
        return self.kurse[symbol]

    def wechselkurs(self, paar="USD/EUR"):
        self._abruf("wechselkurs", paar)
        if isinstance(self.usd_eur, Exception):
            raise self.usd_eur
        return self.usd_eur, self.fx_datum


# ---------- Phase 2: KI ohne Aufruf ----------

def ki_beispiel() -> dict:
    """Eine gültige KiBewertung ohne Zahlen im Text."""
    return {"kernaussage": "Der Trend ist gemischt, die Ampel steht auf Gelb.",
            "ampel_kommentar": "Es gibt keinen klaren Vorsprung nach oben oder unten.",
            "elliott": "Die Zählung ist unsicher.", "news": [], "termine": [], "risiken": ["Hohe Schwankung"],
            "ki_sicht": "vorsicht", "begruendung": "Abwarten, bis sich ein Trend zeigt."}


class FalscheKi:
    """Ersatz für einen KI-Aufrufer: liefert immer dieselbe Antwort oder wirft die übergebene Ausnahme."""

    weg, modell = "test", "test-modell"

    def __init__(self, antwort=None):
        self.antwort = ki_beispiel() if antwort is None else antwort
        self.aufrufe = 0

    def frage(self, system, eingabe, schema):
        from morgen.ki.schema import Antwort
        self.aufrufe += 1
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return Antwort(dict(self.antwort), "test-modell", None)


# ---------- Phase 2: News ohne Netz ----------

class FalscheNews:
    """Ersatz für Finnhub ohne Netz: Schlüssel gesetzt, `news` und `termine` je Symbol; `fehler` wird bei jedem Abruf geworfen."""

    key = "falscher-schluessel"

    def __init__(self, news=None, termine=None, fehler=None):
        self._news, self._termine, self.fehler, self.aufrufe = news or {}, termine or {}, fehler, []

    def news(self, symbol, heute, tage=7, max_anzahl=8):
        self.aufrufe.append(("news", symbol, heute))
        if self.fehler is not None:
            raise self.fehler
        return [dict(x) for x in self._news.get(symbol, [])][:max_anzahl]

    def termine(self, symbol, heute, tage=90):
        self.aufrufe.append(("termine", symbol, heute))
        if self.fehler is not None:
            raise self.fehler
        return [dict(x) for x in self._termine.get(symbol, [])]


# ---------- Phase 2: Pipeline ----------

SYMBOLE = ["RKLB", "QBTS", "IONQ"]
#: Montag, 7.12.2026, 06:17:42 in Berlin (00:17 in New York): Markt zu, fertig bis Freitag, 4.12.
JETZT = datetime(2026, 12, 7, 5, 17, 42, tzinfo=timezone.utc)
CODE = "0123456789abcdef0123456789abcdef01234567"


def bis_zum(bars: list[Bar], letzter_tag: str) -> list[Bar]:
    """Dieselben Kerzen auf Werktage umdatiert, die letzte am `letzter_tag`."""
    tage, d = [], date.fromisoformat(letzter_tag)
    while len(tage) < len(bars):
        if d.weekday() < 5:
            tage.append(d.isoformat())
        d -= timedelta(days=1)
    return [dataclasses.replace(b, datum=t) for b, t in zip(bars, reversed(tage))]


def marktdaten(letzter_tag: str = "2026-12-04", n: int = 500) -> dict[str, list[Bar]]:
    """Tageskerzen für die drei Aktien der Watchlist, je eine eigene Testreihe."""
    return {s: bis_zum(reihe(n, i + 1), letzter_tag) for i, s in enumerate(SYMBOLE)}


def falsche_kurse(letzter_tag: str = "2026-12-04", **kw) -> FalscheKurse:
    """FalscheKurse mit Tages- und Stundenkerzen (die letzten 60 Tage) für alle drei Aktien."""
    tage = marktdaten(letzter_tag)
    return FalscheKurse(tage, stunden={s: stunden_aus(t[-60:]) for s, t in tage.items()}, **kw)


_FALSCHE_KI = object()


def falsche_umgebung(daten, kurse, ki=_FALSCHE_KI, news=None, code=CODE):
    """Umgebung der Pipeline ohne Netz: Konfiguration und Kalender aus dem Repo, sonst Ersatzteile."""
    from morgen.daten.kalender import lade_kalender
    from morgen.pipeline import Umgebung
    return Umgebung(Path(daten), KONFIG, lade_kalender(), kurse, FalscheNews() if news is None else news,
                    FalscheKi() if ki is _FALSCHE_KI else ki, code)
