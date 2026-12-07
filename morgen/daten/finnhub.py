"""News und Termine von Finnhub als Zusatzeingaben für die KI-Einordnung.

Beides ist optional: Fehler werden zu Hinweisen, der Lauf geht weiter. Der Schlüssel geht im Kopf
`X-Finnhub-Token` mit, nie in der URL.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from morgen.daten.netz import hole
from morgen.kern.bars import ist_iso_datum

BASIS = "https://finnhub.io/api/v1/"
KEIN_SCHLUESSEL = "Kein Finnhub-Schlüssel: keine News und Termine"
MAX_ZUSAMMENFASSUNG = 300
ZEITEN = {"bmo": "vor Börsenbeginn", "amc": "nach Börsenschluss", "dmh": "während der Handelszeit"}


class FinnhubFehler(Exception):
    """Abruf bei Finnhub gescheitert; der Text ist der Hinweis für die Laufdatei."""


def _kuerzen(text: str, laenge: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= laenge else text[:laenge - 1].rstrip() + "…"


class Finnhub:
    def __init__(self, key: str | None, http=hole):
        self.key, self._http = key, http

    def _abruf(self, pfad: str, **parameter):
        if not self.key:
            raise FinnhubFehler(KEIN_SCHLUESSEL)
        try:
            status, inhalt = self._http(BASIS + pfad + "?" + urlencode(parameter), {"X-Finnhub-Token": self.key})
        except OSError:
            raise FinnhubFehler("Finnhub nicht erreichbar") from None
        if status in (401, 403):
            raise FinnhubFehler("Finnhub-Schlüssel ungültig oder für diese Aktie nicht freigeschaltet")
        if status == 429:
            raise FinnhubFehler("Finnhub-Limit erreicht")
        if status >= 400:
            raise FinnhubFehler(f"Finnhub: Störung (HTTP {status})")
        try:
            return json.loads(inhalt)
        except ValueError:
            raise FinnhubFehler("Finnhub: unlesbare Antwort") from None

    def news(self, symbol: str, heute: str, tage: int = 7, max_anzahl: int = 8) -> list[dict]:
        """Die neuesten Meldungen der letzten `tage` Tage, neueste zuerst, gleiche Titel nur einmal."""
        von = (date.fromisoformat(heute) - timedelta(days=tage)).isoformat()
        roh = self._abruf("company-news", symbol=symbol, **{"from": von, "to": heute})
        if not isinstance(roh, list):
            raise FinnhubFehler("Finnhub: unlesbare News")
        eintraege = [x for x in roh if isinstance(x, dict) and isinstance(x.get("datetime"), int)
                     and str(x.get("headline") or "").strip()]
        aus, gesehen = [], set()
        for x in sorted(eintraege, key=lambda x: -x["datetime"]):
            titel = " ".join(str(x["headline"]).split())
            if titel in gesehen:
                continue
            gesehen.add(titel)
            aus.append({"titel": titel, "quelle": str(x.get("source") or ""),
                        "datum": datetime.fromtimestamp(x["datetime"], timezone.utc).date().isoformat(),
                        "zusammenfassung": _kuerzen(str(x.get("summary") or ""), MAX_ZUSAMMENFASSUNG),
                        "url": str(x.get("url") or "")})
            if len(aus) == max_anzahl:
                break
        return aus

    def termine(self, symbol: str, heute: str, tage: int = 90) -> list[dict]:
        """Anstehende Quartalszahlen von heute bis heute + `tage`, aufsteigend."""
        bis = (date.fromisoformat(heute) + timedelta(days=tage)).isoformat()
        roh = self._abruf("calendar/earnings", symbol=symbol, **{"from": heute, "to": bis})
        liste = roh.get("earningsCalendar") if isinstance(roh, dict) else None
        if not isinstance(liste, list):
            raise FinnhubFehler("Finnhub: unlesbare Termine")
        aus = []
        for x in liste:
            if not isinstance(x, dict) or x.get("symbol") not in (None, symbol):
                continue
            datum = x.get("date")
            if not ist_iso_datum(datum) or not heute <= datum <= bis:
                continue
            termin = {"art": "Quartalszahlen", "datum": datum, "zeit": ZEITEN.get(x.get("hour"))}
            if termin not in aus:
                aus.append(termin)
        return sorted(aus, key=lambda t: t["datum"])


def ki_eingaben(quelle, symbol: str, heute: str) -> dict:
    """News, Termine und Hinweise für die KI. Wirft nie: jeder Fehler wird ein Hinweis."""
    aus: dict = {"news": [], "termine": [], "hinweise": []}
    if quelle is None or not getattr(quelle, "key", None):
        aus["hinweise"].append(KEIN_SCHLUESSEL)
        return aus
    for feld, abruf in (("news", quelle.news), ("termine", quelle.termine)):
        try:
            aus[feld] = abruf(symbol, heute)
        except FinnhubFehler as fehler:
            hinweis = str(fehler)
        except Exception as fehler:  # News sind optional: nichts darf den Lauf stoppen
            hinweis = f"Finnhub: unerwarteter Fehler ({type(fehler).__name__})"
        else:
            continue
        if hinweis not in aus["hinweise"]:
            aus["hinweise"].append(hinweis)
    return aus
