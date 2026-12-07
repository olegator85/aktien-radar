import pytest

from hilfen import bar
from morgen.kern.bars import pruefe


def test_doppelter_tag_ist_fehler():
    with pytest.raises(ValueError, match="doppelt"):
        pruefe([bar("2024-01-02", 10), bar("2024-01-02", 11)])


def test_tage_muessen_aufsteigen():
    with pytest.raises(ValueError, match="aufsteigend"):
        pruefe([bar("2024-01-03", 10), bar("2024-01-02", 11)])


def test_datum_im_iso_format():
    with pytest.raises(ValueError, match="Datum"):
        pruefe([bar("2024-1-2", 10)])


def test_split_sprung_wird_gemeldet():
    assert pruefe([bar("2024-01-02", 100), bar("2024-01-03", 10)]) == \
        ["Kurssprung -90,0 % am 2024-01-03: möglicher Split oder Datenfehler"]


def test_anstieg_ueber_60_prozent_wird_gemeldet():
    assert pruefe([bar("2024-01-02", 10), bar("2024-01-03", 25)]) == \
        ["Kurssprung +150,0 % am 2024-01-03: möglicher Split oder Datenfehler"]


@pytest.mark.parametrize("o, c, text", [(50, 50, "-50,0 %"), (50, 95, "-50,0 %"), (200, 200, "+100,0 %")])
def test_split_2_zu_1_und_umkehrsplit_werden_gemeldet(o, c, text):  # Review I2: auch die Eröffnung zählt
    assert pruefe([bar("2024-01-02", 100), bar("2024-01-03", c, o=o, h=max(o, c), l=min(o, c))]) == \
        [f"Kurssprung {text} am 2024-01-03: möglicher Split oder Datenfehler"]


def test_grosse_bewegung_unter_der_grenze_ist_keine_warnung():  # Faktor 0,6 in beide Richtungen
    assert pruefe([bar("2024-01-02", 100), bar("2024-01-03", 61), bar("2024-01-04", 100)]) == []


def test_normaler_tag_ist_keine_warnung():
    assert pruefe([bar("2024-01-02", 10), bar("2024-01-03", 15)]) == []


def test_vorlaeufige_kerze_nur_am_ende():
    with pytest.raises(ValueError, match="vorläufig"):
        pruefe([bar("2024-01-02", 10, vorlaeufig=True), bar("2024-01-03", 11)])


def test_vorlaeufige_kerze_am_ende_ist_erlaubt():
    assert pruefe([bar("2024-01-02", 10), bar("2024-01-03", 11, vorlaeufig=True)]) == []


def test_hoch_unter_schluss_ist_fehler():
    with pytest.raises(ValueError, match="Hoch"):
        pruefe([bar("2024-01-02", 10, h=9)])


def test_tief_ueber_eroeffnung_ist_fehler():
    with pytest.raises(ValueError, match="Tief"):
        pruefe([bar("2024-01-02", 10, o=9, h=11, l=9.5)])


@pytest.mark.parametrize("preis", [0.0, -1.0, float("nan"), float("inf")])
def test_kurs_muss_positiv_und_endlich_sein(preis):
    with pytest.raises(ValueError, match="positiv"):
        pruefe([bar("2024-01-02", preis)])


@pytest.mark.parametrize("volumen", [-1.0, float("nan")])
def test_volumen_darf_nicht_negativ_sein(volumen):
    with pytest.raises(ValueError, match="Volumen"):
        pruefe([bar("2024-01-02", 10, v=volumen)])


def test_leere_reihe_hat_keine_warnungen():
    assert pruefe([]) == []
