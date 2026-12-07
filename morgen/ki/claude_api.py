"""Weg B: Anthropic-API mit eigenem Schlüssel (ANTHROPIC_API_KEY). Kostet je Aufruf; die Kosten stehen im Lauf."""
from __future__ import annotations

import json

from morgen.ki.schema import Antwort, KiFehler

MAX_TOKENS = 16000  #: Platz für Denken und Antwort; darunter braucht die API kein Streaming
SCHLUESSEL_FEHLER = "API-Schlüssel ungültig"


def _fehlertext(fehler: Exception) -> str:
    status = getattr(fehler, "status_code", None)
    if status == 401 or type(fehler).__name__ == "AuthenticationError":
        return SCHLUESSEL_FEHLER
    return f"Anthropic-API: {type(fehler).__name__}" + (f" (HTTP {status})" if status else "")


class ApiAufruf:
    weg = "api"

    def __init__(self, modell: str, effort: str, preise: dict[str, float], client=None):
        if client is None:
            import anthropic  # nur auf diesem Weg nötig
            client = anthropic.Anthropic()
        self.modell, self.effort, self._preise, self._client = modell, effort, preise, client
        self._kennung: str | None = None

    def _modellkennung(self) -> str:
        """Ein Alias ohne Bindestrich („opus“) wird zum neuesten passenden Modell; die API listet die neuesten zuerst."""
        if "-" in self.modell:
            return self.modell
        if self._kennung is None:
            try:
                passend = [m.id for m in self._client.models.list() if self.modell in m.id]
            except Exception as fehler:
                raise KiFehler(_fehlertext(fehler)) from None
            if not passend:
                raise KiFehler(f"Kein Modell zum Alias {self.modell!r} gefunden")
            self._kennung = passend[0]
        return self._kennung

    def frage(self, system: str, eingabe: str, schema: dict) -> Antwort:
        modell = self._modellkennung()
        try:
            antwort = self._client.messages.create(
                model=modell, max_tokens=MAX_TOKENS, system=system,
                messages=[{"role": "user", "content": eingabe}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}})
        except Exception as fehler:
            raise KiFehler(_fehlertext(fehler)) from None
        if antwort.stop_reason == "refusal":
            raise KiFehler("Claude hat die Antwort abgelehnt")
        if antwort.stop_reason == "max_tokens":
            raise KiFehler("Antwort abgeschnitten (max_tokens erreicht)")
        text = next((b.text for b in antwort.content if getattr(b, "type", None) == "text"), None)
        try:
            daten = json.loads(text)
        except (TypeError, ValueError):
            raise KiFehler("Antwort ist kein JSON") from None
        return Antwort(daten, getattr(antwort, "model", modell), self._kosten(antwort.usage))

    def _kosten(self, usage) -> float:
        mengen = {"eingabe": usage.input_tokens, "ausgabe": usage.output_tokens,
                  "cache_lesen": getattr(usage, "cache_read_input_tokens", 0) or 0,
                  "cache_schreiben": getattr(usage, "cache_creation_input_tokens", 0) or 0}
        return sum(mengen[art] * self._preise[art] for art in mengen) / 1e6
