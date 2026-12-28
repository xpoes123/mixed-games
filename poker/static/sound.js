// Table sounds: studio recordings, layered and balanced by design/sounds/mix.py, several takes each,
// placed where they happen on the table. The rule: a sound means "look here". Folds, checks and calls by
// others are quiet; dealing, collecting the pot and tapping the interface make no sound.
const PACE = 1.4 ** .6; // the same pace the table moves at
const LAND = .147 / PACE; // seconds from leaving a hand to touching the felt, measured

let ac, master, volume = .8, muted = false, loaded = false, tries = 0;
const buf = {}, last = {};
const gain = () => muted ? 0 : volume * 1.3;

export function setSound(vol, mute) {
  volume = vol; muted = mute;
  if (master) master.gain.value = gain();
}

// Browsers only allow sound after a gesture, so everything loads on the first one.
function wake() {
  if (ac) { if (ac.state != 'running') ac.resume(); return load(); }
  ac = new AudioContext({latencyHint: 'interactive'});
  master = ac.createGain(); master.gain.value = gain(); master.connect(ac.destination);
  load();
}
// Without the recordings there is no sound, and the next gesture asks for them again: under a new name, because a browser may
// remember that a module failed.
async function load() {
  if (loaded) return;
  loaded = true;
  try {
    const {CLIPS} = await import(tries++ ? `./clips.js?${tries}` : './clips.js');
    for (const k in CLIPS) {
      buf[k] = CLIPS[k].map(() => null);
      CLIPS[k].forEach((b, i) => ac.decodeAudioData(Uint8Array.from(atob(b), c => c.charCodeAt(0)).buffer).then(d => buf[k][i] = d, () => {}));
    }
  } catch { loaded = false; }
}
addEventListener('pointerdown', wake, true);
addEventListener('keydown', wake, true);

// away: also plays while the tab is in the background
function clip(k, {vol = 1, x = null, at = 0, away = false, rate = 0} = {}) {
  if (document.hidden && !away) return;
  window.played?.push(k);
  const L = buf[k];
  if (!ac || ac.state != 'running' || !L) return;
  let i = Math.floor(Math.random() * L.length);
  if (L.length > 1 && i == last[k]) i = (i + 1) % L.length; // never the same take twice running
  last[k] = i;
  if (!L[i]) return;
  const s = ac.createBufferSource(), v = ac.createGain(), p = ac.createStereoPanner(), f = ac.createBiquadFilter(), hard = Math.random();
  s.buffer = L[i]; s.playbackRate.value = rate || (k == 'turnnote' || k == 'alert' ? 1 : .95 + Math.random() * .1); // notes stay in tune
  v.gain.value = vol * (.78 + hard * .27); // each landing is a bit harder or softer: louder and brighter together
  f.type = 'lowpass'; f.Q.value = .3; f.frequency.value = 6500 + hard * 9500;
  p.pan.value = x == null ? 0 : Math.max(-.6, Math.min(.6, (x - .5) * 1.1));
  s.connect(f).connect(v).connect(p).connect(master); s.start(ac.currentTime + at);
}

// x is where on the table it happens, 0 left to 1 right.
export const snd = {
  flip(x) { clip('turn', {x}); },
  fold(x, vol = 1) { clip('muck', {vol, x, at: .2 / PACE}); },
  knock(x, vol = 1) { clip('knock', {vol, x}); },
  call(x, vol = 1) { clip('call', {vol, x, at: LAND}); },
  bet(x, big) { clip(big ? 'big' : 'bet', {x, at: LAND}); },
  allin(x) { clip('allin', {x}); },
  turn() { clip('turnnote', {away: true}); },
  asks() { for (const at of [0, .16, .32]) clip('knock', {vol: 1.1, at, away: true}); }, // somebody at the door: a seat or chips to approve
  game() { clip('turnnote', {vol: .4, rate: .75}); }, // another game than the hand before: like your turn, but lower and softer
  late() { clip('alert', {away: true}); },
  tick(n) { clip('tick', {vol: .6 + n * .12, away: true}); },
};
