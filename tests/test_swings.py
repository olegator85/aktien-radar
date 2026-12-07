import pytest

from hilfen import bar, engine_pivots, flach, handelstage, reihe
from morgen.kern.swings import Pivot, fib_aus, fibonacci, swing_schwelle, zigzag


def _reihe_aus(preise):
    return [bar(d, p) for d, p in zip(handelstage(len(preise)), preise)]


HANDREIHE = [100, 115, 130, 115, 100, 112, 125]


def test_fibonacci_100_auf_200():
    f = fib_aus(Pivot(0, "2024-01-02", 100.0, "L", False), Pivot(9, "2024-01-15", 200.0, "H", True))
    assert [r["preis"] for r in f["retracements"]] == pytest.approx([176.4, 161.8, 150.0, 138.2, 121.4])
    assert [e["preis"] for e in f["erweiterungen"]] == pytest.approx([227.2, 261.8])
    assert f["richtung"] == "auf" and f["bis"]["vorlaeufig"] is True
    assert f["von"] == {"datum": "2024-01-02", "preis": 100.0}
    assert [r["f"] for r in f["retracements"]] == [0.236, 0.382, 0.5, 0.618, 0.786]


def test_fibonacci_abwaerts():
    f = fib_aus(Pivot(0, "2024-01-02", 200.0, "H", False), Pivot(5, "2024-01-09", 100.0, "L", False))
    assert f["richtung"] == "ab"
    assert f["retracements"][2]["preis"] == pytest.approx(150.0)
    assert f["erweiterungen"][1]["preis"] == pytest.approx(200.0 - 100.0 * 1.618)


def test_zigzag_handreihe():  # 100 → 130 → 100 → 125 bei 20 %: Pivots L100, H130, L100, H125 (vorläufig)
    p = zigzag(_reihe_aus(HANDREIHE), 0.2)
    assert [(x.i, x.typ, x.preis, x.vorlaeufig) for x in p] == \
        [(0, "L", 100, False), (2, "H", 130, False), (4, "L", 100, False), (6, "H", 125, True)]
    assert p[1].datum == handelstage(3)[2]


def test_swing_schwelle_mindestens_10_prozent():
    assert swing_schwelle(flach(100)) == 0.10


def test_swing_schwelle_aus_atr():
    b = [bar(d, 100, h=105, l=95) for d in handelstage(30)]  # ATR14 = 10
    assert swing_schwelle(b) == pytest.approx(0.25)


def test_fibonacci_vom_letzten_swing():
    f = fibonacci(_reihe_aus(HANDREIHE))
    assert f["von"]["preis"] == 100 and f["bis"]["preis"] == 125 and f["bis"]["vorlaeufig"] is True


def test_fibonacci_ohne_swing_ist_none():
    assert fibonacci(flach(100)) is None and fibonacci([]) is None


@pytest.mark.parametrize("seed", [1, 7, 42])
def test_kreuztest_zigzag(seed):
    b = reihe(800, seed)
    assert [(p.i, p.typ, p.preis, p.vorlaeufig) for p in zigzag(b, 0.1)] == engine_pivots(b, 0.1)
