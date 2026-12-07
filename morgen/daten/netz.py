"""HTTP-Abruf für die Datenquellen, nur mit der Standardbibliothek."""
from __future__ import annotations

import urllib.error
import urllib.request


def hole(url: str, kopf: dict[str, str] | None = None, zeitlimit: float = 30) -> tuple[int, bytes]:
    """HTTP-GET. Gibt Status und Inhalt zurück, auch bei 4xx/5xx; Netzfehler lösen OSError aus."""
    anfrage = urllib.request.Request(url, headers={"User-Agent": "wellen-radar-morgen", **(kopf or {})})
    try:
        with urllib.request.urlopen(anfrage, timeout=zeitlimit) as antwort:
            return antwort.status, antwort.read()
    except urllib.error.HTTPError as fehler:
        return fehler.code, fehler.read()
