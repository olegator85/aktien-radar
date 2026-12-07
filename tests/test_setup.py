import pytest

from hilfen import bar, flach, handelstage, reihe, steigende_reihe
from morgen.kern.setup import STUFEN, abstand_zone, merkmale, rsi_zone, volumen_zone


def test_kein_blick_in_die_zukunft():
    b = reihe(400, 3)
    voll = merkmale(b)
    for t in (80, 150, 399):
        assert merkmale(b[: t + 1])[t] == voll[t]


def test_erstes_merkmal_bei_index_69():  # SMA50 von vor 20 Tagen gibt es erst ab Index 69
    m = merkmale(reihe(100, 3))
    assert m[68] is None and set(m[69]) == {"trend", "rsi", "abstand", "volumen"}


def test_grenzen_rsi():  # RSI genau 35 und genau 65 gelten als "mitte"
    assert rsi_zone(35.0) == "mitte" and rsi_zone(65.0) == "mitte" and rsi_zone(34.99) == "tief"
    assert rsi_zone(65.01) == "hoch"


def test_grenzen_abstand_und_volumen():
    assert [abstand_zone(x) for x in (-1.01, -1.0, 1.0, 1.01)] == ["unter", "nah", "nah", "ueber"]
    assert [volumen_zone(x) for x in (0.79, 0.8, 1.2, 1.21)] == ["fallend", "normal", "normal", "steigend"]


def test_trend_auf_bei_stetigem_anstieg():
    assert merkmale(steigende_reihe(120))[119]["trend"] == "auf"


def test_stetiger_anstieg_alle_merkmale():
    assert merkmale(steigende_reihe(120))[119] == {"trend": "auf", "rsi": "hoch", "abstand": "ueber", "volumen": "normal"}


def test_stetiger_fall_alle_merkmale():
    b = [bar(d, 100 * 0.99**i) for i, d in enumerate(handelstage(120))]
    assert merkmale(b)[119] == {"trend": "ab", "rsi": "tief", "abstand": "unter", "volumen": "normal"}


def test_flache_kurse_ohne_spanne():  # ATR 0: Abstand gilt als "nah" statt Division durch null
    assert merkmale(flach(100, 100))[99] == {"trend": "gemischt", "rsi": "hoch", "abstand": "nah", "volumen": "normal"}


@pytest.mark.parametrize("vorher, nachher, erwartet", [(100, 300, "steigend"), (300, 100, "fallend")])
def test_volumen_merkmal(vorher, nachher, erwartet):
    b = [bar(d, 100 * 1.01**i, v=vorher if i < 60 else nachher) for i, d in enumerate(handelstage(80))]
    assert merkmale(b)[79]["volumen"] == erwartet


def test_lockerungsstufen():
    assert STUFEN == [("trend", "rsi", "abstand", "volumen"), ("trend", "rsi", "abstand"), ("trend", "rsi"), ("trend",), ()]
