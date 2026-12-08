"""Weg A (E5): Claude Code im Druckmodus, angemeldet mit dem Claude-Abo über CLAUDE_CODE_OAUTH_TOKEN.

Ohne Werkzeuge, ohne API-Schlüssel in der Umgebung (sonst könnte Claude Code über die API abrechnen),
in einem leeren Arbeitsordner (keine fremde CLAUDE.md) und ohne MCP-Server. `--bare` ist tabu: es liest
die Abo-Anmeldung nie.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from morgen.ki.schema import Antwort, KiFehler

ABO_FEHLER = ("Abo-Anmeldung abgelaufen oder ungültig: bitte `claude setup-token` neu ausführen "
              "und das Secret CLAUDE_CODE_OAUTH_TOKEN ersetzen")
_ANMELDUNG = re.compile(r"/login|oauth|authenticat|unauthori[sz]ed|\b401\b|invalid api key|expired", re.IGNORECASE)
_API_VARIABLEN = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def _fehlertext(text: str) -> str:
    if _ANMELDUNG.search(text):
        return ABO_FEHLER
    return "Claude Code: " + " ".join(text.split())[:300]


class ClaudeCodeAufruf:
    weg = "abo"

    def __init__(self, modell: str, effort: str, starte=subprocess.run, zeitlimit: float = 600):
        self.modell, self.effort, self._starte, self._zeitlimit = modell, effort, starte, zeitlimit

    def argumente(self, system: str, schema: dict) -> list[str]:
        return ["claude", "-p", "--output-format", "json", "--json-schema", json.dumps(schema, ensure_ascii=False),
                "--model", self.modell, "--effort", self.effort, "--tools", "", "--system-prompt", system,
                "--no-session-persistence", "--strict-mcp-config"]

    def frage(self, system: str, eingabe: str, schema: dict) -> Antwort:
        umgebung = {k: v for k, v in os.environ.items() if k not in _API_VARIABLEN}
        if "CLAUDE_CODE_OAUTH_TOKEN" in umgebung:  # ohne einen beim Einfügen mitgerutschten Zeilenumbruch
            umgebung["CLAUDE_CODE_OAUTH_TOKEN"] = umgebung["CLAUDE_CODE_OAUTH_TOKEN"].strip()
        with tempfile.TemporaryDirectory(prefix="ki-") as leer:
            try:
                lauf = self._starte(self.argumente(system, schema), input=eingabe, capture_output=True, text=True,
                                    timeout=self._zeitlimit, cwd=leer, env=umgebung)
            except FileNotFoundError:
                raise KiFehler("Claude Code ist nicht installiert (npm install -g @anthropic-ai/claude-code)") from None
            except subprocess.TimeoutExpired:
                raise KiFehler(f"Claude Code: keine Antwort nach {self._zeitlimit:.0f} s") from None
        return self._auswerten(lauf.returncode, lauf.stdout or "", lauf.stderr or "")

    def _auswerten(self, code: int, stdout: str, stderr: str) -> Antwort:
        try:
            ergebnis = json.loads(stdout)
        except ValueError:
            ergebnis = None
        if not isinstance(ergebnis, dict):
            raise KiFehler(_fehlertext((stderr or stdout).strip() or f"Exit-Code {code}"))
        text = str(ergebnis.get("result") or "")
        if code != 0 or ergebnis.get("is_error") or ergebnis.get("subtype", "success") != "success":
            raise KiFehler(_fehlertext(f"{ergebnis.get('subtype') or 'Fehler'} (Exit-Code {code}): {text or stderr}"))
        daten = ergebnis.get("structured_output")
        if not isinstance(daten, dict):
            try:
                daten = json.loads(text)
            except ValueError:
                daten = None
        if not isinstance(daten, dict):
            raise KiFehler("Claude Code: Antwort ohne strukturiertes Ergebnis")
        modelle = ergebnis.get("modelUsage")
        modell = ", ".join(sorted(modelle)) if isinstance(modelle, dict) and modelle else self.modell
        return Antwort(daten, modell, None)
