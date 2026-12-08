import json
import re
import shutil
import subprocess
import sys
import types
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import jsonschema
import pytest

import morgen.__main__ as kommandozeile
from hilfen import (CODE, JETZT, SYMBOLE, UTC, WURZEL, FalscheKi, FalscheKurse, falsche_kurse, marktdaten,
                    stunden_aus, td_json, falsche_umgebung)
from morgen.daten.finnhub import Finnhub
from morgen.daten.twelvedata import DatenFehler, Kurs, QuellenFehler, TwelveData
from morgen.kerzen_csv import lies_csv
from morgen.ki.schema import KiBewertung
from morgen.pipeline import fuehre_lauf_aus, umgebung_aus

SCHEMA = json.loads((WURZEL / "schema" / "lauf.schema.json").read_text(encoding="utf-8"))


def pruefe_schema(datei):
    jsonschema.validate(datei, SCHEMA)


def laufdatei(daten, lauf_id):
    return json.loads((daten / "laeufe" / lauf_id[:4] / lauf_id[5:7] / f"{lauf_id}.json").read_text(encoding="utf-8"))


def test_auto_und_manuell_gleicher_kern_hash(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse())
    auto = fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    manuell = fuehre_lauf_aus("manuell", SYMBOLE, JETZT + timedelta(minutes=30), u)
    assert auto["lauf"]["status"] == manuell["lauf"]["status"] == "ok"
    assert (auto["lauf"]["ausloeser"], manuell["lauf"]["ausloeser"]) == ("auto", "manuell")
    assert auto["kern"]["kern_hash"] == manuell["kern"]["kern_hash"]
    assert sorted(auto["kern"]["aktien"]) == sorted(SYMBOLE)
    # der zweite Lauf liest die KI-Antworten aus dem Cache
    assert u.ki.aufrufe == 3 and all(e["cache_treffer"] for e in manuell["ki"]["aktien"].values())


def test_einzelne_schritte_wie_ganzer_lauf(tmp_path, monkeypatch):
    ganz = fuehre_lauf_aus("manuell", SYMBOLE, JETZT, falsche_umgebung(tmp_path / "a", falsche_kurse()))
    u = falsche_umgebung(tmp_path / "b", falsche_kurse())
    monkeypatch.setattr(kommandozeile, "umgebung_aus", lambda daten, env: u)
    monkeypatch.setattr(kommandozeile, "jetzt", lambda: JETZT)
    ausgabe = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(ausgabe))
    ordner = tmp_path / "arbeit"
    for schritt in ("start", "daten", "rechnen", "ki", "speichern"):
        extra = ["--ausloeser", "manuell", "--symbole", "alle"] if schritt == "start" else []
        assert kommandozeile.main(["schritt", schritt, "--ordner", str(ordner), "--daten", str(tmp_path / "b"),
                                   *extra]) == 0
    assert "lauf=ja" in ausgabe.read_text(encoding="utf-8").splitlines()
    einzeln = laufdatei(tmp_path / "b", ganz["lauf"]["id"])
    assert einzeln["kern"]["kern_hash"] == ganz["kern"]["kern_hash"]
    assert einzeln["ki"] == ganz["ki"] and einzeln["ki_eingaben"] == ganz["ki_eingaben"]
    assert [s["name"] for s in einzeln["lauf"]["schritte"]] == ["daten", "rechnen", "ki", "speichern"]
    assert f"id={ganz['lauf']['id']}" in ausgabe.read_text(encoding="utf-8").splitlines()


