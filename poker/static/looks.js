// How the table looks in this browser: the settings, and the drawings that depend on them. The controls are in panel.js.
import {BACKS} from './backs.js';
import {setSound} from './sound.js';

/* A drawing in another colour: its main colour becomes the chosen one exactly, and every other colour keeps its distance to it (hue turned, light and strength scaled, in OKLCH, so it looks even). */
const lab=h=>{const[r,g,b]=[1,3,5].map(i=>{const v=parseInt(h.slice(i,i+2),16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}),l=Math.cbrt(.4122214708*r+.5363325363*g+.0514459929*b),m=Math.cbrt(.2119034982*r+.6806995451*g+.1073969566*b),q=Math.cbrt(.0883024619*r+.2817188376*g+.6299787005*b);
  return[.2104542553*l+.793617785*m-.0040720468*q,1.9779984951*l-2.428592205*m+.4505937099*q,.0259040371*l+.7827717662*m-.808675766*q]};
const unlab=([L,a,b])=>{const l=(L+.3963377774*a+.2158037573*b)**3,m=(L-.1055613458*a-.0638541728*b)**3,q=(L-.0894841775*a-1.291485548*b)**3;
  return'#'+[4.0767416621*l-3.3077115913*m+.2309699292*q,-1.2684380046*l+2.6097574011*m-.3413193965*q,-.0041960863*l-.7034186147*m+1.707614701*q].map(v=>Math.round(255*Math.max(0,Math.min(1,v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055))).toString(16).padStart(2,'0')).join('')};
const dyed=new Map();
function dye(svg,from,to){if(!to)return svg;const A=lab(from),B=lab(to),ca=Math.hypot(A[1],A[2]),cb=Math.hypot(B[1],B[2]),turn=ca<.03||cb<.03?0:Math.atan2(B[2],B[1])-Math.atan2(A[2],A[1]),k=Math.max(.55,Math.min(1.4,cb/Math.max(ca,.01)));
  return svg.replace(/#[0-9a-f]{6}\b/gi,h=>{const id=from+to+h;if(!dyed.has(id)){const[L,a,b]=lab(h),c=Math.hypot(a,b),l=L<A[0]?L*B[0]/A[0]:1-(1-L)*(1-B[0])/(1-A[0]),t=Math.atan2(b,a)+turn,kin=Math.exp(-((Math.atan2(Math.sin(t-turn-Math.atan2(A[2],A[1])),Math.cos(t-turn-Math.atan2(A[2],A[1])))/.5)**2)),q=Math.min(c<.02?c:c*(k+(Math.min(1.4,cb/Math.max(ca,.01))-k)*kin),l>.86?.045:1),near=Math.exp(-(((L-A[0])**2+(a-A[1])**2+(b-A[2])**2)/.004)),me=[l,q*Math.cos(t),q*Math.sin(t)];
    dyed.set(id,unlab(me.map((v,i)=>v+(B[i]-v)*near)))}return dyed.get(id)})}
const BACKDYE={red:'#a81c26',ink:'#27477f',moss:'#3c6a3a',plum:'#5b3a8c',gold:'#c08a1e',night:'#2a2c2f'},MAIN={cat:'#ffc53a',wave:'#1d3b66',seventies:'#c33f27',sun:'#120f16',pixel:'#2d2069',garden:'#2b6349'};
const FELTDYE={green:'#0f5a3c',ink:'#123c78',wine:'#6d1722',plum:'#43265f',slate:'#2c2f34'};

