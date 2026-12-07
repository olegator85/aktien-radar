import json
from datetime import timedelta

import morgen.elliott
from hilfen import JETZT, SYMBOLE, FalscheKi, FalscheKurse, falsche_kurse, marktdaten, falsche_umgebung
from morgen.daten.twelvedata import DatenFehler, QuellenFehler
from morgen.ki.claude_code import ABO_FEHLER
from morgen.ki.schema import KiFehler
from morgen.pipeline import fuehre_lauf_aus

SPAETER = JETZT + timedelta(minutes=30)


def aktuell(daten):
    return json.loads((daten / "aktuell.json").read_text(encoding="utf-8"))


def historie(daten):
    pfad = daten / "historie" / "empfehlungen.jsonl"
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()] if pfad.exists() else []


def test_guter_lauf_in_aktuell(tmp_path):
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse()))
    a, lauf_id = aktuell(tmp_path), datei["lauf"]["id"]
    kopf = {"lauf": lauf_id, "datei": f"laeufe/2026/12/{lauf_id}.json", "zeit": "2026-12-07T05:17:42Z",
            "ausloeser": "auto"}
    assert a["letzter_lauf"] == {**kopf, "status": "ok", "symbole": SYMBOLE}
    assert a["letzter_voller_lauf"] == kopf
    rklb, kern_rklb = a["aktien"]["RKLB"], datei["kern"]["aktien"]["RKLB"]
    assert rklb == {**kopf, "status": "ok", "datum": "2026-12-04", "vorlaeufig": False,
                    "ampel": kern_rklb["ampel"]["farbe"], "ki_sicht": "vorsicht",
                    "morgenlauf": {"lauf": lauf_id, "zeit": "2026-12-07T05:17:42Z", "datum": "2026-12-04",
                                   "ampel": kern_rklb["ampel"]["farbe"], "ki_sicht": "vorsicht"}}


def test_datenquelle_weg_aktuell_unveraendert(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse())
    fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    vorher = aktuell(tmp_path)
    u.kurse = FalscheKurse(marktdaten(), fehler={"*": QuellenFehler("Twelve Data nicht erreichbar")})
    datei = fuehre_lauf_aus("manuell", SYMBOLE, SPAETER, u)
    assert datei["lauf"]["status"] == "fehler" and datei["kern"] is None
    assert datei["lauf"]["fehler"] == {s: "Twelve Data nicht erreichbar" for s in SYMBOLE}
    assert [a[1] for a in u.kurse.aufrufe if a[0] == "tageskerzen"] == ["RKLB"]  # danach kein Abruf mehr
    nachher = aktuell(tmp_path)
    for s in SYMBOLE:
        versuch = nachher["aktien"][s].pop("letzter_versuch")
        assert versuch == {"lauf": datei["lauf"]["id"], "datei": f"laeufe/2026/12/{datei['lauf']['id']}.json",
                           "zeit": "2026-12-07T05:47:42Z", "ausloeser": "manuell",
                           "fehler": "Twelve Data nicht erreichbar"}
    assert nachher["aktien"] == vorher["aktien"]
    assert nachher["letzter_voller_lauf"] == vorher["letzter_voller_lauf"]
    assert nachher["letzter_lauf"]["status"] == "fehler"


def test_eine_aktie_weg_die_anderen_aktualisiert(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse())
    erster = fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    vorher = aktuell(tmp_path)
    u.kurse = falsche_kurse(fehler={"QBTS": DatenFehler("QBTS: Twelve Data meldet Symbol unbekannt")})
    datei = fuehre_lauf_aus("manuell", SYMBOLE, SPAETER, u)
    assert datei["lauf"]["status"] == "teilweise"
    assert datei["lauf"]["fehler"] == {"QBTS": "QBTS: Twelve Data meldet Symbol unbekannt"}
    assert sorted(datei["kern"]["aktien"]) == ["IONQ", "RKLB"] and sorted(datei["ki"]["aktien"]) == ["IONQ", "RKLB"]
    nachher = aktuell(tmp_path)
    for s in ("RKLB", "IONQ"):
        assert nachher["aktien"][s]["lauf"] == datei["lauf"]["id"] and "letzter_versuch" not in nachher["aktien"][s]
        assert nachher["aktien"][s]["morgenlauf"]["lauf"] == erster["lauf"]["id"]  # manuell ändert den Morgenlauf nicht
    qbts = nachher["aktien"]["QBTS"]
    assert qbts.pop("letzter_versuch")["fehler"] == "QBTS: Twelve Data meldet Symbol unbekannt"
    assert qbts == vorher["aktien"]["QBTS"]
    assert nachher["letzter_voller_lauf"] == vorher["letzter_voller_lauf"]
    # ein späterer Erfolg nimmt den Fehlversuch wieder heraus
    u.kurse = falsche_kurse()
    fuehre_lauf_aus("manuell", ["QBTS"], SPAETER + timedelta(minutes=30), u)
    assert "letzter_versuch" not in aktuell(tmp_path)["aktien"]["QBTS"]


