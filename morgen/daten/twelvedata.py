"""Kurse von Twelve Data: Tages- und Stundenkerzen, aktueller Kurs und Wechselkurs.

Der Schlüssel steht nur in der Anfrage-URL. Fehlertexte nennen nie die URL und nie den Schlüssel.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlencode

from morgen.daten.netz import hole
from morgen.kern.bars import Bar

BASIS = "https://api.twelvedata.com/"
MAX_JE_MINUTE = 8      #: Gratistarif: 8 Abrufe je Minute
FENSTER_S = 61.0       #: gleitendes Fenster mit einer Sekunde Reserve (wie app.js)
WARTEN_429_S = 61.0
WIEDERHOLUNGEN_429 = 2

_ZEITPUNKT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


class QuellenFehler(Exception):
    """Die Quelle ist für alle Aktien unbrauchbar (Schlüssel, Netz, Limit)."""


class DatenFehler(Exception):
    """Nur eine Aktie ist betroffen (unbekanntes Symbol, unvollständige Daten)."""


@dataclass(frozen=True)
class Kurs:
    """Aktueller Stand des Handelstags aus `quote`; `c` ist der letzte Kurs."""

    datum: str
    o: float
    h: float
    l: float
    c: float
    v: float
    markt_offen: bool


class TwelveData:
    """Zugriff auf Twelve Data mit Drossel auf 8 Abrufe je Minute."""

    def __init__(self, key: str, http=hole, uhr=time.monotonic, schlafen=time.sleep):
        self._key, self._http, self._uhr, self._schlafen = key, http, uhr, schlafen
        self._zeiten: deque[float] = deque()

    def _drossel(self) -> None:
        while True:
            jetzt = self._uhr()
            while self._zeiten and jetzt - self._zeiten[0] >= FENSTER_S:
                self._zeiten.popleft()
            if len(self._zeiten) < MAX_JE_MINUTE:
                self._zeiten.append(jetzt)
                return
            self._schlafen(FENSTER_S - (jetzt - self._zeiten[0]))

    def _ohne_schluessel(self, text: str) -> str:
        return text.replace(self._key, "***") if self._key else text

    def _abruf(self, pfad: str, wofuer: str, **parameter) -> dict:
        url = BASIS + pfad + "?" + urlencode({**parameter, "apikey": self._key})
        for versuch in range(WIEDERHOLUNGEN_429 + 1):
            self._drossel()
            try:
                status, inhalt = self._http(url)
            except OSError:
                raise QuellenFehler("Twelve Data nicht erreichbar") from None
            try:
                antwort = json.loads(inhalt)
            except ValueError:
                antwort = None
            if isinstance(antwort, dict) and status < 400 and antwort.get("status") != "error" and "code" not in antwort:
                return antwort
            code = antwort.get("code") if isinstance(antwort, dict) else None
            code = code if isinstance(code, int) else status
            text = self._ohne_schluessel(str(antwort.get("message") or "")) if isinstance(antwort, dict) else ""
            if code == 429:
                if "for the day" in text.lower():
                    raise QuellenFehler("Twelve Data: Tageslimit an Abrufen erreicht")
                if versuch < WIEDERHOLUNGEN_429:
                    self._schlafen(WARTEN_429_S)
                    continue
                raise QuellenFehler("Twelve Data: Abruflimit erreicht, auch nach dem Warten")
            if code in (401, 403):
                raise QuellenFehler("Twelve-Data-Schlüssel ungültig oder gesperrt")
            if code >= 500 or not isinstance(antwort, dict):
                raise QuellenFehler(f"Twelve Data: Störung (Code {code})")
            raise DatenFehler(f"{wofuer}: Twelve Data meldet {text or f'Code {code}'}")
        raise AssertionError("unerreichbar")

    @staticmethod
    def _kerzen(wofuer: str, antwort: dict, zeit) -> list[Bar]:
        werte = antwort.get("values", [])
        if not isinstance(werte, list):
            raise DatenFehler(f"{wofuer}: unlesbare Kerzen von Twelve Data")
        try:
            bars = [Bar(zeit(str(w["datetime"])), float(w["open"]), float(w["high"]), float(w["low"]),
                        float(w["close"]), float(w.get("volume") or 0)) for w in werte]
        except (KeyError, TypeError, ValueError):
            raise DatenFehler(f"{wofuer}: unlesbare Kerze von Twelve Data") from None
        return sorted(bars, key=lambda b: b.datum)

    def tageskerzen(self, symbol: str, ab: str) -> list[Bar]:
        """Tageskerzen ab `ab` (JJJJ-MM-TT), aufsteigend."""
        antwort = self._abruf("time_series", symbol, symbol=symbol, interval="1day", start_date=ab,
                              outputsize=5000, order="ASC")
        return self._kerzen(symbol, antwort, lambda d: d)

    def stundenkerzen(self, symbol: str, anzahl: int = 1000) -> list[Bar]:
        """Die letzten `anzahl` Stundenkerzen; `datum` als UTC-Zeitpunkt JJJJ-MM-TTThh:mm:ssZ."""
        antwort = self._abruf("time_series", symbol, symbol=symbol, interval="1h", outputsize=anzahl,
                              timezone="UTC", order="ASC")
        return self._kerzen(symbol, antwort, lambda d: d.replace(" ", "T") + "Z" if " " in d else d)

    def kurs(self, symbol: str) -> Kurs:
        """Stand des aktuellen (oder letzten) Handelstags."""
        a = self._abruf("quote", symbol, symbol=symbol)
        try:
            return Kurs(str(a["datetime"])[:10], float(a["open"]), float(a["high"]), float(a["low"]),
                        float(a["close"]), float(a.get("volume") or 0), a.get("is_market_open") is True)
        except (KeyError, TypeError, ValueError):
            raise DatenFehler(f"{symbol}: unvollständiger Kurs von Twelve Data") from None

    def wechselkurs(self, paar: str = "USD/EUR") -> tuple[float, str]:
        """(Kurs, Datum): Wert von 1 Einheit der ersten Währung in der zweiten; Datum = UTC-Tag des Zeitstempels."""
        a = self._abruf("exchange_rate", paar, symbol=paar)
        try:
            kurs, zeit = float(a["rate"]), int(a["timestamp"])
        except (KeyError, TypeError, ValueError):
            raise DatenFehler(f"{paar}: unvollständiger Wechselkurs von Twelve Data") from None
        if not (math.isfinite(kurs) and kurs > 0):
            raise DatenFehler(f"{paar}: ungültiger Wechselkurs {kurs}")
        return kurs, datetime.fromtimestamp(zeit, timezone.utc).date().isoformat()


def pruefe_stunden(bars: list[Bar]) -> str | None:
    """Grund, die Stundenkerzen zu verwerfen, oder None: Format, aufsteigende Zeitpunkte, gültige Kurse."""
    vorher = None
    for b in bars:
        try:
            gueltig = bool(_ZEITPUNKT.fullmatch(b.datum)) and datetime.fromisoformat(b.datum[:-1]) is not None
        except ValueError:
            gueltig = False
        if not gueltig:
            return f"Zeitpunkt {b.datum!r} nicht im Format JJJJ-MM-TTThh:mm:ssZ"
        if vorher is not None and b.datum <= vorher:
            return f"Stundenkerzen nicht aufsteigend bei {b.datum}"
        if not (all(math.isfinite(x) and x > 0 for x in (b.o, b.h, b.l, b.c)) and b.h >= b.l
                and math.isfinite(b.v) and b.v >= 0):
            return f"Kurse um {b.datum} ungültig"
        vorher = b.datum
    return None