/* ---------- felts: our own drawings, for any width and height ---------- */
const CLOTHS=(()=>{let uid=0;const f=n=>+n.toFixed(1),dice=q=>()=>(q=q*16807%2147483647)/2147483647;
const SUIT=['M12 2C8 8 3 10 3 15a4 4 0 0 0 7.500 2.200L9 22h6l-1.500-4.800A4 4 0 0 0 21 15C21 10 16 8 12 2z','M12 21C5 15 2 12 2 8a5 5 0 0 1 10-1.500A5 5 0 0 1 22 8c0 4-3 7-10 13z','M12 2a4.600 4.600 0 0 0-3.900 7A4.600 4.600 0 1 0 10.700 16L9 22h6l-1.700-6A4.600 4.600 0 1 0 15.900 9 4.600 4.600 0 0 0 12 2z','M12 2l7.500 10L12 22 4.500 12z'];
const tile=(w,h,tw,th,g)=>{const k='ct'+(++uid);return `<defs><pattern id="${k}" width="${tw}" height="${th}" patternUnits="userSpaceOnUse" x="${f(w/2)}" y="${f(h/2)}">${g}</pattern></defs><rect width="${f(w)}" height="${f(h)}" fill="url(#${k})"/>`};
const ring=(w,h,i,c,t,a='')=>`<rect x="${f(i)}" y="${f(i)}" width="${f(w-2*i)}" height="${f(h-2*i)}" rx="${f(Math.min(w,h)/2-i)}" fill="none" stroke="${c}" stroke-width="${t}" ${a}/>`;
// a place on the oval: t goes once around, k is how far out
const spot=(w,h,t,k)=>{const r=Math.min(w,h)/2,X=w/2-r,Y=h/2-r,c=Math.cos(t),n=Math.sin(t);return[w/2+Math.sign(c)*X*Math.min(1,Math.abs(c)*1.5)+c*r*k,h/2+Math.sign(n)*Y*Math.min(1,Math.abs(n)*1.5)+n*r*k]};
return[
{id:'classic',name:'Classic',svg:()=>''},
{id:'suited',name:'Suited',svg:(w,h,s)=>tile(w,h,44,44,SUIT.map((d,i)=>`<path d="${d}" fill="#fff" opacity=".1" transform="translate(${i%2*22+3} ${(i>>1)*22+3}) scale(${s?.8:.62})"/>`).join(''))},
{id:'walnut',name:'Walnut',own:['#53341f','#6b4529'],svg(w,h,s){const R=dice(11),up=h>w,A=up?h:w,B=up?w:h,n=s?4:7,t=B/n,C=['#5e3c24','#4e311d','#66422a','#573720','#4a2e1b','#623f27','#543520'];let g='';
  for(let i=0;i<n;i++){g+=`<rect y="${f(i*t)}" width="${f(A)}" height="${f(t+.5)}" fill="${C[i%7]}"/>`;for(let k=0;k<(s?2:7);k++){const y=(i+.1+.8*R())*t,b=()=>(R()-.5)*t*.35;g+=`<path d="M0 ${f(y)}C${f(A*.3)} ${f(y+b())} ${f(A*.6)} ${f(y+b())} ${f(A)} ${f(y+b()*.4)}" fill="none" stroke="${R()<.7?'#2d1a0d':'#94663f'}" stroke-opacity="${f(.2+R()*.25)}" stroke-width="${f((s?2:.7)+R()*1.1)}"/>`}
    const x=(.15+.7*R())*A;g+=`<path d="M0 ${f(i*t)}H${f(A)}M${f(x)} ${f(i*t)}v${f(t)}" stroke="#1d1008" stroke-opacity=".75" stroke-width="${s?2.5:1.4}"/>`}
  return up?`<g transform="translate(${f(w)} 0) rotate(90)">${g}</g>`:g}},
{id:'deco',name:'Deco',own:['#121315','#22242a'],svg(w,h,s){const u=s?56:46,c='#d9b25f',arcs=[1,.76,.52,.28],fan=(x,y)=>arcs.map(a=>`<path d="M${f(x-u/2*a)} ${y}a${f(u/2*a)} ${f(u/2*a)} 0 0 1 ${f(u*a)} 0"/>`).join('');
  return tile(w,h,u,u/2*2,`<g fill="none" stroke="${c}" stroke-opacity=".2" stroke-width="${s?2.6:1.1}">${fan(u/2,u/2)}${fan(0,u)}${fan(u,u)}</g>`)+ring(w,h,s?14:12,c,s?5:2.5,'stroke-opacity=".8"')+ring(w,h,s?24:18,c,s?2:1,'stroke-opacity=".6"')}},
{id:'rug',name:'Rug',own:['#6e1c20','#872a2b'],svg(w,h,s){const m=Math.min(w,h),a=m*.035,b=m*(s?.13:.1),cr='#ecd9b0',x=w/2,y=h/2,q=(k,o)=>`<path d="M${f(x-w*k)} ${f(y)}Q${f(x-w*k*.35)} ${f(y-h*k*.35)} ${f(x)} ${f(y-h*k)}Q${f(x+w*k*.35)} ${f(y-h*k*.35)} ${f(x+w*k)} ${f(y)}Q${f(x+w*k*.35)} ${f(y+h*k*.35)} ${f(x)} ${f(y+h*k)}Q${f(x-w*k*.35)} ${f(y+h*k*.35)} ${f(x-w*k)} ${f(y)}z" ${o}/>`;
  return tile(w,h,38,38,`<path d="M19 9l5 10-5 10-5-10z" fill="${cr}" opacity=".13"/><path d="M0-5l3 5-3 5-3-5zM38-5l3 5-3 5-3-5zM0 33l3 5-3 5-3-5zM38 33l3 5-3 5-3-5z" fill="#1c2b4d" opacity=".55"/>`)
   +q(.36,`fill="#1c2b4d" fill-opacity=".5" stroke="${cr}" stroke-opacity=".3" stroke-width="1.5"`)+q(.29,`fill="none" stroke="${cr}" stroke-opacity=".2" stroke-width="1.2"`)
   +ring(w,h,a+b/2,'#1c2b4d',f(b))+ring(w,h,a+b/2,cr,f(b*.36),`stroke-opacity=".5" stroke-dasharray="${f(b*.36)} ${f(b*.5)}"`)+ring(w,h,a,cr,s?4:2,'stroke-opacity=".8"')+ring(w,h,a+b,cr,s?4:2,'stroke-opacity=".8"')}},
{id:'pond',name:'Pond',own:['#0d4a52','#17666c'],calm:1,svg(w,h,s){const m=Math.min(w,h),z=m/330*(s?1.7:1);let g='';
  const pad=(t,k,r,a,c)=>{const[x,y]=spot(w,h,t,k);r*=z;return `<g transform="translate(${f(x)} ${f(y)}) rotate(${a})"><circle r="${f(r)}" cx="3" cy="4" fill="#04262b" opacity=".4"/><path d="M0 0L${f(r*.96)} ${f(-r*.26)}A${f(r)} ${f(r)} 0 1 0 ${f(r*.96)} ${f(r*.26)}z" fill="${c}"/><path d="M0 0L${f(-r*.8)} 0M0 0L${f(-r*.5)} ${f(-r*.65)}M0 0L${f(-r*.5)} ${f(r*.65)}M0 0L${f(r*.25)} ${f(-r*.8)}M0 0L${f(r*.25)} ${f(r*.8)}" stroke="#0c3b30" stroke-opacity=".5" stroke-width="1.2"/></g>`};
  const rip=(t,k)=>{const[x,y]=spot(w,h,t,k);return[14,26,40].map((r,i)=>`<circle cx="${f(x)}" cy="${f(y)}" r="${f(r*z)}" fill="none" stroke="#c9f0ee" stroke-opacity="${f(.34-i*.1)}" stroke-width="1.3"/>`).join('')};
  const koi=(t,k,a,c)=>{const[x,y]=spot(w,h,t,k);return `<g transform="translate(${f(x)} ${f(y)}) rotate(${a}) scale(${f(z*1.25)})"><path d="M-6-7Q-2-20 9-17Q4-10 5-6zM-6 7Q-2 20 9 17Q4 10 5 6z" fill="#fff" opacity=".6"/><path d="M27 0C18-11-4-11-22 0C-4 11 18 11 27 0z" fill="#fbf4e6"/><path d="M-20 0Q-31-11-40-9Q-35-2-36 3Q-37 9-31 11Q-28 4-20 0z" fill="#fff" opacity=".85"/><path d="M22-5C15-10 9-9 6-5C9 0 16 1 20 5C25 3 26-1 22-5zM-1-8C-7-7-12-4-14-2C-10 4-3 5 2 3C4-2 3-6-1-8z" fill="${c}"/></g>`};
  g+=rip(2.5,.62)+rip(-.75,.6)+pad(-2.5,.86,30,40,'#2f8055')+pad(-2.25,.97,19,-60,'#4a9a5f')+pad(.62,.88,33,150,'#2f8055')+pad(.92,.97,18,30,'#4a9a5f')+pad(2.05,.95,20,200,'#3b8c58');
  return g+koi(-.62,.72,38,'#f0622d')+koi(2.52,.7,-140,'#e8432f')}},
{id:'sky',name:'Night sky',own:['#141a3f','#232c61'],calm:1,svg(w,h,s){const R=dice(5),m=Math.min(w,h),z=m/330*(s?1.9:1);let g='';for(let i=0;i<(s?26:Math.min(190,w*h/1500));i++)g+=`<circle cx="${f(R()*w)}" cy="${f(R()*h)}" r="${f((s?1.6:.5)+R()*1.1)}" fill="#fff" opacity="${f(.25+R()*.6)}"/>`;
  // the four suits as constellations
  const S=[[[0,-30],[22,-4],[16,14],[0,6],[-16,14],[-22,-4],[0,-30],[0,6],[0,30]],[[0,28],[-26,-2],[-20,-22],[0,-10],[20,-22],[26,-2],[0,28]],[[0,-30],[20,0],[0,30],[-20,0],[0,-30]],[[0,30],[0,2],[-22,8],[-20,-10],[-8,-10],[-10,-28],[10,-28],[8,-10],[20,-10],[22,8],[0,2]]];
  S.forEach((L,i)=>{const[x,y]=spot(w,h,[-2.45,-.7,2.45,.7][i],.7);g+=`<g transform="translate(${f(x)} ${f(y)}) rotate(${[-14,12,10,-10][i]}) scale(${f(z)})"><path d="M${L.map(p=>p.join(' ')).join('L')}" fill="none" stroke="#b9c6ff" stroke-opacity=".5" stroke-width="1"/>${L.map((p,n)=>`<circle cx="${p[0]}" cy="${p[1]}" r="${n%3?1.9:2.8}" fill="#fff"/>`).join('')}</g>`});return g}},
{id:'arcade',name:'Arcade',own:['#17122b','#261d45'],calm:1,svg:(w,h,s)=>{const c=['#ff4fa3','#33d6e0','#ffd23f','#8f6bff'],L=(d,k,t=5)=>`<path d="${d}" fill="none" stroke="${c[k]}" stroke-width="${t}" stroke-linecap="round" stroke-linejoin="round"/>`;
  return tile(w,h,150,150,'<g opacity=".72">'+L('M12 30q9-16 18 0t18 0t18 0',0)+L('M104 16l22 8-18 16z',1,4)+L('M20 84l10 14 10-14 10 14 10-14',2)+`<circle cx="92" cy="72" r="11" fill="none" stroke="${c[3]}" stroke-width="5"/>`+L('M120 82q16 8 0 17t0 18',0)+L('M66 124h16M74 116v16',1)+L('M22 126a12 12 0 0 1 24 0',3)+L('M106 134l20 5',2)+`<circle cx="60" cy="56" r="3.500" fill="${c[2]}"/><circle cx="134" cy="56" r="3.500" fill="${c[0]}"/><circle cx="6" cy="62" r="3.500" fill="${c[1]}"/><circle cx="96" cy="108" r="3.500" fill="${c[2]}"/></g>`)}},
]})();

