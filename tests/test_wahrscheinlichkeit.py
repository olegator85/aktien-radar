import pytest

from hilfen import KONFIG, bar, handelstage, reihe, steigende_reihe, verfaelscht
from morgen.kern.setup import merkmale
from morgen.kern.wahrscheinlichkeit import faelle, schaetze, wahrscheinlichkeiten, wilson

HEUTE = {"trend": "auf", "rsi": "mitte", "abstand": "nah", "volumen": "normal"}


def _reihe_aus(preise):
    return [bar(d, p) for d, p in zip(handelstage(len(preise)), preise)]


def test_wilson_bekannte_werte():
    assert wilson(0, 10) == pytest.approx((0.0, 0.2775), abs=1e-4)
    assert wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    assert wilson(10, 10) == pytest.approx((0.7225, 1.0), abs=1e-4)


def test_wilson_ohne_faelle():
    assert wilson(0, 0) == (0.0, 1.0)


def test_entclusterung():  # Setup passt an 10 Tagen in Folge (Index 50–59), h = 5 → 2 unabhängige Fälle
    m = [None] * 50 + [HEUTE] * 10 + [None] * 41
    idx, n_tage = faelle(m, HEUTE, ("trend",), h=5, bis=100)
    assert idx == [50, 55] and n_tage == 10


def test_basis_zaehlt_alle_tage_mit_merkmalen():
    anders = {**HEUTE, "trend": "ab"}
    m = [None] * 50 + [HEUTE] * 5 + [anders] * 5 + [None] * 41
    assert faelle(m, HEUTE, ("trend",), h=5, bis=100) == ([50], 5)
    assert faelle(m, HEUTE, (), h=5, bis=100) == ([50, 55], 10)


def test_fall_zaehlt_nur_mit_ergebnis_bis_bis():
    assert faelle([HEUTE] * 101, HEUTE, ("trend",), h=5, bis=20) == ([0, 5, 10, 15], 16)


def test_ergebnisse_nach_bis_werden_nicht_benutzt():
    b = reihe(500, 5); m = merkmale(b)
    a = schaetze(b, m, m[300], 10, 0.08, 0.08, 30, bis=300)
    b2 = b[:301] + [verfaelscht(x) for x in b[301:]]
    assert schaetze(b2, merkmale(b2), m[300], 10, 0.08, 0.08, 30, bis=300) == a


def test_vorlaeufige_kerze_aendert_keine_fallzahlen():
    b = reihe(500, 5)
    ohne = wahrscheinlichkeiten(b, merkmale(b), merkmale(b)[-1], KONFIG)
    mit = b + [bar("2026-12-08", b[-1].c * 1.2, vorlaeufig=True)]
    w = wahrscheinlichkeiten(mit, merkmale(mit), merkmale(mit)[-1], KONFIG)
    assert [x["basis"] for x in w] == [x["basis"] for x in ohne]


def test_eine_zeile_je_horizont_mit_schwellen_aus_der_konfiguration():
    b = reihe(500, 5); m = merkmale(b)
    w = wahrscheinlichkeiten(b, m, m[-1], KONFIG)
    assert [(x["horizont"], x["schwelle_auf"], x["schwelle_ab"]) for x in w] == \
        [(5, 0.05, 0.05), (10, 0.08, 0.08), (20, 0.12, 0.12)]


def test_warnung_bei_kleinem_n():
    b = reihe(150, 9); m = merkmale(b)
    w = schaetze(b, m, m[-1], 10, 0.08, 0.08, 30)
    assert w["stufe"] == ["trend"] and w["warnung"] == "Weniger als 30 unabhängige Fälle – Ergebnis unsicher"


def test_stetiger_anstieg_ist_immer_auf():
    b = steigende_reihe(500); m = merkmale(b)
    w = schaetze(b, m, m[-1], 10, 0.08, 0.08, 30)
    assert w["stufe"] == ["trend", "rsi", "abstand", "volumen"] and (w["n"], w["n_tage"]) == (43, 421)
    assert (w["p_auf"], w["p_ab"], w["warnung"]) == (1.0, 0.0, None)
    assert w["p_auf_bereich"] == pytest.approx(list(wilson(43, 43)))
    assert w["basis"] == {"n": 43, "p_auf": 1.0, "p_ab": 0.0}


def test_hauptwert_ist_genaueste_stufe_mit_genug_faellen():
    b = steigende_reihe(400)
    m = [{"trend": "auf", "rsi": "mitte", "abstand": "nah" if t % 3 == 0 else "ueber",
          "volumen": "normal" if t % 9 == 0 else "steigend"} for t in range(400)]
    w = schaetze(b, m, m[0], 10, 0.08, 0.08, 30)
    assert w["stufe"] == ["trend", "rsi", "abstand"] and w["n"] == 33 and w["warnung"] is None
    assert [s["n"] for s in w["stufen"]] == [22, 33, 39, 39, 39]


def test_schwellen_gelten_streng_ueber_und_unter():  # Anforderung: „über +X %“ bzw. „unter −Y %“
    auf = _reihe_aus([8.0] * 10 + [9.0] * 30)   # +12,5 % genau
    ab = _reihe_aus([2.0] * 10 + [1.0] * 30)    # −50 % genau
    assert schaetze(auf, [HEUTE] * 40, HEUTE, 10, 0.125, 0.125, 1)["p_auf"] == 0.0
    assert schaetze(ab, [HEUTE] * 40, HEUTE, 10, 0.5, 0.5, 1)["p_ab"] == 0.0
    assert schaetze(auf, [HEUTE] * 40, HEUTE, 10, 0.12, 0.12, 1)["p_auf"] > 0


def test_ohne_merkmale_fuer_heute_gibt_es_nur_die_warnung():
    b = reihe(300, 2); m = merkmale(b)
    w = schaetze(b, m, None, 10, 0.08, 0.08, 30)
    assert w["n"] == 0 and w["p_auf"] is None and w["warnung"] is not None and w["basis"]["n"] > 0