def test_laufdatei_schema_gueltig(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse(fehler={"QBTS": DatenFehler("QBTS: Symbol unbekannt")}))
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, u, anfrage="knopf-42")
    pruefe_schema(datei)
    assert datei == laufdatei(tmp_path, datei["lauf"]["id"])
    lauf = datei["lauf"]
    assert lauf["anfrage"] == "knopf-42" and lauf["code"] == CODE and lauf["symbole"] == SYMBOLE
    assert lauf["zeit"] == "2026-12-07T05:17:42Z" and lauf["fehler"] == {"QBTS": "QBTS: Symbol unbekannt"}
    assert all(s["sekunden"] >= 0 for s in lauf["schritte"])
    # auch ein Lauf ganz ohne Ergebnis passt zum Schema
    u.kurse = FalscheKurse(marktdaten(), fehler={"*": QuellenFehler("Twelve Data nicht erreichbar")})
    leer = fuehre_lauf_aus("manuell", SYMBOLE, JETZT + timedelta(minutes=30), u)
    pruefe_schema(leer)
    assert leer["kern"] is None and leer["ki"] is None
    # das Schema ist nicht beliebig
    with pytest.raises(jsonschema.ValidationError):
        pruefe_schema({**datei, "lauf": {**datei["lauf"], "status": "super"}})


def test_schema_der_bewertung_passt_zum_modell():
    assert set(SCHEMA["$defs"]["ki_bewertung"]["properties"]) == set(KiBewertung.model_fields)


def test_lauf_id_und_ordner_nach_berliner_zeit(tmp_path):
    jetzt = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    u = falsche_umgebung(tmp_path, FalscheKurse(marktdaten(), fehler={"*": QuellenFehler("Twelve Data nicht erreichbar")}))
    erster = fuehre_lauf_aus("auto", SYMBOLE, jetzt, u)
    assert erster["lauf"]["id"] == "2027-01-01_0030_auto" and erster["lauf"]["zeit"] == "2026-12-31T23:30:00Z"
    assert (tmp_path / "laeufe" / "2027" / "01" / "2027-01-01_0030_auto.json").is_file()
    u.kurse = falsche_kurse()
    zweiter = fuehre_lauf_aus("auto", SYMBOLE, jetzt, u)
    assert zweiter["lauf"]["id"] == "2027-01-01_0030_auto_2"
    assert (tmp_path / "laeufe" / "2027" / "01" / "2027-01-01_0030_auto_2.json").is_file()


def test_vorlaeufige_kerze_bei_offenem_markt(tmp_path):
    jetzt = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)  # Dienstag, 10:00 in New York
    kurse = falsche_kurse("2026-12-07", kurse={"RKLB": Kurs("2026-12-08", 50.0, 52.0, 49.0, 51.5, 3e6, True)})
    datei = fuehre_lauf_aus("manuell", ["RKLB"], jetzt, falsche_umgebung(tmp_path, kurse))
    rklb = datei["kern"]["aktien"]["RKLB"]
    assert rklb["daten"]["vorlaeufig"] is True and rklb["daten"]["bis"] == "2026-12-08"
    assert rklb["kurs"]["usd"] == 51.5 and rklb["kurs"]["eur"] == pytest.approx(51.5 * 0.86)
    assert rklb["kurs"]["datum"] == "2026-12-08" and rklb["kurs"]["vorlaeufig"] is True
    cache = lies_csv(tmp_path / "cache" / "RKLB_1d.csv")
    assert cache[-1].datum == "2026-12-07" and not any(b.vorlaeufig for b in cache)
    assert ("kurs", "RKLB") in kurse.aufrufe


def test_ohne_aktuellen_kurs_bis_gestern_mit_hinweis(tmp_path):
    jetzt = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)
    datei = fuehre_lauf_aus("manuell", ["RKLB"], jetzt, falsche_umgebung(tmp_path, falsche_kurse("2026-12-07")))
    assert datei["kern"]["aktien"]["RKLB"]["kurs"]["datum"] == "2026-12-07"
    assert any(h.startswith("RKLB: kein aktueller Kurs") for h in datei["lauf"]["hinweise"])


