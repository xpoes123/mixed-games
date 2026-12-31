// How the table looks in this browser: the settings, and the drawings that depend on them. The controls are in settings.js.
import {BACKS as PLAIN} from './backs.js';
import * as fun from './fun.js';
import {setSound} from './sound.js';

// two families, so that neither is a long list: Classic, and Fun
const merry = list => list.map(x => ({...x, fun: true})), BACKS = [...PLAIN, ...merry(fun.BACKS)];

/* A drawing in another colour: its main colour becomes the chosen one exactly, and every other colour keeps its distance to it (hue turned, light and strength scaled, in OKLCH, so it looks even). */
const lab=h=>{const[r,g,b]=[1,3,5].map(i=>{const v=parseInt(h.slice(i,i+2),16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}),l=Math.cbrt(.4122214708*r+.5363325363*g+.0514459929*b),m=Math.cbrt(.2119034982*r+.6806995451*g+.1073969566*b),q=Math.cbrt(.0883024619*r+.2817188376*g+.6299787005*b);
  return[.2104542553*l+.793617785*m-.0040720468*q,1.9779984951*l-2.428592205*m+.4505937099*q,.0259040371*l+.7827717662*m-.808675766*q]};
const unlab=([L,a,b])=>{const l=(L+.3963377774*a+.2158037573*b)**3,m=(L-.1055613458*a-.0638541728*b)**3,q=(L-.0894841775*a-1.291485548*b)**3;
  return'#'+[4.0767416621*l-3.3077115913*m+.2309699292*q,-1.2684380046*l+2.6097574011*m-.3413193965*q,-.0041960863*l-.7034186147*m+1.707614701*q].map(v=>Math.round(255*Math.max(0,Math.min(1,v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055))).toString(16).padStart(2,'0')).join('')};
const dyed=new Map();
function dye(svg,from,to){if(!to)return svg;const A=lab(from),B=lab(to),ca=Math.hypot(A[1],A[2]),cb=Math.hypot(B[1],B[2]),turn=ca<.03||cb<.03?0:Math.atan2(B[2],B[1])-Math.atan2(A[2],A[1]),k=Math.max(.55,Math.min(1.4,cb/Math.max(ca,.01)));
  return svg.replace(/#[0-9a-f]{6}\b/gi,h=>{const id=from+to+h;if(!dyed.has(id)){const[L,a,b]=lab(h),c=Math.hypot(a,b),l=L<A[0]?L*B[0]/A[0]:1-(1-L)*(1-B[0])/(1-A[0]),t=Math.atan2(b,a)+turn,kin=Math.exp(-((Math.atan2(Math.sin(t-turn-Math.atan2(A[2],A[1])),Math.cos(t-turn-Math.atan2(A[2],A[1])))/.5)**2)),q=Math.min(c<.02?c:c*(k+(Math.min(1.4,cb/Math.max(ca,.01))-k)*kin),l>.86?.045:1),near=Math.exp(-(((L-A[0])**2+(a-A[1])**2+(b-A[2])**2)/.004)),me=[l,q*Math.cos(t),q*Math.sin(t)];
    dyed.set(id,unlab(me.map((v,i)=>v+(B[i]-v)*near)))}return dyed.get(id)})}
const BACKDYE={red:'#a81c26',ink:'#27477f',moss:'#3c6a3a',plum:'#5b3a8c',gold:'#c08a1e',night:'#2a2c2f'},MAIN={foil:'#16171a',cat:'#ffc53a',wave:'#1d3b66',seventies:'#c33f27',sun:'#120f16',pixel:'#2d2069',garden:'#2b6349',...Object.fromEntries(fun.BACKS.map(b=>[b.id,b.main]))};
const FELTDYE={green:'#0f5a3c',ink:'#123c78',wine:'#6d1722',plum:'#43265f',slate:'#2c2f34'};

