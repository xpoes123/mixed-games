# From a commit to a release

`tools/release.sh` on `main` runs `tools/suite.py` and tags what passes. `deploy/deploy.sh` takes only such a tag.

1. **Quick** (seconds): every module of the page parses, the engine, the table. A failure here ends the run.
2. **At the same time**: the whole of pytest, the longest tests first (`tests/slow.txt`), and beside it the browser steps, then restarts in the middle of hands. Each failure is printed at once as `now failed`.
3. **Second tries**, on the same files, when nothing else runs. See below.

The last line is `PASSED`, `PASSED, FLAKY: names` or `FAILED: names`. If none of them is there, the run was killed: look for `oom` in the journal.

## Memory
A pytest worker needs up to 0.6 GB, four browser steps together up to 2.6 GB. `suite.py` takes fewer workers when less is free at the start. It cannot know what starts later, so nothing else that is big may.

## What may be tried again
- **Too few events.** A test of random play says with `enough(...)` (tests/conftest.py) what must have come up to show anything. If the cards gave too little, the test is played again from the start with
  other cards, five times at most. The end of the run names it. A test that is named often has a fault of its own: a loop that stops, or a number too high.
- **Waited too long.** A test or a browser step whose failure was a time that ran out may pass later: pytest twice with the same cards and three times with others, a browser step three times. Then it is FLAKY, and named in the output and in the tag.
  At most two in one run.
- **Everything else stands**, even if it never comes back. A wrong chip or a card in the wrong place that shows once in a hundred runs is a fault that is there.

To repeat a failure: the line `to repeat: POKER_SEED=...` in its output. The seed is made by the tests, which replace `secrets` from outside. The server has nothing of the kind, and `tests/test_conftest.py` watches that.

## GitHub Actions
`.github/workflows/tests.yml` runs the same tests in parts on GitHub's machines, when a commit is pushed to the branch `test` or somebody starts it. It has no secrets, may only read the code, and its actions are pinned to a commit.

**Could a release trust a result from there?** Not switched on. The answer in three parts:
- What the server runs is what a tag points at, and a tag is not signed: whoever can push to the repository can already make one that `deploy.sh` accepts. A person still has to start the deploy. Actions does not change that, as long as
  its jobs may only read. So never give a job the right to write, a secret or a way to the server, and never let a workflow make the tag.
- What a bad action or package in the run could do is say "green" when it is not. That gives an untested release, not foreign code. It is a smaller risk than it sounds, but it is one, so the privacy tests, the browser steps and the
  restarts should always run at home too.
- If it is to count: home asks for the result of exactly that commit from exactly that workflow file on `main`, runs its own part, and only then makes the tag, which says where each part ran.

Better in any case: sign the tags at home, and let `deploy.sh` check the signature against a key that lies on the server. Then a stolen GitHub login alone puts nothing there.
