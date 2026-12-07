import dataclasses
import hashlib
import json

import jsonschema
import pytest

from hilfen import KONFIG, WURZEL, bar, node_pflicht, reihe, stunden_aus
from morgen.config import konfig_hash
from morgen.kern.ergebnis import KERN_VERSION, analysiere_aktie, kanonisch, kern

EIN = {"RKLB": (reihe(600, 1), None), "QBTS": (reihe(600, 2), None)}
SCHEMA = json.loads((WURZEL / "schema" / "lauf.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def K():
    return kern(EIN, 0.86, "2026-12-07", KONFIG)


def test_gleiche_eingaben_gleiche_bytes(K):
    assert kanonisch(kern(EIN, 0.86, "2026-12-07", KONFIG)) == kanonisch(K)


def test_reihenfolge_der_watchlist_egal(K):
    umgedreht = dict(reversed(list(EIN.items())))
    assert kern(umgedreht, 0.86, "2026-12-07", KONFIG)["kern_hash"] == K["kern_hash"]


def test_neue_kerze_aendert_eingabe_hash(K):
    mehr = {**EIN, "RKLB": (reihe(601, 1), None)}
    assert kern(mehr, 0.86, "2026-12-07", KONFIG)["eingabe_hash"] != K["eingabe_hash"]


def test_schema_gueltig(K):
    jsonschema.validate({"schema": "wellen-radar/lauf@1", "kern": K}, SCHEMA)


def test_schema_gueltig_mit_trades_und_stundenkerzen():
    node_pflicht()
    B = reihe(1300, 11)  # so lang wie die echte RKLB-Historie, mit Trades in beiden Backtests
    r = kern({"RKLB": (B, stunden_aus(B[-120:]))}, 0.86, "2026-12-07", KONFIG)
    a = r["aktien"]["RKLB"]
    assert a["backtest"]["oos"]["trades"] > 0 and a["backtest"]["in_sample"]["trades"] > 0
    assert a["elliott"]["klein"] is not None and a["daten"]["stunden"] == 840
    jsonschema.validate({"schema": "wellen-radar/lauf@1", "kern": r}, SCHEMA)


def test_schema_ist_nicht_beliebig(K):
    falsch = json.loads(kanonisch(K))
    falsch["aktien"]["RKLB"]["ampel"]["farbe"] = "blau"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"schema": "wellen-radar/lauf@1", "kern": falsch}, SCHEMA)


def test_eur_umrechnung():
    B = reihe(600, 1)
    assert analysiere_aktie(KONFIG.watchlist[0], B, None, 0.86, KONFIG)["kurs"]["eur"] == pytest.approx(B[-1].c * 0.86)


def test_kopf_des_kerns(K):
    assert K["kern_version"] == KERN_VERSION == "1.0.0"
    assert K["konfig_hash"] == konfig_hash(KONFIG) and K["fx"] == {"usd_eur": 0.86, "datum": "2026-12-07"}
    ohne = {x: y for x, y in K.items() if x != "kern_hash"}
    assert K["kern_hash"] == hashlib.sha256(kanonisch(ohne)).hexdigest()


def test_eingabe_hash_unabhaengig_von_ganzzahl_oder_kommazahl():
    ganz = [bar(d, 10, v=1000) for d in ("2024-01-02", "2024-01-03")]
    komma = [bar(d, 10.0, v=1000.0) for d in ("2024-01-02", "2024-01-03")]
    assert kern({"RKLB": (ganz, None)}, 0.86, "2026-12-07", KONFIG)["eingabe_hash"] == \
        kern({"RKLB": (komma, None)}, 0.86, "2026-12-07", KONFIG)["eingabe_hash"]


def test_kanonisch_sortiert_und_rundet_auf_10_stellen():
    assert kanonisch({"b": 1.0, "a": [0.1 + 0.2, True, None, "ä", 3]}) == '{"a":[0.3,true,null,"ä",3],"b":1.0}'.encode()


@pytest.mark.parametrize("x", [float("nan"), float("inf")])
def test_kanonisch_lehnt_nan_ab(x):
    with pytest.raises(ValueError):
        kanonisch({"x": x})