def test_wechselkurs_wird_gemerkt_und_ersetzt(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse(usd_eur=0.9))
    assert fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)["kern"]["fx"] == {"usd_eur": 0.9, "datum": "2026-12-04"}
    u.kurse = falsche_kurse(usd_eur=QuellenFehler("Twelve Data nicht erreichbar"))
    datei = fuehre_lauf_aus("manuell", SYMBOLE, JETZT + timedelta(minutes=30), u)
    assert datei["kern"]["fx"] == {"usd_eur": 0.9, "datum": "2026-12-04"} and datei["lauf"]["status"] == "ok"
    assert any("gemerkter Wert vom 2026-12-04" in h for h in datei["lauf"]["hinweise"])
    # ohne gemerkten Wert fällt der Lauf für alle Aktien aus
    neu = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path / "neu", u.kurse))
    assert neu["lauf"]["status"] == "fehler" and neu["kern"] is None
    assert set(neu["lauf"]["fehler"]) == set(SYMBOLE)
    assert all(t.startswith("Kein Wechselkurs USD/EUR") for t in neu["lauf"]["fehler"].values())


class _FalscherClient:
    def __init__(self, api_key=None):
        self.api_key = api_key


def test_umgebung_aus_den_variablen(tmp_path, monkeypatch):
    # die Weiche hängt nicht davon ab, ob das Paket anthropic installiert ist (CI installiert nur .[dev])
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=_FalscherClient))
    u = umgebung_aus(tmp_path, {})
    assert u.kurse is None and u.news.key is None and u.ki is None and "CLAUDE_CODE_OAUTH_TOKEN" in u.ki_hinweis
    assert [a.symbol for a in u.konfig.watchlist] == SYMBOLE and u.daten == tmp_path
    assert umgebung_aus(tmp_path, {"CLAUDE_CODE_OAUTH_TOKEN": "x"}).ki.weg == "abo"
    assert umgebung_aus(tmp_path, {"ANTHROPIC_API_KEY": "x"}).ki.weg == "api"
    assert umgebung_aus(tmp_path, {"CLAUDE_CODE_OAUTH_TOKEN": "x", "ANTHROPIC_API_KEY": "x"}).ki.weg == "abo"
    api = umgebung_aus(tmp_path, {"CLAUDE_CODE_OAUTH_TOKEN": "x", "KI_WEG": "api", "ANTHROPIC_API_KEY": "y"}).ki
    assert api.weg == "api" and api._client.api_key == "y"
    aus = umgebung_aus(tmp_path, {"CLAUDE_CODE_OAUTH_TOKEN": "x", "KI_WEG": "aus"})
    assert aus.ki is None and "KI_WEG" in aus.ki_hinweis
    assert umgebung_aus(tmp_path, {"KI_WEG": "api"}).ki is None
    with pytest.raises(ValueError, match="KI_WEG"):
        umgebung_aus(tmp_path, {"KI_WEG": "abbo"})
    td = umgebung_aus(tmp_path, {"TWELVEDATA_KEY": "a", "FINNHUB_KEY": "b"})
    assert isinstance(td.kurse, TwelveData) and td.news.key == "b"


def test_schluessel_ohne_zeilenumbruch(tmp_path, monkeypatch):
    # beim Einfügen am Handy rutscht leicht ein Leerzeichen oder Zeilenumbruch mit ins Secret
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=_FalscherClient))
    u = umgebung_aus(tmp_path, {"TWELVEDATA_KEY": " td-schluessel\n", "FINNHUB_KEY": "fh-schluessel\n",
                                "CLAUDE_CODE_OAUTH_TOKEN": "\n", "ANTHROPIC_API_KEY": "sk-schluessel\r\n"})
    assert u.kurse._key == "td-schluessel" and u.news.key == "fh-schluessel"
    assert u.ki.weg == "api" and u.ki._client.api_key == "sk-schluessel"  # ein Token aus Leerraum zählt nicht
    nichts = umgebung_aus(tmp_path, {"TWELVEDATA_KEY": " ", "FINNHUB_KEY": "\n", "CLAUDE_CODE_OAUTH_TOKEN": " "})
    assert nichts.kurse is None and nichts.news.key is None and nichts.ki is None