/* ---------- felts: our own drawings, for any width and height ---------- */
const CLOTHS=(()=>{let uid=0;const f=n=>+n.toFixed(1),dice=q=>()=>(q=q*16807%2147483647)/2147483647;
const tile=(w,h,tw,th,g)=>{const k='ct'+(++uid);return `<defs><pattern id="${k}" width="${tw}" height="${th}" patternUnits="userSpaceOnUse" x="${f(w/2)}" y="${f(h/2)}">${g}</pattern></defs><rect width="${f(w)}" height="${f(h)}" fill="url(#${k})"/>`};
const ring=(w,h,i,c,t,a='')=>`<rect x="${f(i)}" y="${f(i)}" width="${f(w-2*i)}" height="${f(h-2*i)}" rx="${f(Math.min(w,h)/2-i)}" fill="none" stroke="${c}" stroke-width="${t}" ${a}/>`;
// real tables: a pattern where the players sit, a plain field in the middle, one or two lines between them
const field=(w,h,i,c)=>`<rect x="${f(i)}" y="${f(i)}" width="${f(w-2*i)}" height="${f(h-2*i)}" rx="${f(Math.min(w,h)/2-i)}" fill="${c}"/>`;
// where the line runs: outside of the bets, and further out where words stand beside a square of cards
let tight=false;const edge=(w,h,k=tight?.05:.1)=>Math.min(w,h)*k;
// a drawing that goes on behind the words is weaker there. hollow: next to nothing of it is left, for shapes and stars the size of letters
const hollow=(w,h,c,o)=>field(w,h,Math.min(w,h)*(tight?.07:.14),c+Math.round(o*255).toString(16).padStart(2,'0'));
const quiet=(w,h,c,o)=>`<rect x="${f(w*.08)}" y="${f(h*.08)}" width="${f(w*.84)}" height="${f(h*.84)}" rx="${f(Math.min(w,h)*.42)}" fill="${c}" fill-opacity="${o}"/>`;
const net=(w,h,s,c,o)=>{const u=s?44:26;return tile(w,h,u,u,`<path d="M0 0L${u} ${u}M${u} 0L0 ${u}" stroke="${c}" stroke-opacity="${o}" stroke-width="${s?1.8:.8}" fill="none"/><circle cx="${u/2}" cy="${u/2}" r="${s?3:1.7}" fill="${c}" fill-opacity="${o*1.6}"/><path d="M0 0" />`)};
const all=[
{id:'classic',name:'Original',svg:()=>''},
{id:'racetrack',name:'Racetrack',svg(w,h,s){const t=edge(w,h),R=dice(7);let g=ring(w,h,t/2,'#5a371f',f(t));for(let k=0;k<(s?4:11);k++)g+=ring(w,h,t*(.06+.88*R()),R()<.65?'#371d0e':'#8d5c36',f((s?1.6:.6)+R()*1.2),`stroke-opacity="${f(.25+R()*.3)}"`);return g+ring(w,h,t,'#1a0e07',s?4:2.4)+ring(w,h,t+(s?4:2),'#d8b36a',s?2.5:1.1,'stroke-opacity=".8"')}},
{id:'club',name:'Club',own:['#16181b','#1b1d21','#121316'],svg(w,h,s){const i=edge(w,h),c='#c9a24e';return net(w,h,s,c,.34)+field(w,h,i,'#121316')+ring(w,h,i,c,s?4:2)+ring(w,h,i+(s?8:5),c,s?1.6:.8,'stroke-opacity=".8"')}},
{id:'twotone',name:'Two tone',own:['#7a1a26','#821d2a','#4f0f18'],svg(w,h,s){const i=edge(w,h);return field(w,h,i,'#4f0f18')+ring(w,h,i,'#ecd9b0',s?4:2,'stroke-opacity=".85"')}},
{id:'studio',name:'Studio',own:['#25282d','#2a2d33'],svg(w,h,s){const t=s?6:3;return ring(w,h,t/2,'#b31c27',t)+ring(w,h,edge(w,h),'#fff',s?3:1.4,'stroke-opacity=".5"')}},
{id:'wood',name:'Cherry wood',own:['#6e3a22','#7a432a'],svg(w,h,s){const R=dice(23),up=h>w,A=up?h:w,B=up?w:h;let g='';
  // one sheet of veneer, its grain mirrored on the middle line
  const n=s?6:23;for(let k=0;k<n;k++){const y=B/2*Math.pow((k+.5)/n,1.15),a=(R()-.3)*B*.05,b=(R()-.5)*B*.04,c=R()<.62?'#3d1a0c':'#b3683f',o=(.3+R()*.35).toFixed(2),t=f((s?1.8:.5)+R()*(s?2:1.5));
    for(const q of[-1,1])g+=`<path d="M0 ${f(B/2+q*y)}C${f(A*.28)} ${f(B/2+q*(y+a))} ${f(A*.45)} ${f(B/2+q*(y+a+b))} ${f(A*.6)} ${f(B/2+q*(y+b))}S${f(A*.85)} ${f(B/2+q*(y-a))} ${f(A)} ${f(B/2+q*y)}" fill="none" stroke="${c}" stroke-opacity="${o}" stroke-width="${t}"/>`}
  g+=`<path d="M0 ${f(B/2)}H${f(A)}" stroke="#2a180b" stroke-opacity=".5" stroke-width="${s?1.6:.8}"/>`;
  return(up?`<g transform="translate(${f(w)} 0) rotate(90)">${g}</g>`:g)+ring(w,h,s?10:7,'#2a180b',s?2.5:1.2,'stroke-opacity=".7"')}},
{id:'walnut',name:'Walnut planks',own:['#3a2a20','#45332a'],svg(w,h,s){const R=dice(11),up=h>w,A=up?h:w,B=up?w:h,n=s?4:7,t=B/n,C=['#43312a','#33251d','#4a372c','#3b2b22','#30221b','#463329','#382820'];let g='';
  for(let i=0;i<n;i++){g+=`<rect y="${f(i*t)}" width="${f(A)}" height="${f(t+.5)}" fill="${C[i%7]}"/>`;for(let k=0;k<(s?2:7);k++){const y=(i+.1+.8*R())*t,b=()=>(R()-.5)*t*.35;g+=`<path d="M0 ${f(y)}C${f(A*.3)} ${f(y+b())} ${f(A*.6)} ${f(y+b())} ${f(A)} ${f(y+b()*.4)}" fill="none" stroke="${R()<.7?'#1a110c':'#75594a'}" stroke-opacity="${f(.2+R()*.25)}" stroke-width="${f((s?2:.7)+R()*1.1)}"/>`}
    const x=(.15+.7*R())*A;g+=`<path d="M0 ${f(i*t)}H${f(A)}M${f(x)} ${f(i*t)}v${f(t)}" stroke="#0e0806" stroke-opacity=".75" stroke-width="${s?2.5:1.4}"/>`}
  return up?`<g transform="translate(${f(w)} 0) rotate(90)">${g}</g>`:g}},
{id:'deco',name:'Deco',own:['#121315','#22242a'],svg(w,h,s){const u=s?56:46,c='#d9b25f',arcs=[1,.76,.52,.28],fan=(x,y)=>arcs.map(a=>`<path d="M${f(x-u/2*a)} ${y}a${f(u/2*a)} ${f(u/2*a)} 0 0 1 ${f(u*a)} 0"/>`).join('');
  return tile(w,h,u,u/2*2,`<g fill="none" stroke="${c}" stroke-opacity=".2" stroke-width="${s?2.6:1.1}">${fan(u/2,u/2)}${fan(0,u)}${fan(u,u)}</g>`)+quiet(w,h,'#121315',.8)+ring(w,h,s?14:12,c,s?5:2.5,'stroke-opacity=".8"')+ring(w,h,s?24:18,c,s?2:1,'stroke-opacity=".6"')}},
{id:'rug',name:'Rug',own:['#6e1c20','#872a2b'],svg(w,h,s){const m=Math.min(w,h),a=m*.035,b=m*(s?.13:.1),cr='#ecd9b0',x=w/2,y=h/2,q=(k,o)=>`<path d="M${f(x-w*k)} ${f(y)}Q${f(x-w*k*.35)} ${f(y-h*k*.35)} ${f(x)} ${f(y-h*k)}Q${f(x+w*k*.35)} ${f(y-h*k*.35)} ${f(x+w*k)} ${f(y)}Q${f(x+w*k*.35)} ${f(y+h*k*.35)} ${f(x)} ${f(y+h*k)}Q${f(x-w*k*.35)} ${f(y+h*k*.35)} ${f(x-w*k)} ${f(y)}z" ${o}/>`;
  return tile(w,h,38,38,`<path d="M19 9l5 10-5 10-5-10z" fill="${cr}" opacity=".09"/><path d="M0-5l3 5-3 5-3-5zM38-5l3 5-3 5-3-5zM0 33l3 5-3 5-3-5zM38 33l3 5-3 5-3-5z" fill="#1c2b4d" opacity=".55"/>`)
   +q(.36,`fill="#1c2b4d" fill-opacity=".34" stroke="${cr}" stroke-opacity=".16" stroke-width="1.5"`)
   +ring(w,h,a+b/2,'#1c2b4d',f(b))+ring(w,h,a+b/2,cr,f(b*.36),`stroke-opacity=".5" stroke-dasharray="${f(b*.36)} ${f(b*.5)}"`)+ring(w,h,a,cr,s?4:2,'stroke-opacity=".8"')+ring(w,h,a+b,cr,s?4:2,'stroke-opacity=".8"')}},
{id:'sky',name:'Night sky',own:['#141a3f','#232c61'],fun:true,svg(w,h,s){const R=dice(5),m=Math.min(w,h),z=m/330*(s?1.9:1);let g='';for(let i=0;i<(s?26:Math.min(190,w*h/1500));i++)g+=`<circle cx="${f(R()*w)}" cy="${f(R()*h)}" r="${f((s?1.6:.5)+R()*1.1)}" fill="#fff" opacity="${f(.25+R()*.6)}"/>`;
  g+=hollow(w,h,'#141a3f',.6);
  // the four suits as constellations
  const S=[[[0,-30],[22,-4],[16,14],[0,6],[-16,14],[-22,-4],[0,-30],[0,6],[0,30]],[[0,28],[-26,-2],[-20,-22],[0,-10],[20,-22],[26,-2],[0,28]],[[0,-30],[20,0],[0,30],[-20,0],[0,-30]],[[0,30],[0,2],[-22,8],[-20,-10],[-8,-10],[-10,-28],[10,-28],[8,-10],[20,-10],[22,8],[0,2]]];
  S.forEach((L,i)=>{const[x,y]=Object.values(fun.corners(w,h,s))[i];g+=`<g transform="translate(${f(x)} ${f(y)}) rotate(${[-14,12,10,-10][i]}) scale(${f(z*.8)})"><path d="M${L.map(p=>p.join(' ')).join('L')}" fill="none" stroke="#b9c6ff" stroke-opacity=".5" stroke-width="1"/>${L.map((p,n)=>`<circle cx="${p[0]}" cy="${p[1]}" r="${n%3?1.9:2.8}" fill="#fff"/>`).join('')}</g>`});return g}},
{id:'arcade',name:'Arcade',own:['#17122b','#261d45'],fun:true,svg:(w,h,s)=>{const c=['#ff4fa3','#33d6e0','#ffd23f','#8f6bff'],L=(d,k,t=5)=>`<path d="${d}" fill="none" stroke="${c[k]}" stroke-width="${t}" stroke-linecap="round" stroke-linejoin="round"/>`;
  return tile(w,h,150,150,'<g opacity=".72">'+L('M12 30q9-16 18 0t18 0t18 0',0)+L('M104 16l22 8-18 16z',1,4)+L('M20 84l10 14 10-14 10 14 10-14',2)+`<circle cx="92" cy="72" r="11" fill="none" stroke="${c[3]}" stroke-width="5"/>`+L('M120 82q16 8 0 17t0 18',0)+L('M66 124h16M74 116v16',1)+L('M22 126a12 12 0 0 1 24 0',3)+L('M106 134l20 5',2)+`<circle cx="60" cy="56" r="3.500" fill="${c[2]}"/><circle cx="134" cy="56" r="3.500" fill="${c[0]}"/><circle cx="6" cy="62" r="3.500" fill="${c[1]}"/><circle cx="96" cy="108" r="3.500" fill="${c[2]}"/></g>`)+hollow(w,h,'#17122b',.93)}},
];
return[...all,...merry(fun.CLOTHS)].map(c=>({...c,draw:(w,h,s,close)=>{tight=close;return c.svg(w,h,s,close)}}))})();