/* ---------- the settings, kept in this browser ---------- */
const KEY = 'poker-table';
export const cfg = {cloth: 'classic', felt: 'orig', pat: 'classic', back: 'orig', face: 'modern', deck: '4', unit: 'chips', vol: .8, mute: false, talk: true, throws: true, runs: 'ask'};
let saved = {}; try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { /* storage blocked: use the defaults */ }
if (!saved.cloth) { if (saved.felt == 'green') saved.felt = 'orig'; if (saved.back == 'red') saved.back = 'orig'; } // from before every design took colours
Object.assign(cfg, saved);
export let FACES = [];
const pairs = (list) => list.map(({id, name}) => [id, name]);
/** Every choice as [value, name]. The first colour is the design's own. */
export const CHOICES = {
  cloth: pairs(CLOTHS), felt: [['orig', 'Original'], ['green', 'Green'], ['ink', 'Blue'], ['wine', 'Wine'], ['plum', 'Purple'], ['slate', 'Slate']],
  pat: pairs(BACKS), back: [['orig', 'Original'], ['red', 'Red'], ['ink', 'Blue'], ['moss', 'Green'], ['plum', 'Purple'], ['gold', 'Gold'], ['night', 'Black']],
  face: [], deck: [['4', 'Four'], ['2', 'Two']], unit: [['chips', 'Chips'], ['bb', 'Big blinds']],
};
for (const k in CHOICES) if (k != 'face' && !CHOICES[k].some(([v]) => v == cfg[k])) cfg[k] = CHOICES[k][0][0];

