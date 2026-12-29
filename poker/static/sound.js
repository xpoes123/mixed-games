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
  load(); loadMoods();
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

/* ---------- emotes: one at a time, quieter the more there are, and never together with "your turn" ---------- */
const QUIET = 20000, CLEAR = 700; // this long without one and it is as loud as ever; and this far after "your turn"
const HEARD = .002, LATE = .4; // a sound begins where it first gets this loud (design/sounds/moods.py); one that would miss more than this part of it is left out
let moodBuf = {}, moods = null, now = null, heard = [], turnAt = -1e9;
/** All decoded before the first is needed: with the first gesture. */
function loadMoods() {
  return moods ||= import('./moodclips.js').then(({CLIPS}) => Promise.all(Object.entries(CLIPS).map(async ([k, L]) => {
    moodBuf[k] = await Promise.all(L.map(async b => {
      const buffer = await ac.decodeAudioData(Uint8Array.from(atob(b), c => c.charCodeAt(0)).buffer);
      return {buffer, lead: Math.max(0, buffer.getChannelData(0).findIndex(v => Math.abs(v) > HEARD)) / buffer.sampleRate}; // every decoder puts another silence before an mp3
    }));
  }))).catch(() => { moods = null; }); // without them emotes are silent, and the next one asks again
}
function hush() {
  if (now?.v) { now.v.gain.cancelScheduledValues(0); now.v.gain.setTargetAtTime(0, ac.currentTime, .015); now.s.stop(ac.currentTime + .1); }
  now = null;
}
/** The sound of an emote that has come up, to begin at `at` on the clock of its movement (performance.now). While another one sounds, or right after "your turn", there is none. */
export async function mood(id, x, at) {
  if (now || document.hidden || muted || ac?.state != 'running') return;
  const mine = now = {};
  await loadMoods();
  if (now !== mine) return;
  const L = moodBuf[id], b = L?.[Math.floor(Math.random() * L.length)], wait = (at - performance.now()) / 1000 - Math.min(.3, ac.outputLatency || ac.baseLatency || 0);
  if (!b || at - turnAt < CLEAR || wait < -LATE * b.buffer.duration) return now = null;
  heard = heard.filter(t => at - t < QUIET);
  const s = mine.s = ac.createBufferSource(), v = mine.v = ac.createGain(), p = ac.createStereoPanner(), vol = Math.max(.2, .72 ** heard.length);
  s.buffer = b.buffer; s.playbackRate.value = .985 + Math.random() * .03; v.gain.value = vol; p.pan.value = Math.max(-.5, Math.min(.5, x - .5)); // hardly another speed: the movement keeps time with it
  s.connect(v).connect(p).connect(master); s.start(ac.currentTime + Math.max(0, wait), b.lead + Math.max(0, -wait));
  s.onended = () => { if (now === mine) now = null; };
  heard.push(at); window.played?.push(`mood ${id} ${vol.toFixed(2)} ${Math.round(Math.max(0, -wait) * 1000)}`);
}
const turnComes = () => { turnAt = performance.now(); hush(); };

// x is where on the table it happens, 0 left to 1 right.
export const snd = {
  flip(x) { clip('turn', {x}); },
  fold(x, vol = 1) { clip('muck', {vol, x, at: .2 / PACE}); },
  knock(x, vol = 1) { clip('knock', {vol, x}); },
  call(x, vol = 1) { clip('call', {vol, x, at: LAND}); },
  bet(x, big) { clip(big ? 'big' : 'bet', {x, at: LAND}); },
  allin(x) { clip('allin', {x}); },
  turn() { turnComes(); clip('turnnote', {away: true}); },
  asks() { for (const at of [0, .16, .32]) clip('knock', {vol: 1.1, at, away: true}); }, // somebody at the door: a seat or chips to approve
  game() { clip('turnnote', {vol: .4, rate: .75}); }, // another game than the hand before: like your turn, but lower and softer
  late() { turnComes(); clip('alert', {away: true}); },
  tick(n) { clip('tick', {vol: .6 + n * .12, away: true}); },
};
