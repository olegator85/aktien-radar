from hilfen import KONFIG
from morgen.kern.ampel import ampel


def _w(p_auf, p_ab, n=40, basis_auf=0.25, basis_ab=0.25):
    return {"horizont": 10, "schwelle_auf": 0.08, "schwelle_ab": 0.08, "n": n, "p_auf": p_auf, "p_ab": p_ab,
            "basis": {"n": 100, "p_auf": basis_auf, "p_ab": basis_ab}}


def test_genau_10_prozentpunkte_vorsprung_ist_gruen():  # 0,3 − 0,2 ergibt in Gleitkomma 0,0999…
    assert ampel(_w(0.3, 0.2, basis_auf=0.25), "auf", KONFIG)["farbe"] == "gruen"


def test_9_9_prozentpunkte_sind_gelb():
    assert ampel(_w(0.399, 0.3, basis_auf=0.2), "auf", KONFIG)["farbe"] == "gelb"


def test_zu_wenig_faelle_ist_gelb():
    g = ampel(_w(0.6, 0.1, n=29), "auf", KONFIG)
    assert g["farbe"] == "gelb" and g["gruende"] == ["zu wenig vergleichbare Fälle (n = 29, nötig 30)"]


def test_ohne_faelle_ist_gelb():
    assert ampel(_w(None, None, n=0), "auf", KONFIG)["farbe"] == "gelb"


def test_abwaertstrend_verhindert_gruen():
    g = ampel(_w(0.5, 0.2), "ab", KONFIG)
    assert g["farbe"] == "gelb" and "Abwärtstrend verhindert Grün" in g["gruende"]


def test_zu_nah_an_der_basis_ist_gelb():
    g = ampel(_w(0.5, 0.2, basis_auf=0.46), "auf", KONFIG)
    assert g["farbe"] == "gelb" and "Anstieg nur 4,0 Prozentpunkte über der Basisrate (nötig 5)" in g["gruende"]


def test_rot_bei_klarem_rueckgang_auch_im_aufwaertstrend():
    assert ampel(_w(0.2, 0.45, basis_ab=0.35), "auf", KONFIG)["farbe"] == "rot"


def test_rot_braucht_abstand_zur_basis():
    assert ampel(_w(0.2, 0.45, basis_ab=0.42), "gemischt", KONFIG)["farbe"] == "gelb"


def test_kein_klarer_vorsprung_wird_begruendet():
    g = ampel(_w(0.35, 0.3), "gemischt", KONFIG)
    assert g["farbe"] == "gelb" and "kein klarer Vorsprung (5,0 Prozentpunkte, nötig 10)" in g["gruende"]


def test_gruende_bei_gruen_nennen_die_zahlen():
    g = ampel(_w(0.45, 0.30, n=34, basis_auf=0.36), "auf", KONFIG)
    assert g == {"farbe": "gruen", "gruende": [
        "Nach 10 Tagen: über +8 % in 45,0 % der Fälle, unter -8 % in 30,0 % (n = 34)",
        "Vorsprung für Anstieg 15,0 Prozentpunkte (nötig 10)",
        "Anstieg 9,0 Prozentpunkte über der Basisrate (nötig 5)",
    ]}
