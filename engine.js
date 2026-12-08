/* Wellen-Radar – Analyse-Engine: Indikatoren, ZigZag, Elliott-Zählung, Projektion, Konfluenz-Zonen, Konstellationen.
   Keine DOM-Zugriffe. Bars: {t (Unix s), o, h, l, c, v} */
'use strict';
const WR = (() => {
const sma=(a,n)=>a.map((_,i)=>{if(i<n-1)return null;let s=0;for(let j=i-n+1;j<=i;j++)s+=a[j];return s/n});
const ema=(a,n)=>{const k=2/(n+1);let e=null;return a.map((v,i)=>{e=e==null?v:v*k+e*(1-k);return i<n-1?null:e})};
function rsi(c,n=14){const r=Array(c.length).fill(null);let g=0,l=0;for(let i=1;i<c.length;i++){const d=c[i]-c[i-1],up=Math.max(d,0),dn=Math.max(-d,0);
 if(i<=n){g+=up;l+=dn;if(i===n){g/=n;l/=n;r[i]=l===0?100:100-100/(1+g/l)}}else{g=(g*(n-1)+up)/n;l=(l*(n-1)+dn)/n;r[i]=l===0?100:100-100/(1+g/l)}}return r}
function atr(b,n=14){let a=null;return b.map((x,i)=>{const tr=i?Math.max(x.h-x.l,Math.abs(x.h-b[i-1].c),Math.abs(x.l-b[i-1].c)):x.h-x.l;a=a==null?tr:(a*(n-1)+tr)/n;return a})}
const last=a=>a[a.length-1];

/* ---------- Aggregation ---------- */
const DAY=86400;
function toDaily(h){const m=new Map();for(const x of h){const k=Math.floor(x.t/DAY)*DAY,y=m.get(k);
 if(!y)m.set(k,{t:k,o:x.o,h:x.h,l:x.l,c:x.c,v:x.v||0});else{y.h=Math.max(y.h,x.h);y.l=Math.min(y.l,x.l);y.c=x.c;y.v+=x.v||0}}return[...m.values()]}
function to4h(h){const out=[];let cur=null,n=0,day=-1;for(const x of h){const dk=Math.floor(x.t/DAY);
 if(dk!==day||n===4){if(cur)out.push(cur);cur={...x,v:x.v||0};n=0;day=dk}else{cur.h=Math.max(cur.h,x.h);cur.l=Math.min(cur.l,x.l);cur.c=x.c;cur.v+=x.v||0}n++}
 if(cur)out.push(cur);return out}
function futTimes(bars,tf,n){const out=[],lt=last(bars).t,wd=t=>{const w=new Date(t*1000).getUTCDay();return w>0&&w<6};
 if(tf==='1D'){let t=lt;while(out.length<n){t+=DAY;if(wd(t))out.push(t)}return out}
 const offs=[...new Set(bars.slice(-40).map(b=>((b.t%DAY)+DAY)%DAY))].sort((a,b)=>a-b),ld=lt-((lt%DAY)+DAY)%DAY;
 offs.forEach(o=>{if(ld+o>lt&&out.length<n)out.push(ld+o)});let day=ld;
 while(out.length<n){day+=DAY;if(!wd(day))continue;for(const o of offs)if(out.length<n)out.push(day+o)}return out}

/* ---------- ZigZag & Elliott ---------- */
const pv=(b,i,type)=>({i,t:b[i].t,p:type==='H'?b[i].h:b[i].l,type});
function zigzag(b,pct){const P=[];let dir=0,hi=0,lo=0,ext=0;
 for(let i=1;i<b.length;i++){const x=b[i];
  if(dir===0){if(x.h>b[hi].h)hi=i;if(x.l<b[lo].l)lo=i;
   if(b[hi].h/b[lo].l-1>=pct){if(hi>lo){P.push(pv(b,lo,'L'));dir=1;ext=hi}else{P.push(pv(b,hi,'H'));dir=-1;ext=lo}}}
  else if(dir===1){if(x.h>=b[ext].h)ext=i;else if(x.l<=b[ext].h*(1-pct)){P.push(pv(b,ext,'H'));dir=-1;ext=i}}
  else{if(x.l<=b[ext].l)ext=i;else if(x.h>=b[ext].l*(1+pct)){P.push(pv(b,ext,'L'));dir=1;ext=i}}}
 if(dir!==0){const p=pv(b,ext,dir===1?'H':'L');p.prov=true;P.push(p)}return P}
const LBL=['0','1','2','3','4','5','A','B','C'];
function counts(P){const res=[],N=P.length;
 for(let s=Math.max(0,N-10);s<=N-3;s++){const pts=P.slice(s),n=pts.length-1;if(n>8)continue;
  const d=pts[0].type==='L'?1:-1,v=pts.map(x=>x.p),L=k=>Math.abs(v[k]-v[k-1]);
  if(n>=2&&d*(v[2]-v[0])<=0)continue;if(n>=3&&d*(v[3]-v[1])<=0)continue;if(n>=4&&d*(v[4]-v[1])<=0)continue;
  if(n>=5&&(d*(v[5]-v[3])<=0||(L(3)<L(1)&&L(3)<L(5))))continue;if(n>=7&&d*(v[7]-v[5])>=0)continue;
  let sc=n*0.6;if(n>=2)sc+=1-Math.min(1,Math.abs(L(2)/L(1)-0.55)/0.45);if(n>=3)sc+=Math.min(1,L(3)/L(1)/1.3);
  if(n>=4)sc+=1-Math.min(1,Math.abs(L(4)/L(3)-0.38)/0.4);if(n>=8&&d*(v[8]-v[6])<0)sc+=0.7;
  if(v[0]===(d>0?Math.min(...v):Math.max(...v)))sc+=1.2;res.push({sc,pts,d,n})}
 res.sort((a,b)=>b.sc-a.sc);const best=res[0]||null;
 const alt=best?res.find(r=>r!==best&&(r.pts[0]!==best.pts[0]||r.n!==best.n)&&r.sc>=best.sc*0.6)||null:null;
 return{best,alt}}
const RUN={1:'Welle 1 läuft',2:'Welle 2 korrigiert',3:'Welle 3 läuft',4:'Welle 4 korrigiert',5:'Welle 5 läuft',6:'Welle A läuft',7:'Welle B läuft',8:'Welle C läuft'};
const RUNL={1:'ein neuer Impuls beginnt',2:'Rücksetzer nach Welle 1',3:'meist die stärkste Phase',4:'Rücksetzer vor dem letzten Schub',5:'der letzte Schub des Impulses',6:'erste Gegenbewegung nach dem Impuls',7:'Zwischenerholung in der Korrektur',8:'letzter Teil der Korrektur'};
const NEXT={1:'danach Welle 2',2:'danach Welle 3',3:'danach Welle 4',4:'danach Welle 5',5:'danach Korrektur A-B-C',6:'danach Welle B',7:'danach Welle C',8:'danach neuer Impuls'};
function waveInfo(c){if(!c)return null;const v=c.pts.map(x=>x.p),n=c.n,lp=c.pts[n],k=lp.prov?n:Math.min(n+1,8);
 const inv={1:v[0],2:v[0],3:v[2],4:v[1],5:v[4],6:v[5],7:v[5],8:v[7]}[n];const impUp=c.d>0,up=(k%2===1)===impUp;
 return{k,run:RUN[k],long:RUNL[k],next:NEXT[k],inv,up,trend:impUp?'aufwärts':'abwärts',start:c.pts[0],seq:c.pts.slice(1).map((p,i)=>LBL[i+1]+(p.prov?'?':'')).join('-')}}
const PNOTE={2:'61,8 % Rücklauf von Welle 1',3:'1,618 × Welle 1',4:'38,2 % Rücklauf von Welle 3',5:'Welle 5 = Welle 1',6:'38,2 % Rücklauf des Impulses',7:'61,8 % Erholung von A',8:'C = A'};
const DURF={2:0.7,3:1.4,4:0.8,5:1,6:1,7:0.6,8:1};
/* Wellenlängen: Rückläufe (Kauf- und Verkaufszonen, Welle B, Welle C) klassisch in Dollar, wie jedes Fibonacci-Werkzeug.
   Nur die Ziele der Trendwellen 3 und 5 nach unten werden prozentual gemessen: In Dollar ergäbe das 1,618- bis 2-Fache einer großen
   Abwärtswelle (etwa −38 %) Ziele nahe null oder darunter. */
const fRet=(a,b,f)=>b-f*(b-a);                                  // Rücklauf um f der Strecke a→b, vom Ende b aus
const fLin=(p,a,b,f,s)=>p+s*f*Math.abs(b-a);                     // f × Strecke a→b ab p in Richtung s, in Dollar
const fZiel=(p,a,b,f,s)=>s>0?fLin(p,a,b,f,s):p*Math.exp(-f*Math.abs(Math.log(b/a)));  // Ziel einer Trendwelle: nach unten prozentual
const PROZ=', prozentual gemessen';
function proj(c,len,px){if(!c)return[];const d=c.d,v=c.pts.map(x=>x.p),I=c.pts.map(x=>x.i),lp=c.pts[c.n];let m=c.n,cur=null;
 const ds=[];for(let k=1;k<=c.n;k++)if(!(k===c.n&&lp.prov))ds.push(I[k]-I[k-1]);const avg=ds.length?ds.reduce((a,b)=>a+b,0)/ds.length:10;
 if(lp.prov){cur=lp.p;m--;v.length=m+1;I.length=m+1}
 const upw=j=>(j%2===1)===(d>0),out=[];
 for(let j=m+1;j<=8&&out.length<3;j++){let t,note=PNOTE[j];
  if(j===2)t=fRet(v[0],v[1],0.618);else if(j===3)t=fZiel(v[2],v[0],v[1],1.618,d);else if(j===4){t=fRet(v[2],v[3],0.382);if(d*(t-v[1])<=0)t=v[1]+d*0.05*Math.abs(v[1]-v[0])}
  else if(j===5)t=fZiel(v[4],v[0],v[1],1,d);else if(j===6)t=fRet(v[0],v[5],0.382);else if(j===7)t=fRet(v[5],v[6],0.618);else if(j===8)t=fLin(v[7],v[5],v[6],1,-d);else break;
  if(!out.length&&cur!=null){const sg=upw(j)?1:-1;if(sg*(cur-t)>=0){const t2=fZiel(v[2],v[0],v[1],2.618,d);if(j===3&&sg*(cur-t2)<0){t=t2;note='2,618 × Welle 1 (verlängerte Welle 3)'}else{t=cur;note='läuft, aktuelles Extrem'}}}
  if(!out.length&&cur==null&&px!=null){const sg=upw(j)?1:-1;if(sg*(px-t)>=0)note+=', Kurs schon darüber hinaus'}
  if((j===3||j===5)&&d<0&&t!==cur)note+=PROZ;
  const idx=Math.max(len,I[j-1]+Math.max(1,Math.round(avg*DURF[j])));v[j]=t;I[j]=idx;out.push({j,lbl:LBL[j],p:t,i:idx,up:upw(j),note})}
 return out}
const FR=[0.236,0.382,0.5,0.618,0.786],FX=[1.272,1.618];
function fib(P){const m=P.length;if(m<2)return null;const a=P[m-2],b=P[m-1],r=b.p-a.p;return{a,b,ret:FR.map(f=>({f,p:b.p-r*f})),ext:FX.map(f=>({f,p:a.p+r*f}))}}
const pc=f=>(f*100).toLocaleString('de-DE',{maximumFractionDigits:1})+' %';

/* ---------- Plan im Stil "Kaufzone / Zielbox" ---------- */
// Box, in der Welle j wahrscheinlich endet. v: bekannte Wellenpunkte 0..j-1, d: Richtung des Impulses. Längen wie bei proj().
const BOXN={2:'50–78,6 % Rücklauf von Welle 1',3:'1,618–2 × Welle 1',4:'23,6–38,2 % Rücklauf von Welle 3',5:'0,618–1 × Welle 1',6:'38,2–50 % Rücklauf des Impulses',7:'50–78,6 % Erholung von Welle A',8:'Welle C = 1–1,618 × Welle A'};
function boxFor(j,v,d,cur){let r,note=BOXN[j];const W1=f=>fZiel(v[2],v[0],v[1],f,d),W5=f=>fZiel(v[4],v[0],v[1],f,d);
 if(j===2)r=[fRet(v[0],v[1],0.5),fRet(v[0],v[1],0.786)];
 else if(j===3){r=[W1(1.618),W1(2)];if(cur!=null&&d*(cur-r[1])>0){r=[W1(2),W1(2.618)];note='2–2,618 × Welle 1 (verlängerte Welle 3)'}}
 else if(j===4){r=[fRet(v[2],v[3],0.236),fRet(v[2],v[3],0.382)];const lim=v[1]+d*0.02*Math.abs(v[1]-v[0]);r=r.map(p=>d*(p-lim)<0?lim:p)}
 else if(j===5){r=[W5(0.618),W5(1)];if(cur!=null&&d*(cur-r[1])>0){r=[W5(1),W5(1.618)];note='1–1,618 × Welle 1 (verlängerte Welle 5)'}}
 else if(j===6)r=[fRet(v[0],v[5],0.382),fRet(v[0],v[5],0.5)];
 else if(j===7)r=[fRet(v[5],v[6],0.5),fRet(v[5],v[6],0.786)];
 else if(j===8)r=[fLin(v[7],v[5],v[6],1,-d),fLin(v[7],v[5],v[6],1.618,-d)];
 else return null;
 if(!r.every(p=>p>0&&isFinite(p)))return null;
 if((j===3||j===5)&&d<0)note+=PROZ;
 const corr=j%2===0,up=(j%2===1)===(d>0);
 return{j,lbl:LBL[j],lo:Math.min(...r),hi:Math.max(...r),corr,up,note,kind:corr?(d>0?'buy':'sell'):'target',name:corr?(d>0?'Kaufzone':'Verkaufszone'):'Zielbox'}}
function planOf(c,w,piv,px,pr){if(!c||!w)return null;const d=c.d,lp=c.pts[c.n],k=w.k;if(k>8)return null;
 const v=c.pts.map(x=>x.p).slice(0,k),cur=lp.prov?lp.p:null,boxes=[];
 const b1=boxFor(k,v,d,cur);if(b1){b1.running=true;boxes.push(b1);
  // angenommenes Ende der laufenden Welle: Mitte der Box, oder das aktuelle Extrem, wenn schon darüber hinaus
  const mid=(b1.lo+b1.hi)/2,sg=b1.up?1:-1;let end=mid;if(cur!=null&&sg*(cur-mid)>0)end=cur;
  const b2=k<8?boxFor(k+1,[...v,end],d,null):null;if(b2)boxes.push(b2)}
 boxes.forEach(b=>{const q=(pr||[]).find(q=>q.j===b.j);b.i=q?q.i:null});
 const endRun=b1?(()=>{const mid=(b1.lo+b1.hi)/2,sg=b1.up?1:-1;return cur!=null&&sg*(cur-mid)>0?cur:mid})():null;
 // Bestätigung: Bruch des letzten Gegen-Wendepunkts in Richtung der erwarteten Bewegung
 const b0=boxes[0],nextUp=b0?(b0.corr?!b0.up:b0.up):w.up;let conf=null;
 if(b0&&!b0.corr&&cur!=null){conf={p:cur,why:'neues '+(b0.up?'Hoch':'Tief')+' der laufenden Welle '+b0.lbl}}
 else{const after=piv.filter(p=>p.t>=c.pts[k-1].t&&!p.prov&&p.type===(nextUp?'H':'L')&&(nextUp?p.p>px:p.p<px));const q=after.length?after[after.length-1]:null;
  if(q)conf={p:q.p,why:'letztes '+(nextUp?'Zwischenhoch':'Zwischentief')+' der Gegenbewegung'}}
 let state='vor';if(b0){if(px>=b0.lo&&px<=b0.hi)state='in';else if(b0.up?px>b0.hi:px<b0.lo)state='durch'}
 return{k,run:w.run,impUp:d>0,boxes,conf,inv:w.inv,nextUp,state,cur,start:v[k-1],endRun}}

/* ---------- Muster aus der Vergangenheit ----------
   Für jeden abgeschlossenen ZigZag-Schwung werden Zustände gespeichert: wie weit der Kurs seit dem bisherigen Extrem zurückgelaufen ist
   (pb, in Einheiten der Schwelle) und wie weit der Schwung danach noch über dieses Extrem hinaus lief (er, logarithmisch).
   Daraus ergibt sich die Wahrscheinlichkeit, dass ein laufender Schwung eine Box noch erreicht. Im Rückblick-Test (nur vergangene
   Schwünge als Basis) passten Vorhersage und Eintreffen gut zusammen; reine Größenvergleiche ohne diesen Zustand schätzten deutlich zu hoch. */
const pbBin=pb=>pb<0.15?0:pb<0.35?1:pb<0.6?2:3;
function swings(b,pct){const TL=-Math.log(1-pct),P=zigzag(b,pct).filter(p=>!p.prov),SW=[];
 for(let i=1;i<P.length;i++){const m=P[i-1],e=P[i],up=e.type==='H';let ci=-1,ext=m.p;
  for(let j=m.i+1;j<=e.i;j++){if(up){ext=Math.max(ext,b[j].h);if(b[j].h>=m.p*(1+pct)){ci=j;break}}else{ext=Math.min(ext,b[j].l);if(b[j].l<=m.p*(1-pct)){ci=j;break}}}
  if(ci<0)continue;const sz=p=>Math.abs(Math.log(p/m.p)),fin=sz(e.p),st=[];let ex=ext;
  for(let j=ci;j<=e.i;j++){ex=up?Math.max(ex,b[j].h):Math.min(ex,b[j].l);st.push([Math.abs(Math.log(ex/b[j].c))/TL,fin-sz(ex)])}
  for(let k=e.i+1;k<b.length;k++){const c=b[k];if(up?c.l<=e.p*(1-pct):c.h>=e.p*(1+pct))break;st.push([Math.abs(Math.log(e.p/c.c))/TL,0])}
  const ref=i>=2?Math.abs(m.p-P[i-2].p):0;SW.push({up,fin,st,i0:m.i,i1:e.i,t0:m.t,t1:e.t,p0:m.p,p1:e.p,rr:ref>0?Math.abs(e.p-m.p)/ref:null})}
 return{pct,TL,SW,from:b.length?b[0].t:null,bars:b.length}}
// P(laufender Schwung geht noch mindestens dx über sein bisheriges Extrem hinaus | ähnlicher Rücklauf seit dem Extrem)
function pExt(B,up,pb,dx){if(!B)return null;const bin=pbBin(pb);let W=0,H=0,n=0;
 for(const s of B.SW){if(s.up!==up)continue;const w=1/s.st.length;let u=0;for(const[q,er]of s.st){if(pbBin(q)!==bin)continue;W+=w;u=1;if(er>=dx-1e-9)H+=w}n+=u}
 return n>=8&&W>0?{p:H/W,n}:null}
// P(ein neuer Schwung in Richtung up wird mindestens dx groß) – für die Box nach der laufenden Welle
function pFresh(B,up,dx){if(!B)return null;const L=B.SW.filter(s=>s.up===up);return L.length>=8?{p:L.filter(s=>s.fin>=dx-1e-9).length/L.length,n:L.length}:null}
/* Nachkalibrierung p' = σ(a + b·logit(p)). Die Rohwerte oben gelten für beliebige Kursziele; an den Boxen des Plans weichen sie
   systematisch ab (die Boxen liegen dort, wo Wellen häufig enden). Gelernt im Rückblick auf RKLB, QBTS, Airbus, QNC sowie
   AAPL, QQQ, BTC und EUR/USD, über Kreuz geprüft (gelernt auf der einen Gruppe, geprüft auf der anderen).
   Schlüssel: Ebene (M Tag, m Stunde) + R laufende Box / N nächste Box + c Kauf-/Verkaufszone / t Zielbox; F = weiter über die Box, wenn schon drin.
   Weiter über die Box, solange sie noch nicht erreicht ist: Rohwert, der passte im Test besser.
   Seit Zielboxen nur noch nach unten prozentual gemessen werden, gilt für MRt wieder der Wert für die klassischen Boxen; er passte
   im Rückblick besser als der Rohwert und als der Wert für durchweg prozentuale Boxen (Brier 0,146 statt 0,153 bzw. 0,199 statt 0,213). */
const KAL={MRc:[1.35,1.28],MRt:[1.17,1.2],MNc:[0.94,0.31],MNt:[-0.69,0.61],mRc:[0.43,0.96],mRt:[0.57,0.96],mNc:[0.57,0.5],mNt:[-0.6,0.79],MF:[0.84,1.22],mF:[0.65,0.79]};
const logit=p=>{p=Math.min(0.98,Math.max(0.02,p));return Math.log(p/(1-p))},kal=(k,p)=>{const c=KAL[k];return c&&p<1?1/(1+Math.exp(-(c[0]+c[1]*logit(p)))):p};
function boxOdds(pl,B,px,deg){if(!pl||!B||!pl.boxes.length)return;const b=pl.boxes[0],cur=pl.cur;deg=deg==='M'?'M':'m';
 if(cur!=null&&cur>0){const up=b.up,tol=0.15*(b.hi-b.lo),near=up?b.lo:b.hi,far=up?b.hi+tol:b.lo-tol,past=p=>up?cur>=p:cur<=p,dist=p=>Math.abs(Math.log(p/cur)),pb=Math.abs(Math.log(cur/px))/B.TL;
  // Ein knappes Unterschreiten der Box-Kante (bis 15 % der Box-Höhe) zählt noch als "in der Box"
  const r1=past(near)?{p:1,n:0}:pExt(B,up,pb,dist(near)),r2=past(far)?{p:1,n:0}:pExt(B,up,pb,dist(far));
  if(r1&&r2){const reached=past(near),passed=past(far),reach=reached?1:kal(deg+'R'+(b.corr?'c':'t'),r1.p),beyond=passed?1:reached?kal(deg+'F',r2.p):Math.min(reach,r2.p);
   b.odds={reach,beyond,turn:Math.max(0,reach-beyond),raw:{reach:r1.p,beyond:Math.min(r1.p,r2.p)},n:Math.max(r1.n,r2.n)||B.SW.filter(s=>s.up===up).length,reached,passed,pb,
    back:reached&&!passed&&(up?px<b.lo:px>b.hi),ext:cur}}}
 const n2=pl.boxes[1];if(n2&&pl.endRun>0){const near=n2.up?n2.lo:n2.hi,e=pl.endRun,dx=p=>(n2.up?1:-1)*Math.log(p/e);
  const r1=dx(near)<=0?{p:1,n:0}:pFresh(B,n2.up,dx(near));if(r1)n2.odds={reach:kal(deg+'N'+(n2.corr?'c':'t'),r1.p),raw:{reach:r1.p},n:r1.n,cond:true}}}
/* Empfehlung je Box aus Wahrscheinlichkeit und Lage. code: wait (warten), alarm (Alarm setzen, nicht vorher handeln), far (eher außer Reichweite),
   active (Box aktiv, auf Bestätigung achten), thru (Box durchlaufen), real/ambi/ok/over (Zielbox). Texte in der App. */
function advice(pl){if(!pl||!pl.boxes.length)return null;const b=pl.boxes[0],o=b.odds;if(!o)return null;let code;
 if(b.corr)code=o.passed?'thru':o.reached?(o.beyond>=0.5?'thru-risk':'active'):o.reach>=0.6?'wait':o.reach>=0.3?'alarm':'far';
 else code=o.passed?'over':o.reached?'ok':o.reach>=0.6?'real':o.reach>=0.3?'open':'ambi';
 const n=pl.boxes[1],no=n&&n.odds;return{code,p:o.reached?(o.passed?null:1-o.beyond):o.reach,next:no?{code:no.reach>=0.6?'likely':no.reach>=0.3?'open':'rare',p:no.reach}:null}}
// Typische Rücksetzer: Tiefe relativ zum vorigen Schwung (Fibonacci-Bänder), Dauer, Indikatoren am Wendepunkt
const BANDS=[0,0.382,0.5,0.618,0.786,1,Infinity];
const med=a=>{const s=a.filter(x=>x!=null&&isFinite(x)).sort((x,y)=>x-y);if(!s.length)return null;const m=(s.length-1)/2;return(s[Math.floor(m)]+s[Math.ceil(m)])/2};
function profile(b,B,downAfterUp){const R=rsi(b.map(x=>x.c)),S5=sma(b.map(x=>x.c),50),L=[];
 B.SW.forEach((s,k)=>{if(s.up===downAfterUp||s.rr==null)return;const nx=B.SW[k+1],i=s.i1;
  L.push({rr:s.rr,bars:s.i1-s.i0,rsi:R[i],d50:S5[i]?b[i].c/S5[i]-1:null,cont:nx?(downAfterUp?nx.p1>s.p0:nx.p1<s.p0):null,t:s.t1})});
 const bands=BANDS.slice(0,-1).map((lo,i)=>{const M=L.filter(x=>x.rr>=lo&&x.rr<BANDS[i+1]);return{lo,hi:BANDS[i+1],n:M.length,cont:M.filter(x=>x.cont).length}});
 return{n:L.length,bands,rr:med(L.map(x=>x.rr)),bars:med(L.map(x=>x.bars)),rsi:med(L.map(x=>x.rsi)),d50:med(L.map(x=>x.d50)),contRate:L.filter(x=>x.cont!=null).length?L.filter(x=>x.cont).length/L.filter(x=>x.cont!=null).length:null,list:L}}
// Bilanz einzelner Kerzenmuster in der eigenen Historie: Richtung stimmt nach h Kerzen?
function candleStats(b,h){const out={},up=[];if(b.length<60)return null;
 for(let i=30;i<b.length-h;i++){up.push(b[i+h].c>b[i].c);for(const k of candles(b.slice(i-29,i+1),[],'')){if(k.age!==0||k.dir===0)continue;const o=out[k.key]=out[k.key]||{n:0,hit:0,dir:k.dir};o.n++;if(k.dir*(b[i+h].c-b[i].c)>0)o.hit++}}
 const bu=up.filter(Boolean).length/(up.length||1);for(const k in out)out[k].base=out[k].dir>0?bu:1-bu;return{h,S:out,n:up.length}}
// Wo steht der laufende Tages-Schwung? Tiefe relativ zum Schwung davor (wie bei den Rücksetzern der Historie)
function nowSwing(P,px,n){if(!P||P.length<3)return null;const E=P[P.length-1],L=P[P.length-2],R=P[P.length-3];if(!E.prov)return null;const ref=Math.abs(L.p-R.p);if(!(ref>0))return null;
 return{up:E.type==='H',depth:Math.abs(px-L.p)/ref,max:Math.abs(E.p-L.p)/ref,start:L.p,ext:E.p,ref:R.p,bars:n-1-L.i,t0:L.t}}
// Alles zusammen: Wahrscheinlichkeiten je Box, Empfehlung, typische Rücksetzer, Kerzen-Bilanz. Tageshistorie so lang wie vorhanden.
function history(x,D){const o={};try{const BD=swings(D.d,x.pMaj),BH=swings(D.h,x.pMin);o.BD=BD;o.BH=BH;
  boxOdds(x.planM,BD,x.px,'M');boxOdds(x.planm,BH,x.px,'m');o.adM=advice(x.planM);o.adm=advice(x.planm);
  const imp=x.planM?x.planM.impUp:x.wM?x.wM.up:true;o.imp=imp;o.pr={dn:profile(D.d,BD,true),up:profile(D.d,BD,false)};
  o.now=nowSwing(x.PM,x.px,D.d.length);o.days=D.d.length;o.from=D.d.length?D.d[0].t:null;
  o.kD=candleStats(D.d,5);o.kH=candleStats(D.h,7)}catch(e){o.err=e.message}x.hist=o;return o}

/* ---------- Kerzen-Signale ---------- */
function candles(b,Z,tfName){const n=b.length;if(n<10)return[];const AT=atr(b),out=[];
 const add=(i,key,dir,lvl,title,text)=>out.push({i,t:b[i].t,age:n-1-i,key,dir,lvl,title,text,tf:tfName});
 for(let i=n-3;i<n;i++){const x=b[i],p=b[i-1],a=AT[i-1]||AT[i],rg=x.h-x.l;if(!(rg>0)||!(a>0))continue;
  const body=Math.abs(x.c-x.o),up=x.h-Math.max(x.o,x.c),lo=Math.min(x.o,x.c)-x.l,bull=x.c>=x.o,pb=Math.abs(p.c-p.o),pre=p.c-b[Math.max(0,i-7)].c,fall=pre<-a,rise=pre>a;
  const zH=Z.find(z=>z.s===3&&x.l<=z.hi&&x.l>=z.lo-0.3*a&&x.c>z.hi&&lo>=0.45*rg&&lo>=body),zS=Z.find(z=>z.s===3&&x.h>=z.lo&&x.h<=z.hi+0.3*a&&x.c<z.lo&&up>=0.45*rg&&up>=body);
  if(zH&&rg>=0.8*a){add(i,'zhold',1,3,'Zone hält','Der Docht ist in die Zone eingetaucht, der Schluss liegt wieder darüber. Käufer verteidigen diesen Bereich.');continue}
  if(zS&&rg>=0.8*a){add(i,'zrej',-1,3,'Zone weist ab','Der Docht ist in die Zone gestiegen, der Schluss liegt wieder darunter. Verkäufer verteidigen diesen Bereich.');continue}
  if(body>=0.5*a&&pb>0&&(bull!==(p.c>=p.o))&&Math.max(x.o,x.c)>=Math.max(p.o,p.c)&&Math.min(x.o,x.c)<=Math.min(p.o,p.c)&&body>pb){
   add(i,bull?'engB':'engS',bull?1:-1,(bull?fall:rise)?3:2,bull?'Bullisches Engulfing':'Bärisches Engulfing',bull?'Eine grüne Kerze verschluckt die rote davor komplett. Käufer haben das Ruder übernommen'+(fall?', nach einem Rückgang ein typisches Wendesignal.':'.'):'Eine rote Kerze verschluckt die grüne davor komplett. Verkäufer haben das Ruder übernommen'+(rise?', nach einem Anstieg ein typisches Wendesignal.':'.'));continue}
  if(lo>=2*body&&lo>=0.55*rg&&up<=0.25*rg&&rg>=0.7*a){if(fall)add(i,'hammer',1,2,'Hammer','Langer unterer Docht nach einem Rückgang: Verkäufer haben gedrückt, Käufer haben alles zurückgekauft. Häufig ein Boden.');else if(rise)add(i,'hang',-1,1,'Hängender Mann','Langer unterer Docht nach einem Anstieg: erste Verkäufer zeigen sich. Bestätigung erst mit der nächsten roten Kerze.');else add(i,'wickL',1,1,'Langer unterer Docht','Tiefere Kurse wurden abgelehnt. Käufer warten darunter.');continue}
  if(up>=2*body&&up>=0.55*rg&&lo<=0.25*rg&&rg>=0.7*a){if(rise)add(i,'star',-1,2,'Sternschnuppe','Langer oberer Docht nach einem Anstieg: Käufer wurden zurückgeschlagen. Häufig ein Hoch.');else if(fall)add(i,'invh',1,1,'Umgekehrter Hammer','Langer oberer Docht nach einem Rückgang: erste Käufer zeigen sich. Bestätigung erst mit der nächsten grünen Kerze.');else add(i,'wickU',-1,1,'Langer oberer Docht','Höhere Kurse wurden abgelehnt. Verkäufer warten darüber.');continue}
  if(body<=0.1*rg&&rg>=0.5*a){add(i,'doji',0,rise||fall?2:1,'Doji','Eröffnung und Schluss fast gleich: Käufer und Verkäufer im Gleichgewicht.'+(rise?' Nach einem Anstieg oft eine Pause oder Wende.':fall?' Nach einem Rückgang oft eine Pause oder Wende.':''));continue}
  if(body>=0.75*rg&&body>=1.6*a){add(i,bull?'bigB':'bigS',bull?1:-1,2,bull?'Kraftvolle grüne Kerze':'Kraftvolle rote Kerze',`Fast ohne Docht und deutlich größer als üblich (${(body/a).toLocaleString('de-DE',{maximumFractionDigits:1})}-fache Schwankung). ${bull?'Käufer':'Verkäufer'} haben klar die Kontrolle.`);continue}
  if(i===n-1&&x.h<p.h&&x.l>p.l)add(i,'inside',0,1,'Innenstab','Die Kerze liegt komplett in der Spanne der vorigen. Der Markt sammelt sich, ein Ausbruch über das Hoch oder unter das Tief der Mutterkerze gibt die Richtung vor.')}
 const l3=b.slice(-3);if(l3.every((x,k)=>x.c>x.o&&(k===0||x.c>l3[k-1].c)&&x.c-x.o>=0.4*AT[n-1]))add(n-1,'three',1,1,'Drei steigende Kerzen','Drei kräftige grüne Kerzen in Folge mit höheren Schlusskursen: stabiler Kaufdruck.');
 if(l3.every((x,k)=>x.c<x.o&&(k===0||x.c<l3[k-1].c)&&x.o-x.c>=0.4*AT[n-1]))add(n-1,'three',-1,1,'Drei fallende Kerzen','Drei kräftige rote Kerzen in Folge mit tieferen Schlusskursen: stabiler Verkaufsdruck.');
 return out.sort((x,y)=>x.age-y.age||y.lvl-x.lvl)}

/* ---------- Konfluenz-Zonen ---------- */
function niceStep(p){const e=Math.pow(10,Math.floor(Math.log10(p)));const m=p/e;return e*(m<2?0.25:m<5?0.5:1)}
function zones(x){const{px,atrD,fM,fm,prM,prm,s50,s200,e21,pd,PM,Pm}=x;const lv=[],add=(p,src,k,w)=>{if(p>0&&isFinite(p))lv.push({p,src,k,w})};
 if(fM){fM.ret.forEach(r=>add(r.p,pc(r.f)+' Rücklauf, große Welle','fibG',r.f===0.618||r.f===0.382?1.3:1));fM.ext.forEach(r=>add(r.p,r.f.toLocaleString('de-DE')+'-Ziel, große Welle','fibG',0.9))}
 if(fm){fm.ret.forEach(r=>add(r.p,pc(r.f)+' Rücklauf, kleine Welle','fibK',r.f===0.618||r.f===0.382?0.9:0.7));fm.ext.forEach(r=>add(r.p,r.f.toLocaleString('de-DE')+'-Ziel, kleine Welle','fibK',0.6))}
 prM.forEach(q=>add(q.p,'Punkt ('+q.lbl+'), große Welle','prj',1.3));prm.forEach(q=>add(q.p,'Punkt ('+q.lbl+'), kleine Welle','prj',0.9));
 add(s50,'SMA 50 (Tag)','ma',1);add(s200,'SMA 200 (Tag)','ma',1.4);add(e21,'EMA 21 (Stunde)','ma',0.35);
 if(pd){add(pd.h,'Vortageshoch','day',0.6);add(pd.l,'Vortagestief','day',0.6)}
 PM.slice(-6,-1).forEach(q=>add(q.p,(q.type==='H'?'Hoch':'Tief')+' der großen Welle','swing',1.1));Pm.slice(-6,-1).forEach(q=>add(q.p,(q.type==='H'?'Hoch':'Tief')+' der kleinen Welle','swing',0.6));
 const st=niceStep(px);for(let r=Math.ceil(px*0.75/st)*st;r<=px*1.3;r+=st)add(r,'runde Marke','round',0.3);
 const tol=Math.max(0.15*atrD,0.003*px),L=lv.filter(l=>l.p>px*0.7&&l.p<px*1.35).sort((a,b)=>a.p-b.p),Z=[];
 for(const l of L){const z=Z[Z.length-1];if(z&&l.p-z.first<=tol*1.5)z.items.push(l);else Z.push({first:l.p,items:[l]})}
 return Z.map(z=>{const ps=z.items.map(i=>i.p),kinds=new Set(z.items.map(i=>i.k)),raw=z.items.reduce((s,i)=>s+i.w,0),score=raw*(1+0.25*(kinds.size-1));
  const lo=Math.min(...ps)-tol*0.25,hi=Math.max(...ps)+tol*0.25,s=score>=3.6&&kinds.size>=3?3:score>=2.4&&kinds.size>=2?2:1;
  return{lo,hi,mid:(lo+hi)/2,score,kinds:kinds.size,s,src:[...new Set(z.items.sort((a,b)=>b.w-a.w).map(i=>i.src))]}}).filter(z=>z.s>=2)}

/* ---------- Trend je Zeiteinheit ---------- */
function trendOf(cl,f,s){const a=last(ema(cl,f)),b=last(ema(cl,s)),c=last(cl);if(a==null||b==null)return 0;return a>b&&c>b?1:a<b&&c<b?-1:0}

/* ---------- Hauptanalyse ---------- */
function analyze(D){const h=D.h,d=D.d,ch=h.map(x=>x.c),cd=d.map(x=>x.c),px=last(ch);
 const atrH=last(atr(h)),atrD=last(atr(d));
 // Schwellen: erst mit Mindestschwelle (10 % Tag, 2,5 % Stunde). Findet sich so keine Zählung (ruhige Werte), zweiter Versuch mit der reinen ATR-Schwelle.
 const fit=(b,p0,p1)=>{let P=zigzag(b,p0),C=counts(P),p=p0;if(!C.best&&p1<p0*0.9){const P2=zigzag(b,p1),C2=counts(P2);if(C2.best){P=P2;C=C2;p=p1}}return[p,P,C]};
 const[pMaj,PM,CM]=fit(d,Math.max(0.1,2.5*atrD/px),Math.max(0.03,2.5*atrD/px)),[pMin,Pm,Cm]=fit(h,Math.max(0.025,3*atrH/px),Math.max(0.006,3*atrH/px)),cM=CM.best,cm=Cm.best;
 const ind={rsiH:rsi(ch),rsiD:rsi(cd),e9:ema(ch,9),e21:ema(ch,21),s50:sma(cd,50),s200:sma(cd,200)};
 const s50=last(ind.s50),s200=last(ind.s200),rH=last(ind.rsiH),rD=last(ind.rsiD),e21=last(ind.e21);
 const wM=waveInfo(cM),wm=waveInfo(cm),fM=fib(PM),fm=fib(Pm),prM=proj(cM,d.length,px),prm=proj(cm,h.length,px),pd=d.length>1?d[d.length-2]:null;
 const x={px,atrH,atrD,pMaj,pMin,PM,Pm,cM,cm,altM:CM.alt,altm:Cm.alt,wM,wm,waM:waveInfo(CM.alt),wam:waveInfo(Cm.alt),fM,fm,prM,prm,ind,s50,s200,rH,rD,e21,pd};
 const Zall=zones(x);x.inZone=Zall.filter(z=>px>=z.lo&&px<=z.hi).sort((a,b)=>b.score-a.score)[0]||null;
 const up=Zall.filter(z=>z.lo>px&&z!==x.inZone).sort((a,b)=>a.lo-b.lo).slice(0,3),dn=Zall.filter(z=>z.hi<px&&z!==x.inZone).sort((a,b)=>b.hi-a.hi).slice(0,3);
 x.Z=[...up,...(x.inZone?[x.inZone]:[]),...dn].sort((a,b)=>b.mid-a.mid);
 x.R=x.Z.filter(z=>z.lo>px&&z!==x.inZone).sort((a,b)=>a.lo-b.lo);x.S=x.Z.filter(z=>z.hi<px&&z!==x.inZone).sort((a,b)=>b.hi-a.hi);
 const near=[x.inZone,x.R[0],x.S[0]].filter(Boolean).sort((a,b)=>Math.abs(a.mid-px)-Math.abs(b.mid-px));x.nearest=near[0]||null;
 x.dist=x.inZone?0:x.nearest?(x.nearest.mid>px?(x.nearest.lo/px-1):(x.nearest.hi/px-1)):null;
 x.tf={h:trendOf(ch,9,21),h4:trendOf(to4h(h).map(b=>b.c),9,21),d:(()=>{if(s50==null)return trendOf(cd,9,21);const sl=s50-ind.s50[ind.s50.length-6];return px>s50&&sl>0?1:px<s50&&sl<0?-1:0})()};
 let bias=x.tf.h+x.tf.h4+x.tf.d;if(s50&&s200)bias+=s50>s200?0.5:-0.5;if(wm)bias+=wm.up?1:-1;if(wM)bias+=wM.up?0.5:-0.5;x.bias=bias;
 const hs=Pm.filter(p=>p.type==='H').slice(-2),ls=Pm.filter(p=>p.type==='L').slice(-2);x.div=0;
 if(hs.length===2&&hs[1].p>hs[0].p&&ind.rsiH[hs[1].i]<ind.rsiH[hs[0].i])x.div=-1;if(ls.length===2&&ls[1].p<ls[0].p&&ind.rsiH[ls[1].i]>ind.rsiH[ls[0].i])x.div=1;
 const Pmm=zigzag(h,pMin/2);x.planM=planOf(cM,wM,Pm,px,prM);x.planm=planOf(cm,wm,Pmm,px,prm);
 // Trendfilter: Zeigt der Plan in Richtung Tagestrend und großer Welle (bzw. SMA 200)? 1 = mit dem großen Trend, -1 = dagegen, 0 = gemischt
 const align=(pl,big)=>{if(!pl)return;const s=pl.nextUp?1:-1;let sc=0;if(x.tf.d)sc+=x.tf.d===s?1:-1;if(big!=null)sc+=big===pl.nextUp?1:-1;pl.trend=sc>=2?1:sc<=-1?-1:0};
 align(x.planm,wM?wM.up:null);align(x.planM,s200?px>s200:null);
 x.cH=candles(h,x.Z,'Stunde');x.cD=candles(d,x.Z,'Tag');
 x.alerts=alerts(x,D);return x}

function alerts(x,D){const A=[],d=D.d,cd=d.map(b=>b.c),{px,atrD,atrH,ind}=x,add=(lvl,key,title,text)=>A.push({lvl,key,title,text});
 if(x.inZone){const z=x.inZone;if(x.div)add(3,'turn','Wendepunkt-Kandidat',`Der Kurs steht in einer ${z.s===3?'starken':'mittleren'} Zone (${z.kinds} Quellen) und der Stunden-RSI zeigt eine ${x.div>0?'bullische':'bärische'} Divergenz. Hier dreht der Kurs oft.`);
  else add(z.s===3?3:2,'zone',z.s===3?'Kurs in starker Zone':'Kurs in Zone',`${z.kinds} Quellen treffen hier zusammen, u. a. ${z.src[0]}. Erst die Reaktion abwarten: Hält die Zone oder bricht sie?`)}
 else if(x.nearest&&Math.abs(x.dist)<0.35*atrD/px&&x.nearest.s===3)add(2,'near','Starke Zone in Reichweite',`Nur ${Math.abs(x.dist*100).toLocaleString('de-DE',{maximumFractionDigits:1})} % entfernt. Ein guter Moment, die Alarme zu prüfen.`);
 for(const[w,deg,ab]of[[x.wm,'kleinen',1.5*atrH],[x.wM,'großen',atrD]]){if(!w)continue;
  if(w.k===3)add(2,'w3'+deg,`Welle 3 der ${deg} Welle läuft`,'Die meist stärkste Phase. Rücksetzer werden in diesem Fall oft schnell gekauft bzw. verkauft.');
  if(Math.abs(px-w.inv)<ab)add(2,'inv'+deg,`Zählung der ${deg} Welle kippt bald`,`Ungültig ${w.inv<px?'unter':'über'} ${w.inv.toLocaleString('de-DE',{maximumFractionDigits:3})}. Danach gilt eher die alternative Zählung.`)}
 const rD=x.rD;if(rD>70)add(rD>78?2:1,'rsiH','Tages-RSI überkauft','RSI '+rD.toFixed(0)+'. Der Anstieg ist gedehnt, Rücksetzer werden wahrscheinlicher.');if(rD<30)add(rD<22?2:1,'rsiL','Tages-RSI überverkauft','RSI '+rD.toFixed(0)+'. Der Abverkauf ist gedehnt, Erholungen werden wahrscheinlicher.');
 const s50=ind.s50,s200=ind.s200,n=d.length;
 for(let i=Math.max(1,n-5);i<n;i++)if(s50[i]!=null&&s200[i]!=null&&s50[i-1]!=null&&s200[i-1]!=null&&Math.sign(s50[i]-s200[i])!==Math.sign(s50[i-1]-s200[i-1])){add(2,'cross',s50[i]>s200[i]?'Golden Cross':'Death Cross',`SMA 50 hat die SMA 200 am ${new Date(d[i].t*1000).toLocaleDateString('de-DE')} ${s50[i]>s200[i]?'nach oben':'nach unten'} gekreuzt.`);break}
 for(let i=Math.max(1,n-3);i<n;i++)if(s200[i]!=null&&s200[i-1]!=null&&Math.sign(cd[i]-s200[i])!==Math.sign(cd[i-1]-s200[i-1])){add(2,'s200',cd[i]>s200[i]?'Über die SMA 200 gestiegen':'Unter die SMA 200 gefallen','Die 200-Tage-Linie trennt langfristig Aufwärts- und Abwärtsphasen.');break}
 if(n>140){const bw=[];for(let i=n-120;i<n;i++){const sl=cd.slice(i-19,i+1),m=sl.reduce((a,b)=>a+b,0)/20,sd=Math.sqrt(sl.reduce((a,b)=>a+(b-m)**2,0)/20);bw.push(4*sd/m)}
  const lw=last(bw),rank=bw.filter(b=>b<lw).length/bw.length;if(rank<=0.1)add(2,'squeeze','Ruhe vor dem Ausbruch','Die Schwankungsbreite ist so eng wie selten in den letzten 6 Monaten. Darauf folgt oft eine kräftige Bewegung, Richtung noch offen.')}
 if(n>22){const vs=d.slice(-21,-1).map(b=>b.v||0),av=vs.reduce((a,b)=>a+b,0)/20,lv=last(d).v||0;if(av>0&&lv>2*av)add(2,'vol','Ungewöhnlich hohes Volumen',`Heute bisher ${(lv/av).toLocaleString('de-DE',{maximumFractionDigits:1})}-mal so viel wie im Schnitt. Große Marktteilnehmer sind aktiv.`)}
 if(n>2){const g=last(d).o/d[n-2].c-1;if(Math.abs(g)>Math.max(0.03,0.8*atrD/px))add(1,'gap',g>0?'Kurslücke nach oben':'Kurslücke nach unten',`Eröffnung ${(g*100).toLocaleString('de-DE',{maximumFractionDigits:1})} % gegenüber dem Vortagesschluss. Lücken werden oft später wieder geschlossen.`)}
 // Kerzenmuster nur noch als Zusatzinfo: Im Rückblick-Test lagen sie für sich allein im Bereich des Zufalls.
 for(const k of[...x.cD.filter(k=>k.age<=1),...x.cH.filter(k=>k.age===0)].filter(k=>k.lvl>=2).slice(0,1))add(1,'k'+k.key+k.tf,`${k.title} (${k.tf==='Tag'?'Tageskerze':'Stundenkerze'})`,k.text+' Für sich allein kein verlässliches Signal.');
 return A.sort((a,b)=>b.lvl-a.lvl)}

/* ---------- Selbsttest: Plan der Nahaufnahme rückwirkend durchspielen ----------
   An jeder Stunde sieht die Analyse nur die Kurse bis dahin. Ereignisse: Kurs erreicht eine Kaufzone (Ziel Bestätigung bzw. nächste Zielbox)
   oder es gibt eine Zielbox vor dem Kurs. Stop = Ungültig-Marke, Stop wird zuerst geprüft. Vergleich: zufällige Zeitpunkte, gleiche Richtung und Abstände. */
function stInit(H,Dd){const per=new Map();H.forEach(b=>{const k=Math.floor(b.t/DAY);per.set(k,(per.get(k)||0)+1)});
 const v=[...per.values()].sort((a,b)=>a-b),bpd=Math.max(1,Math.round(v[Math.floor(v.length/2)]||7));
 return{H,Dd,t:Math.min(1000,H.length),bpd,N:15*bpd,ev:[],seen:new Set(),seed:12345,evals:0}}
function stSim(H,t,up,tg,stop,N){for(let i=t+1;i<Math.min(H.length,t+1+N);i++){const b=H[i];if(up){if(b.l<=stop)return-1;if(b.h>=tg)return 1}else{if(b.h>=stop)return-1;if(b.l<=tg)return 1}}return 0}
function stStep(S,max){const{H,Dd,N}=S,rnd=()=>{S.seed=(S.seed*1664525+1013904223)>>>0;return S.seed/4294967296};
 const base=(up,tg,stop,px)=>{if(H.length-1000-N<20)return null;let w=0,n=0;for(let j=0;j<40;j++){const u=1000+Math.floor(rnd()*(H.length-1000-N)),e=H[u].c,rt=Math.abs(tg/px-1),rs=Math.abs(stop/px-1);
  const r=stSim(H,u,up,up?e*(1+rt):e*(1-rt),up?e*(1-rs):e*(1+rs),N);if(r){n++;if(r>0)w++}}return n?w/n:null};
 for(let k=0;k<max&&S.t<H.length;k++,S.t++){const t=S.t,day0=Math.floor(H[t].t/DAY)*DAY;let lo=0,hi=Dd.length;while(lo<hi){const m=(lo+hi)>>1;if(Dd[m].t<day0)lo=m+1;else hi=m}
  const d=Dd.slice(Math.max(0,lo-399),lo),td=toDaily(H.slice(Math.max(0,t-60),t+1)).filter(x=>x.t===day0);if(td.length)d.push(td[0]);if(d.length<30)continue;
  let a;try{a=analyze({h:H.slice(Math.max(0,t-999),t+1),d})}catch(e){continue}S.evals++;
  const pl=a.planm,c=a.cm;if(!pl||!c||!pl.boxes.length)continue;const b0=pl.boxes[0],key=c.d+'|'+c.pts[0].t+'|'+pl.k,px=H[t].c,stop=pl.inv;
  if(b0.corr&&pl.state==='in'&&!S.seen.has(key+'|in')){S.seen.add(key+'|in');const up=pl.nextUp;if(up?stop<px:stop>px){
   const nb=pl.boxes[1],T1=pl.conf&&(up?pl.conf.p>px:pl.conf.p<px)?pl.conf.p:null,T2=nb?(nb.up?nb.lo:nb.hi):null;
   for(const[nm,tg]of[['conf',T1],['next',T2!=null&&(up?T2>px:T2<px)?T2:null]]){if(tg==null)continue;
    S.ev.push({type:nm,up,r:stSim(H,t,up,tg,stop,N),rt:Math.abs(tg/px-1),rs:Math.abs(stop/px-1),trend:pl.trend,bw:base(up,tg,stop,px),t:H[t].t})}}}
  if(!b0.corr&&pl.state==='vor'&&!S.seen.has(key+'|tg')){S.seen.add(key+'|tg');const up=b0.up,tg=up?b0.lo:b0.hi;
   if(up?stop<px&&tg>px:stop>px&&tg<px)S.ev.push({type:'target',up,r:stSim(H,t,up,tg,stop,N),rt:Math.abs(tg/px-1),rs:Math.abs(stop/px-1),trend:pl.trend,bw:base(up,tg,stop,px),t:H[t].t})}}
 return S.t>=H.length}
function stSum(S){const grp=f=>{const L=S.ev.filter(e=>f(e)&&e.r!==0),B=L.filter(e=>e.bw!=null),w=L.filter(e=>e.r>0).length;
  return{n:L.length,hit:L.length?w/L.length:null,rand:B.length?B.reduce((x,e)=>x+e.bw,0)/B.length:null,R:L.length?L.reduce((x,e)=>x+(e.r>0?e.rt/e.rs:-1),0)/L.length:null}};
 const out={};for(const ty of['conf','next','target']){out[ty]=grp(e=>e.type===ty);out[ty+'T']=grp(e=>e.type===ty&&e.trend===1);out[ty+'X']=grp(e=>e.type===ty&&e.trend!==1)}
 const H=S.H;return{res:out,from:H[Math.min(1000,H.length-1)].t,to:H[H.length-1].t,evals:S.evals,days:Math.round((H.length-1000)/S.bpd)}}

return{sma,ema,rsi,atr,toDaily,to4h,futTimes,zigzag,LBL,boxFor,proj,fib,analyze,last,DAY,candles,history,swings,pExt,pFresh,BANDS,KAL,advice,stInit,stStep,stSum};
})();