/* ---------- the rail, the room, the plates ---------- */
const RAILS=[{id:'black',name:'Original, black leather',c:'#202329',e:'#5a5f69'},{id:'brown',name:'Brown leather',c:'#4a2c1d',e:'#855a40'},{id:'tan',name:'Tan leather',c:'#7d5433',e:'#a37850'},{id:'wine',name:'Wine leather',c:'#4d101b',e:'#97404f'},{id:'walnut',name:'Walnut',c:'#5d3920',e:'#94643f',wood:1},...merry(fun.RAILS)];
const ROOMS=[['black','Black','#0b0c0e'],['grey','Gray','#1c1e22'],['navy','Navy','#0c1424'],['brown','Brown','#1a120d'],['teal','Deep green','#07201f'],['plum','Plum','#190f20']];
const PLATES=[['black','Black','#141518'],['grey','Gray','#2b2e34'],['navy','Navy','#14203a'],['brown','Brown','#2c1c13'],['wine','Wine','#35121a']];
/** The rail around a felt of w by h, T wide, as a drawing that starts T outside of it. Leather and wood are padded: lighter along the middle, with a dark seam at the cloth, so a dark rail is an edge on a dark cloth too. */
export function railOf(w, h, id = cfg.rail, T = 15) {
  const r = RAILS.find(x => x.id == id), W = w + 2 * T, H = h + 2 * T, g = (i, c, t, o = 1) => `<rect x="${i}" y="${i}" width="${W - 2 * i}" height="${H - 2 * i}" rx="${Math.min(W, H) / 2 - i}" fill="none" stroke="${c}" stroke-width="${t}" stroke-opacity="${o}"/>`;
  return `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true">${g(T / 2, r.c, T)}${r.wood ? [[.2, '#2c180b', .8, .5], [.36, '#8f6038', .6, .5], [.47, '#2c180b', 1.2, .4], [.63, '#2c180b', .6, .55], [.78, '#8f6038', .7, .45]].map(([k, c, t, o]) => g(T * k, c, t * T / 15, o)).join('') : ''}${r.draw ? '' : [.82, .62, .42, .22].map(t => g(T * .44, r.e, T * t, .13)).join('') + g(T * .96, '#000', T * .1, .6)}${r.draw?.((k, c, t, a = '') => `<rect x="${T * k}" y="${T * k}" width="${W - 2 * T * k}" height="${H - 2 * T * k}" rx="${Math.min(W, H) / 2 - T * k}" fill="none" stroke="${c}" stroke-width="${t}" ${a}/>`, T, W, H) || ''}${g(.5, r.e, 1)}</svg>`;
}