const heard = new Set();
/** f(name of the setting) after every change. Returns how to stop listening. */
export const onLook = f => { heard.add(f); return () => heard.delete(f); };
function tell(k) {
  const root = document.documentElement, {felt, hi} = clothOf(10, 10, cfg.cloth, true);
  root.dataset.deck = cfg.deck; root.style.setProperty('--felt', felt); root.style.setProperty('--felt-hi', hi);
  setSound(cfg.vol, cfg.mute);
  for (const f of heard) f(k);
}
export function setLook(k, v) {
  cfg[k] = v; if (k == 'vol') cfg.mute = false;
  try { localStorage.setItem(KEY, JSON.stringify(cfg)); } catch { /* storage blocked */ }
  tell(k);
}
/** The next choice. Returns its name. A design without colours of its own has no Original, only the same thing twice. */
export function nextLook(k) {
  const own = {felt: cloth().own, back: back().own}, L = CHOICES[k].filter(([v]) => v != 'orig' || own[k] || !(k in own)), i = L.findIndex(([v]) => v == cfg[k]);
  const [v, name] = L[(i < 0 && k in own ? 1 : i + 1) % L.length]; setLook(k, v); return name;
}
import('./faces.js').then(m => { FACES = m.FACES; CHOICES.face = pairs(FACES); tell('face'); }, () => { /* without the file, the built-in face */ });
tell();

