"""Konfiguration der Morgenanalyse laden, prüfen und hashen."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import typing
from dataclasses import dataclass
from datetime import date
from pathlib import Path


PREISARTEN = {"eingabe", "ausgabe", "cache_lesen", "cache_schreiben"}
STANDARD_KONFIG = Path(__file__).resolve().parent.parent / "config" / "morgen.json"


@dataclass(frozen=True)
class Aktie:
    symbol: str
    name: str
    ab_datum: str  # erster Handelstag, der zählt (z. B. nach einer SPAC-Fusion)


@dataclass(frozen=True)
class AmpelKonfig:
    horizont: int
    mindestvorsprung: float
    mindest_ueber_basis: float


@dataclass(frozen=True)
class KostenKonfig:
    gebuehr_eur_je_order: float
    positionsgroesse_eur: float
    slippage_je_seite: float


@dataclass(frozen=True)
class BacktestKonfig:
    aufwaermtage: int
    schritt_tage: int


@dataclass(frozen=True)
class KiKonfig:
    modell: str
    effort: str
    prompt_version: int
    preise_usd_je_mio_token: dict[str, float]  # nur für den API-Weg: eingabe, ausgabe, cache_lesen, cache_schreiben


@dataclass(frozen=True)
class Konfig:
    watchlist: list[Aktie]
    historie_jahre_max: int
    horizonte: list[int]
    schwellen: dict[int, tuple[float, float]]  # Horizont → (Schwelle auf, Schwelle ab)
    min_n: int
    ampel: AmpelKonfig
    kosten: KostenKonfig
    backtest: BacktestKonfig
    abklingzeit_min: int
    ki: KiKonfig


def _pfad(oben: str, name: object) -> str:
    return f"{oben}.{name}" if oben else str(name)


def _wert(roh: object, typ: object, pfad: str) -> object:
    """Prüft einen Rohwert aus JSON gegen den erwarteten Typ und wandelt ihn um."""
    if isinstance(typ, type) and dataclasses.is_dataclass(typ):
        return _objekt(roh, typ, pfad)
    herkunft = typing.get_origin(typ)
    if herkunft is list:
        (element,) = typing.get_args(typ)
        if not isinstance(roh, list):
            raise ValueError(f"{pfad}: Liste erwartet")
        return [_wert(x, element, f"{pfad}[{i}]") for i, x in enumerate(roh)]
    if herkunft is tuple:
        typen = typing.get_args(typ)
        if not isinstance(roh, list) or len(roh) != len(typen):
            raise ValueError(f"{pfad}: Liste mit {len(typen)} Werten erwartet")
        return tuple(_wert(x, t, f"{pfad}[{i}]") for i, (x, t) in enumerate(zip(roh, typen)))
    if herkunft is dict:
        schluesseltyp, werttyp = typing.get_args(typ)
        if not isinstance(roh, dict):
            raise ValueError(f"{pfad}: Objekt erwartet")
        aus = {}
        for k, v in roh.items():
            try:
                schluessel = schluesseltyp(k)  # JSON-Schlüssel sind immer Text
            except ValueError:
                raise ValueError(f"{pfad}: Schlüssel {k!r} ist keine Zahl") from None
            aus[schluessel] = _wert(v, werttyp, _pfad(pfad, k))
        return aus
    if typ is int:
        if isinstance(roh, bool) or not isinstance(roh, int):
            raise ValueError(f"{pfad}: ganze Zahl erwartet, gefunden {roh!r}")
        return roh
    if typ is float:
        if isinstance(roh, bool) or not isinstance(roh, (int, float)):
            raise ValueError(f"{pfad}: Zahl erwartet, gefunden {roh!r}")
        return float(roh)
    if typ is str:
        if not isinstance(roh, str):
            raise ValueError(f"{pfad}: Text erwartet, gefunden {roh!r}")
        return roh
    raise TypeError(f"{pfad}: Typ {typ!r} wird nicht unterstützt")


def _objekt(roh: object, klasse: type, pfad: str) -> object:
    if not isinstance(roh, dict):
        raise ValueError(f"{pfad or 'Konfiguration'}: Objekt erwartet")
    felder = typing.get_type_hints(klasse)
    for name in roh:
        if name not in felder:
            raise ValueError(f"unbekannter Schlüssel {_pfad(pfad, name)!r}")
    werte = {}
    for name, typ in felder.items():
        if name not in roh:
            raise ValueError(f"fehlender Schlüssel {_pfad(pfad, name)!r}")
        werte[name] = _wert(roh[name], typ, _pfad(pfad, name))
    return klasse(**werte)


def _pruefe_inhalt(k: Konfig) -> None:
    symbole = [a.symbol for a in k.watchlist]
    for s in symbole:
        if symbole.count(s) > 1:
            raise ValueError(f"Symbol {s} steht doppelt in der Watchlist")
    for a in k.watchlist:
        try:
            date.fromisoformat(a.ab_datum)
        except ValueError:
            raise ValueError(f"ab_datum {a.ab_datum!r} von {a.symbol} ist kein Datum") from None
    if not k.horizonte or any(h < 1 for h in k.horizonte) or len(set(k.horizonte)) != len(k.horizonte):
        raise ValueError(f"horizonte {k.horizonte}: positive, verschiedene ganze Zahlen erwartet")
    for h in k.horizonte:
        if h not in k.schwellen:
            raise ValueError(f"keine Schwelle für Horizont {h}")
    for h, (auf, ab) in k.schwellen.items():
        if h not in k.horizonte:
            raise ValueError(f"Schwelle für Horizont {h}, der nicht in horizonte steht")
        if not (auf > 0 and ab > 0):
            raise ValueError(f"Schwellen für Horizont {h} müssen positiv sein")
    if k.ampel.horizont not in k.horizonte:
        raise ValueError(f"Ampel-Horizont {k.ampel.horizont} ist keiner der Horizonte {k.horizonte}")
    if k.min_n < 1 or k.historie_jahre_max < 1:
        raise ValueError("min_n und historie_jahre_max müssen mindestens 1 sein")
    if k.backtest.aufwaermtage < 1 or k.backtest.schritt_tage < 1:
        raise ValueError("aufwaermtage und schritt_tage müssen mindestens 1 sein")
    if k.kosten.positionsgroesse_eur <= 0 or k.kosten.gebuehr_eur_je_order < 0 or k.kosten.slippage_je_seite < 0:
        raise ValueError("Kosten: Positionsgröße positiv, Gebühr und Slippage nicht negativ")
    preise = k.ki.preise_usd_je_mio_token
    if set(preise) != PREISARTEN or any(p < 0 for p in preise.values()):
        raise ValueError(f"ki.preise_usd_je_mio_token: genau {sorted(PREISARTEN)} mit Preisen ≥ 0 erwartet")


def lade_konfig(pfad: Path) -> Konfig:
    """Liest die Konfiguration. Unbekannte, fehlende oder falsch getypte Schlüssel sind Fehler."""
    roh = json.loads(Path(pfad).read_text(encoding="utf-8"))
    k = _objekt(roh, Konfig, "")
    _pruefe_inhalt(k)
    return k


def konfig_hash(k: Konfig) -> str:
    """SHA-256 über die kanonische JSON-Form der Konfiguration."""
    roh = dataclasses.asdict(k)
    roh["schwellen"] = {str(h): list(v) for h, v in k.schwellen.items()}
    text = json.dumps(roh, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