/* ---------- the settings, kept in this browser ---------- */
const KEY = 'poker-table';
export const cfg = {cloth: 'classic', felt: 'orig', rail: 'black', room: 'black', pat: 'classic', back: 'orig', face: 'modern', chips: 'lodge', plate: 'black', moving: false, deck: '4', unit: 'chips', vol: .8, mute: false, talk: true, moods: true, throws: true, runs: 'ask',
  bets: null, odds: 'ev', left: false, notify: false, outs: false, peel: 'ask', usage: true};
let saved = {}; try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { /* storage blocked: use the defaults */ }
if (!saved.cloth) { if (saved.felt == 'green') saved.felt = 'orig'; if (saved.back == 'red') saved.back = 'orig'; } // from before every design took colours
Object.assign(cfg, saved);
export let FACES = [];
const pairs = (list) => list.map(({id, name}) => [id, name]);
export const FUN = {cloth: CLOTHS, rail: RAILS, pat: BACKS, chips: fun.CHIPS.map(([id]) => ({id, fun: true}))}; // which of them belong to Fun: isFun
export const isFun = (k, v) => !!FUN[k]?.some(x => x.id == v && x.fun);
/** Every choice as [value, name]. The first colour is the design's own. */
export const CHOICES = {
  cloth: pairs(CLOTHS), felt: [['orig', 'Original'], ['green', 'Green'], ['ink', 'Blue'], ['wine', 'Wine'], ['plum', 'Purple'], ['slate', 'Slate']],
  pat: pairs(BACKS), back: [['orig', 'Original'], ['red', 'Red'], ['ink', 'Blue'], ['moss', 'Green'], ['plum', 'Purple'], ['gold', 'Gold'], ['night', 'Black']],
  rail: pairs(RAILS), room: ROOMS.map(r => r.slice(0, 2)), chips: [['lodge', 'Original'], ['clay', 'Clay'], ['block', 'Blocks'], ['plain', 'Plain'], ...fun.CHIPS], plate: PLATES.map(r => r.slice(0, 2)),
  face: [], deck: [['4', 'Four'], ['2', 'Two']], unit: [['chips', 'Chips'], ['bb', 'Big blinds']],
};
// designs that are gone, and the nearest that is there
const GONE = {pat: {weave: 'scroll', rays: 'classic', pinline: 'dot'}, cloth: {cardroom: 'twotone', suited: 'classic'}};
for (const k in CHOICES) if (k != 'face' && !CHOICES[k].some(([v]) => v == cfg[k])) cfg[k] = GONE[k]?.[cfg[k]] || CHOICES[k][0][0];

