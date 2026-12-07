"""Antwortformat der KI-Einordnung (geprüft mit Pydantic) und die gemeinsamen Typen der KI-Schicht."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NewsBewertung(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titel: str = Field(description="Titel der Meldung, wie in der Eingabe")
    relevanz: Literal["hoch", "mittel", "gering"] = Field(description="Bedeutung für den Kurs in den nächsten Wochen")
    begruendung: str = Field(description="Warum diese Relevanz, höchstens zwei Sätze")


class KiBewertung(BaseModel):
    """Die Einordnung einer Aktie; immer dieselben Felder, damit das Dashboard sie gleich darstellt."""

    model_config = ConfigDict(extra="forbid")

    kernaussage: str = Field(description="Das Wichtigste in einem bis zwei Sätzen")
    ampel_kommentar: str = Field(description="Was die Ampel des Rechenkerns bedeutet und worauf sie beruht")
    elliott: str = Field(description="Einordnung der Wellenzählung, oder dass sie fehlt oder unsicher ist")
    news: list[NewsBewertung] = Field(description="Jede Meldung aus der Eingabe mit Relevanz; leer ohne Meldungen")
    termine: list[str] = Field(description="Anstehende Termine mit Datum, z. B. Quartalszahlen")
    risiken: list[str] = Field(description="Die wichtigsten Risiken, je ein kurzer Satz")
    ki_sicht: Literal["zustimmung", "vorsicht", "widerspruch"] = Field(
        description="Stimmst du der Ampel zu, rätst du zur Vorsicht oder widersprichst du?")
    begruendung: str = Field(description="Begründung der ki_sicht, höchstens drei Sätze")


def ki_schema() -> dict:
    """JSON-Schema der Antwort für Claude Code (--json-schema) und die API (output_config.format)."""
    return KiBewertung.model_json_schema()


class KiFehler(Exception):
    """Die KI-Einordnung ist gescheitert; der Text erklärt, warum, und steht so in der Laufdatei."""


@dataclass(frozen=True)
class Antwort:
    """Rohe Antwort eines Aufrufers: das Objekt, das tatsächlich genutzte Modell und die Kosten (None beim Abo)."""

    daten: dict
    modell: str
    kosten_usd: float | None
