"""Ablage im Daten-Repo: Laufdatei, `aktuell.json` und die Historie der Empfehlungen.

- Die Laufdatei liegt unter `laeufe/JJJJ/MM/<id>.json` (kanonisches JSON, wie der Block „kern“).
- `aktuell.json` zeigt je Aktie auf ihren letzten erfolgreichen Lauf. Ein Fehlversuch ändert diesen Stand nie,
  er steht daneben als `letzter_versuch`, bis die Aktie wieder ein Ergebnis hat.
- `historie/empfehlungen.jsonl` bekommt je Aktie mit Ergebnis eine Zeile, Aktien ohne Ergebnis keine.
- `bilanz.json` wird nach jedem Lauf aus der Historie und dem Kurs-Cache neu berechnet.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from morgen.bilanz import bilanz
from morgen.config import Konfig
from morgen.daten.cache import cache_pfad
from morgen.kern.ergebnis import kanonisch
from morgen.kerzen_csv import lies_csv

AKTUELL_SCHEMA = "wellen-radar/aktuell@1"
HISTORIE = Path("historie") / "empfehlungen.jsonl"
#: Felder je Aktie in aktuell.json, solange sie noch keinen erfolgreichen Lauf hatte
LEERE_AKTIE = {"lauf": None, "datei": None, "zeit": None, "ausloeser": None, "status": None, "datum": None,
               "vorlaeufig": None, "ampel": None, "ki_sicht": None, "morgenlauf": None}


def laufdatei_relativ(lauf_id: str) -> str:
    """Pfad der Laufdatei im Daten-Repo; Jahr und Monat stammen aus der Kennung (Berliner Zeit)."""
    return f"laeufe/{lauf_id[:4]}/{lauf_id[5:7]}/{lauf_id}.json"


def freie_id(daten: Path, kennung: str) -> str:
    """Die Kennung, oder mit _2, _3 …, wenn es die Laufdatei schon gibt."""
    basis = re.sub(r"_\d+$", "", kennung)
    kandidat, n = basis, 1
    while (Path(daten) / laufdatei_relativ(kandidat)).exists():
        n += 1
        kandidat = f"{basis}_{n}"
    return kandidat


def schreibe_atomar(pfad: Path, inhalt: bytes) -> None:
    """Erst in eine Nebendatei, dann umbenennen: ein Abbruch hinterlässt nie eine halbe Datei."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    neu = pfad.with_name(pfad.name + ".neu")
    neu.write_bytes(inhalt)
    os.replace(neu, pfad)


def lies_aktuell(daten: Path) -> tuple[dict, str | None]:
    """(Inhalt von aktuell.json, Hinweis). Fehlt die Datei oder ist sie unlesbar, beginnt ein leerer Stand."""
    leer = {"schema": AKTUELL_SCHEMA, "letzter_lauf": None, "letzter_voller_lauf": None, "aktien": {}}
    pfad = Path(daten) / "aktuell.json"
    if not pfad.exists():
        return leer, None
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
        if not isinstance(roh, dict) or not isinstance(roh.get("aktien"), dict):
            raise ValueError("kein Objekt mit „aktien“")
    except (OSError, ValueError):
        return leer, "aktuell.json war unlesbar und wurde neu angelegt (der Stand vor diesem Lauf fehlt dort)"
    return {**leer, **roh}, None


def ergebnisse(datei: dict, k: Konfig) -> dict[str, dict]:
    """Kurzfassung je Aktie mit Ergebnis, in der Reihenfolge des Laufs: Kurs, Ampel, Häufigkeiten am Ampel-Horizont, KI-Sicht."""
    aktien = (datei.get("kern") or {}).get("aktien") or {}
    ki = (datei.get("ki") or {}).get("aktien") or {}
    aus = {}
    for symbol in datei["lauf"]["symbole"]:
        a = aktien.get(symbol)
        if a is None or "fehler" in a:
            continue
        w = next((x for x in a["wahrscheinlichkeiten"] if x["horizont"] == k.ampel.horizont), {})
        bewertung = (ki.get(symbol) or {}).get("bewertung") or {}
        aus[symbol] = {"datum": a["kurs"]["datum"], "vorlaeufig": a["kurs"]["vorlaeufig"],
                       "kurs_usd": a["kurs"]["usd"], "kurs_eur": a["kurs"]["eur"], "ampel": a["ampel"]["farbe"],
                       "horizont": k.ampel.horizont, "p_auf": w.get("p_auf"), "p_ab": w.get("p_ab"), "n": w.get("n"),
                       "ki_sicht": bewertung.get("ki_sicht")}
    return aus