const colour = (L, k = 'room', v = cfg[k]) => L.find(r => r[0] == v)[2];
const heard = new Set();
/** f(name of the setting) after every change. Returns how to stop listening. */
export const onLook = f => { heard.add(f); return () => heard.delete(f); };
function tell(k) {
  const root = document.documentElement, {felt, hi, mid} = clothOf(10, 10, cfg.cloth, true);
  root.dataset.deck = cfg.deck; root.style.setProperty('--felt', felt); root.style.setProperty('--felt-hi', hi); root.style.setProperty('--felt-mid', mid);
  root.style.setProperty('--room', colour(ROOMS)); root.style.setProperty('--plate', colour(PLATES, 'plate')); root.dataset.chips = cfg.chips;
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', colour(ROOMS));
  setSound(cfg.vol, cfg.mute);
  for (const f of heard) f(k);
}
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(cfg)); } catch { /* storage blocked */ } };
export function setLook(k, v) {
  cfg[k] = v; if (k == 'vol') cfg.mute = false;
  keep(); tell(k);
}

/* ---------- whole sets ---------- */
/** The parts that belong to a set. Suit colours, amounts and sound are nobody's taste but yours: no set touches them. */
export const PARTS = ['cloth', 'felt', 'rail', 'room', 'pat', 'back', 'face', 'chips', 'plate'];
const set = (id, name, ...v) => ({id, name, look: Object.fromEntries(PARTS.map((k, i) => [k, v[i]]))});
const joke = (...v) => ({...set(...v), fun: true});
export const SETS = [
  set('house', 'House', 'classic', 'orig', 'black', 'black', 'classic', 'orig', 'modern', 'lodge', 'black'),
  set('club', 'Members\u2019 club', 'racetrack', 'orig', 'brown', 'brown', 'banknote', 'moss', 'jumbo', 'clay', 'brown'),
  set('stream', 'High stakes', 'club', 'orig', 'black', 'black', 'foil', 'orig', 'jumbo', 'block', 'black'),
  set('kitchen', 'Kitchen table', 'wood', 'orig', 'walnut', 'brown', 'argyle', 'ink', 'modern', 'plain', 'brown'),
  set('velvet', 'Velvet', 'twotone', 'orig', 'wine', 'black', 'trellis', 'night', 'modern', 'block', 'wine'),
  // Fun
  joke('doodle', 'Masterpiece', 'doodle', 'orig', 'pen', 'grey', 'scribble', 'orig', 'scrawl', 'pen', 'black'),
  joke('box', 'Budget cuts', 'box', 'orig', 'tape', 'brown', 'carton', 'orig', 'modern', 'cap', 'brown'),
  joke('pond', 'Koi pond', 'pond', 'orig', 'bamboo', 'teal', 'koi', 'orig', 'modern', 'clay', 'black'),
  joke('train', 'Toy train', 'train', 'orig', 'track', 'brown', 'engine', 'orig', 'modern', 'plain', 'brown'),
  joke('dragon', 'Dragon\u2019s hoard', 'dragon', 'orig', 'scales', 'black', 'eye', 'orig', 'modern', 'block', 'black'),
  joke('ramen', 'Ramen', 'ramen', 'orig', 'bowl', 'black', 'swirls', 'orig', 'modern', 'cake', 'black'),
  joke('picnic', 'Picnic', 'picnic', 'orig', 'grass', 'black', 'ants', 'orig', 'modern', 'cap', 'black'),
  joke('ice', 'Frozen lake', 'ice', 'orig', 'snow', 'navy', 'jumper', 'orig', 'modern', 'button', 'navy'),
  joke('cats', 'Cats', 'cats', 'orig', 'cushion', 'plum', 'cat', 'orig', 'modern', 'button', 'black'),
  joke('crop', 'Crop circles', 'crop', 'orig', 'fence', 'black', 'abduct', 'orig', 'modern', 'plain', 'black'),
  joke('sky', 'Night sky', 'sky', 'orig', 'orbit', 'navy', 'sun', 'orig', 'modern', 'plain', 'navy'),
  joke('arcade', 'Arcade', 'arcade', 'orig', 'neon', 'plum', 'pixel', 'orig', 'solid', 'block', 'black'),
];
/** Several parts at once. Returns what was there before. */
export function setLooks(look) {
  const was = Object.fromEntries(PARTS.map(k => [k, cfg[k]])), changed = Object.keys(look).filter(k => cfg[k] != look[k]);
  Object.assign(cfg, look); keep(); for (const k of changed) tell(k); return was;
}
/** What everybody starts with, part by part: the way back from any other choice. */
export const ORIGINAL = {...SETS[0].look, deck: '4'};
export const isSet = s => PARTS.every(k => cfg[k] == s.look[k]);
/** Any table with any cards, out of one family. The faces stay: they are for reading. */
export function surprise(merry) {
  const any = k => { if (merry && (k == 'felt' || k == 'back')) return 'orig'; const L = CHOICES[k].filter(([v]) => v != 'orig' && (!FUN[k] || isFun(k, v) == merry)); return L[Math.floor(Math.random() * L.length)][0]; };
  return Object.fromEntries(PARTS.filter(k => k != 'face').map(k => [k, any(k)]));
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
export function backOf(id = cfg.pat, small = false, ink = cfg.back) {
  const b = BACKS.find(b => b.id == id), to = BACKDYE[ink];
  return b.own ? dye(b.svg('', '#ffffff', small), MAIN[id], to) : b.svg(to || BACKDYE.red, '#fff', small);
}
/** {svg, felt, hi, mid, own}: the drawing for a felt of w by h, the two colours under it, and the colour in the middle, behind the words. close: words stand close to the edge. */
export function clothOf(w, h, id = cfg.cloth, small = false, colour = cfg.felt, close = false) {
  const c = CLOTHS.find(c => c.id == id), to = FELTDYE[colour], from = c.own?.[0] || FELTDYE.green, d = t => dye(t, from, to);
  return {svg: `<svg viewBox="0 0 ${w} ${h}" aria-hidden="true">${d(c.draw(w, h, small, close))}</svg>`, felt: d(from), hi: d(c.own?.[1] || '#13684a'), mid: d(c.own?.[2] || from), own: !!c.own};
}
/** What lies on a table besides its drawing: [{svg, size, x, y, a}] */
export const restOf = (w, h, id = cfg.cloth) => CLOTHS.find(c => c.id == id).rest?.(w, h) || [];
/** The same as one still drawing, T around the felt like the rail. */
export function stillOf(w, h, id = cfg.cloth, T = 15) {
  const all = restOf(w, h, id), n = v => v.toFixed(1);
  return all.length ? `<svg viewBox="${-T} ${-T} ${w + 2 * T} ${h + 2 * T}" aria-hidden="true">${all.map(({svg, size: z, x, y, a}) => `<g transform="translate(${n(x)} ${n(y)}) rotate(${n(a)})">${svg.replace('<svg ', `<svg x="${n(-z / 2)}" y="${n(-z / 2)}" width="${n(z)}" height="${n(z)}" `)}</g>`).join('')}</svg>` : '';
}
/** Can this table move, and may it here? Off until somebody turns it on; the system's wish for less motion goes before that. */
export const canMove = id => !!CLOTHS.find(c => c.id == id).moves, calm = matchMedia('(prefers-reduced-motion:reduce)');
export const moving = () => cfg.moving === true && !calm.matches && canMove(cfg.cloth);
calm.addEventListener('change', () => tell('moving'));
/** The colour of a swatch, or '' for Original when the design has no colours of its own. */
export const swatch = (k, v) => k == 'room' ? colour(ROOMS, k, v) : k == 'plate' ? colour(PLATES, k, v) : k == 'felt' ? v == 'orig' ? cloth().own?.[0] || '' : FELTDYE[v] : v == 'orig' ? back().own ? MAIN[cfg.pat] : '' : BACKDYE[v];
