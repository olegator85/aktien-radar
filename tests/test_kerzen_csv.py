import pytest

from hilfen import bar, reihe, stunden_aus
from morgen.kerzen_csv import lies_csv, schreibe_csv, zuschneiden


def test_csv_hin_und_zurueck(tmp_path):
    b = reihe(50, 1) + [bar("2022-12-01", 50.5, vorlaeufig=True)]
    schreibe_csv(tmp_path / "RKLB_1d.csv", b)
    assert lies_csv(tmp_path / "RKLB_1d.csv") == b


def test_csv_ohne_spalte_vorlaeufig(tmp_path):
    pfad = tmp_path / "x.csv"
    pfad.write_text("datum,o,h,l,c,v\n2024-01-02,10,11,9,10.5,1000\n", encoding="utf-8")
    assert lies_csv(pfad) == [bar("2024-01-02", 10.5, o=10, h=11, l=9, v=1000)]


def test_csv_mit_fehlender_spalte_ist_fehler(tmp_path):
    pfad = tmp_path / "x.csv"
    pfad.write_text("datum,o,h,l,c\n2024-01-02,10,11,9,10.5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Spalte v fehlt"):
        lies_csv(pfad)


def test_zuschneiden_ab_startdatum():
    b = [bar(d, 10) for d in ("2021-08-24", "2021-08-25", "2021-08-26")]
    assert [x.datum for x in zuschneiden(b, "2021-08-25", 10)] == ["2021-08-25", "2021-08-26"]


def test_zuschneiden_auf_hoechstens_n_jahre():
    b = [bar(d, 10) for d in ("2014-12-05", "2014-12-07", "2020-01-02", "2024-12-07")]
    assert [x.datum for x in zuschneiden(b, "2000-01-01", 10)] == ["2014-12-07", "2020-01-02", "2024-12-07"]


def test_zuschneiden_stundenkerzen_nach_tag():
    s = stunden_aus([bar("2021-08-24", 10), bar("2021-08-25", 10)])
    assert len(zuschneiden(s, "2021-08-25", 10)) == 7 and zuschneiden([], "2021-08-25", 10) == []