def test_ki_weg_ist_teilweise(tmp_path):
    ki = FalscheKi(KiFehler("Claude Code: überlastet"))
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse(), ki=ki))
    assert datei["lauf"]["status"] == "teilweise" and sorted(datei["kern"]["aktien"]) == sorted(SYMBOLE)
    assert datei["ki"]["aktien"] == {s: {"fehler": "Claude Code: überlastet"} for s in SYMBOLE} and ki.aufrufe == 3
    a = aktuell(tmp_path)
    assert all(a["aktien"][s]["lauf"] == datei["lauf"]["id"] and a["aktien"][s]["ki_sicht"] is None for s in SYMBOLE)
    assert a["letzter_voller_lauf"] is None
    assert [z["ki_sicht"] for z in historie(tmp_path)] == [None, None, None]


def test_nach_anmeldefehler_kein_weiterer_aufruf(tmp_path):
    ki = FalscheKi(KiFehler(ABO_FEHLER))
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse(), ki=ki))
    assert ki.aufrufe == 1
    assert datei["ki"]["aktien"] == {s: {"fehler": ABO_FEHLER} for s in SYMBOLE}


def test_elliott_ausfall_ist_teilweise(tmp_path, monkeypatch):
    monkeypatch.setattr(morgen.elliott, "SKRIPT", tmp_path / "fehlt" / "engine_lauf.mjs")
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse()))
    assert datei["lauf"]["status"] == "teilweise"
    assert all(a["elliott"] is None and a["hinweise"] for a in datei["kern"]["aktien"].values())
    assert all("fehler" not in e for e in datei["ki"]["aktien"].values())


def test_historie_nur_aktien_mit_ergebnis(tmp_path):
    u = falsche_umgebung(tmp_path, falsche_kurse(fehler={"QBTS": DatenFehler("QBTS: kaputt")}))
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, u)
    zeilen = historie(tmp_path)
    assert [z["symbol"] for z in zeilen] == ["RKLB", "IONQ"]
    k = datei["kern"]["aktien"]["RKLB"]
    w = next(x for x in k["wahrscheinlichkeiten"] if x["horizont"] == 10)
    assert zeilen[0] == {"lauf": datei["lauf"]["id"], "zeit": "2026-12-07T05:17:42Z", "ausloeser": "auto",
                         "symbol": "RKLB", "datum": "2026-12-04", "vorlaeufig": False,
                         "kurs_usd": k["kurs"]["usd"], "kurs_eur": k["kurs"]["eur"], "ampel": k["ampel"]["farbe"],
                         "horizont": 10, "p_auf": w["p_auf"], "p_ab": w["p_ab"], "n": w["n"], "ki_sicht": "vorsicht"}
    u.kurse = FalscheKurse(marktdaten(), fehler={"*": QuellenFehler("Twelve Data nicht erreichbar")})
    fuehre_lauf_aus("manuell", SYMBOLE, SPAETER, u)
    assert len(historie(tmp_path)) == 2


def test_kaputtes_aktuell_wird_neu_angelegt(tmp_path):
    (tmp_path / "aktuell.json").write_text("{kaputt", encoding="utf-8")
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse()))
    assert any("aktuell.json" in h for h in datei["lauf"]["hinweise"])
    assert sorted(aktuell(tmp_path)["aktien"]) == sorted(SYMBOLE)
