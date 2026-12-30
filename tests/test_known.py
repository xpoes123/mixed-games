"""The list of problems of the page that are known: what is new stays red, and the list only gets shorter."""
import re
from pathlib import Path

import pytest

TOOLS = Path(__file__).parent.parent / "tools"
MOST = 13  # as many lines as there are. Lower it when one is repaired. To raise it is to let a new fault in


def test_the_list_only_gets_shorter():
    lines = [x for x in (TOOLS / "known_problems.txt").read_text().splitlines() if x and x[0] != "#"]
    assert len(lines) == MOST == len(set(lines)) and all(re.fullmatch(r"\S.* \| \S.*", x) for x in lines)
    assert not any("check stopped" in x or "page error" in x for x in lines)  # a check that did not get to its end says nothing about the rest


@pytest.fixture
def judge():
    """Without playwright here, so only this part of the file."""
    text = (TOOLS / "check_table.py").read_text()
    space = {"re": re}
    exec(text[text.index("def sized(text):"):text.index("def job(j):")], space)
    return space["judge"]


def test_what_is_known_and_what_is_not(judge):
    known = {("felt phone", "pot over cards"): (10, 4), ("felt phone", "no name"): (0, 0), ("felt desk", "pot over cards"): (5, 5)}
    assert judge([("felt phone", ["pot over cards by 12x6", "no name"])], known) == ([], [("felt phone", "pot over cards by 12x6"), ("felt phone", "no name")], [])
    assert judge([("felt phone", ["pot over cards by 13x4", "no name"])], known)[0] == [("felt phone", "pot over cards by 13x4")]  # it has grown
    assert judge([("felt phone", ["pot over cards by 9x4", "no name", "bet over cards by 1x1"])], known)[0] == [("felt phone", "bet over cards by 1x1")]
    assert judge([("felt tablet", ["pot over cards by 9x4"])], known)[0]  # another size of the page
    assert judge([("felt phone", ["no name"])], known)[2] == ["felt phone | pot over cards"]  # repaired. The check that did not run says nothing
