"""The toggles of the picker (static/mix.js): every game is reached by them, no press leads to what does not go together, and what is kept in the browser is checked."""
import json
import subprocess
from pathlib import Path

import pytest

from poker.games import FAMILY, READY, game

STATIC = Path(__file__).parent.parent / "poker/static"


def node(code: str):
    head = f"""const kept={{}};globalThis.localStorage={{getItem:k=>kept[k]??null,setItem:(k,v)=>{{kept[k]=v}}}};
      const M=await import({json.dumps(str(STATIC / "mix.js"))}),R=await import({json.dumps(str(STATIC / "recipes.js"))}),G=await import({json.dumps(str(STATIC / "games.js"))}),out=x=>console.log(JSON.stringify(x));"""
    run = subprocess.run(["node", "--input-type=module", "-e", head + code], capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr[-800:]
    return json.loads(run.stdout)


WALK = """const T=[...Object.keys(R.MIX.cards).map(x=>['cards',x]),...['row','nine','sixteen','dice'].map(x=>['board',x]),['two','two'],...Object.keys(R.MIX.steps).map(x=>['steps',x]),...Object.keys(R.MIX.parts).map(x=>['parts',x]),['limit','no'],['limit','pot']];
  const id=r=>R.keyOf(r)+(r.double?'+':''),seen=new Map(),q=[R.recipeOf('nlhe')],bad=[];seen.set(id(q[0]),0);
  while(q.length){const r=q.shift();for(const t of T){const n=M.press(r,...t,%d);if(!n.recipe){if(!n.why)bad.push([id(r),t]);continue}const x=n.recipe,k=id(x);if(seen.has(k))continue;
    seen.set(k,seen.get(id(r))+1);q.push(x);const f=M.factsOf(x);
    if(R.against(x)||M.tooMany(x,%d)||R.keyOf(R.recipeOf(R.keyOf(x))||{cards:'holdem',board:'row',steps:[],parts:[]})!==R.keyOf(x)||/undefined|NaN/.test(M.sentenceOf(x))||f.parts.some(p=>!G.PARTS[p])||f.steps.split(' ').some(s=>!G.STEPS[s]))bad.push(k)}}"""


def test_every_mix_is_reached_and_none_that_does_not_go():
    seen, named, total, bad = node(WALK % (2, 2) + """const plain=[...seen.keys()].filter(k=>!k.endsWith('+'));let n=0;
      const sub=L=>L.reduce((a,x)=>a.concat(a.map(s=>[...s,x])),[[]]);
      for(const cards in R.MIX.cards)for(const board in R.MIX.board)for(const steps of sub(Object.keys(R.MIX.steps)))for(const parts of sub(Object.keys(R.MIX.parts).filter(p=>p!='omaha'&&p!='holdem')))for(const limit in R.MIX.limit)if(!steps.includes('team')&&!R.against(R.recipe({cards,board,steps,parts,limit})))n++;
      out([plain.length,Object.keys(R.MIX.named).filter(g=>seen.has(g)).length,[n,Object.keys(R.MIX.named).length-1],bad])""")
    assert bad == [] and [seen, named] == total  # but for the teams, which two players do not get


@pytest.mark.parametrize("players", [4, 6])
def test_no_press_leads_to_a_mix_that_has_too_few_cards_for_who_is_here(players):
    assert node(WALK % (players, players) + "out([bad,seen.has('teamplo')])") == [[], True]


def test_what_is_pressed_stays_when_the_cards_change_and_two_boards_are_the_tables_option():
    got = node("""const p=(id,...t)=>{let r=R.recipeOf(id);for(const [g,x] of t){const n=M.press(r,g,x);if(n.why)return n.why;r=n.recipe}return M.orderOf(r)};
      out([p('drawmabacc',['cards','sohe5']),p('drawmabacc',['cards','omaha4']),p('plo',['two','two']),p('plo',['two','two'],['cards','omaha5']),p('plo',['two','two'],['two','two']),p('tictac',['two','two'],['board','row']),p('plo',['parts','bacc']),p('tesseract',['two','two'])])""")
    assert got[0]["game"] == "sodrawbacc" and got[2:5] == [{"game": "plo", "double": True}, {"game": "plo5", "double": True}, {"game": "plo", "double": False}]
    assert got[1]["game"] == "o4-draw" and got[5] == {"game": "plo", "double": True} and "Omaha" in got[6] and "second board" in got[7]


def test_own_games_are_kept_by_their_key_and_junk_in_the_browser_is_left_out():
    got = node("""const r=R.recipeOf('o5-draw-bid-bacc-few');M.saveOwn('  Friday special that is much too long  ',r);M.saveOwn('Friday',r);const one=M.ownGames().map(x=>[x.name,R.keyOf(x.recipe)]),raw=JSON.parse(kept['poker.own']);
      kept['poker.own']=JSON.stringify([{name:'x',key:'o5-nope'},{name:7,key:'plo'},null,{name:'<b>y</b>',key:'o5-draw'}]);const two=M.ownGames().map(x=>x.name);kept['poker.own']='{';const three=M.ownGames();M.saveOwn('a',r);M.dropOwn(r);out([one,raw,two,three,M.ownGames()])""")
    assert got == [[["Friday", "o5-draw-bid-bacc-few"]], [{"name": "Friday", "key": "o5-draw-bid-bacc-few"}], ["<b>y</b>"], [], []]


def test_the_ready_lists_hold_games_that_exist_and_can_be_dealt_to_who_is_here():
    code = f"""
        const any = new Proxy(function () {{}}, {{ get: (t, k) => (k === Symbol.toPrimitive ? () => "" : k === Symbol.iterator ? function* () {{}} : any), set: () => true, apply: () => any, construct: () => any }});
        for (const k of ["document", "window", "matchMedia", "addEventListener"]) globalThis[k] ??= any;
        kept["poker.lists"] = JSON.stringify([{{ name: "Ours", games: ["plo", "no-such-game", "nlhe"] }}, {{ name: "Gone", games: ["no-such-game"] }}, 7]);
        kept["poker.stars"] = '["tictac","no-such-game","tictac"]';
        const L = await import({json.dumps(str(STATIC / "lists.js"))}), K = await import({json.dumps(str(STATIC / "likes.js"))});
        const at = (n, games) => ({{ people: Array(n).fill({{}}), likes: {{ games: {{ tictac: 2, nlhe: 1 }}, names: {{}} }}, table: {{ games }} }});
        out({{ two: L.lists(at(2, [])), six: L.lists(at(6, [])), name: [["plo6", "plo", "plo5"], ["plo", "nlhe"], ["plo5"]].map((g) => L.listName(at(2, g))), stars: K.stars() }});"""
    got = node(code)
    two, six = ({x["name"]: x["games"] for x in got[k]} for k in ("two", "six"))
    assert list(two) == ["All games", "Hold'em only", "Omaha night", "Split pots", "Crazy", "Favourites", "Ours"]
    assert {g for games in two.values() for g in games} <= set(READY)
    assert two["Favourites"] == ["tictac"] and two["Ours"] == ["plo", "nlhe"]  # one star alone is no favourite of the table
    assert all(game(g).seats >= 6 for games in six.values() for g in games)
    assert got["name"] == ["Omaha night", "Ours", ""] and got["stars"] == ["tictac"]


def test_what_stands_first_where_a_game_is_picked():
    """14 entries: your own, what you starred, what is played most, and for a new table a list to start with. What is chosen already is always one of them."""
    heads = list(dict.fromkeys(FAMILY.get(g, g) for g in READY))
    got = node(f"""const S=await import({json.dumps(str(STATIC / "shortlist.js"))}),H={json.dumps(heads)},s=(L,x)=>[...S.shortOf(L,x)];
      out({{fresh:s(H,{{}}),on:s(H,{{on:'nlhe'}}),few:s(H.slice(0,14),{{usual:['x']}}),played:s(H,{{on:'plo',usual:['omahajack','gone','bigo'],stars:['irish'],own:['o5-draw']}}),mix:s([...H,'o5-draw'],{{own:['o5-draw']}}),stars:s(H,{{stars:H}})}})""")
    assert len(heads) > 15 and len(got["fresh"]) == 14 and set(got["fresh"]) <= set(heads)
    assert got["on"] == [*got["fresh"], "nlhe"] and "nlhe" not in got["fresh"]
    assert got["few"] == heads[:14]
    assert got["played"] == ["irish", "omahajack", "bigo", *got["fresh"][:11]] and "plo" in got["played"]
    assert got["mix"][0] == "o5-draw" and len(got["mix"]) == 14 and got["stars"] == heads[:14]
