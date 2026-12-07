import morgen.elliott as elliott_modul
from hilfen import node_pflicht, reihe, stunden_aus
from morgen.elliott import elliott

TAGE = reihe(400, 4)
STUNDEN = stunden_aus(TAGE[-120:])


def test_elliott_deterministisch():
    node_pflicht()
    a, b = elliott(TAGE, STUNDEN), elliott(TAGE, STUNDEN)
    assert a == b and a[0] is not None and a[1] is None


def test_elliott_inhalt():
    node_pflicht()
    e, _ = elliott(TAGE, STUNDEN)
    assert set(e) == {"kurs", "gross", "klein", "plan_gross", "plan_klein", "zonen"}
    assert e["kurs"] == STUNDEN[-1].c
    assert e["gross"] is not None and e["plan_gross"] is not None
    assert {p["datum"] for p in e["gross"]["punkte"]} <= {b.datum for b in TAGE}
    assert e["gross"]["punkte"][0]["label"] == "0"
    assert 1 <= len(e["zonen"]) <= 5 and all(z["von"] <= z["bis"] for z in e["zonen"])
    assert all(b["von"] <= b["bis"] for b in e["plan_gross"]["boxen"])


def test_elliott_ohne_stunden_nur_grosse_welle():
    node_pflicht()
    e, hinweis = elliott(TAGE, None)
    assert e["gross"] is not None and e["klein"] is None and e["plan_klein"] is None
    assert hinweis == "Ohne Stundenkerzen nur die große Welle"


def test_elliott_leere_stundenliste_wie_keine():
    node_pflicht()
    assert elliott(TAGE, []) == elliott(TAGE, None)


def test_elliott_ohne_node(monkeypatch):
    monkeypatch.setenv("PATH", "")
    assert elliott(TAGE, STUNDEN) == (None, "Node.js fehlt, die Elliott-Zählung entfällt")


def test_elliott_bricht_nach_zeitlimit_ab(monkeypatch):
    node_pflicht()
    monkeypatch.setattr(elliott_modul, "ZEITLIMIT_S", 0.001)
    e, hinweis = elliott(TAGE, STUNDEN)
    assert e is None and "Zeitlimit" in hinweis


def test_elliott_ohne_tageskerzen():
    assert elliott([], None) == (None, "Keine Tageskerzen für die Elliott-Zählung")


def test_elliott_fehler_wird_zum_hinweis(monkeypatch, tmp_path):  # der Hinweis nennt die Fehlerzeile, nicht die Node-Version
    node_pflicht()
    skript = tmp_path / "kaputt.mjs"
    skript.write_text("throw new Error('kaputt');\n", encoding="utf-8")
    monkeypatch.setattr(elliott_modul, "SKRIPT", skript)
    e, hinweis = elliott(TAGE, None)
    assert e is None and hinweis == "Elliott-Zählung fehlgeschlagen: Error: kaputt"


def test_fehlende_bruecke_wird_klar_benannt(monkeypatch, tmp_path):  # Review I3: Paket nicht aus dem Quellordner
    monkeypatch.setattr(elliott_modul, "SKRIPT", tmp_path / "tools" / "engine_lauf.mjs")
    e, hinweis = elliott(TAGE, None)
    assert e is None and "engine_lauf.mjs fehlt" in hinweis and "pip install -e" in hinweis