/* ---------- drawings in the chosen colours ---------- */
const cloth = () => CLOTHS.find(c => c.id == cfg.cloth), back = () => BACKS.find(b => b.id == cfg.pat);
export function backOf(id = cfg.pat, small = false) {
  const b = BACKS.find(b => b.id == id), to = BACKDYE[cfg.back];
  return b.own ? dye(b.svg('', '#ffffff', small), MAIN[id], to) : b.svg(to || BACKDYE.red, '#fff', small);
}
/** {svg, felt, hi, own, calm}: the drawing for a felt of w by h, and the two colours under it. */
export function clothOf(w, h, id = cfg.cloth, small = false) {
  const c = CLOTHS.find(c => c.id == id), to = FELTDYE[cfg.felt], from = c.own?.[0] || FELTDYE.green, d = t => dye(t, from, to);
  return {svg: `<svg viewBox="0 0 ${w} ${h}" aria-hidden="true">${d(c.svg(w, h, small))}</svg>`, felt: d(from), hi: d(c.own?.[1] || '#1a7a53'), own: !!c.own, calm: !!c.calm};
}
/** The colour of a swatch, or '' for Original when the design has no colours of its own. */
export const swatch = (k, v) => k == 'felt' ? v == 'orig' ? cloth().own?.[0] || '' : FELTDYE[v] : v == 'orig' ? back().own ? MAIN[cfg.pat] : '' : BACKDYE[v];
