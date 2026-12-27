// Card backs: our own drawings (docs/research/card-backs.md). svg(ink, line, small): small ones get fewer, thicker lines. `own`: has its own colours.
export const BACKS=(()=>{
let uid=0;
const f=n=>+n.toFixed(1);
// a card in its own coordinates, 0..100 by 0..140, cut to the rounded shape
const full=(bg,g,edge='#000',o=.35)=>{const k='bk'+(++uid);return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140"><clipPath id="${k}"><rect width="100" height="140" rx="8.5"/></clipPath><g clip-path="url(#${k})"><rect width="100" height="140" fill="${bg}"/>${g}<rect x=".6" y=".6" width="98.8" height="138.8" rx="8" fill="none" stroke="${edge}" stroke-opacity="${o}" stroke-width="1.2"/></g></svg>`};
const P=(d,c,a='')=>`<path d="${d}" fill="${c}" ${a}/>`;
const L=(d,c,w,a='')=>`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" ${a}/>`;
const C=(x,y,r,c,a='')=>`<circle cx="${f(x)}" cy="${f(y)}" r="${f(r)}" fill="${c}" ${a}/>`;
const pol=(x,y,r,t)=>`${f(x+r*Math.cos(t))} ${f(y+r*Math.sin(t))}`;
const star=(x,y,r,q=.3)=>{let d='';for(let i=0;i<8;i++)d+=(i?'L':'M')+pol(x,y,i%2?r*q:r,i*Math.PI/4-Math.PI/2);return d+'z'};
// pixel rows: one letter per cell
const pix=(rows,x,y,u,pal)=>{const by={};rows.forEach((r,j)=>{for(let i=0;i<r.length;){const c=r[i];let n=1;while(r[i+n]==c)n++;if(pal[c])by[c]=(by[c]||'')+`M${f(x+i*u)} ${f(y+j*u)}h${f(n*u)}v${f(u)}h${f(-n*u)}z`;i+=n}});return Object.entries(by).map(([c,d])=>P(d,pal[c],'shape-rendering="crispEdges"')).join('')};
// the classic: origin in the middle, white border, one ink
const card=(m,l,i,g,fr='')=>{const k='bk'+(++uid);return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140"><clipPath id="${k}"><rect x="${-44+i}" y="${-64+i}" width="${88-2*i}" height="${128-2*i}" rx="${i?1:3}"/></clipPath><rect width="100" height="140" rx="8.5" fill="#fff"/><g transform="translate(50 70)" fill="none" stroke="${l}"><rect x="-44" y="-64" width="88" height="128" rx="3" fill="${m}" stroke="none"/><g clip-path="url(#${k})">${g}</g>${fr}</g></svg>`};
const rect=(i,w,r=1.5)=>`<rect x="${-44+i}" y="${-64+i}" width="${88-2*i}" height="${128-2*i}" rx="${r}" stroke-width="${w}"/>`;
const lattice=(w,h)=>{let d='';
  const n=Math.ceil((44+64*w/h)/w)+1;for(let i=-n;i<=n;i++){const c=(i+.5)*w,s=64*w/h;d+=`M${f(c-s)}-64L${f(c+s)} 64M${f(c+s)}-64L${f(c-s)} 64`}return d};
const petals=(n,r0,r1,w,off=0,cx=0,cy=0)=>{let d='';for(let i=0;i<n;i++){const t=(i+off)*2*Math.PI/n,c=Math.cos(t),s=Math.sin(t),q=r0+(r1-r0)*.62,pt=(r,o)=>`${f(cx+r*c-o*s)} ${f(cy+r*s+o*c)}`;
  d+=`M${pt(r0,0)}Q${pt(q,w)} ${pt(r1,0)}Q${pt(q,-w)} ${pt(r0,0)}`}return d.replace(/ -/g,'-')};
const circ=(r,w,x=0,y=0,fill='')=>`<circle cx="${f(x)}" cy="${f(y)}" r="${f(r)}" stroke-width="${w}"${fill?` fill="${fill}"`:''}/>`;
const frame=s=>rect(s?3:2.8,s?1.7:.9);
const Q=(d,a)=>`<path d="${d}" ${a}/>`;
return[
{id:'cat',name:'Cat',own:true,svg:(m,l,s)=>{const k='#221f2b',y='#ffc53a',p='#ff8fa3';let cards='';for(const a of[-27,-9,9,27])cards+=`<rect x="42" y="88" width="16" height="25" rx="2.5" fill="#fff" stroke="${k}" stroke-width="1.6" transform="rotate(${a} 50 128)"/>`;
  return full(y,P('M14 142C10 102 24 80 50 80S90 102 86 142z',k)+`<g transform="translate(0 -5)">`+P('M16 50L13 11C13 7 17 6 20 9L40 26C46 24 54 24 60 26L80 9C83 6 87 7 87 11L84 50C88 78 70 90 50 90S12 78 16 50z',k)+P('M20 19L22 38L34 28zM80 19L78 38L66 28z',p)
  +`<ellipse cx="34" cy="50" rx="12.5" ry="11" fill="#fff"/><ellipse cx="66" cy="50" rx="12.5" ry="11" fill="#fff"/>`+C(40.5,51,s?6.5:6,k)+C(72.5,51,s?6.5:6,k)+P('M20 36H48V47H20zM52 36H80V47H52z',k)+P('M45 65H55L50 71z',p)+L('M50 71V74M50 74C47 79 42 79 40 76M50 74C53 79 58 79 60 76',p,1.8,'stroke-linecap="round"')
  +(s?'':L('M24 68L4 64M24 73L5 76M76 68L96 64M76 73L95 76','#fff',1.1,'stroke-linecap="round"'))+'</g>'+cards+`<ellipse cx="35" cy="123" rx="10" ry="8" fill="${k}" stroke="${y}" stroke-width="1.5"/><ellipse cx="65" cy="123" rx="10" ry="8" fill="${k}" stroke="${y}" stroke-width="1.5"/>`+L('M32 125V129M38 125V129M62 125V129M68 125V129',y,1.3))}},
{id:'classic',name:'Classic',own:false,svg:(m,l,s)=>card(m,l,s?5.6:4.8,Q(s?lattice(14.67,14.67):lattice(7.2,7.2),`stroke-width="${s?1.25:.75}"`)+circ(s?35:36.5,s?2:1.3,0,0,m)+(s?'':circ(34.3,.6))+Q(petals(s?18:32,s?13:14.5,s?31:32.5,s?4:2.9),`fill="${l}" stroke="none"`)+circ(s?10:12,s?1.6:.8)+Q(petals(8,1,s?7:10,s?3:2.8),`fill="${l}" stroke="none"`),frame(s))},
{id:'wave',name:'Wave',own:true,svg:(m,l,s)=>{const w='#fbf6ea',n='#1d3b66',b='#3f78a8';let fo='';const pts=[[-2,31,8],[9,23,8],[20,17,8],[32,14,8],[44,16,8],[54,22,8],[62,31,7],[66,41,6],[64,50,5],[60,56,3.5]];for(const p of pts)fo+=C(p[0],p[1],p[2],w);for(const p of[[52,33,5],[57,41,4.5],[46,29,4.5],[70,53,2],[60,64,1.8],[73,44,1.5]])fo+=C(p[0],p[1],p[2],w);
  return full('#f2dcb3',C(76,24,15,'#d63e2c')+P('M-2 32C14 10 48 8 62 32C66 42 64 50 60 55C58 45 48 38 39 44C27 54 32 82 56 96C72 105 88 101 102 92V142H-2z',n)+fo+L('M4 44C16 28 30 25 42 30M4 60C12 44 22 36 34 36M8 80C10 62 18 50 27 46M20 96C16 82 17 70 22 62',b,s?4:3,'stroke-linecap="round"')
  +P('M-2 112C10 98 24 98 34 108C46 119 58 119 68 110C80 100 92 101 102 108V142H-2z',b)+L('M-2 112C10 98 24 98 34 108C46 119 58 119 68 110C80 100 92 101 102 108',w,5)+P('M-2 128C12 120 24 121 34 127C48 135 62 134 74 126C84 120 94 121 102 125V142H-2z',n)+L('M-2 128C12 120 24 121 34 127C48 135 62 134 74 126C84 120 94 121 102 125',w,3))}},
{id:'dot',name:'Dot',own:false,svg:(m,l,s)=>full(m,C(17,17,s?6:4.5,l)+C(83,123,s?6:4.5,l),l,.28)},
{id:'seventies',name:'Seventies',own:true,svg:()=>{let g='';['#5b2c1d','#c33f27','#e97b2b','#f3b53a','#2f7f79'].forEach((c,i)=>{const r=44-9*i,q=52-r;g+=L(`M${50-r} -2V44A${r} ${r} 0 0 0 50 ${44+r}A${q} ${q} 0 0 1 ${50+q} 96V142`,c,9.3)});return full('#f6e6c4',g)}},
{id:'sun',name:'Sun and moon',own:true,svg:(m,l,s)=>{const k='bg'+(++uid),g=`url(#${k})`,d='#120f16';let r='';const n=s?12:28,y=s?36:39;for(let i=0;i<n;i++){const t=i*2*Math.PI/n-Math.PI/2,w=s?.24:.1,R=s?33:i%2?25:31;r+=`M${pol(50,y,s?17:16,t-w)}L${pol(50,y,R,t)}L${pol(50,y,s?17:16,t+w)}z`}
  const mo=(x,r,q)=>P(`M${x} ${88-r}A${r} ${r} 0 1 ${q} ${x} ${88+r}A${f(r*1.35)} ${f(r*1.35)} 0 0 ${1-q} ${x} ${88-r}z`,g);
  return full(d,`<defs><linearGradient id="${k}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="100" y2="140"><stop offset="0" stop-color="#fbe9ae"/><stop offset=".3" stop-color="#dba648"/><stop offset=".6" stop-color="#f6dd95"/><stop offset="1" stop-color="#b17c2e"/></linearGradient></defs>`+`<rect x="${s?2.5:4.5}" y="${s?2.5:4.5}" width="${s?95:91}" height="${s?135:131}" rx="${s?6.5:5}" fill="none" stroke="${g}" stroke-width="${s?4:1.6}"/>`+(s?'':`<rect x="7.5" y="7.5" width="85" height="125" rx="3" fill="none" stroke="${g}" stroke-width=".6"/>`)
  +P(r,g)+C(50,y,s?14:13.5,g)+(s?C(50,y,5,d):C(50,y,10.5,d)+C(50,y,8.5,g)+P('M40 39Q50 30 60 39Q50 48 40 39z',d)+C(50,39,3.6,g))+mo(30,8,0)+mo(70,8,1)+C(50,88,9,g)
  +P(star(50,112,9)+star(26,112,5)+star(74,112,5)+star(17,22,5)+star(83,22,5),g),'#fbe9ae',s?0:.25)}},
{id:'pixel',name:'Pixel',own:true,svg:(m,l,s)=>{const u=5,H=['.kk.kk.','krrkrrk','krwrrrk','krrrrrk','.krrrk.','..krk..','...k...'],pal={k:'#120c2e',r:'#ff3d6e',w:'#fff',e:'#4b3a8f'},E=H.map(r=>r.replace(/[rw]/g,'e'));let g='';
  g+=pix(H,4,10,4,pal)+pix(H,36,10,4,pal)+pix(E,68,10,4,pal);
  g+=pix(['..kkkkkkkkkk..','.kbbbbbbbbbbk.','kbbyyyyyyyybbk','kbbbbbbbbbbbbk','kkkkkyyyykkkkk','kbbbbykkybbbbk','kbbbbyyyybbbbk','kbbbbbbbbbbbbk','kbbbbbbbbbbbbk','kkkkkkkkkkkkkk'],15,82,5,{k:'#120c2e',b:'#b8622e',y:'#ffd23f'})+pix(['..c..','.ccc.','ccwcc','.ccc.','..c..'],40,52,4,{c:'#3df0d0',w:'#fff'});
  return full('#2d2069',P('M0 120H100V140H0z','#3c8f4d')+P('M0 120H100V125H0z','#7bdc5c')+g)}},
{id:'garden',name:'Garden',own:true,svg:(m,l,s)=>{const v=s?2.6:1.5,lf=(x,y,a,z,c,w)=>`<g transform="translate(${x} ${y}) rotate(${a}) scale(${z})"><path d="M0 0C-17-12-16-38 0-56C16-38 17-12 0 0z" fill="${c}"/><path d="M0 2V-46M0-10L-9-20M0-10L9-20M0-22L-9-32M0-22L9-32${s?'':'M0-34L-6-41M0-34L6-41'}" stroke="${w}" stroke-width="${v}" fill="none"/></g>`,A='#2b6349',B='#79ab8c',a='#8fc0a0',b='#eaf2e4';
  const fl=(x,y,r,c,n)=>{let o='';for(let i=0;i<n;i++)o+=`<ellipse cy="${-r}" rx="${f(r*3.3/n)}" ry="${r}" fill="${c}" transform="translate(${x} ${y}) rotate(${i*360/n})"/>`;return o+C(x,y,r*.5,'#f6c453')};const k='bl'+(++uid);
  return full('#f8ddd3',`<g id="${k}">${lf(-4,86,24,1.05,B,b)+lf(-8,58,44,1.1,A,a)+lf(36,-12,172,1.1,B,b)+lf(67,-10,190,1.15,A,a)+lf(108,40,-58,1.05,B,b)+lf(106,66,-40,1,A,a)+fl(17,17,s?11:10,'#e0664f',6)+fl(84,s?19:21,s?8:7,'#fff',7)}</g><use href="#${k}" transform="rotate(180 50 70)"/>`+fl(50,70,s?9:9,'#e0664f',6))}},
];
})();
