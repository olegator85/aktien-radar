import pytest

from hilfen import bar, handelstage
from morgen.kern.indikatoren import atr, ema, rsi, sma, volumentrend


def test_sma_einfach():
    assert sma([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]


def test_ema_startet_mit_erstem_wert_wie_engine():
    e = ema([10, 11, 12], 2)
    assert e[0] is None and e[1:] == pytest.approx([10.666666666666666, 11.555555555555555])


def test_rsi_nur_anstiege():
    r = rsi([float(i) for i in range(1, 21)])
    assert r[:14] == [None] * 14 and r[14:] == [100.0] * 6


def test_rsi_wilder_glaettung():
    c = [1.0 if i % 2 == 0 else 2.0 for i in range(16)]  # 7 Anstiege und 7 Rückgänge um 1, dann +1
    r = rsi(c)
    assert r[13] is None and r[14] == pytest.approx(50.0)
    assert r[15] == pytest.approx(100 - 100 * 6.5 / 14)


def test_atr_erste_kerze_ist_spanne():
    assert atr([bar("2024-01-02", 10, h=12, l=9)])[0] == 3.0


def test_atr_wilder_mit_kurslucke():
    b = [bar("2024-01-02", 10, h=12, l=9), bar("2024-01-03", 15, h=16, l=14)]  # wahre Spanne 6
    assert atr(b)[1] == pytest.approx((3.0 * 13 + 6) / 14)


def test_volumentrend_20_zu_60_tage():
    b = [bar(d, 10, v=100 if i < 40 else 300) for i, d in enumerate(handelstage(60))]
    vt = volumentrend(b)
    assert vt[58] is None and vt[59] == pytest.approx(300 / ((40 * 100 + 20 * 300) / 60))


def test_volumentrend_ohne_volumen_ist_none():
    b = [bar(d, 10, v=0) for d in handelstage(60)]
    assert volumentrend(b)[59] is None
