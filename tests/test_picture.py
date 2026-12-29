"""Pictures of players. The hard rules: only a small clean JPEG gets in, only the table gets it out, it is nowhere on disk or in a log, and it goes at once."""
import base64
import json
import logging
from pathlib import Path
from typing import get_args

import pytest

from poker.photo import MAX_PHOTO, clean
from poker.table import Clock, Face, Table
from test_server_helpers import FREE, Player, site, table
from test_table import NOW, code, host, make, person

# 96 by 96, one colour, as a browser's canvas writes it.
PLAIN = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgQEBMQExYWFhYWFhoYGhsbGxoaGhobGxsdHR0iIiIdHR0bGx0dICAiIiUmJSMjIiMmJigoKDAwLi44ODpFRVP/xABMAAEBAAAAAAAAAAAAAAAAAAAABQEBAQAAAAAAAAAAAAAAAAAAAAYQAQAA"
    "AAAAAAAAAAAAAAAAAAARAQAAAAAAAAAAAAAAAAAAAAD/wAARCABgAGADASIAAhEAAxEA/9oADAMBAAIRAxEAPwCQApEwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//2Q==")


def segment(kind, body):
    return bytes([0xFF, kind]) + (len(body) + 2).to_bytes(2) + body


def with_(*more, photo=PLAIN):
    return photo[:2] + b"".join(more) + photo[2:]


def sized(w, h):
    at = PLAIN.index(b"\xff\xc0")
    return PLAIN[:at + 5] + h.to_bytes(2) + w.to_bytes(2) + PLAIN[at + 9:]


# --- the file ---

