# Moonshot: table audio

**Delusional version:** a hand played eyes-closed sounds like expensive clay chips on felt in a quiet room. Nobody asks to change a sound.
**Floor:** no hiss, nothing dated, and it beats every earlier set on the same measures.
**Rules:** zero spend, no PokerNow files, no dealing sound, no beeps.

## Scoreboard (`design/sounds/score.py`)
| Check | Target |
|---|---|
| Hiss: loudest moment vs what is left at the end of each clip | 50 dB or more, every clip |
| Production quality of a rendered hand (Audiobox Aesthetics, trained on human ratings, 1 to 10) | higher than all earlier sets |
| Harshness: share of energy above 8 kHz | under 12% for every chip sound |
| Variety: takes of one sound are not copies | correlation under 0.9 |
| Balance: chip < flip < call < bet < all in, in loudness | in order |
| David | says it sounds good. The only check that really counts |

Budget: 15 rounds or 3 hours.

## Log
| Round | Rating of the same hand | Note |
|---|---|---|
| Game pack | 7.48 | David: outdated |
| Generated | 7.51 | David: terrible |
| Free clips | 7.64 | David: grainy. Hiss as little as 14 dB down in the sources |
| 1: studio layers | 7.84 | chip sources 100+ dB clean |
| 2: six tunings | 7.68 to 7.84 | plateau; shipped brighter with a hint of room |
| 3: real gestures | 7.82 | David: bet too long, fold and all in weak. Scattered single hits replaced by unbroken recorded drops; time-low call and clock added |
| 4: single clumps | not rated | David: raise sounds rhythmic. Every chip sound is now one burst; more chips means thicker, not longer |
| 5: one hit | not rated | David: bet has an ABA pattern. Found a second and third bump at 80 to 240 ms. Now `mix.py` only keeps takes with a single hit. Clicks, pot collection and shuffle removed: sound only when a person should look |

The spread is small, so the rating is a guide and not proof. David after round 5: "sound is good now, good work". Done.
