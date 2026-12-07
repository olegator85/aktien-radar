"""KI-Einordnung einer Aktie mit Cache: gleiche Anfrage → gespeicherte Antwort, kein neuer Aufruf."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from morgen.config import Konfig
from morgen.kern.ergebnis import kanonisch
from morgen.ki.prompt import SYSTEM_PROMPT, eingabe_text
from morgen.ki.schema import KiBewertung, KiFehler, ki_schema
from morgen.ki.waechter import ungepruefte_zahlen


def cache_schluessel(k: Konfig, system: str, schema: dict, eingabe: str) -> str:
    """SHA-256 über alles, was die Antwort bestimmt: Prompt-Version, Modell, Effort, Systemprompt, Schema, Eingabe.

    Die Eingabe enthält den ganzen Kern-Block der Aktie (samt Elliott aus engine.js), nicht nur eingabe_hash.
    """
    return hashlib.sha256(kanonisch({"prompt_version": k.ki.prompt_version, "modell": k.ki.modell,
                                     "effort": k.ki.effort, "system": system, "schema": schema,
                                     "eingabe": eingabe})).hexdigest()


def _aus_cache(pfad: Path) -> dict | None:
    try:
        gespeichert = json.loads(pfad.read_text(encoding="utf-8"))
        return {"bewertung": KiBewertung.model_validate(gespeichert["bewertung"]).model_dump(),
                "modell": str(gespeichert.get("modell") or ""), "kosten_usd": gespeichert.get("kosten_usd")}
    except (OSError, ValueError, KeyError, TypeError, ValidationError):
        return None  # fehlt oder kaputt: neu fragen


def bewerte(symbol: str, aktie_kern: dict, ki_eingaben: dict, k: Konfig, aufrufer, cache_ordner: Path) -> dict:
    """Einordnung einer Aktie: {cache_treffer, bewertung, ungepruefte_zahlen, modell, kosten_usd}; wirft KiFehler."""
    eingabe, schema = eingabe_text(symbol, aktie_kern, ki_eingaben), ki_schema()
    pfad = Path(cache_ordner) / f"{cache_schluessel(k, SYSTEM_PROMPT, schema, eingabe)}.json"
    gespeichert = _aus_cache(pfad)
    if gespeichert is not None:
        treffer, bewertung, modell = True, gespeichert["bewertung"], gespeichert["modell"]
        kosten = None if gespeichert["kosten_usd"] is None else 0.0
    else:
        antwort = aufrufer.frage(SYSTEM_PROMPT, eingabe, schema)
        try:
            bewertung = KiBewertung.model_validate(antwort.daten).model_dump()
        except ValidationError as fehler:
            raise KiFehler(f"Antwort passt nicht zum Schema ({fehler.error_count()} Fehler)") from None
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(json.dumps({"bewertung": bewertung, "modell": antwort.modell, "kosten_usd": antwort.kosten_usd},
                                   ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        treffer, modell, kosten = False, antwort.modell, antwort.kosten_usd
    return {"cache_treffer": treffer, "bewertung": bewertung, "modell": modell, "kosten_usd": kosten,
            "ungepruefte_zahlen": ungepruefte_zahlen(bewertung, {"kern": aktie_kern, "ki_eingaben": ki_eingaben})}