def test_aktie_enthaelt_alle_bloecke(K):
    a = K["aktien"]["RKLB"]
    assert set(a) == {"name", "daten", "kurs", "indikatoren", "fibonacci", "setup", "wahrscheinlichkeiten",
                      "backtest", "elliott", "ampel", "hinweise"}
    assert [w["horizont"] for w in a["wahrscheinlichkeiten"]] == [5, 10, 20]
    assert a["daten"]["kerzen"] == 600 and a["kurs"]["usd"] == float(f"{EIN['RKLB'][0][-1].c:.10g}")  # kanonisch gerundet
    assert a["indikatoren"]["atr14_pct"] == pytest.approx(a["indikatoren"]["atr14"] / a["kurs"]["usd"])


def test_kerzen_vor_dem_startdatum_werden_gemeldet(K):  # Testreihen beginnen 2020, RKLB zählt ab 2021-08-25
    assert any("Startdatum 2021-08-25" in w for w in K["aktien"]["RKLB"]["daten"]["warnungen"])


def _halbiert_ab(bars, i):
    """Simuliert einen 2:1-Split in nicht angepassten Daten: ab Index i alle Preise halbiert."""
    return bars[:i] + [dataclasses.replace(b, o=b.o / 2, h=b.h / 2, l=b.l / 2, c=b.c / 2) for b in bars[i:]]


def test_kurssprung_im_letzten_jahr_steht_bei_der_ampel():  # Review I2
    B = _halbiert_ab(reihe(300, 1), 290)
    a = analysiere_aktie(KONFIG.watchlist[0], B, None, 0.86, KONFIG)
    assert any(g.startswith("Datenwarnung: Kurssprung") and B[290].datum in g for g in a["ampel"]["gruende"])


def test_alter_kurssprung_nur_bei_den_datenwarnungen():
    B = _halbiert_ab(reihe(600, 1), 100)
    a = analysiere_aktie(KONFIG.watchlist[0], B, None, 0.86, KONFIG)
    assert any(w.startswith("Kurssprung") and B[100].datum in w for w in a["daten"]["warnungen"])
    assert not any("Kurssprung" in g for g in a["ampel"]["gruende"])


def test_vorlaeufige_kerze_ist_gekennzeichnet():
    B = reihe(600, 1) + [bar("2026-12-08", 60.0, vorlaeufig=True)]
    a = analysiere_aktie(KONFIG.watchlist[0], B, None, 0.86, KONFIG)
    assert a["daten"]["vorlaeufig"] is True and a["kurs"] == {"usd": 60.0, "eur": 60.0 * 0.86, "datum": "2026-12-08", "vorlaeufig": True}


@pytest.mark.parametrize("kaputt, grund", [
    (reihe(100, 3) + [reihe(100, 3)[-1]], "doppelt"),
    (reihe(99, 3) + [dataclasses.replace(reihe(100, 3)[-1], c=float("nan"))], "positiv"),
    ([], "Keine Tageskerzen"),
])
def test_datenfehler_einer_aktie_stoppt_die_anderen_nicht(kaputt, grund):
    r = kern({"RKLB": (reihe(300, 1), None), "QBTS": (kaputt, None)}, 0.86, "2026-12-07", KONFIG)
    assert grund in r["aktien"]["QBTS"]["fehler"] and r["aktien"]["QBTS"]["name"] == "D-Wave Quantum"
    assert "ampel" in r["aktien"]["RKLB"]
    jsonschema.validate({"schema": "wellen-radar/lauf@1", "kern": r}, SCHEMA)


@pytest.mark.parametrize("usd_eur, fx_datum", [(0, "2026-12-07"), (-0.86, "2026-12-07"), (float("nan"), "2026-12-07"),
                                               (0.86, "07.12.2026"), (0.86, None)])
def test_wechselkurs_und_datum_werden_geprueft(usd_eur, fx_datum):
    with pytest.raises(ValueError):
        kern(EIN, usd_eur, fx_datum, KONFIG)


def test_symbol_ausserhalb_der_watchlist_ist_fehler():
    with pytest.raises(ValueError, match="TSLA"):
        kern({"TSLA": (reihe(100, 1), None)}, 0.86, "2026-12-07", KONFIG)
