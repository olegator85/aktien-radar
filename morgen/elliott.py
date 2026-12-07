"""Elliott-Zählung, Plan mit Box-Chancen und Zonen unverändert aus engine.js (über Node).

So zeigen Morgenanalyse und Ansicht „Aktie“ dieselbe Zählung, und es gibt nur eine Fassung
der Wellenlogik. Fehlt Node oder bricht der Aufruf ab, gibt es statt der Zählung einen Hinweis.
"""
from __future__ import annotations

import dataclasses
import json
import re
import shutil
import subprocess
from pathlib import Path

from morgen.kern.bars import Bar

SKRIPT = Path(__file__).resolve().parent.parent / "tools" / "engine_lauf.mjs"
ZEITLIMIT_S: float = 60

_FEHLERZEILE = re.compile(r"^\s*[A-Za-z]*Error\b")


def _fehlerzeile(stderr: str) -> str:
    """Die aussagekräftige Zeile aus Nodes Fehlerausgabe (z. B. „TypeError: …“), nicht die Versionszeile am Ende."""
    zeilen = [z.strip() for z in stderr.splitlines() if z.strip()]
    for z in zeilen:
        if _FEHLERZEILE.match(z):
            return z
    return zeilen[-1] if zeilen else "ohne Meldung"


def elliott(tage: list[Bar], stunden: list[Bar] | None) -> tuple[dict | None, str | None]:
    """Rückgabe (Ergebnis, Hinweis). Ergebnis None heißt: keine Zählung, der Hinweis sagt warum."""
    if not tage:
        return None, "Keine Tageskerzen für die Elliott-Zählung"
    if not SKRIPT.is_file():  # z. B. Paket nicht editierbar installiert: die Brücke liegt im Quellordner
        return None, (f"Elliott-Zählung nicht möglich: {SKRIPT.name} fehlt neben dem Paket "
                      "(aus dem Quellordner installieren: pip install -e)")
    stunden = stunden or None  # eine leere Liste zählt wie keine Stundenkerzen
    node = shutil.which("node")
    if node is None:
        return None, "Node.js fehlt, die Elliott-Zählung entfällt"
    eingabe = json.dumps({
        "aufgabe": "analyse",
        "tage": [dataclasses.asdict(b) for b in tage],
        "stunden": None if stunden is None else [dataclasses.asdict(b) for b in stunden],
    })
    try:
        lauf = subprocess.run([node, str(SKRIPT)], input=eingabe, capture_output=True, text=True,
                              timeout=ZEITLIMIT_S, check=False)
    except subprocess.TimeoutExpired:
        return None, f"Elliott-Zählung nach dem Zeitlimit von {ZEITLIMIT_S:g} s abgebrochen"
    if lauf.returncode:
        return None, f"Elliott-Zählung fehlgeschlagen: {_fehlerzeile(lauf.stderr)}"
    try:
        ergebnis = json.loads(lauf.stdout)
    except json.JSONDecodeError:
        return None, "Elliott-Zählung lieferte kein gültiges JSON"
    hinweise = []
    if stunden is None:
        hinweise.append("Ohne Stundenkerzen nur die große Welle")
    fehler = ergebnis.pop("fehler", None)
    if fehler:
        hinweise.append(f"Box-Chancen nicht berechnet: {fehler}")
    return ergebnis, "; ".join(hinweise) or None
