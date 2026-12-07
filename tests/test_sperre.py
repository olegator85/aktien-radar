import json
from datetime import datetime, timedelta

import morgen.__main__ as kommandozeile
from hilfen import JETZT, KONFIG, SYMBOLE, UTC, FalscheKi, falsche_kurse, falsche_umgebung
from morgen.ki.schema import KiFehler
from morgen.pipeline import fuehre_lauf_aus
from morgen.sperre import pruefe_start

T = datetime(2026, 12, 7, 5, 17, 42, tzinfo=UTC)  # Berlin 06:17:42


def aktuell(voll=None, **zeiten):
    """aktuell.json mit dem letzten vollen Lauf (UTC-Text) und dem letzten Erfolg je Aktie."""
    return {"letzter_voller_lauf": None if voll is None else {"lauf": "x", "datei": "x", "zeit": voll,
                                                              "ausloeser": "auto"},
            "aktien": {s: {"zeit": z} for s, z in zeiten.items()}}


def test_doppelstart_wird_abgelehnt(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse())
    assert fuehre_lauf_aus("manuell", SYMBOLE, JETZT, u) is not None
    vorher = (tmp_path / "aktuell.json").read_bytes()
    assert fuehre_lauf_aus("manuell", SYMBOLE, JETZT + timedelta(seconds=30), u) is None
    assert (tmp_path / "aktuell.json").read_bytes() == vorher
    assert len(list((tmp_path / "laeufe").rglob("*.json"))) == 1


def test_abklingzeit_genau_zehn_minuten():
    a = aktuell(RKLB="2026-12-07T05:17:42Z")
    assert pruefe_start("manuell", ["RKLB"], a, T + timedelta(minutes=9, seconds=59), KONFIG) == \
        "Abklingzeit: RKLB wurde um 06:17 analysiert, neuer Lauf ab 06:28 möglich"
    assert pruefe_start("manuell", ["RKLB"], a, T + timedelta(minutes=10), KONFIG) is None


def test_abklingzeit_nur_fuer_dieselben_aktien():
    a = aktuell(RKLB="2026-12-07T05:17:42Z", QBTS="2026-12-07T05:10:00Z")
    eine_minute = T + timedelta(minutes=1)
    assert pruefe_start("manuell", ["IONQ"], a, eine_minute, KONFIG) is None
    # bei mehreren gesperrten Aktien zählt die, deren Abklingzeit zuletzt endet
    assert pruefe_start("manuell", ["QBTS", "IONQ", "RKLB"], a, eine_minute, KONFIG) == \
        "Abklingzeit: RKLB wurde um 06:17 analysiert, neuer Lauf ab 06:28 möglich"
    # die Abklingzeit gilt nur für Handläufe
    assert pruefe_start("auto", ["RKLB"], a, eine_minute, KONFIG) is None


def test_heute_schon_gelaufen_nach_berliner_datum():
    # voller Lauf am 29.3. um 00:30 Berliner Zeit, in UTC noch der 28.3.; um 02:00 springt Berlin auf Sommerzeit
    a = aktuell(voll="2026-03-28T23:30:00Z")
    assert pruefe_start("auto", SYMBOLE, a, datetime(2026, 3, 29, 4, 17, tzinfo=UTC), KONFIG) == \
        "Heute schon gelaufen (Stand 00:30)"


def test_am_naechsten_tag_wieder_erlaubt():
    a = aktuell(voll="2026-03-28T22:59:00Z")  # Berlin 28.3. 23:59
    assert pruefe_start("auto", SYMBOLE, a, datetime(2026, 3, 28, 23, 1, tzinfo=UTC), KONFIG) is None  # 29.3. 00:01
    assert pruefe_start("auto", SYMBOLE, a, datetime(2026, 3, 28, 22, 59, 30, tzinfo=UTC), KONFIG) is not None
    assert pruefe_start("auto", SYMBOLE, aktuell(), T, KONFIG) is None  # noch nie gelaufen


def test_teilweiser_lauf_haelt_auto_nicht_auf(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse(), ki=FalscheKi(KiFehler("Claude Code: überlastet")))
    assert fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)["lauf"]["status"] == "teilweise"
    u.ki = FalscheKi()
    zweiter = fuehre_lauf_aus("auto", SYMBOLE, JETZT + timedelta(hours=1), u)  # das Sicherheitsnetz
    assert zweiter is not None and zweiter["lauf"]["status"] == "ok"
    assert fuehre_lauf_aus("auto", SYMBOLE, JETZT + timedelta(hours=2), u) is None


def test_ablehnung_ueber_die_kommandozeile(tmp_path, monkeypatch, capsys):
    u = falsche_umgebung(tmp_path, falsche_kurse())
    fuehre_lauf_aus("manuell", SYMBOLE, JETZT, u)
    monkeypatch.setattr(kommandozeile, "umgebung_aus", lambda daten, env: u)
    monkeypatch.setattr(kommandozeile, "jetzt", lambda: JETZT + timedelta(minutes=1))
    ausgabe = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(ausgabe))
    ordner = tmp_path / "arbeit"
    assert kommandozeile.main(["schritt", "start", "--ordner", str(ordner), "--daten", str(tmp_path),
                               "--ausloeser", "manuell", "--symbole", "RKLB"]) == 0
    assert "::notice title=Abgelehnt::Abklingzeit: RKLB wurde um 06:17 analysiert, neuer Lauf ab 06:28 möglich" \
        in capsys.readouterr().out
    assert ausgabe.read_text(encoding="utf-8").splitlines() == ["lauf=nein"]
    assert not (ordner / "lauf.json").exists()
    assert kommandozeile.main(["lauf", "--ausloeser", "manuell", "--daten", str(tmp_path)]) == 0
    assert "::notice title=Abgelehnt::" in capsys.readouterr().out
    assert json.loads((tmp_path / "aktuell.json").read_text(encoding="utf-8"))["letzter_lauf"]["zeit"] == \
        "2026-12-07T05:17:42Z"
