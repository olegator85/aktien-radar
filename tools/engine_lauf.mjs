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
  // Elliott-Zählung, Plan mit Box-Chancen und Zonen genau wie in der App (analyze + history).
  // Ohne Stundenkerzen dienen die Tageskerzen als Ersatz; die kleine Welle fällt dann weg.
  analyse({ tage, stunden }) {
    const d = zuBars(tage), h = stunden ? zuBars(stunden) : d, D = { h, d };
    const x = WR.analyze(D);
    WR.history(x, D);
    const welle = (c, w, pr, liste) => (c && w) ? {
      stand: w.run, bedeutung: w.long, danach: w.next, folge: w.seq, impuls: w.trend, richtung: w.up ? 'auf' : 'ab',
      punkte: c.pts.map((p, j) => ({ label: WR.LBL[j], datum: liste[p.i].datum, preis: p.p, vorlaeufig: !!p.prov })),
      ungueltig: w.inv ?? null,
      projektionen: pr.map(p => ({ welle: p.lbl, preis: p.p, kerzen_voraus: p.i - (liste.length - 1), hinweis: p.note })),
    } : null;
    const plan = (pl, ad) => pl ? {
      stand: pl.run, richtung: pl.nextUp ? 'auf' : 'ab', zustand: pl.state, trendfilter: pl.trend ?? null,
      boxen: pl.boxes.filter(Boolean).map(b => ({ welle: b.lbl, name: b.name, art: b.kind, von: b.lo, bis: b.hi, hinweis: b.note,
        chancen: b.odds ? { erreichen: b.odds.reach, weiter: b.odds.beyond ?? null, wende: b.odds.turn ?? null, n: b.odds.n ?? null,
          erreicht: !!b.odds.reached, durchlaufen: !!b.odds.passed, bedingt: !!b.odds.cond } : null })),
      bestaetigung: pl.conf ? { preis: pl.conf.p, grund: pl.conf.why } : null,
      ungueltig: pl.inv ?? null,
      empfehlung: ad ? { code: ad.code, chance: ad.p ?? null } : null,
    } : null;
    const zonen = [...x.Z].sort((a, b) => b.score - a.score).slice(0, 5)
      .map(z => ({ von: z.lo, bis: z.hi, mitte: z.mid, staerke: z.s, punkte: z.score, quellen: z.src }));
    return {
      kurs: x.px,
      gross: welle(x.cM, x.wM, x.prM, tage),
      klein: stunden ? welle(x.cm, x.wm, x.prm, stunden) : null,
      plan_gross: plan(x.planM, x.hist && x.hist.adM),
      plan_klein: stunden ? plan(x.planm, x.hist && x.hist.adm) : null,
      zonen,
      fehler: x.hist && x.hist.err ? String(x.hist.err) : null,
    };
  },
};

const eingabe = JSON.parse(readFileSync(0, 'utf8'));
const aufgabe = aufgaben[eingabe.aufgabe];
if (!aufgabe) { process.stderr.write(`unbekannte Aufgabe: ${eingabe.aufgabe}\n`); process.exit(2); }
process.stdout.write(JSON.stringify(aufgabe(eingabe)));
