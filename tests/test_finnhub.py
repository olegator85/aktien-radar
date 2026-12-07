import json
from datetime import datetime

from hilfen import UTC, FalschesNetz
from morgen.daten.finnhub import Finnhub, ki_eingaben

HEUTE = "2026-12-07"


def _news(n: int) -> bytes:
    basis = int(datetime(2026, 12, 1, 12, 0, tzinfo=UTC).timestamp())
    titel = [f"Titel {i}" for i in range(n - 1)] + [f"Titel {n - 2}"]  # die neueste Meldung doppelt
    return json.dumps([{"category": "company", "datetime": basis + i * 3600, "headline": titel[i], "id": i,
                        "image": "", "related": "RKLB", "source": "Quelle", "summary": "x" * 400,
                        "url": f"https://example.com/{i}"} for i in range(n)]).encode()


def test_ohne_schluessel_leer_mit_hinweis():
    assert ki_eingaben(Finnhub(None), "RKLB", HEUTE) == \
        {"news": [], "termine": [], "hinweise": ["Kein Finnhub-Schlüssel: keine News und Termine"]}


def test_news_neueste_zuerst_hoechstens_acht():
    news = Finnhub("k", http=FalschesNetz((200, _news(10)))).news("RKLB", HEUTE)
    assert [n["titel"] for n in news] == [f"Titel {i}" for i in (8, 7, 6, 5, 4, 3, 2, 1)]
    erste = news[0]
    assert set(erste) == {"titel", "quelle", "datum", "zusammenfassung", "url"}
    assert erste["datum"] == "2026-12-01" and erste["quelle"] == "Quelle" and erste["url"] == "https://example.com/9"
    assert len(erste["zusammenfassung"]) == 300 and erste["zusammenfassung"].endswith("…")


def test_news_zeitraum():
    netz = FalschesNetz((200, b"[]"))
    assert Finnhub("k", http=netz).news("RKLB", HEUTE) == []
    assert netz.urls[0].startswith("https://finnhub.io/api/v1/company-news?")
    for teil in ("symbol=RKLB", "from=2026-11-30", "to=2026-12-07"):
        assert teil in netz.urls[0]


def test_termine_nur_kuenftige_im_zeitraum():
    kalender = {"earningsCalendar": [
        {"date": "2027-03-10", "hour": "", "quarter": 4, "symbol": "RKLB", "year": 2026},
        {"date": "2026-12-01", "hour": "amc", "quarter": 3, "symbol": "RKLB", "year": 2026},
        {"date": "2027-02-26", "hour": "amc", "quarter": 4, "symbol": "RKLB", "year": 2026},
        {"date": "2026-12-08", "hour": "bmo", "quarter": 3, "symbol": "RKLB", "year": 2026}]}
    netz = FalschesNetz((200, json.dumps(kalender).encode()))
    assert Finnhub("k", http=netz).termine("RKLB", HEUTE) == [
        {"art": "Quartalszahlen", "datum": "2026-12-08", "zeit": "vor Börsenbeginn"},
        {"art": "Quartalszahlen", "datum": "2027-02-26", "zeit": "nach Börsenschluss"}]
    assert "from=2026-12-07" in netz.urls[0] and "to=2027-03-07" in netz.urls[0]


def test_ungueltiger_schluessel_wird_hinweis():
    fh = Finnhub("k", http=FalschesNetz((401, b'{"error":"Invalid API key"}')))
    assert ki_eingaben(fh, "RKLB", HEUTE) == {"news": [], "termine": [], "hinweise": [
        "Finnhub-Schlüssel ungültig oder für diese Aktie nicht freigeschaltet"]}


def test_limit_und_netzfehler_werden_hinweis():
    assert ki_eingaben(Finnhub("k", http=FalschesNetz((429, b"{}"))), "RKLB", HEUTE)["hinweise"] == \
        ["Finnhub-Limit erreicht"]
    assert ki_eingaben(Finnhub("k", http=FalschesNetz(OSError("weg"))), "RKLB", HEUTE)["hinweise"] == \
        ["Finnhub nicht erreichbar"]


def test_schluessel_im_kopf_nicht_in_der_url():
    netz = FalschesNetz((200, b"[]"))
    Finnhub("GEHEIM456", http=netz).news("RKLB", HEUTE)
    assert "GEHEIM456" not in netz.urls[0] and netz.koepfe[0] == {"X-Finnhub-Token": "GEHEIM456"}
