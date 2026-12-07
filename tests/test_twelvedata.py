import dataclasses
import json
from datetime import datetime

import pytest

from hilfen import UTC, FalschesNetz, reihe, stunden_aus, td_json
from morgen.daten.twelvedata import DatenFehler, Kurs, QuellenFehler, TwelveData, pruefe_stunden
from morgen.kern.bars import Bar

QUOTE = json.dumps({"symbol": "RKLB", "datetime": "2026-12-07", "timestamp": 1796659200, "open": "55.10000",
                    "high": "56.20000", "low": "54.80000", "close": "55.92000", "volume": "8123456",
                    "previous_close": "55.00000", "is_market_open": True}).encode()


def test_tageskerzen_aus_antwort():
    b = reihe(30, 1)
    netz = FalschesNetz((200, td_json(list(reversed(b)))))
    assert TwelveData("k", http=netz).tageskerzen("RKLB", b[0].datum) == b
    url = netz.urls[0]
    assert url.startswith("https://api.twelvedata.com/time_series?")
    for teil in ("symbol=RKLB", "interval=1day", f"start_date={b[0].datum}", "outputsize=5000", "order=ASC"):
        assert teil in url


def test_stundenkerzen_in_utc_iso():
    st = [Bar("2026-12-04T14:30:00Z", 10, 11, 9, 10.5, 100), Bar("2026-12-04T15:30:00Z", 10.5, 11, 10, 10.8, 200)]
    netz = FalschesNetz((200, td_json(st, "1h")))
    assert TwelveData("k", http=netz).stundenkerzen("RKLB") == st
    for teil in ("interval=1h", "timezone=UTC", "outputsize=1000", "order=ASC"):
        assert teil in netz.urls[0]


def test_kurs_aus_quote():
    assert TwelveData("k", http=FalschesNetz((200, QUOTE))).kurs("RKLB") == \
        Kurs("2026-12-07", 55.1, 56.2, 54.8, 55.92, 8123456.0, True)


def test_drosselt_auf_acht_abrufe_je_minute():
    uhr, geschlafen = [0.0], []

    def schlafen(s):
        geschlafen.append(s)
        uhr[0] += s

    td = TwelveData("k", http=FalschesNetz((200, QUOTE)), uhr=lambda: uhr[0], schlafen=schlafen)
    for _ in range(8):
        td.kurs("RKLB")
    assert geschlafen == []
    td.kurs("RKLB")
    assert geschlafen == [61]


def test_429_wartet_und_wiederholt():
    geschlafen = []
    netz = FalschesNetz((429, b'{"code":429,"message":"You have run out of API credits for the current minute.",'
                              b'"status":"error"}'), (200, QUOTE))
    assert TwelveData("k", http=netz, schlafen=geschlafen.append).kurs("RKLB").c == 55.92
    assert geschlafen == [61] and len(netz.urls) == 2


def test_429_ohne_ende_ist_quellenfehler():
    netz = FalschesNetz((200, b'{"code":429,"message":"You have run out of API credits for the current minute.",'
                              b'"status":"error"}'))
    with pytest.raises(QuellenFehler, match="Abruflimit"):
        TwelveData("k", http=netz, schlafen=lambda s: None).kurs("RKLB")
    assert len(netz.urls) == 3


def test_ungueltiger_schluessel_ist_quellenfehler_ohne_schluessel_im_text():
    netz = FalschesNetz((401, b'{"code":401,"message":"**apikey** parameter is incorrect or not specified. '
                              b'You passed GEHEIM123.","status":"error"}'))
    with pytest.raises(QuellenFehler) as e:
        TwelveData("GEHEIM123", http=netz).kurs("RKLB")
    assert "GEHEIM123" not in str(e.value) and "ungültig" in str(e.value)
    assert "apikey=GEHEIM123" in netz.urls[0]  # der Schlüssel steht nur in der Anfrage


def test_netzfehler_ist_quellenfehler_ohne_url():
    netz = FalschesNetz(OSError("https://api.twelvedata.com/quote?symbol=RKLB&apikey=GEHEIM123 nicht erreichbar"))
    with pytest.raises(QuellenFehler) as e:
        TwelveData("GEHEIM123", http=netz).kurs("RKLB")
    assert str(e.value) == "Twelve Data nicht erreichbar" and e.value.__suppress_context__


def test_unbekanntes_symbol_ist_datenfehler():
    netz = FalschesNetz((404, b'{"code":404,"message":"**symbol** not found: XXXX. Please specify it correctly.",'
                              b'"status":"error"}'))
    with pytest.raises(DatenFehler, match="XXXX"):
        TwelveData("k", http=netz).tageskerzen("XXXX", "2026-01-01")


def test_wechselkurs_mit_datum():
    zeit = int(datetime(2026, 12, 7, 15, 0, tzinfo=UTC).timestamp())
    netz = FalschesNetz((200, json.dumps({"symbol": "USD/EUR", "rate": 0.8612, "timestamp": zeit}).encode()))
    assert TwelveData("k", http=netz).wechselkurs() == (0.8612, "2026-12-07")
    assert "symbol=USD%2FEUR" in netz.urls[0]


def test_stunden_pruefung():
    gut = stunden_aus(reihe(3, 1))
    assert pruefe_stunden(gut) is None
    assert "Format" in pruefe_stunden([dataclasses.replace(gut[0], datum="2020-01-02 14:30:00")] + gut[1:])
    assert "aufsteigend" in pruefe_stunden([gut[1], gut[0]] + gut[2:])
    assert "ungültig" in pruefe_stunden(gut[:-1] + [dataclasses.replace(gut[-1], l=0.0)])