def neuer_stand(aktuell: dict, datei: dict, je_aktie: dict[str, dict], watchlist: list[str]) -> dict:
    """aktuell.json nach diesem Lauf. Nur Aktien des Laufs ändern sich; ohne Ergebnis nur ihr `letzter_versuch`."""
    lauf = datei["lauf"]
    kopf = {"lauf": lauf["id"], "datei": laufdatei_relativ(lauf["id"]), "zeit": lauf["zeit"],
            "ausloeser": lauf["ausloeser"]}
    stand = {**aktuell, "aktien": {s: dict(v) for s, v in aktuell["aktien"].items()}}
    stand["letzter_lauf"] = {**kopf, "status": lauf["status"], "symbole": lauf["symbole"]}
    if lauf["status"] == "ok" and set(watchlist) <= set(lauf["symbole"]):
        stand["letzter_voller_lauf"] = kopf
    for symbol in lauf["symbole"]:
        eintrag = {**LEERE_AKTIE, **stand["aktien"].get(symbol, {})}
        e = je_aktie.get(symbol)
        if e is None:
            eintrag["letzter_versuch"] = {**kopf, "fehler": lauf["fehler"].get(symbol) or "Kein Ergebnis"}
        else:
            eintrag.update(kopf, status=lauf["status"], datum=e["datum"], vorlaeufig=e["vorlaeufig"],
                           ampel=e["ampel"], ki_sicht=e["ki_sicht"])
            if lauf["ausloeser"] == "auto":
                eintrag["morgenlauf"] = {"lauf": lauf["id"], "zeit": lauf["zeit"], "datum": e["datum"],
                                         "ampel": e["ampel"], "ki_sicht": e["ki_sicht"]}
            eintrag.pop("letzter_versuch", None)
        stand["aktien"][symbol] = eintrag
    return stand


def lies_historie(daten: Path) -> list[dict]:
    """Alle Empfehlungen aus historie/empfehlungen.jsonl; unlesbare Zeilen fallen weg."""
    pfad = Path(daten) / HISTORIE
    if not pfad.exists():
        return []
    zeilen = []
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(zeile)
        except ValueError:
            continue
        if isinstance(e, dict):
            zeilen.append(e)
    return zeilen


def _kurse_aus_cache(daten: Path, symbole: set[str]) -> dict:
    kurse = {}
    for symbol in sorted(s for s in symbole if isinstance(s, str)):
        pfad = cache_pfad(Path(daten) / "cache", symbol)
        try:
            kurse[symbol] = lies_csv(pfad) if pfad.exists() else []
        except (OSError, ValueError):
            kurse[symbol] = []
    return kurse


def schreibe_bilanz(daten: Path, k: Konfig) -> None:
    historie = lies_historie(daten)
    b = bilanz(historie, _kurse_aus_cache(daten, {e.get("symbol") for e in historie}), k)
    schreibe_atomar(Path(daten) / "bilanz.json",
                    (json.dumps(json.loads(kanonisch(b)), ensure_ascii=False, indent=1, sort_keys=True) + "\n")
                    .encode("utf-8"))


def lege_ab(daten: Path, datei: dict, aktuell: dict, k: Konfig) -> None:
    """Laufdatei, Historie, Bilanz, dann aktuell.json: aktuell.json zeigt so nie auf eine Datei, die es noch nicht gibt."""
    daten = Path(daten)
    lauf = datei["lauf"]
    schreibe_atomar(daten / laufdatei_relativ(lauf["id"]), kanonisch(datei) + b"\n")
    je_aktie = ergebnisse(datei, k)
    if je_aktie:
        (daten / HISTORIE).parent.mkdir(parents=True, exist_ok=True)
        with open(daten / HISTORIE, "ab") as f:
            for symbol, e in je_aktie.items():
                f.write(kanonisch({"lauf": lauf["id"], "zeit": lauf["zeit"], "ausloeser": lauf["ausloeser"],
                                   "symbol": symbol, **e}) + b"\n")
    schreibe_bilanz(daten, k)
    stand = neuer_stand(aktuell, datei, je_aktie, [a.symbol for a in k.watchlist])
    schreibe_atomar(daten / "aktuell.json",
                    (json.dumps(stand, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"))
