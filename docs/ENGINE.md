# Engine: exact shapes

`from poker.games import GAMES, ORDER, Stakes` and `from poker.engine import Hand, IllegalAction`

- `ORDER` = `["td27", "lhe", "o8", "razz", "stud", "stud8", "nlhe", "plo"]`. `GAMES[key]["name"]` is the display name.
- **Only `READY` = `["nlhe", "plo"]` can be played now.** Any other key raises `ValueError("game not ready")`, so offer `READY`, not
  `ORDER`. Everything below about limit, stud and draw games is the planned shape, coded but not tested.
- `Stakes(small_bet=20, ante=4, bring_in=5, small_blind=5, big_blind=10)`. Whole chips.
  Limit games bet `small_bet` early and twice that late; their blinds are `small_bet // 2` and `small_bet`.
  Stud games use `ante` and `bring_in`. NLHE and PLO use `small_blind` and `big_blind`.
  `Stakes(**dict)` and `dataclasses.asdict(stakes)` convert. Bad values raise `ValueError` with a fixed message.
- `Hand.new(...)` needs 2 to 6 distinct seats, every stack at least 1, button on one of the seats. Otherwise `ValueError`.
  **A new hand can already be `done`** (blinds or antes put everyone all in). Check `done` after `new`, not only after `act`.

## legal()
Always these five keys. For nobody to act, all are off (`false`/`null`).
```json
{"fold": true, "check": false, "call": 40,
 "raise": {"kind": "raise", "min": 80, "max": 80, "pot": null}, "discard": null}
```
- `call`: chips to ADD now, already capped at the stack. `null` when there is nothing to call.
- `raise`: `null`, or `kind` = `bet`, `raise` or `complete`. **The action sent must equal `kind`.** `min`/`max` are totals for
  the street. `min == max` in limit or when only an all-in fits. `pot` is the pot-size total (NLHE and PLO), capped to `min..max`.
- `discard`: `{"max": 5}` on a draw, and everything else is off. Stand pat is `discard` with `cards: []`.
- `fold` is true on every betting turn, even when check is free, with one exception:
  **the stud/razz bring-in cannot fold or check.** It gets `fold: false, check: false, call: <bring-in>` and a `complete`.
  So the timeout rule is: discard `[]` if `discard`; else check if `check`; else fold if `fold`; else call.
- A player who can only check because nobody is left to bet against is checked automatically, no turn is offered.
- Kick or leave: when their turn comes, fold if `fold`; on a draw send `discard []`; on a bring-in send `call`.

## act(seat, action, amount=None, cards=None)
`amount` only with bet/raise/complete (may be omitted when `min == max`). `cards` only with `discard`: distinct 0-based positions
in your own `cards` list. `IllegalAction.code` (also `str(e)`), checked in this order; nothing changes when raised:

| code | when |
|---|---|
| `hand_over` | the hand is done |
| `not_your_turn` | seat is not `to_act` |
| `unknown_action` | not one of the 7 actions |
| `not_allowed` | real action, not legal now |
| `bad_amount` | missing, not an int, out of range, or sent with an action that takes none |
| `bad_cards` | missing, not a list of distinct valid positions, or sent with another action |

## view(seat)
Safe to send to that seat as is. `None` gives the public view. Same keys for every viewer and every game.
```json
{"hand": "h1", "game": "stud", "name": "Seven Card Stud", "button": 3, "turn": 7, "to_act": 2, "done": false,
 "street": "4th street",
 "board": [CARD],
 "pot": 120, "pots": [{"amount": 80, "seats": [1, 2]}],
 "players": [{"seat": 1, "stack": 960, "bet": 20, "folded": false, "all_in": false,
              "shown": false, "mucked": false, "drew": [3, 1], "cards": [CARD]}],
 "wins": [],
 "seals": [["64 hex", "... 52 of them"]],
 "log": [{"type": "call", "seat": 2, "amount": 20}]}
```
- CARD you may see: `{"card": "Td", "deck": 0, "i": 17, "salt": "32 hex"}`. Your own cards also have `"visible"`: true if the
  others can see it now (up card, or shown). CARD you may not see: exactly `{"down": true}`.
- `players` is in dealing order: left of the button first. `cards` is `[]` for others' folded or mucked hands. You always keep
  your own, also after folding, until the hand object is dropped; that is where the server gets cards for a voluntary `show`.
  Sort shown cards before broadcasting: the order of your own hand tells which cards were drawn last.
- `pot` includes bets on the street; `pots` is the collected main and side pots. After the end `pots` is `[]` and `pot` is what was won.
- `drew`: cards replaced per draw so far, 0 for pat. Counts are all anyone else learns.
- `wins`: empty until done, then `{"pot": 0, "half": null, "seat": 1, "amount": 60, "hand": "Two pair"}` per pot and winner. `half` is `"high"`, `"low"` or `null` (not a split game, or one hand won it all). `hand` is `null`
  without showdown. An uncalled bet goes back to the stack and is not a win.
- `log` types: `ante blind bring_in fold check call bet raise complete` with `seat` and `amount` (`null` for fold and check);
  bet, raise and complete amounts are street totals, others are chips added. `draw` with `seat`, `count`; `street` with `name`;
  `reshuffle` with `deck`; `show` and `muck` with `seat`; `win` with `seat`, `amount`. Never a card.

## Seals
`seals[deck][i] = sha256(salt (16 raw bytes) + bytes([i]) + card (2 ASCII chars, "Td"))` in hex.
Cards are dealt from random positions, so `i` says nothing about when a card was dealt.
Usually one deck. If a draw runs out, a second list appears and **all 52 cards are resealed**, held ones too, with new salts and
positions, and every visible card then points to the newest deck. Otherwise the deck number of a shown card would reveal that it was drawn late.

## dump() / load(d)
SECRET: holds every card. `{"v": 1, "id", "game", "seats": [[seat, stack]], "button", "stakes": {...},
"decks": [{"cards": [52], "salts": [52 hex], "order": [52 ints]}], "actions": [[seat, action, amount, cards]]}`.
`load` replays the actions, so a dump must not outlive a rules change: finish live hands before deploying one.
When `done`, store `view(None)` as history and delete the dump. `view(None)` holds no salt or card beyond what was shown.
Engine exceptions never carry cards. `RuntimeError("engine: ...")` means a bug: reload the hand from the last stored dump.
