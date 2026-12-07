import math

import pytest

from hilfen import KONFIG, bar, flach, handelstage, reihe, signale_an, steigende_reihe, verfaelscht
from morgen.kern.backtest import backtest, max_drawdown, signale_walk_forward, simuliere
from morgen.kern.setup import merkmale

B, K = reihe(600, 11), KONFIG.kosten


def test_einstieg_zum_naechsten_eroeffnungskurs():
    t = simuliere(B, signale_an(len(B), 10), h=5, kosten=K)["liste"][0]
    assert t["einstieg"] == pytest.approx(B[11].o * 1.002)
    assert t["ausstieg"] == pytest.approx(B[15].c * 0.998)
    assert (t["signal_datum"], t["einstieg_datum"], t["ausstieg_datum"]) == (B[10].datum, B[11].datum, B[15].datum)


def test_kosten_bei_flachen_kursen():  # 2 × 0,2 % Slippage + 2 × 1 €/1.000 € ≈ −0,6 %
    F = flach(100)
    r = simuliere(F, signale_an(len(F), 10, 40), h=5, kosten=K)
    assert r["trefferquote"] == 0 and r["avg_verlust"] == pytest.approx(-0.006, abs=2e-4)
    assert r["trades"] == 2 and r["avg_gewinn"] is None


def test_max_drawdown():
    assert max_drawdown([1.0, 1.2, 0.9, 1.1]) == pytest.approx(0.25)
    assert max_drawdown([1.0, 1.1, 1.2]) == 0.0 and max_drawdown([]) == 0.0


def test_keine_ueberlappenden_positionen():
    assert simuliere(B, ["gruen"] * len(B), h=10, kosten=K)["trades"] == (len(B) - 1) // 10


def test_neues_signal_am_ausstiegstag_zaehlt():
    assert simuliere(B, signale_an(len(B), 10, 15), h=5, kosten=K)["trades"] == 2
    assert simuliere(B, signale_an(len(B), 10, 14), h=5, kosten=K)["trades"] == 1


def test_unfertiger_trade_zaehlt_nicht():
    assert simuliere(B, signale_an(len(B), len(B) - 3), h=5, kosten=K)["trades"] == 0


def test_kennzahlen_bei_stetigem_anstieg():
    S = steigende_reihe(100)
    r = simuliere(S, signale_an(len(S), 10, 30, 50), h=10, kosten=K)
    renditen = [x["rendite"] for x in r["liste"]]
    assert r["trades"] == 3 and r["trefferquote"] == 1.0 and r["avg_verlust"] is None
    assert r["avg_gewinn"] == pytest.approx(sum(renditen) / 3)
    assert r["rendite"] == pytest.approx(math.prod(1 + x for x in renditen) - 1)
    # einziger Rückgang: die Kosten am Einstiegstag (Slippage und eine Gebühr)
    s, g = K.slippage_je_seite, K.gebuehr_eur_je_order / K.positionsgroesse_eur
    assert r["max_drawdown"] == pytest.approx(1 - (1 / (1 + s) - g))


def test_drawdown_auch_innerhalb_eines_trades():  # Review I1: Tagesschlüsse zählen, nicht nur das Trade-Ende
    preise = [100] * 5 + [70] * 3 + [102] * 5
    b = [bar(d, p) for d, p in zip(handelstage(len(preise)), preise)]
    r = simuliere(b, signale_an(len(b), 0), h=10, kosten=K)
    s, g = K.slippage_je_seite, K.gebuehr_eur_je_order / K.positionsgroesse_eur
    assert r["trades"] == 1 and r["rendite"] > 0
    assert r["max_drawdown"] == pytest.approx(1 - (70 / (100 * (1 + s)) - g))


def test_ohne_signale_keine_trades():
    r = simuliere(B, [None] * len(B), h=10, kosten=K)
    assert (r["trades"], r["trefferquote"], r["avg_gewinn"], r["avg_verlust"], r["rendite"], r["max_drawdown"]) == \
        (0, None, None, None, 0.0, 0.0)


def test_walk_forward_ohne_vorwissen():
    s = signale_walk_forward(B, merkmale(B), KONFIG)
    B2 = B[:400] + [verfaelscht(x) for x in B[400:]]
    assert signale_walk_forward(B2, merkmale(B2), KONFIG)[:400] == s[:400]


def test_walk_forward_erst_nach_der_aufwaermzeit():
    s = signale_walk_forward(B, merkmale(B), KONFIG)
    assert len(s) == len(B) and s[:250] == [None] * 250 and set(s[250:]) <= {"gruen", "gelb", "rot"}


def test_vorlaeufige_kerze_nicht_im_backtest():
    mit = B + [bar("2026-12-08", B[-1].c * 1.3, vorlaeufig=True)]
    assert backtest(mit, merkmale(mit), KONFIG) == backtest(B, merkmale(B), KONFIG)


def test_backtest_aufbau():
    r = backtest(B, merkmale(B), KONFIG)
    assert set(r) == {"horizont", "von", "bis", "oos", "in_sample", "kaufen_und_halten"}
    assert (r["horizont"], r["von"], r["bis"]) == (10, B[250].datum, B[-1].datum)


def test_kaufen_und_halten_im_selben_zeitraum():
    S = steigende_reihe(300)
    kh = backtest(S, merkmale(S), KONFIG)["kaufen_und_halten"]
    erwartet = (S[-1].c * 0.998) / (S[251].o * 1.002) - 1 - 2 * 1.0 / 1000
    assert kh["rendite"] == pytest.approx(erwartet) and kh["max_drawdown"] == 0.0


def test_zu_kurze_historie():
    r = backtest(B[:200], merkmale(B[:200]), KONFIG)
    assert r["oos"]["trades"] == 0 and r["kaufen_und_halten"] is None and r["von"] is None
