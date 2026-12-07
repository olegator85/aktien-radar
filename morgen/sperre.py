"""Sperre und Abklingzeit: wann ein Lauf gar nicht erst startet.

- Automatisch: höchstens ein vollständiger Lauf je Berliner Tag. Der zweite Termin im Zeitplan ist das
  Sicherheitsnetz: Er läuft nur, wenn der erste ausfiel oder nur teilweise gelang (z. B. ohne KI).
- Von Hand: nicht, solange eine der gewählten Aktien vor weniger als `abklingzeit_min` Minuten erfolgreich
  analysiert wurde. Zwei Läufe gleichzeitig verhindert zusätzlich die Concurrency-Gruppe der Action.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from morgen.config import Konfig
from morgen.daten.kalender import BERLIN


def _zeitpunkt(text) -> datetime | None:
    """UTC-Zeitpunkt aus aktuell.json (JJJJ-MM-TTThh:mm:ssZ); None, wenn er fehlt oder unlesbar ist."""
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _uhrzeit(zeitpunkt: datetime, aufrunden: bool = False) -> str:
    """hh:mm in Berliner Zeit; aufgerundet auf die nächste volle Minute, wenn es um „ab wann“ geht."""
    b = zeitpunkt.astimezone(BERLIN)
    if aufrunden and (b.second or b.microsecond):
        b = b.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return f"{b:%H:%M}"


def pruefe_start(ausloeser: str, symbole: list[str], aktuell: dict, jetzt: datetime, k: Konfig) -> str | None:
    """Ablehnungsgrund für einen neuen Lauf oder None, wenn er starten darf."""
    if jetzt.tzinfo is None:
        raise ValueError("Zeitpunkt ohne Zeitzone")
    if ausloeser == "auto":
        voll = _zeitpunkt((aktuell.get("letzter_voller_lauf") or {}).get("zeit"))
        if voll is not None and voll.astimezone(BERLIN).date() == jetzt.astimezone(BERLIN).date():
            return f"Heute schon gelaufen (Stand {_uhrzeit(voll)})"
        return None
    abklingzeit = timedelta(minutes=k.abklingzeit_min)
    gesperrt = []
    for symbol in symbole:
        zuletzt = _zeitpunkt(((aktuell.get("aktien") or {}).get(symbol) or {}).get("zeit"))
        if zuletzt is not None and jetzt - zuletzt < abklingzeit:
            gesperrt.append((zuletzt + abklingzeit, zuletzt, symbol))
    if not gesperrt:
        return None
    ende, zuletzt, symbol = max(gesperrt)
    return (f"Abklingzeit: {symbol} wurde um {_uhrzeit(zuletzt)} analysiert, "
            f"neuer Lauf ab {_uhrzeit(ende, aufrunden=True)} möglich")
