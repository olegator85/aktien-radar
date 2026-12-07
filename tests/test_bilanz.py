import json

import pytest

from hilfen import JETZT, KONFIG, SYMBOLE, bar, falsche_kurse, falsche_umgebung, handelstage, marktdaten
from morgen.bilanz import bilanz
from morgen.pipeline import fuehre_lauf_aus

TAGE = handelstage(12, "2026-11-02")


def empfehlung(datum, ampel="gruen", symbol="RKLB", vorlaeufig=False, p_auf=0.4, p_ab=0.2, horizont=10):
    return {"lauf": "x", "zeit": "2026-11-02T05:17:00Z", "ausloeser": "auto", "symbol": symbol, "datum": datum,
            "vorlaeufig": vorlaeufig, "kurs_usd": 100.0, "kurs_eur": 86.0, "ampel": ampel, "horizont": horizont,
            "p_auf": p_auf, "p_ab": p_ab, "n": 40, "ki_sicht": None}


def kerzen(*schluss):
    return [bar(d, c) for d, c in zip(TAGE, schluss)]


def test_handgerechnetes_beispiel():
    # Schluss 100 an den Tagen 0–9, Tag 10: 110, Tag 11: 95
    kurse = {"RKLB": kerzen(*[100.0] * 10, 110.0, 95.0)}
    b = bilanz([empfehlung(TAGE[0], p_auf=0.5, p_ab=0.1), empfehlung(TAGE[1], p_auf=0.3, p_ab=0.3)], kurse, KONFIG)
    assert (b["horizont"], b["stand"]) == (10, TAGE[11])
    gruen = b["farben"]["gruen"]
    assert (gruen["n"], gruen["offen"]) == (2, 0)
    assert gruen["rendite_mittel"] == pytest.approx(0.025)  # (+10 % − 5 %) / 2
    assert (gruen["anteil_auf"], gruen["anteil_ab"]) == (0.5, 0.0)
    assert gruen["p_auf_mittel"] == pytest.approx(0.4) and gruen["p_ab_mittel"] == pytest.approx(0.2)
    leer = {"n": 0, "offen": 0, "rendite_mittel": None, "anteil_auf": None, "anteil_ab": None,
            "p_auf_mittel": None, "p_ab_mittel": None}
    assert b["farben"]["gelb"] == b["farben"]["rot"] == leer


def test_nicht_abgelaufene_horizonte_zaehlen_nicht():
    b = bilanz([empfehlung(TAGE[0])], {"RKLB": kerzen(*[100.0] * 10)}, KONFIG)  # nur 9 Kerzen danach
    assert b["farben"]["gruen"] == {"n": 0, "offen": 1, "rendite_mittel": None, "anteil_auf": None,
                                    "anteil_ab": None, "p_auf_mittel": None, "p_ab_mittel": None}


def test_vorlaeufige_empfehlungen_zaehlen_nicht():
    b = bilanz([empfehlung(TAGE[0], vorlaeufig=True)], {"RKLB": kerzen(*[100.0] * 12)}, KONFIG)
    assert (b["farben"]["gruen"]["n"], b["farben"]["gruen"]["offen"]) == (0, 0)


def test_doppelte_empfehlung_eines_tages_zaehlt_einmal():
    kurse = {"RKLB": kerzen(*[100.0] * 11, 120.0)}
    b = bilanz([empfehlung(TAGE[1], "gruen"), empfehlung(TAGE[1], "rot")], kurse, KONFIG)
    assert (b["farben"]["gruen"]["n"], b["farben"]["rot"]["n"]) == (0, 1)
    assert b["farben"]["rot"]["rendite_mittel"] == pytest.approx(0.2)


def test_andere_aktien_und_andere_horizonte_getrennt():
    kurse = {"RKLB": kerzen(*[100.0] * 10, 110.0, 95.0), "IONQ": kerzen(*[50.0] * 10, 40.0, 40.0)}
    b = bilanz([empfehlung(TAGE[0]), empfehlung(TAGE[0], symbol="IONQ"), empfehlung(TAGE[1], horizont=5),
                empfehlung(TAGE[0], symbol="QBTS")], kurse, KONFIG)
    gruen = b["farben"]["gruen"]
    assert (gruen["n"], gruen["offen"]) == (2, 1)  # QBTS ohne Kerzen bleibt offen, Horizont 5 zählt nicht
    assert gruen["rendite_mittel"] == pytest.approx((0.10 - 0.20) / 2)
    assert (gruen["anteil_auf"], gruen["anteil_ab"]) == (0.5, 0.5)


def test_bilanz_datei_nach_dem_lauf(tmp_path):
    rklb = marktdaten()["RKLB"]
    alt = empfehlung(rklb[-15].datum, "gelb")
    (tmp_path / "historie").mkdir()
    (tmp_path / "historie" / "empfehlungen.jsonl").write_text(json.dumps(alt) + "\n", encoding="utf-8")
    datei = fuehre_lauf_aus("auto", SYMBOLE, JETZT, falsche_umgebung(tmp_path, falsche_kurse()))
    b = json.loads((tmp_path / "bilanz.json").read_text(encoding="utf-8"))
    assert (b["horizont"], b["stand"]) == (10, "2026-12-04")
    assert b["farben"]["gelb"]["n"] == 1
    assert b["farben"]["gelb"]["rendite_mittel"] == pytest.approx(rklb[-5].c / rklb[-15].c - 1)
    farben = [a["ampel"]["farbe"] for a in datei["kern"]["aktien"].values()]
    assert sum(f["offen"] for f in b["farben"].values()) == len(farben) == 3  # die neuen Empfehlungen laufen noch