def test_everything_but_the_picture_is_gone():
    place, camera = b"Exif\0\0II*\0GPS 42.36 -71.09", b"Shot on a camera"
    dirty = with_(segment(0xE1, place), segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0<x/>"), segment(0xE2, b"ICC_PROFILE\0" + b"x" * 500), segment(0xED, b"Photoshop"), segment(0xFE, camera)) + b"PK\x03\x04 and a zip behind it"
    out = clean(dirty)
    for word in (b"Exif", b"GPS", b"adobe", b"ICC", b"Photoshop", camera, b"PK\x03\x04", b"JFIF"):
        assert word not in out
    assert out == clean(PLAIN) == clean(out) and out[:2] == b"\xff\xd8" and out[-2:] == b"\xff\xd9" and len(out) < len(PLAIN)
    late = PLAIN[:-2] + segment(0xFE, camera) + b"\xff\xd9"  # also between the pixels and the end
    assert clean(late) == out


@pytest.mark.parametrize("data", [
    b"", b"\xff", b"\xff\xd8", b"\xff\xd8\xff", b"\xff\xd8\xff\xd9", b"GIF89a" + b"\0" * 200, b"\x89PNG\r\n\x1a\n" + b"\0" * 200, b"RIFF\x20\0\0\0WEBPVP8 " + b"\0" * 40,
    b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", b"<html>", b" " + PLAIN, PLAIN + b"\0" * MAX_PHOTO,
    PLAIN[:100], PLAIN[:-2], PLAIN[:-40], sized(97, 96), sized(63, 63), sized(129, 129), sized(65500, 65500), sized(0, 0),
    PLAIN.replace(b"\xff\xc0", b"\xff\xc3"), PLAIN.replace(b"\xff\xc0", b"\xff\xc9"), with_(segment(0xCC, b"xx")), with_(segment(0xC0, b"\x08\0\x60\0\x60\x01\x01\x11\0")),
    with_(b"\xff\xe1\0\0"), with_(b"\xff\xe1\0\x01"), with_(b"\xff\xe1\xff\xff"), with_(b"\0")], ids=range(28))
def test_nothing_else_gets_in(data):
    with pytest.raises(ValueError):
        clean(data)


def test_no_cut_or_changed_file_breaks_it():
    for i in range(len(PLAIN)):
        for bad in (PLAIN[:i], PLAIN[:i] + b"\xff" + PLAIN[i + 1:], PLAIN[:i] + b"\0" + PLAIN[i + 1:]):
            try:
                assert clean(clean(bad)) == clean(bad)
            except ValueError:
                pass


# --- the table ---

def test_the_page_draws_every_face_and_no_other():
    import re
    js = (Path(__file__).parent.parent / "poker/static/picture.js").read_text()
    assert sorted(re.findall(r"^  (\w+): \[\"", js[js.index("export const FACES"):js.index("drawing one:")], re.M)) == sorted(get_args(Face))


def pictures(t, viewer=0):
    return [p["picture"] for p in t.view_for(person(t, viewer).id, NOW)["people"]]


def test_a_face_a_photo_none_and_the_host():
    t = make(3)
    a, b, c = (person(t, i).id for i in range(3))
    assert pictures(t) == [None] * 3
    t.command(b, {"type": "picture", "face": "fox"}, NOW)
    ref = t.set_photo(c, b"one", False)
    assert pictures(t) == [None, "fox", ref] and t.photo(ref) == b"one" and len(ref) == 22
    new = t.set_photo(c, b"two", False)
    assert new != ref and t.photo(ref) is None and t.photo(new) == b"two" and list(t.photos) == [new]  # one for each person
    for bad in ({"face": "brick"}, {"face": new}, {}, {"face": "fox", "person": a}):
        assert code(t.command, b, {"type": "picture", **bad}, NOW) == "invalid"
    assert code(t.command, b, {"type": "unpicture", "person": c}, NOW) == "forbidden"
    host(t, "unpicture", person=c)
    assert pictures(t) == [None, "fox", None] and not t.photos
    assert code(lambda: t.set_photo(c, b"two", True)) == "illegal"  # their page does not bring it back by itself
    assert t.set_photo(c, b"two", False) and t.unpictured == []
    t.command(b, {"type": "picture", "face": None}, NOW)
    assert pictures(t)[1] is None


def test_the_host_switch_covers_them():
    t = make(3)
    b, c = person(t, 1).id, person(t, 2).id
    t.command(b, {"type": "picture", "face": "owl"}, NOW)
    ref = t.set_photo(c, b"one", False)
    host(t, "settings", throws=False)
    assert pictures(t) == [None] * 3 and t.photo(ref) is None
    assert code(t.command, b, {"type": "picture", "face": "fox"}, NOW) == "illegal" and code(lambda: t.set_photo(c, b"x", False)) == "illegal"
    assert t.command(b, {"type": "picture", "face": None}, NOW) == {}  # taking it away always works


@pytest.mark.parametrize("how", ["leave", "kick", "watch"])
def test_it_goes_with_the_seat(how):
    t = make(3)
    b, c = person(t, 1).id, person(t, 2).id
    ref = t.set_photo(c, b"one", False)
    t.command(b, {"type": "picture", "face": "owl"}, NOW)
    host(t, "start")
    host(t, "kick", person=c) if how == "kick" else t.command(c, {"type": how}, NOW)
    t.dump()  # as after every command
    assert not t.photos and ref not in json.dumps(t.public_view(NOW)) and t.pictures == {b: "owl"}


def test_a_restart_keeps_faces_and_forgets_photos():
    t = make(3)
    b, c = person(t, 1).id, person(t, 2).id
    t.command(b, {"type": "picture", "face": "owl"}, NOW)
    t.set_photo(c, b"PIXELS", False)
    state, hand = json.loads(json.dumps(t.dump()))
    assert "PIXELS" not in json.dumps(state) and "photos" not in state
    new = Table.load(state, hand, Clock(), NOW)
    assert pictures(new) == [None, "owl", None]
    assert new.set_photo(c, b"PIXELS", True)  # and the page of whoever is there sends it again
    for key in ("pictures", "unpictured"):
        del state[key]  # as stored before there were any
    assert pictures(Table.load(state, hand, Clock(), NOW)) == [None] * 3


# --- the site ---

def send(p, body=PLAIN, code=None, **kw):
    query = "?again=1" if kw.pop("again", False) else ""
    return p.site.http.request("POST", f"/api/t/{code or p.code}/picture{query}", headers=p.headers(**kw), content=body)


def get(p, ref, code=None):
    return p.site.http.request("GET", f"/api/t/{code or p.code}/picture/{ref}", headers=p.headers())


def test_only_the_table_gets_it(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    with site(tmp_path / "p.db") as s:
        ps = maya, leo, priya = table(s, 3)
        r = send(leo)
        assert r.status_code == 200
        ref = r.json()["picture"]
        for p in ps:
            p.wait(lambda st: ref in [x["picture"] for x in st["people"]])
            got = get(p, ref)
            assert got.status_code == 200 and got.content == clean(PLAIN) and got.headers["content-type"] == "image/jpeg"
            assert got.headers["cache-control"] == "no-store" and got.headers["x-content-type-options"] == "nosniff" and "default-src 'self'" in got.headers["content-security-policy"] and "data:" not in got.headers["content-security-policy"]
        wrong = get(maya, "x" * 22)
        stranger, waiting, other = Player(s, "Zed"), Player(s, "Ann"), table(s, 2)[0]
        waiting.ask(maya.code)
        for p in (stranger, waiting, other):
            no = get(p, ref, maya.code)
            assert (no.status_code, no.content) == (wrong.status_code, wrong.content) == (404, get(p, ref, "y" * 16).content)
            assert send(p, code=maya.code).status_code == 404
            assert ref not in p.status(maya.code).text and "picture" not in p.status(maya.code).text
        assert get(other, ref).status_code == 404  # nor through a table of one's own
        assert send(leo, origin="https://evil.example").status_code == 403
        size = max(len(json.dumps(p.state)) for p in ps)
        assert size < 12_000 and base64.b64encode(clean(PLAIN))[:60].decode() not in json.dumps(maya.state)  # named in the state, never in it
        # The host takes it away: gone for everybody, also by its address.
        maya.do("unpicture", person=leo.id)
        leo.wait(lambda st: not any(x["picture"] for x in st["people"]))
        assert get(leo, ref).status_code == 404 and send(leo, again=True).status_code == 403
        again = send(leo).json()["picture"]
        maya.wait(lambda st: again in json.dumps(st))
        leo.post("leave")
        maya.wait(lambda st: again not in json.dumps(st))
        assert get(maya, again).status_code == 404
        pixels = clean(PLAIN)[20:60]
    for f in tmp_path.iterdir():
        assert pixels not in f.read_bytes(), f.name  # not in the database, its log or the game log
    assert not [r for r in caplog.records if r.name.split('.')[0] not in ("httpx", "httpcore", "websockets") and ref in r.getMessage()]  # those are this test's own browser


def test_what_is_not_a_picture_and_too_often(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "picture": (4, 0)}) as s:
        maya, leo = table(s, 2)
        assert [send(leo, b).json().get("error") for b in (b"<svg/>", b"\0" * (MAX_PHOTO + 1), PLAIN, PLAIN, PLAIN)] == ["invalid", "too_big", None, None, "slow_down"]
        assert leo.send("picture", face="fox")["error"] == "slow_down"  # one limit for both ways
        assert maya.send("picture", face="fox")["ok"]


def test_a_failed_save_keeps_the_photos(tmp_path, monkeypatch):
    with site(tmp_path / "p.db") as s:
        maya, leo = table(s, 2)
        ref = send(leo).json()["picture"]
        room, save = s.room(maya.code), s.server.store.save
        monkeypatch.setattr(s.server.store, "save", lambda *a: (_ for _ in ()).throw(OSError()))
        assert maya.send("chat", text="x")["error"] == "server"
        monkeypatch.setattr(s.server.store, "save", save)
        maya.do("chat", text="y")
        assert room.table.photo(ref) and get(maya, ref).status_code == 200
