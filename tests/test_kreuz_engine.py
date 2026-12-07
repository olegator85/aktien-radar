"""Kreuztests: Python und engine.js müssen bitgenau dieselben Werte liefern (braucht Node, in CI Pflicht)."""
import pytest

from hilfen import engine, reihe
from morgen.kern.indikatoren import atr, ema, rsi, sma


@pytest.mark.parametrize("seed", [1, 7, 42])
def test_kreuztest_indikatoren_bitgenau(seed):
    b = reihe(600, seed)
    js = engine("indikatoren", bars=b)
    c = [x.c for x in b]
    for n in (20, 50, 200):
        assert sma(c, n) == js[f"sma{n}"]
        assert ema(c, n) == js[f"ema{n}"]
    assert rsi(c, 14) == js["rsi14"]
    assert atr(b, 14) == js["atr14"]