def test_ki_modell_aus_der_variablen(tmp_path):
    # Plan: „Opus, falls dein Abo es in Claude Code enthält, sonst Sonnet“ — umstellbar im Daten-Repo, ohne App-Änderung
    u = umgebung_aus(tmp_path, {"CLAUDE_CODE_OAUTH_TOKEN": "x", "KI_MODELL": " sonnet\n"})
    assert u.ki.modell == "sonnet" and u.konfig.ki.modell == "sonnet"  # auch der Schlüssel des KI-Caches
    standard = umgebung_aus(tmp_path, {"CLAUDE_CODE_OAUTH_TOKEN": "x", "KI_MODELL": ""})
    assert standard.ki.modell == standard.konfig.ki.modell == "opus"
    with pytest.raises(ValueError, match="KI_MODELL"):
        umgebung_aus(tmp_path, {"KI_MODELL": "sonnet bitte"})


def test_anderer_wechselkurs_nutzt_die_ki_antwort_wieder(tmp_path):
    ki = FalscheKi()
    u = falsche_umgebung(tmp_path, falsche_kurse(), ki=ki)
    fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    u.kurse = falsche_kurse(usd_eur=0.8615)  # der Knopf elf Minuten später: nur USD/EUR hat sich bewegt
    datei = fuehre_lauf_aus("manuell", SYMBOLE, JETZT + timedelta(minutes=11), u)
    assert datei["kern"]["fx"]["usd_eur"] == 0.8615 and datei["lauf"]["status"] == "ok"
    assert ki.aufrufe == len(SYMBOLE)


def test_api_ohne_paket_anthropic(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)  # import anthropic → ImportError
    u = umgebung_aus(tmp_path, {"ANTHROPIC_API_KEY": "x"})
    assert u.ki is None and "Paket anthropic fehlt" in u.ki_hinweis


def test_code_ist_der_commit_der_app(tmp_path):
    if shutil.which("git") is None or not (WURZEL / ".git").exists():
        pytest.skip("kein Git-Checkout")
    kopf = subprocess.run(["git", "rev-parse", "HEAD"], cwd=WURZEL, capture_output=True, text=True).stdout.strip()
    assert umgebung_aus(tmp_path, {"GITHUB_SHA": "f" * 40}).code == kopf


def test_ohne_schluessel_fehler_fuer_alle(tmp_path):
    u = umgebung_aus(tmp_path, {})
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    assert datei["lauf"]["status"] == "fehler"
    assert all("TWELVEDATA_KEY" in t for t in datei["lauf"]["fehler"].values())


def test_ki_aus_ist_teilweise_mit_hinweis(tmp_path):
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse(), ki=None))
    assert datei["lauf"]["status"] == "teilweise"
    assert datei["ki"]["weg"] == "aus" and datei["ki"]["aktien"] == {} and datei["ki"]["hinweis"]


def test_schluessel_nie_in_dateien(tmp_path, capsys):
    geheim = {"TWELVEDATA_KEY": "TDGEHEIM4711", "FINNHUB_KEY": "FHGEHEIM4711",
              "CLAUDE_CODE_OAUTH_TOKEN": "OAUTHGEHEIM4711", "ANTHROPIC_API_KEY": "APIGEHEIM4711"}
    u = umgebung_aus(tmp_path / "daten", {**geheim, "KI_WEG": "abo"})
    assert isinstance(u.kurse, TwelveData) and u.news.key == "FHGEHEIM4711" and u.ki.weg == "abo"
    tage, uhr = marktdaten(), [0.0]

    def twelve_data(url, kopf=None, zeitlimit=30):
        q = parse_qs(urlsplit(url).query)
        assert q["apikey"] == ["TDGEHEIM4711"]
        if urlsplit(url).path.endswith("exchange_rate"):
            return 200, json.dumps({"symbol": "USD/EUR", "rate": 0.86, "timestamp": 1764979200}).encode()
        symbol = q["symbol"][0]
        if symbol == "QBTS":
            return 400, json.dumps({"code": 400, "status": "error",
                                    "message": "symbol not available for apikey TDGEHEIM4711"}).encode()
        if q["interval"] == ["1h"]:
            return 200, td_json(stunden_aus(tage[symbol][-60:]), "1h")
        return 200, td_json(tage[symbol])

    def finnhub(url, kopf=None, zeitlimit=30):
        assert kopf == {"X-Finnhub-Token": "FHGEHEIM4711"}
        return 403, b'{"error": "FHGEHEIM4711 has no access"}'

    u.kurse = TwelveData("TDGEHEIM4711", http=twelve_data, uhr=lambda: uhr[0],
                         schlafen=lambda s: uhr.__setitem__(0, uhr[0] + s))
    u.news, u.ki = Finnhub("FHGEHEIM4711", http=finnhub), FalscheKi()
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    assert datei["lauf"]["status"] == "teilweise" and set(datei["kern"]["aktien"]) == {"RKLB", "IONQ"}
    assert "***" in datei["lauf"]["fehler"]["QBTS"]
    assert datei["ki_eingaben"]["RKLB"]["hinweise"]  # Finnhub-Fehler als Hinweis
    ausgabe = capsys.readouterr()
    texte = [p.read_bytes() for p in (tmp_path / "daten").rglob("*") if p.is_file()]
    texte += [json.dumps(datei, ensure_ascii=False).encode(), (ausgabe.out + ausgabe.err).encode()]
    assert len(texte) > 5
    for wert in geheim.values():
        assert not any(wert.encode() in t for t in texte), wert


