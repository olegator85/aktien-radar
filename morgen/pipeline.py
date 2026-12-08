"""Pipeline der Morgenanalyse: Start, Daten laden, Rechnen, KI-Auswertung, Speichern.

Jeder Schritt arbeitet im Arbeitsordner des Laufs (`lauf.json`, `daten.json`, CSVs, `kern.json`, `ki.json`).
Daten laden pflegt dazu den Kurs-Cache im Daten-Repo, Speichern legt dort Laufdatei, `aktuell.json` und
Historie ab. In der GitHub Action laufen die Schritte einzeln (`python -m morgen schritt …`), lokal mit
`fuehre_lauf_aus` am Stück; beides liefert dasselbe Ergebnis.

Schlüssel stehen nur in den Objekten der Umgebung, nie in einer Datei. Unerwartete Ausnahmen landen nur mit
ihrem Typ in der Laufdatei, nie mit ihrem Text (er könnte eine Adresse mit Schlüssel enthalten).
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from morgen import speicher
from morgen.config import STANDARD_KONFIG, Aktie, Konfig, lade_konfig
from morgen.daten.cache import aktualisiere
from morgen.daten.finnhub import Finnhub, ki_eingaben
from morgen.daten.kalender import (BERLIN, NEW_YORK, Kalender, abgeschlossen_bis, lade_kalender, us_markt_offen,
                                   vorlaeufige_kerze)
from morgen.daten.twelvedata import DatenFehler, QuellenFehler, TwelveData, pruefe_stunden
from morgen.kern.bars import Bar, ist_iso_datum
from morgen.kern.ergebnis import kanonisch, kern
from morgen.kerzen_csv import lies_csv, schreibe_csv, zuschneiden
from morgen.ki.bewertung import bewerte
from morgen.ki.claude_api import SCHLUESSEL_FEHLER, ApiAufruf
from morgen.ki.claude_code import ABO_FEHLER, ClaudeCodeAufruf
from morgen.ki.schema import KiFehler
from morgen.sperre import pruefe_start

SCHEMA_NAME = "wellen-radar/lauf@1"
AUSLOESER = ("auto", "manuell")
KI_WEGE = ("abo", "api", "aus")
SCHRITTE = ("daten", "rechnen", "ki", "speichern")
#: Nach einem dieser Fehler fragt der Lauf die KI für keine weitere Aktie
ANMELDEFEHLER = frozenset({ABO_FEHLER, SCHLUESSEL_FEHLER})
KEIN_TD_SCHLUESSEL = "Kein Twelve-Data-Schlüssel: Secret TWELVEDATA_KEY fehlt"
FX_DATEI = "fx_USD_EUR.json"
MODELL_MUSTER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-\[\]]{0,63}")  # Alias (sonnet) oder Kennung
MAX_ANFRAGE = 200
WURZEL = Path(__file__).resolve().parent.parent
_ARBEITSDATEIEN = ("lauf.json", "daten.json", "kern.json", "ki.json")


class KeinLauf(Exception):
    """Im Arbeitsordner wurde kein Lauf gestartet."""


@dataclass
class Umgebung:
    """Alles, was ein Lauf von außen braucht. `kurse` ist None ohne Twelve-Data-Schlüssel, `ki` None ohne KI;
    `ki_hinweis` sagt dann, warum."""

    daten: Path
    konfig: Konfig
    kalender: Kalender
    kurse: object | None
    news: object
    ki: object | None
    code: str = ""
    ki_hinweis: str | None = None


def _code() -> str:
    """Git-Commit des App-Codes (des Repos, in dem dieses Paket liegt); leer, wenn er sich nicht ermitteln lässt.

    Nicht GITHUB_SHA: In der Action des Daten-Repos ist das der Commit des Daten-Repos.
    """
    try:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel", "HEAD"], cwd=WURZEL, capture_output=True,
                           text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    zeilen = r.stdout.splitlines()
    if r.returncode or len(zeilen) != 2 or Path(zeilen[0]).resolve() != WURZEL:
        return ""
    return zeilen[1] if re.fullmatch(r"[0-9a-f]{40}", zeilen[1]) else ""


def umgebung_aus(daten: Path, env: Mapping[str, str]) -> Umgebung:
    """Umgebung aus Umgebungsvariablen: TWELVEDATA_KEY, FINNHUB_KEY, KI_WEG (abo, api, aus) und KI_MODELL.

    Ohne KI_WEG gilt abo, wenn CLAUDE_CODE_OAUTH_TOKEN gesetzt ist, sonst api mit ANTHROPIC_API_KEY, sonst aus.
    KI_MODELL ersetzt das Modell der Konfiguration (z. B. sonnet, wenn das Abo Opus in Claude Code nicht enthält).
    Werte werden ohne umgebenden Leerraum gelesen: beim Einfügen eines Secrets rutscht leicht ein Zeilenumbruch mit.
    """
    def wert(name: str) -> str:
        return (env.get(name) or "").strip()

    k = lade_konfig(STANDARD_KONFIG)
    modell = wert("KI_MODELL")
    if modell:
        if not MODELL_MUSTER.fullmatch(modell):
            raise ValueError(f"KI_MODELL muss ein Modellname wie sonnet oder opus sein, nicht {modell!r}")
        k = replace(k, ki=replace(k.ki, modell=modell))
    gewaehlt = wert("KI_WEG").lower()
    if gewaehlt and gewaehlt not in KI_WEGE:
        raise ValueError(f"KI_WEG muss abo, api oder aus sein, nicht {gewaehlt!r}")
    weg = gewaehlt or ("abo" if wert("CLAUDE_CODE_OAUTH_TOKEN") else "api" if wert("ANTHROPIC_API_KEY") else "aus")
    ki, hinweis = None, None
    if weg == "abo":
        ki = ClaudeCodeAufruf(k.ki.modell, k.ki.effort)
    elif weg == "api" and not wert("ANTHROPIC_API_KEY"):
        hinweis = "KI_WEG=api, aber das Secret ANTHROPIC_API_KEY fehlt"
    elif weg == "api":
        try:
            import anthropic
        except ImportError:
            hinweis = "KI über die API nicht möglich: Paket anthropic fehlt (pip install -e '.[ki]')"
        else:
            ki = ApiAufruf(k.ki.modell, k.ki.effort, k.ki.preise_usd_je_mio_token,
                           client=anthropic.Anthropic(api_key=wert("ANTHROPIC_API_KEY")))
    elif gewaehlt:
        hinweis = "KI-Auswertung ausgeschaltet (KI_WEG=aus)"
    else:
        hinweis = "Keine KI-Anmeldung: weder CLAUDE_CODE_OAUTH_TOKEN noch ANTHROPIC_API_KEY ist gesetzt"
    td = wert("TWELVEDATA_KEY")
    return Umgebung(Path(daten), k, lade_kalender(), TwelveData(td) if td else None,
                    Finnhub(wert("FINNHUB_KEY") or None), ki, _code(), hinweis)


# ---------- Arbeitsordner ----------

def _lies(ordner: Path, name: str):
    """Inhalt einer Arbeitsdatei; None, wenn es sie nicht gibt (der Schritt lief nicht bis zum Ende)."""
    pfad = Path(ordner) / name
    return json.loads(pfad.read_text(encoding="utf-8")) if pfad.is_file() else None


def _schreibe(ordner: Path, name: str, inhalt) -> None:
    (Path(ordner) / name).write_text(json.dumps(inhalt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _lauf(ordner: Path) -> dict:
    lauf = _lies(ordner, "lauf.json")
    if lauf is None:
        raise KeinLauf(f"Kein gestarteter Lauf in {ordner}: zuerst `schritt start` ausführen")
    return lauf


def _fertig(ordner: Path, lauf: dict, name: str, status: str, start: float) -> None:
    """Vermerkt den Schritt in lauf.json; das ist seine letzte Handlung."""
    lauf["schritte"] = [s for s in lauf["schritte"] if s["name"] != name] + \
        [{"name": name, "status": status, "sekunden": round(time.monotonic() - start, 1)}]
    _schreibe(ordner, "lauf.json", lauf)


def _status(mit_ergebnis: int, gesamt: int) -> str:
    return "ok" if mit_ergebnis == gesamt else "teilweise" if mit_ergebnis else "fehler"


def _utc_text(jetzt: datetime) -> str:
    if jetzt.tzinfo is None:
        raise ValueError("Zeitpunkt ohne Zeitzone")
    return jetzt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bereinigt(anfrage: str) -> str:
    """Kennung aus dem Knopf: eine Zeile ohne Steuerzeichen, höchstens MAX_ANFRAGE Zeichen."""
    text = " ".join(str(anfrage or "").split())
    return "".join(z for z in text if z.isprintable())[:MAX_ANFRAGE]


# ---------- Schritte ----------

def starte(ordner: Path, u: Umgebung, ausloeser: str, symbole: list[str], jetzt: datetime,
           anfrage: str = "") -> str | None:
    """Legt `ordner/lauf.json` an; gibt den Ablehnungsgrund zurück, None heißt: Der Lauf darf starten.

    Alte Arbeitsdateien im Ordner werden vorher gelöscht, damit kein Schritt Reste eines früheren Laufs liest.
    Abgelehnt wird nach `sperre.pruefe_start` (heute schon gelaufen, Abklingzeit).
    """
    zeit = _utc_text(jetzt)
    if ausloeser not in AUSLOESER:
        raise ValueError(f"Auslöser muss auto oder manuell sein, nicht {ausloeser!r}")
    watchlist = [a.symbol for a in u.konfig.watchlist]
    fremd = [s for s in symbole if s not in watchlist]
    if fremd or not symbole:
        raise ValueError(f"Nicht in der Watchlist: {', '.join(fremd)}" if fremd else "Keine Aktie gewählt")
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    for name in [*_ARBEITSDATEIEN, *(f"{s}_{art}.csv" for s in watchlist for art in ("1d", "1h"))]:
        (ordner / name).unlink(missing_ok=True)
    gewaehlt = [s for s in watchlist if s in symbole]
    grund = pruefe_start(ausloeser, gewaehlt, speicher.lies_aktuell(u.daten)[0], jetzt, u.konfig)
    if grund is not None:
        return grund  # ohne lauf.json: kein weiterer Schritt arbeitet in diesem Ordner
    kennung = speicher.freie_id(u.daten, f"{jetzt.astimezone(BERLIN):%Y-%m-%d_%H%M}_{ausloeser}")
    _schreibe(ordner, "lauf.json", {
        "id": kennung, "zeit": zeit, "ausloeser": ausloeser, "anfrage": _bereinigt(anfrage),
        "symbole": gewaehlt, "code": u.code, "status": "laeuft",
        "schritte": [], "fehler": {}, "hinweise": []})
    return None


def _gemerkter_wechselkurs(pfad: Path) -> dict | None:
    try:
        fx = json.loads(pfad.read_text(encoding="utf-8"))
        kurs, datum = fx["usd_eur"], fx["datum"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(kurs, bool) or not isinstance(kurs, (int, float)) or not math.isfinite(kurs) or kurs <= 0 \
            or not ist_iso_datum(datum):
        return None
    return {"usd_eur": float(kurs), "datum": datum}


def _wechselkurs(kurse, cache: Path, hinweise: list[str]) -> tuple[dict | None, str]:
    """(Wechselkurs, Fehlertext): neu von Twelve Data und gemerkt; fällt der Abruf aus, der gemerkte Wert."""
    pfad = cache / FX_DATEI
    try:
        kurs, datum = kurse.wechselkurs("USD/EUR")
    except (QuellenFehler, DatenFehler) as fehler:
        gemerkt = _gemerkter_wechselkurs(pfad)
        if gemerkt is None:
            return None, f"Kein Wechselkurs USD/EUR: {fehler}"
        hinweise.append(f"Wechselkurs USD/EUR nicht abrufbar ({fehler}): gemerkter Wert vom {gemerkt['datum']}")
        return gemerkt, ""
    fx = {"usd_eur": kurs, "datum": datum}
    speicher.schreibe_atomar(pfad, (json.dumps(fx) + "\n").encode("utf-8"))
    return fx, ""


def _kerzen(aktie: Aktie, u: Umgebung, cache: Path, jetzt: datetime,
            hinweise: list[str]) -> tuple[list[Bar], list[Bar] | None]:
    """Tageskerzen (Cache plus Nachladen, bei offenem Markt mit vorläufiger Kerze) und Stundenkerzen."""
    s, kal, jahre = aktie.symbol, u.kalender, u.konfig.historie_jahre_max
    tage, warnungen = aktualisiere(aktie, cache, u.kurse, abgeschlossen_bis(jetzt, kal), jahre)
    hinweise.extend(f"{s}: {w}" for w in warnungen)
    if us_markt_offen(jetzt, kal):
        try:
            kurs = u.kurse.kurs(s)
        except DatenFehler as fehler:
            hinweise.append(f"{s}: kein aktueller Kurs, gerechnet bis {tage[-1].datum} ({fehler})")
        else:
            kerze = vorlaeufige_kerze(kurs, jetzt, kal)
            if kerze is None:
                hinweise.append(f"{s}: kein Kurs von heute (Stand {kurs.datum}), gerechnet bis {tage[-1].datum}")
            elif kerze.datum > tage[-1].datum:
                tage = [*tage, kerze]
    try:
        stunden = u.kurse.stundenkerzen(s)
    except DatenFehler as fehler:
        hinweise.append(f"{s}: keine Stundenkerzen ({fehler})")
        return tage, None
    grund = pruefe_stunden(stunden)
    if grund:
        hinweise.append(f"{s}: Stundenkerzen verworfen: {grund}")
        return tage, None
    stunden = zuschneiden(stunden, aktie.ab_datum, jahre)
    if stunden:
        schreibe_csv(cache / f"{s}_1h.csv", stunden)
    return tage, stunden or None


def lade_daten(ordner: Path, u: Umgebung, jetzt: datetime) -> None:
    """Kerzen, Wechselkurs und KI-Eingaben je Aktie. Ein Datenfehler trifft nur seine Aktie; ein Ausfall der
    Quelle (oder ein fehlender Schlüssel) alle Aktien, die noch nicht geladen sind."""
    start, ordner = time.monotonic(), Path(ordner)
    lauf = _lauf(ordner)
    hinweise, fehler, kal = lauf["hinweise"], lauf["fehler"], u.kalender
    if jetzt.astimezone(NEW_YORK).date().isoformat() > kal.gepflegt_bis:
        hinweise.append(f"Börsenkalender nur bis {kal.gepflegt_bis} gepflegt: Feiertage danach fehlen "
                        "(config/boersenfeiertage.json ergänzen)")
    watchlist = {a.symbol: a for a in u.konfig.watchlist}
    cache = Path(u.daten) / "cache"
    fx, geladen = None, {}
    if u.kurse is None:
        fehler.update({s: KEIN_TD_SCHLUESSEL for s in lauf["symbole"]})
    else:
        fx, grund = _wechselkurs(u.kurse, cache, hinweise)
        quelle_weg = None if fx is not None else grund
        for s in lauf["symbole"]:
            if quelle_weg is not None:
                fehler[s] = quelle_weg
                continue
            try:
                tage, stunden = _kerzen(watchlist[s], u, cache, jetzt, hinweise)
            except QuellenFehler as f:
                quelle_weg = fehler[s] = str(f)
                continue
            except (DatenFehler, ValueError) as f:
                fehler[s] = str(f)
                continue
            schreibe_csv(ordner / f"{s}_1d.csv", tage)
            if stunden:
                schreibe_csv(ordner / f"{s}_1h.csv", stunden)
            geladen[s] = {"stunden": stunden is not None}
    heute = jetzt.astimezone(BERLIN).date().isoformat()
    _schreibe(ordner, "daten.json", {"fx": fx, "aktien": geladen,
                                     "ki_eingaben": {s: ki_eingaben(u.news, s, heute) for s in geladen}})
    _fertig(ordner, lauf, "daten", _status(len(geladen), len(lauf["symbole"])), start)


def rechne(ordner: Path, u: Umgebung) -> None:
    """Rechenkern über alle Aktien mit Daten; ohne eine einzige ist der Block „kern“ null."""
    start, ordner = time.monotonic(), Path(ordner)
    lauf = _lauf(ordner)
    daten = _lies(ordner, "daten.json") or {}
    aktien = daten.get("aktien") or {}
    if not aktien:
        _schreibe(ordner, "kern.json", None)
        _fertig(ordner, lauf, "rechnen", "uebersprungen", start)
        return
    eingaben = {s: (lies_csv(ordner / f"{s}_1d.csv"), lies_csv(ordner / f"{s}_1h.csv") if info["stunden"] else None)
                for s, info in aktien.items()}
    ergebnis = kern(eingaben, daten["fx"]["usd_eur"], daten["fx"]["datum"], u.konfig)
    (ordner / "kern.json").write_bytes(kanonisch(ergebnis) + b"\n")
    for s, a in ergebnis["aktien"].items():
        if "fehler" in a:
            lauf["fehler"][s] = a["fehler"]
    _fertig(ordner, lauf, "rechnen",
            _status(sum("fehler" not in a for a in ergebnis["aktien"].values()), len(aktien)), start)


def _mit_ergebnis(lauf: dict, kern_block: dict | None) -> list[str]:
    aktien = (kern_block or {}).get("aktien") or {}
    return [s for s in lauf["symbole"] if s in aktien and "fehler" not in aktien[s]]


def bewerte_ki(ordner: Path, u: Umgebung) -> None:
    """KI-Einordnung je Aktie mit Ergebnis. Nach dem ersten Anmeldefehler wird die KI nicht mehr gefragt."""
    start, ordner = time.monotonic(), Path(ordner)
    lauf = _lauf(ordner)
    kern_block = _lies(ordner, "kern.json")
    symbole = _mit_ergebnis(lauf, kern_block)
    if not symbole:
        _schreibe(ordner, "ki.json", None)
        _fertig(ordner, lauf, "ki", "uebersprungen", start)
        return
    k = u.konfig
    block = {"weg": getattr(u.ki, "weg", "aus"), "modell": None, "prompt_version": k.ki.prompt_version,
             "kosten_usd": None, "aktien": {}, "hinweis": None}
    if u.ki is None:
        block["hinweis"] = u.ki_hinweis or "KI-Auswertung ausgeschaltet"
        _schreibe(ordner, "ki.json", block)
        _fertig(ordner, lauf, "ki", "uebersprungen", start)
        return
    eingaben = (_lies(ordner, "daten.json") or {}).get("ki_eingaben") or {}
    anmeldung = None
    for s in symbole:
        if anmeldung is not None:
            block["aktien"][s] = {"fehler": anmeldung}
            continue
        try:
            block["aktien"][s] = bewerte(s, kern_block["aktien"][s],
                                         eingaben.get(s) or {"news": [], "termine": [], "hinweise": []},
                                         k, u.ki, Path(u.daten) / "ki_cache")
        except KiFehler as f:
            block["aktien"][s] = {"fehler": str(f)}
            if str(f) in ANMELDEFEHLER:
                anmeldung = str(f)
    gut = [e for e in block["aktien"].values() if "fehler" not in e]
    block["modell"] = ", ".join(sorted({e["modell"] for e in gut if e["modell"]})) or None
    kosten = [e["kosten_usd"] for e in gut if e["kosten_usd"] is not None]
    block["kosten_usd"] = sum(kosten) if kosten else None
    _schreibe(ordner, "ki.json", block)
    _fertig(ordner, lauf, "ki", _status(len(gut), len(symbole)), start)


def speichere(ordner: Path, u: Umgebung) -> dict:
    """Laufdatei, aktuell.json und Historie ins Daten-Repo; gibt die Laufdatei zurück.

    Status: fehler, wenn keine Aktie ein Ergebnis hat; teilweise, wenn eine Aktie, die KI oder die
    Elliott-Zählung fehlt; sonst ok. Ein Schritt ohne Vermerk in lauf.json gilt als abgebrochen.
    """
    start, ordner = time.monotonic(), Path(ordner)
    lauf = _lauf(ordner)
    erledigt = {s["name"] for s in lauf["schritte"]}
    abgebrochen = [n for n in SCHRITTE[:3] if n not in erledigt]
    lauf["schritte"] += [{"name": n, "status": "abgebrochen", "sekunden": None} for n in abgebrochen]
    daten = (_lies(ordner, "daten.json") if "daten" in erledigt else None) or {}
    kern_block = _lies(ordner, "kern.json") if "rechnen" in erledigt else None
    ki_block = _lies(ordner, "ki.json") if "ki" in erledigt else None
    symbole = _mit_ergebnis(lauf, kern_block)
    for s in lauf["symbole"]:
        if s not in symbole and s not in lauf["fehler"]:
            lauf["fehler"][s] = f"Kein Ergebnis: Schritt {abgebrochen[0]} abgebrochen" if abgebrochen else "Kein Ergebnis"
    ki_aktien = (ki_block or {}).get("aktien") or {}
    ohne_ki = [s for s in symbole if "fehler" in ki_aktien.get(s, {"fehler": None})]
    ohne_elliott = [s for s in symbole if kern_block["aktien"][s]["elliott"] is None]
    if ohne_elliott:
        lauf["hinweise"].append(f"Ohne Elliott-Zählung: {', '.join(ohne_elliott)}")
    if ohne_ki:
        lauf["hinweise"].append(f"Ohne KI-Einordnung: {', '.join(ohne_ki)}")
    if not symbole:
        lauf["status"] = "fehler"
    elif len(symbole) < len(lauf["symbole"]) or ohne_ki or ohne_elliott:
        lauf["status"] = "teilweise"
    else:
        lauf["status"] = "ok"
    aktuell, hinweis = speicher.lies_aktuell(u.daten)
    if hinweis:
        lauf["hinweise"].append(hinweis)
    lauf["id"] = speicher.freie_id(u.daten, lauf["id"])
    lauf["schritte"] = sorted(lauf["schritte"] + [{"name": "speichern", "status": "ok",
                                                   "sekunden": round(time.monotonic() - start, 1)}],
                              key=lambda s: SCHRITTE.index(s["name"]))
    datei = json.loads(kanonisch({"schema": SCHEMA_NAME, "lauf": lauf, "kern": kern_block,
                                  "ki_eingaben": daten.get("ki_eingaben") or {}, "ki": ki_block}))
    speicher.lege_ab(u.daten, datei, aktuell, u.konfig)
    _schreibe(ordner, "lauf.json", lauf)
    return datei


# ---------- Am Stück ----------

def _vermerke_abbruch(ordner: Path, name: str, fehler: Exception) -> None:
    lauf = _lauf(ordner)
    lauf["hinweise"].append(f"Schritt {name} abgebrochen ({type(fehler).__name__}); "
                            "Einzelheiten stehen im Protokoll des Laufs")
    _schreibe(ordner, "lauf.json", lauf)


def lauf_am_stueck(ordner: Path, u: Umgebung, ausloeser: str, symbole: list[str], jetzt: datetime,
                   anfrage: str = "") -> tuple[str | None, dict | None]:
    """(Ablehnungsgrund, Laufdatei). Bricht ein Schritt unerwartet ab, laufen die übrigen trotzdem, der Lauf wird
    gespeichert und die erste Ausnahme danach weitergereicht."""
    grund = starte(ordner, u, ausloeser, symbole, jetzt, anfrage)
    if grund is not None:
        return grund, None
    abbruch = None
    for name, schritt in (("daten", lambda: lade_daten(ordner, u, jetzt)), ("rechnen", lambda: rechne(ordner, u)),
                          ("ki", lambda: bewerte_ki(ordner, u))):
        try:
            schritt()
        except Exception as fehler:  # noqa: BLE001 – vermerken, speichern, dann weiterreichen
            abbruch = abbruch or fehler
            _vermerke_abbruch(ordner, name, fehler)
    datei = speichere(ordner, u)
    if abbruch is not None:
        raise abbruch
    return None, datei


def fuehre_lauf_aus(ausloeser: str, symbole: list[str], jetzt: datetime, u: Umgebung,
                    anfrage: str = "") -> dict | None:
    """Alle Schritte in einem temporären Arbeitsordner; gibt die Laufdatei zurück, None, wenn abgelehnt."""
    with tempfile.TemporaryDirectory(prefix="morgenlauf-") as tmp:
        grund, datei = lauf_am_stueck(Path(tmp), u, ausloeser, symbole, jetzt, anfrage)
    return None if grund is not None else datei
