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
function proj(c,len,px){if(!c)return[];const d=c.d,v=c.pts.map(x=>x.p),I=c.pts.map(x=>x.i),lp=c.pts[c.n];let m=c.n,cur=null;
 const ds=[];for(let k=1;k<=c.n;k++)if(!(k===c.n&&lp.prov))ds.push(I[k]-I[k-1]);const avg=ds.length?ds.reduce((a,b)=>a+b,0)/ds.length:10;
 if(lp.prov){cur=lp.p;m--;v.length=m+1;I.length=m+1}
 const L=(a,b)=>Math.abs(v[b]-v[a]),upw=j=>(j%2===1)===(d>0),out=[];
 for(let j=m+1;j<=8&&out.length<3;j++){let t,note=PNOTE[j];
  if(j===2)t=v[1]-d*0.618*L(0,1);else if(j===3)t=v[2]+d*1.618*L(0,1);else if(j===4){t=v[3]-d*0.382*L(2,3);if(d*(t-v[1])<=0)t=v[1]+d*0.05*L(0,1)}
  else if(j===5)t=v[4]+d*L(0,1);else if(j===6)t=v[5]-d*0.382*Math.abs(v[5]-v[0]);else if(j===7)t=v[6]+d*0.618*L(5,6);else if(j===8)t=v[7]-d*L(5,6);else break;
  if(!out.length&&cur!=null){const sg=upw(j)?1:-1;if(sg*(cur-t)>=0){const t2=v[2]+d*2.618*L(0,1);if(j===3&&sg*(cur-t2)<0){t=t2;note='2,618 × Welle 1 (verlängerte Welle 3)'}else{t=cur;note='läuft, aktuelles Extrem'}}}
  if(!out.length&&cur==null&&px!=null){const sg=upw(j)?1:-1;if(sg*(px-t)>=0)note+=', Kurs schon darüber hinaus'}
  const idx=Math.max(len,I[j-1]+Math.max(1,Math.round(avg*DURF[j])));v[j]=t;I[j]=idx;out.push({j,lbl:LBL[j],p:t,i:idx,up:upw(j),note})}
 return out}
const FR=[0.236,0.382,0.5,0.618,0.786],FX=[1.272,1.618];
function fib(P){const m=P.length;if(m<2)return null;const a=P[m-2],b=P[m-1],r=b.p-a.p;return{a,b,ret:FR.map(f=>({f,p:b.p-r*f})),ext:FX.map(f=>({f,p:a.p+r*f}))}}
const pc=f=>(f*100).toLocaleString('de-DE',{maximumFractionDigits:1})+' %';

/* ---------- Plan im Stil "Kaufzone / Zielbox" ---------- */
// Box, in der Welle j wahrscheinlich endet. v: bekannte Wellenpunkte 0..j-1, d: Richtung des Impulses
const BOXN={2:'50–78,6 % Rücklauf von Welle 1',3:'1,618–2 × Welle 1',4:'23,6–38,2 % Rücklauf von Welle 3',5:'0,618–1 × Welle 1',6:'38,2–50 % Rücklauf des Impulses',7:'50–78,6 % Erholung von Welle A',8:'Welle C = 1–1,618 × Welle A'};
function boxFor(j,v,d,cur){const L=(a,b)=>Math.abs(v[b]-v[a]);let r,note=BOXN[j];
 if(j===2)r=[v[1]-d*0.5*L(0,1),v[1]-d*0.786*L(0,1)];
 else if(j===3){r=[v[2]+d*1.618*L(0,1),v[2]+d*2*L(0,1)];if(cur!=null&&d*(cur-r[1])>0){r=[v[2]+d*2*L(0,1),v[2]+d*2.618*L(0,1)];note='2–2,618 × Welle 1 (verlängerte Welle 3)'}}
 else if(j===4){r=[v[3]-d*0.236*L(2,3),v[3]-d*0.382*L(2,3)];const lim=v[1]+d*0.02*L(0,1);r=r.map(p=>d*(p-lim)<0?lim:p)}
 else if(j===5){r=[v[4]+d*0.618*L(0,1),v[4]+d*L(0,1)];if(cur!=null&&d*(cur-r[1])>0){r=[v[4]+d*L(0,1),v[4]+d*1.618*L(0,1)];note='1–1,618 × Welle 1 (verlängerte Welle 5)'}}
 else if(j===6)r=[v[5]-d*0.382*L(0,5),v[5]-d*0.5*L(0,5)];
 else if(j===7)r=[v[6]+d*0.5*L(5,6),v[6]+d*0.786*L(5,6)];
 else if(j===8)r=[v[7]-d*L(5,6),v[7]-d*1.618*L(5,6)];
 else return null;
 if(!r.every(p=>p>0&&isFinite(p)))return null;
 const corr=j%2===0,up=(j%2===1)===(d>0);
 return{j,lbl:LBL[j],lo:Math.min(...r),hi:Math.max(...r),corr,up,note,kind:corr?(d>0?'buy':'sell'):'target',name:corr?(d>0?'Kaufzone':'Verkaufszone'):'Zielbox'}}
