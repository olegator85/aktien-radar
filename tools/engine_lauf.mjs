// Lädt engine.js ohne Browser und beantwortet eine Aufgabe: JSON von stdin, JSON nach stdout.
// Eingabe: {"aufgabe": "indikatoren", "bars": [{"datum": "2024-01-02", "o": …, "h": …, "l": …, "c": …, "v": …}, …]}
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const hier = dirname(fileURLToPath(import.meta.url));
const WR = new Function(readFileSync(join(hier, '..', 'engine.js'), 'utf8') + ';return WR')();

// engine.js erwartet {t (Unix-Sekunden), o, h, l, c, v}; ein Tagesdatum zählt als 00:00 UTC.
const zuBars = liste => liste.map(b => ({ t: Date.parse(b.datum.length === 10 ? b.datum + 'T00:00:00Z' : b.datum) / 1000,
  o: b.o, h: b.h, l: b.l, c: b.c, v: b.v }));

const aufgaben = {
  indikatoren({ bars }) {
    const b = zuBars(bars), c = b.map(x => x.c), aus = {};
    for (const n of [20, 50, 200]) { aus['sma' + n] = WR.sma(c, n); aus['ema' + n] = WR.ema(c, n); }
    aus.rsi14 = WR.rsi(c, 14);
    aus.atr14 = WR.atr(b, 14);
    return aus;
  },
  zigzag({ bars, pct }) {
    return { pivots: WR.zigzag(zuBars(bars), pct).map(p => [p.i, p.type, p.p, !!p.prov]) };
  },
};

const eingabe = JSON.parse(readFileSync(0, 'utf8'));
const aufgabe = aufgaben[eingabe.aufgabe];
if (!aufgabe) { process.stderr.write(`unbekannte Aufgabe: ${eingabe.aufgabe}\n`); process.exit(2); }
process.stdout.write(JSON.stringify(aufgabe(eingabe)));
