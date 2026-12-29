# From a commit to a release

`tools/release.sh` on `main` runs `tools/suite.py` and tags what passes. `deploy/deploy.sh` takes only such a tag.

1. **Quick** (seconds): every module of the page parses, the engine, the table. A failure here ends the run.
2. **At the same time**: the whole of pytest, the longest tests first (`tests/slow.txt`), and beside it the browser steps and restarts in the middle of hands. Each failure is printed at once as `now failed`.
3. **Second tries**, on the same files, when nothing else runs. See below.

The last line is `PASSED`, `PASSED, FLAKY: names` or `FAILED: names`. If none of them is there, the run was killed: look for `oom` in the journal.

A release is always the whole suite. There is no short lane for small changes: which tests a change can touch would be a guess, and the whole takes minutes.

If the last run failed, its failed tests come right after the quick ones, so that a repair that does not help is known in seconds. They run with all the others again.

## The second machine
If `TEST_HOST` or the file `~/.config/mixed-games/test-host` says `user@machine`, and ssh gets there without a question, part of pytest runs there (`tools/part.py`). It gets the files as they are and
makes a Python with exactly the packages of the server. Browser steps and restarts always run at home.

- **It decides nothing.** pytest says what tests there are, on both sides, and each must have a result in the end. What has none runs at home: also when the other machine is off, a game begins on its TV, its memory gets short or the connection breaks.
- A failure there is a failure. It is tried again at home, by the same rules as any other.
- A test that was skipped, as for want of node or gcc, has failed.
- It stops by itself within seconds when the run at home is gone.
- The parts are made for how fast each machine usually is. If the second one is done first, it takes over the last ones of what is left at home.
- The tag says how many tests ran where. `--alone` leaves the machine out.

`tools/suite.py slow FOLDER` writes `tests/slow.txt` anew from a run. The longest go first and the two parts are made from it, so do that when a run has a long tail.

## Time in tests
- A test over real sockets does not wait until the end of a hand has been shown: `Site.skip` puts the server's clock to the moment it is over. Only once every player has seen that state and nobody may act or answer; and
  each time that runs out is still a step of its own. So no test needs short times to be quick, and a slow machine does not make `too_late` out of them.
- `tests/quick_lookup.py` finds the best five cards by number in PokerKit's own table. `POKERKIT=slow` runs everything without it.

## Memory
A pytest worker needs 0.25 GB, some for a moment 0.4 GB, four browser steps together up to 2.6 GB. `suite.py` takes fewer workers when less is free at the start, or when other work keeps the processor busy: then browser steps would be late, and look like a fault. It cannot know what starts later, so nothing else that is big may.

## What may be tried again
- **Too few events.** A test of random play says with `enough(...)` (tests/conftest.py) what must have come up to show anything. If the cards gave too little, the test is played again from the start with
  other cards, five times at most. The end of the run names it. A test that is named often has a fault of its own: a loop that stops, or a number too high.
- **Waited too long.** (Only if nothing else failed. Otherwise the run has failed anyway, and says so at once.) A test or a browser step whose failure was a time that ran out may pass later: pytest twice with the same cards and three times with others, a browser step three times. Then it is FLAKY, and named in the output and in the tag.
  At most two in one run.
- **Everything else stands**, even if it never comes back. A wrong chip or a card in the wrong place that shows once in a hundred runs is a fault that is there.

To repeat a failure: the line `to repeat: POKER_SEED=...` in its output. The seed is made by the tests, which replace `secrets` from outside. The server has nothing of the kind, and `tests/test_conftest.py` watches that.

## The screens
`tools/check_table.py` looks at the real table at all sizes, in 16 parts on the branch `screens` (`screens.yml`) or anywhere with `--part 3/14`. It is no part of a release.

- It deals the same cards each time, so what is new comes from the change. `--seed 7` deals others: that finds what the usual cards do not show, and is worth a run now and then.
- `tools/known_problems.txt` lists what is known and not repaired. All else is red, also a known overlap that has grown and a line that is no longer true. `tests/test_known.py` says how long the list may be, and that number only goes down. When a change deals a check other cards, a line with a step in it may move to another step: look at the picture, and change the line only if it is the same problem.

## GitHub Actions
An extra, not the way to a release. `.github/workflows/tests.yml` runs the same tests in parts on GitHub's machines, when a commit is pushed to the branch `test` or somebody starts it. It has no secrets, may only read the code, and its actions are pinned to a commit.

Packages are not cached there: installing them takes 10 to 25 seconds of a job, and a cache would be one more action to trust.

**Could a release trust a result from there?** Not switched on. The answer in three parts:
- What the server runs is what a tag points at, and a tag is not signed: whoever can push to the repository can already make one that `deploy.sh` accepts. A person still has to start the deploy. Actions does not change that, as long as
  its jobs may only read. So never give a job the right to write, a secret or a way to the server, and never let a workflow make the tag.
- What a bad action or package in the run could do is say "green" when it is not. That gives an untested release, not foreign code. It is a smaller risk than it sounds, but it is one, so the privacy tests, the browser steps and the
  restarts should always run at home too.
- If it is to count: home asks for the result of exactly that commit from exactly that workflow file on `main`, runs its own part, and only then makes the tag, which says where each part ran.

Better in any case: sign the tags at home, and let `deploy.sh` check the signature against a key that lies on the server. Then a stolen GitHub login alone puts nothing there.