function planOf(c,w,piv,px,pr){if(!c||!w)return null;const d=c.d,lp=c.pts[c.n],k=w.k;if(k>8)return null;
 const v=c.pts.map(x=>x.p).slice(0,k),cur=lp.prov?lp.p:null,boxes=[];
 const b1=boxFor(k,v,d,cur);if(b1){b1.running=true;boxes.push(b1);
  // angenommenes Ende der laufenden Welle: Mitte der Box, oder das aktuelle Extrem, wenn schon darüber hinaus
  const mid=(b1.lo+b1.hi)/2,sg=b1.up?1:-1;let end=mid;if(cur!=null&&sg*(cur-mid)>0)end=cur;
  const b2=k<8?boxFor(k+1,[...v,end],d,null):null;if(b2)boxes.push(b2)}
 boxes.forEach(b=>{const q=(pr||[]).find(q=>q.j===b.j);b.i=q?q.i:null});
 // Bestätigung: Bruch des letzten Gegen-Wendepunkts in Richtung der erwarteten Bewegung
 const b0=boxes[0],nextUp=b0?(b0.corr?!b0.up:b0.up):w.up;let conf=null;
 if(b0&&!b0.corr&&cur!=null){conf={p:cur,why:'neues '+(b0.up?'Hoch':'Tief')+' der laufenden Welle '+b0.lbl}}
 else{const after=piv.filter(p=>p.t>=c.pts[k-1].t&&!p.prov&&p.type===(nextUp?'H':'L')&&(nextUp?p.p>px:p.p<px));const q=after.length?after[after.length-1]:null;
  if(q)conf={p:q.p,why:'letztes '+(nextUp?'Zwischenhoch':'Zwischentief')+' der Gegenbewegung'}}
 let state='vor';if(b0){if(px>=b0.lo&&px<=b0.hi)state='in';else if(b0.up?px>b0.hi:px<b0.lo)state='durch'}
 return{k,run:w.run,impUp:d>0,boxes,conf,inv:w.inv,nextUp,state}}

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
 const atrH=last(atr(h)),atrD=last(atr(d)),pMaj=Math.max(0.1,2.5*atrD/px),pMin=Math.max(0.025,3*atrH/px);
 const PM=zigzag(d,pMaj),Pm=zigzag(h,pMin),CM=counts(PM),Cm=counts(Pm),cM=CM.best,cm=Cm.best;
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
 for(const k of[...x.cD.filter(k=>k.age<=1),...x.cH.filter(k=>k.age===0)].filter(k=>k.lvl>=2).slice(0,2))add(k.lvl,'k'+k.key+k.tf,`${k.title} (${k.tf==='Tag'?'Tageskerze':'Stundenkerze'})`,k.text);
 return A.sort((a,b)=>b.lvl-a.lvl)}

return{sma,ema,rsi,atr,toDaily,to4h,futTimes,zigzag,LBL,analyze,last,DAY,candles};
})();
