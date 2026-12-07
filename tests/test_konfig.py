import json
from pathlib import Path

import pytest

from morgen.config import konfig_hash, lade_konfig

STANDARD = Path(__file__).resolve().parent.parent / "config" / "morgen.json"


def _schreibe(tmp_path, aenderung):
    roh = json.loads(STANDARD.read_text(encoding="utf-8"))
    aenderung(roh)
    pfad = tmp_path / "konfig.json"
    pfad.write_text(json.dumps(roh), encoding="utf-8")
    return pfad


def test_standardkonfig():
    k = lade_konfig(STANDARD)
    assert [a.symbol for a in k.watchlist] == ["RKLB", "QBTS", "IONQ"]
    assert k.horizonte == [5, 10, 20] and k.min_n == 30 and k.historie_jahre_max == 10
    assert k.schwellen[10] == (0.08, 0.08)


def test_standardwerte_wie_im_plan():
    k = lade_konfig(STANDARD)
    assert [a.ab_datum for a in k.watchlist] == ["2021-08-25", "2022-08-08", "2021-10-01"]
    assert k.schwellen == {5: (0.05, 0.05), 10: (0.08, 0.08), 20: (0.12, 0.12)}
    assert (k.ampel.horizont, k.ampel.mindestvorsprung, k.ampel.mindest_ueber_basis) == (10, 0.10, 0.05)
    assert (k.kosten.gebuehr_eur_je_order, k.kosten.positionsgroesse_eur, k.kosten.slippage_je_seite) == (1.0, 1000.0, 0.002)
    assert (k.backtest.aufwaermtage, k.backtest.schritt_tage) == (250, 21)
    assert k.abklingzeit_min == 10 and k.ki.effort == "medium" and k.ki.prompt_version == 1


def test_unbekannter_schluessel_ist_fehler(tmp_path):
    with pytest.raises(ValueError, match="minn"):
        lade_konfig(_schreibe(tmp_path, lambda r: r.update(minn=3)))


def test_unbekannter_schluessel_in_teilkonfiguration_ist_fehler(tmp_path):
    with pytest.raises(ValueError, match="gebuehr"):
        lade_konfig(_schreibe(tmp_path, lambda r: r["kosten"].update(gebuehr=2)))


def test_fehlender_schluessel_ist_fehler(tmp_path):
    with pytest.raises(ValueError, match="min_n"):
        lade_konfig(_schreibe(tmp_path, lambda r: r.pop("min_n")))


def test_falscher_typ_ist_fehler(tmp_path):
    with pytest.raises(ValueError, match="min_n"):
        lade_konfig(_schreibe(tmp_path, lambda r: r.update(min_n="30")))


def test_schwelle_fuer_jeden_horizont_noetig(tmp_path):
    with pytest.raises(ValueError, match="20"):
        lade_konfig(_schreibe(tmp_path, lambda r: r["schwellen"].pop("20")))


def test_ampel_horizont_muss_ein_horizont_sein(tmp_path):
    with pytest.raises(ValueError, match="15"):
        lade_konfig(_schreibe(tmp_path, lambda r: r["ampel"].update(horizont=15)))


def test_symbol_nur_einmal(tmp_path):
    with pytest.raises(ValueError, match="RKLB"):
        lade_konfig(_schreibe(tmp_path, lambda r: r["watchlist"].append(dict(r["watchlist"][0]))))


def test_konfig_hash_ist_stabil_und_haengt_an_den_werten(tmp_path):
    h = konfig_hash(lade_konfig(STANDARD))
    assert len(h) == 64 and h == konfig_hash(lade_konfig(STANDARD))
    assert konfig_hash(lade_konfig(_schreibe(tmp_path, lambda r: r.update(min_n=31)))) != h


def test_ki_preise(tmp_path):
    assert lade_konfig(STANDARD).ki.preise_usd_je_mio_token == \
        {"eingabe": 4.0, "ausgabe": 20.0, "cache_lesen": 0.2, "cache_schreiben": 5.0}
    with pytest.raises(ValueError, match="preise_usd_je_mio_token"):
        lade_konfig(_schreibe(tmp_path, lambda r: r["ki"]["preise_usd_je_mio_token"].pop("cache_lesen")))
    with pytest.raises(ValueError, match="preise_usd_je_mio_token"):
        lade_konfig(_schreibe(tmp_path, lambda r: r["ki"]["preise_usd_je_mio_token"].update(ausgabe=-1)))