def test_absturz_eines_schritts_wird_vermerkt(tmp_path, monkeypatch):
    import morgen.pipeline as pipeline

    def kaputt(*args, **kwargs):
        raise RuntimeError("geheime Einzelheit")

    u = falsche_umgebung(tmp_path, falsche_kurse())
    monkeypatch.setattr(pipeline, "kern", kaputt)
    with pytest.raises(RuntimeError):
        fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    aktuell = json.loads((tmp_path / "aktuell.json").read_text(encoding="utf-8"))
    datei = laufdatei(tmp_path, aktuell["letzter_lauf"]["lauf"])
    pruefe_schema(datei)
    assert datei["lauf"]["status"] == "fehler" and datei["kern"] is None
    assert {s["name"]: s["status"] for s in datei["lauf"]["schritte"]}["rechnen"] == "abgebrochen"
    assert any("RuntimeError" in h for h in datei["lauf"]["hinweise"])
    assert "geheime Einzelheit" not in json.dumps(datei, ensure_ascii=False)


def test_kommandozeile_lauf(tmp_path, monkeypatch, capsys):
    u = falsche_umgebung(tmp_path, falsche_kurse())
    monkeypatch.setattr(kommandozeile, "umgebung_aus", lambda daten, env: u)
    monkeypatch.setattr(kommandozeile, "jetzt", lambda: JETZT)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    assert kommandozeile.main(["lauf", "--ausloeser", "auto", "--daten", str(tmp_path), "--symbole", "rklb, ionq"]) == 0
    assert "2026-12-07_0617_auto: ok" in capsys.readouterr().out
    aktuell = json.loads((tmp_path / "aktuell.json").read_text(encoding="utf-8"))
    assert aktuell["letzter_lauf"]["symbole"] == ["RKLB", "IONQ"]
    with pytest.raises(SystemExit) as fehler:
        kommandozeile.main(["lauf", "--ausloeser", "manuell", "--daten", str(tmp_path), "--symbole", "TSLA"])
    assert fehler.value.code == 2
    with pytest.raises(SystemExit) as fehler:
        kommandozeile.main(["schritt", "start", "--ordner", str(tmp_path / "x"), "--daten", str(tmp_path)])
    assert fehler.value.code == 2  # start ohne --ausloeser
    with pytest.raises(SystemExit) as fehler:
        kommandozeile.main(["schritt", "daten", "--ordner", str(tmp_path / "leer"), "--daten", str(tmp_path)])
    assert fehler.value.code == 2  # kein gestarteter Lauf im Ordner


def test_anfrage_wird_bereinigt(tmp_path):
    datei = fuehre_lauf_aus("manuell", ["RKLB"], JETZT, falsche_umgebung(tmp_path, falsche_kurse()),
                            anfrage="a\nb\t c" + "x" * 500)
    assert datei["lauf"]["anfrage"].startswith("a b c") and len(datei["lauf"]["anfrage"]) <= 200
    assert re.fullmatch(r"[^\x00-\x1f]*", datei["lauf"]["anfrage"])
