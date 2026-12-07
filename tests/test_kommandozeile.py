import json
import subprocess
import sys

import pytest

from hilfen import WURZEL, reihe, stunden_aus
from morgen.__main__ import main
from morgen.kerzen_csv import schreibe_csv


def test_kern_ueber_die_kommandozeile(tmp_path):
    tage = reihe(600, 1)
    schreibe_csv(tmp_path / "RKLB_1d.csv", tage)
    schreibe_csv(tmp_path / "RKLB_1h.csv", stunden_aus(tage[-60:]))
    aus = tmp_path / "kern.json"
    assert main(["kern", "--tage", f"RKLB={tmp_path / 'RKLB_1d.csv'}", "--stunden", f"RKLB={tmp_path / 'RKLB_1h.csv'}",
                 "--usd-eur", "0.86", "--aus", str(aus)]) == 0
    k = json.loads(aus.read_text(encoding="utf-8"))
    rklb = k["aktien"]["RKLB"]
    assert rklb["daten"]["von"] == "2021-08-25"  # Vorgeschichte vor dem Startdatum abgeschnitten
    assert not any("Startdatum" in w for w in rklb["daten"]["warnungen"])
    assert rklb["daten"]["stunden"] == 420 and k["fx"] == {"usd_eur": 0.86, "datum": tage[-1].datum}


def test_unbekanntes_symbol_bricht_ab(tmp_path):
    schreibe_csv(tmp_path / "x.csv", reihe(10, 1))
    with pytest.raises(SystemExit):
        main(["kern", "--tage", f"TSLA={tmp_path / 'x.csv'}", "--usd-eur", "0.86"])


def test_python_m_morgen():
    r = subprocess.run([sys.executable, "-m", "morgen", "kern", "--help"], cwd=WURZEL, capture_output=True, text=True)
    assert r.returncode == 0 and "--usd-eur" in r.stdout
