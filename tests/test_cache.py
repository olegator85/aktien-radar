import dataclasses

import pytest

from hilfen import FalscheKurse, reihe
from morgen.config import Aktie
from morgen.daten.cache import aktualisiere
from morgen.daten.twelvedata import DatenFehler
from morgen.kerzen_csv import lies_csv, schreibe_csv

AKTIE = Aktie("RKLB", "Rocket Lab", "2000-01-01")


def zehn_jahre_vor(datum: str) -> str:
    return f"{int(datum[:4]) - 10}{datum[4:]}"


def test_erster_abruf_laedt_ab_startdatum_und_speichert(tmp_path):
    b = reihe(300, 1)
    q = FalscheKurse({"RKLB": b})
    assert aktualisiere(AKTIE, tmp_path, q, b[-1].datum, 10) == (b, [])
    assert q.aufrufe == [("tageskerzen", "RKLB", zehn_jahre_vor(b[-1].datum))]
    assert lies_csv(tmp_path / "RKLB_1d.csv") == b


def test_startdatum_der_aktie_begrenzt_den_ersten_abruf(tmp_path):
    b = reihe(300, 1)
    q = FalscheKurse({"RKLB": b})
    bars, _ = aktualisiere(Aktie("RKLB", "Rocket Lab", b[100].datum), tmp_path, q, b[-1].datum, 10)
    assert q.aufrufe == [("tageskerzen", "RKLB", b[100].datum)] and bars == b[100:]


def test_zweiter_abruf_laedt_ab_dem_fuenftletzten_tag(tmp_path):
    b = reihe(300, 1)
    schreibe_csv(tmp_path / "RKLB_1d.csv", b[:290])
    q = FalscheKurse({"RKLB": b})
    assert aktualisiere(AKTIE, tmp_path, q, b[-1].datum, 10) == (b, [])
    assert q.aufrufe == [("tageskerzen", "RKLB", b[285].datum)]
    assert lies_csv(tmp_path / "RKLB_1d.csv") == b


def test_korrektur_der_letzten_tage_wird_uebernommen(tmp_path):
    b = reihe(300, 1)
    schreibe_csv(tmp_path / "RKLB_1d.csv", b[:290])
    x = b[289]
    neu = b[:289] + [dataclasses.replace(x, c=x.c * 1.005, h=max(x.h, x.c * 1.005))] + b[290:]
    assert aktualisiere(AKTIE, tmp_path, FalscheKurse({"RKLB": neu}), b[-1].datum, 10) == (neu, [])


def test_rueckwirkender_split_laedt_alles_neu(tmp_path):
    b = reihe(300, 1)
    schreibe_csv(tmp_path / "RKLB_1d.csv", b[:290])
    angepasst = [dataclasses.replace(x, o=x.o * 2 / 3, h=x.h * 2 / 3, l=x.l * 2 / 3, c=x.c * 2 / 3, v=x.v * 1.5)
                 for x in b]
    q = FalscheKurse({"RKLB": angepasst})
    bars, warnungen = aktualisiere(AKTIE, tmp_path, q, b[-1].datum, 10)
    assert [a[2] for a in q.aufrufe] == [b[285].datum, zehn_jahre_vor(b[-1].datum)]
    assert bars == angepasst and lies_csv(tmp_path / "RKLB_1d.csv") == angepasst
    assert warnungen == ["Kurse im Cache weichen um bis zu 33,3 % ab: Historie neu geladen "
                         "(z. B. Split rückwirkend angepasst)"]


def test_laufender_tag_wird_nie_gespeichert(tmp_path):
    b = reihe(300, 1)
    bars, _ = aktualisiere(AKTIE, tmp_path, FalscheKurse({"RKLB": b}), b[-2].datum, 10)
    assert bars == b[:-1] and lies_csv(tmp_path / "RKLB_1d.csv") == b[:-1]


def test_nach_zehn_jahren_abgeschnitten(tmp_path):
    b = reihe(2800, 1)  # gut elf Jahre
    schreibe_csv(tmp_path / "RKLB_1d.csv", b[:2790])
    bars, _ = aktualisiere(AKTIE, tmp_path, FalscheKurse({"RKLB": b}), b[-1].datum, 10)
    assert bars == [x for x in b if x.datum >= zehn_jahre_vor(b[-1].datum)] and len(bars) < len(b)


def test_datenfehler_schreibt_keinen_cache(tmp_path):
    b = reihe(300, 1)
    schreibe_csv(tmp_path / "RKLB_1d.csv", b[:290])
    vorher = (tmp_path / "RKLB_1d.csv").read_bytes()
    with pytest.raises(ValueError, match="doppelt"):
        aktualisiere(AKTIE, tmp_path, FalscheKurse({"RKLB": b[:295] + [b[294]] + b[295:]}), b[-1].datum, 10)
    assert (tmp_path / "RKLB_1d.csv").read_bytes() == vorher


def test_keine_kerzen_ist_datenfehler(tmp_path):
    with pytest.raises(DatenFehler, match="RKLB"):
        aktualisiere(AKTIE, tmp_path, FalscheKurse({"RKLB": []}), "2026-12-07", 10)
    assert not (tmp_path / "RKLB_1d.csv").exists()


def test_unlesbarer_cache_wird_neu_geladen(tmp_path):
    # z. B. eine Datei, deren Schreiben abbrach: die Aktie darf nicht dauerhaft ausfallen
    b = reihe(300, 1)
    (tmp_path / "RKLB_1d.csv").write_text("datum,o,h,l,c,v,vorlaeufig\n2021-01-04,1.0,2", encoding="utf-8")
    q = FalscheKurse({"RKLB": b})
    bars, warnungen = aktualisiere(AKTIE, tmp_path, q, b[-1].datum, 10)
    assert bars == b and lies_csv(tmp_path / "RKLB_1d.csv") == b
    assert warnungen == ["Cache der Tageskerzen war unlesbar: Historie neu geladen"]
    assert q.aufrufe == [("tageskerzen", "RKLB", zehn_jahre_vor(b[-1].datum))]


def test_abgebrochenes_schreiben_laesst_die_alte_datei_heil(tmp_path):
    pfad = tmp_path / "RKLB_1d.csv"
    alt, neu = reihe(10, 1), reihe(20, 2)
    schreibe_csv(pfad, alt)
    kaputt = neu[:15] + [dataclasses.replace(neu[15], o="kein Kurs")] + neu[16:]
    with pytest.raises(ValueError):
        schreibe_csv(pfad, kaputt)
    assert lies_csv(pfad) == alt
    assert [p.name for p in tmp_path.iterdir()] == ["RKLB_1d.csv"]
