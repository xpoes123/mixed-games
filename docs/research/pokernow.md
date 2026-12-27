# PokerNow: what to copy, what to cut

Researched 2026-12-26 from public pages only. No account or game was created and nobody's table was opened.

**Labels**
- **Documented**: PokerNow or its founder says it.
- **User-reported**: a player, reviewer or outside developer says it. Usually one person, so treat it as a hint.
- **Inferred**: my reading of the evidence. Not confirmed.

**Limits of this research**
- I never saw a live table, so nothing here is first-hand observation of the table screen.
- I heard none of its sounds. No source I found describes how they sound.
- Many blog posts date from 2020 and 2021. The product has changed since.
- Feedback board posts are mostly requests and complaints. Vote counts are small (the top post had 64), and the board says nothing about how many people are happy.
- PokerNow's [terms](https://network.pokernow.com/service_terms) ban scraping and reverse engineering. I had already pulled about 60 public pages with a script (blog, feedback list, policy pages) before I read that. I then stopped scripted downloads and did not open its game code. Do not build tooling on its site.

## 1. Join flow

| Step | What happens | Label and source |
|---|---|---|
| Create | Host picks a nickname, creates the game, lands on the table, enters a stack and takes a seat. No sign-up. | Documented, [tutorial, 2021](https://www.pokernow.com/blog/no-download-poker-with-friends-tutorial) |
| Share | The room link sits in the middle of the table. Host sends it to friends. | Documented, same tutorial |
| Visitor opens link | A guest opens the link, chooses a nickname, and can ask for a seat. | Documented, [multi-device post, 2026](https://www.pokernow.com/blog/play-poker-multiple-devices) and tutorial |
| Choose a seat | Late arrivals can pick their seat. Players complain this lets them pick a good position. 33 votes. | User-reported, [feedback](https://www.pokernow.com/feedback/9754826133) |
| Stack request | The host types a stack before taking a seat. A guest probably does the same in the request. | Host: documented, tutorial. Guest: inferred |
| Host is told | The host opens Options, sees the player list, and presses Approve. | Documented, tutorial |
| Host alert | Whether the host gets a sound, badge or popup at a cash table. | Not found. Tournaments show a red badge with the number waiting: documented, [check-in post](https://www.pokernow.com/blog/how-to-use-the-check-in-feature-on-your-multi-table-tournament) (read as a search extract) |
| Decline | The host can reject a seat request. Added January 2021. | Documented, [update](https://www.pokernow.com/blog/update-january-11-2021) |
| Edit stack on approval | Whether the host can change the asked amount while approving. | Not found |
| Pending or rejected view | What that person sees. | Not found |
| Who is asking? | Hosts say they cannot tell who is waiting. They ask for names on waiting guests, and a profile link on requests. | User-reported, [names](https://www.pokernow.com/feedback/0038604810), [lobby](https://www.pokernow.com/feedback/1122805273), [profile](https://www.pokernow.com/feedback/8551895169) |

**Returning, second device, cleared browser**
- A guest is tied to one browser session. The same guest on another phone or browser may look like a new visitor, with a new player ID and a new seat request. Documented, [multi-device post](https://www.pokernow.com/blog/play-poker-multiple-devices).
- The fix is an account. Sign in on both devices and they share one player and one seat. The home page then lists open tables under "Back to the table". Documented, same post.
- A guest can sign in from the original table session first, then move. Documented, same post.
- A guest who clears the browser before signing in probably comes back as a stranger. Inferred from the same post. I found no guest recovery method.

**Host powers and leaving**
- The host can pause, stop the game at the next hand, and reshuffle seats after a stop. Documented, [update](https://www.pokernow.com/blog/update-january-11-2021).
- The host can remove an offline player. Documented, same update.
- Missing host: one player says that when the owner leaves, new players cannot join and nobody can top up. They ask for co-hosts or automatic handover. User-reported, [feedback, July 2026](https://www.pokernow.com/feedback/8222156815).
- Handing ownership to someone on purpose: not found for tables.
- Away: a host option, "Deal hands to away players?", also covers offline players. Documented, [update](https://www.pokernow.com/blog/update-january-11-2021).
- The most voted request (64) is to fold offline players at once, because the table waits for their clock. Commenters prefer check/fold to a plain fold. User-reported, [feedback](https://www.pokernow.com/feedback/6664737939).
- Leaving records a buy-out in the ledger. Rejoining adds another session line. Documented, [ledger post](https://www.pokernow.com/blog/session-ledger-buy-in-buy-out-summary).

## 2. What a spectator or unapproved visitor can see

- By default, a person with the link seems to reach the table itself, not a separate waiting page. The tutorial and spectator post both describe unseated people at the table. Inferred, [spectator post](https://www.pokernow.com/blog/how-to-use-poker-now-spectator-mode).
- Any connected person can read the game settings. Only the owner can change them. Documented, [update](https://www.pokernow.com/blog/update-january-11-2021).
- Whether an unapproved visitor sees names, stacks, bets, chat, log and ledger: not confirmed. Assume yes until someone tests it at their own table.
- **Spectator Mode is different.** It shows every seated player's hole cards to chosen unseated people. Documented, [spectator post](https://www.pokernow.com/blog/how-to-use-poker-now-spectator-mode). Its safeguards:
  - It can only be turned on when nobody is seated.
  - The felt turns red.
  - Each player must agree before sitting.
  - The owner allows each spectator one by one.
  - Seated players are warned, and a counter lists who can see cards.
  - A spectator who sits loses the view.
- Weak point: one of those spectators can still message a player outside the site. A player asks for a one-hand delay. Weak point is inferred; the request is user-reported, [feedback](https://www.pokernow.com/feedback/5785471174).

**For us:** an unapproved visitor should get a waiting page and no table data at all.

## 3. In-hand UX

| Topic | Finding | Label and source |
|---|---|---|
| General feel | "The UI is clean and pretty" and "really impressive interface". | User-reported, [Product Hunt](https://www.producthunt.com/products/poker-now?page=1) |
| General feel | Large buttons and clear fonts. | User-reported, [review](https://worldpokerdeals.com/rakeback-deals/pokernow-review) |
| Its own aim | A straightforward interface, because other poker apps are cluttered. | Documented, [about](https://network.pokernow.com/about) |
| Action buttons | Dark outlined buttons, green for most and red for fold, each showing its key (K, R, F). | User-reported by a developer working from a recording, [GitHub](https://github.com/Hemosoo/mypokernow/pull/16) |
| Seat states | Actor's box turns white. Folded seats show an X. Winner's box turns lime with the amount won. Offline players go grey. | User-reported, same developer, [PR](https://github.com/Hemosoo/mypokernow/pull/16) and [readme](https://github.com/Hemosoo/mypokernow) |
| Misclick risk | The confirm-raise button appears where Fold was. 7 votes. | User-reported, [feedback](https://www.pokernow.com/feedback/9709344881) |
| Bet sizing | Presets include min raise, 1/2 pot, 3/4 pot and pot. Players want to edit them, and that request is marked Planned. | User-reported, [feedback](https://www.pokernow.com/feedback/6381124893) |
| Bet sizing | One player found the raise button then slider awkward. | User-reported, [forum](https://www.pokerchipforum.com/goto/post?id=2073842) |
| Bet sizing | An outside extension exists just to change the raise sizes. | User-reported, [Chrome store](https://chromewebstore.google.com/detail/pokernow-button-customize/dciahcmflbmigckhndndmbikbahadnhe) |
| Shortcuts | L opens the log. A player asks for O to open options. No official list found. | User-reported, [feedback](https://www.pokernow.com/feedback/7813890646) |
| Pre-actions | Check/fold or call-any before your turn. | Not found |
| Time bank | Exists. One player says it is unclear how much time is left and when it is your turn. | Exists: documented, [home page](https://www.pokernow.com/). Complaint: user-reported, [feedback](https://www.pokernow.com/feedback/9312733630) |
| Show or muck | A "Show Hand" option exists. Players ask for always-show, always-muck and showing one card. | User-reported, [muck](https://www.pokernow.com/feedback/4994814902), [one card](https://www.pokernow.com/feedback/0578461023) |
| Run it twice | Host turns it on. Players in the all-in are each asked. All must say yes. Hold'em and Omaha Hi only. | Documented, [post, 2021](https://www.pokernow.com/blog/what-is-the-run-it-twice-feature) |
| Run it twice | Players want to set the answer in advance. 17 votes. | User-reported, [feedback](https://www.pokernow.com/feedback/6362212728) |
| Rabbit hunt | Each seated player may press Reveal to see undealt cards. Only those who press see them. | Documented, [post](https://www.pokernow.com/blog/what-is-the-rabbit-hunting-feature) |
| Log | Full session log can be downloaded. | Documented, [home page](https://www.pokernow.com/) |
| Ledger | Live buy-in, buy-out, stack and net per player, with CSV. A forum user praises it. | Documented, [post](https://www.pokernow.com/blog/session-ledger-buy-in-buy-out-summary). Praise: user-reported, [forum](https://www.pokerchipforum.com/goto/post?id=2602564) |
| Chat | Chat history is lost on refresh. | User-reported, [feedback](https://www.pokernow.com/feedback/7179329766) |
| 4-colour deck | No reliable PokerNow source. | Not found |
| Phone | Vertical phone layout added in 2020. | Documented, [2020 recap](https://www.pokernow.com/blog/2020-poker-now-recap) |
| Phone | One user calls it near-unusable on iPhone. A reviewer found no noticeable lag. A 2026 post says a popup covers their cards. | User-reported, [forum](https://www.pokerchipforum.com/goto/post?id=2602564), [review](https://worldpokerdeals.com/rakeback-deals/pokernow-review), [feedback](https://www.pokernow.com/feedback/6884149611) |

## 4. Sound design

**No written source I found describes the character of any PokerNow sound.** I cannot say if they are soft, short or wooden. The owner likes them, so ask the owner which ones and why, or listen at their own table.

| Fact | Label and source |
|---|---|
| Events with sound: fold, check, bet, cards, "your turn", and running out of time. | Documented, [founder's post, 2020](https://x.com/poker_now_club/status/1292550724287635456). Read as a search extract only; the page would not open |
| Players can turn off fold, check, bet and card sounds and keep the two alerts. | Same source and same limit |
| Three volume levels: low 15%, medium 45%, high 100%. | Documented, [update, February 2021](https://www.pokernow.com/blog/update-february-3-2021) |
| A sound button sits on the table screen. | User-reported, [GitHub](https://github.com/Hemosoo/mypokernow/pull/16) |
| The turn alert pulls you back when distracted. | User-reported, [review](https://worldpokerdeals.com/rakeback-deals/pokernow-review) |
| Bet and raise sound the same. The same player asked twice for a different raise sound, suggesting the bet sound played twice. | User-reported, [2026-01](https://www.pokernow.com/feedback/8093482898), [2026-09](https://www.pokernow.com/feedback/1033697059) |
| Emoji sounds ignore the chosen volume and play very loud on a muted table. | User-reported, [feedback](https://www.pokernow.com/feedback/5889629981) |
| Chat beeps constantly at tournament start, and its mute is hard to find. | User-reported, [feedback](https://www.pokernow.com/feedback/2506815769) |
| Players want to mute chat alone. | User-reported, [feedback](https://www.pokernow.com/feedback/1400716068) |
| An extension exists to replace the turn sound with your own. | User-reported, [listing](https://www.extscope.org/extension/fnfnlnfdgkpmiagbofcnalojkiijdmfp) |

I found no written praise for the sounds. The complaints are all about control, not tone.

## 5. Security and fairness

- **Shuffle:** the founder says it uses a Mersenne Twister with random seeds and no weighting. Documented, [Product Hunt](https://www.producthunt.com/products/poker-now?page=1). That was years ago; the current method is unknown.
- **Why we should not copy that:** Python's own docs call the Mersenne Twister "completely unsuitable for cryptographic purposes". Documented, [Python docs](https://docs.python.org/3/library/random.html). I found no evidence that anyone has exploited it on PokerNow. We should use the operating system's secure random source with an unbiased shuffle.
- **Audit:** I found no independent audit.
- **"Rigged" complaints:** players report too many big hands. No evidence given. User-reported, [Product Hunt](https://www.producthunt.com/products/poker-now?page=1).
- **Collusion:** it stores IP addresses to prevent hacking and "in some cases preventing collusion". Documented, [privacy policy](https://network.pokernow.com/privacy).
- **Incidents:** I found no confirmed hole-card leak or superuser case at PokerNow. That is weak evidence. My searches were limited, and I did not reach its Discord or old GitLab tracker.
- **Scam tools:** a reviewer warns about products that claim to change your cards, and calls them impossible. User-reported, [review](https://worldpokerdeals.com/rakeback-deals/pokernow-review).
- **Log contents:** a converter's author says the hole cards in a downloaded log are those of the person who downloaded it. User-reported, [GitHub](https://github.com/evolutionsoftswiss/pokernow-handhistory-converter). That is the right design. I found no reported leak through the log or an API.
- **Log as a scouting tool:** one player wants hands hidden so opponents cannot study them. Another replies that showdown hands must be logged to catch collusion. User-reported, [feedback](https://www.pokernow.com/feedback/4994814902).
- **Extensions pool opponents' data:** one shows statistics gathered by its other users. User-reported, [Chrome store](https://chromewebstore.google.com/detail/pokernow-assistant/jlkcdpgeaonjccpfdkgcpepcajjlclgj). We cannot block extensions. We can make sure the browser never receives a card its user may not see.

## 6. Clutter and complaints

- **Popups:** "Kill pop ups", they cover cards. User-reported, [2934204273](https://www.pokernow.com/feedback/2934204273), [6884149611](https://www.pokernow.com/feedback/6884149611), [6084326352](https://www.pokernow.com/feedback/6084326352).
- **Ads on the felt**, seen even by a paying user. User-reported, [feedback](https://www.pokernow.com/feedback/6410811472). Hiding promotion is a paid feature. Documented, [Plus page](https://www.pokernow.com/subscription/plus).
- **Coins and paid gestures** at the table. Documented, [gestures](https://www.pokernow.com/blog/table-gestures-are-live).
- **Repeated confirmations.** Its Nit Game asked twice per cycle until August 2026. Documented, [post](https://www.pokernow.com/blog/nit-game-fewer-confirmation-prompts). Adding chips also shows a warning each time. User-reported, [feedback](https://www.pokernow.com/feedback/7300412628).
- **Log and ledger window covers the table.** User-reported, [feedback](https://www.pokernow.com/feedback/6385086540).
- **Site menu:** 11 or more sections, including clubs, sit and go, heads up, highlights and themes. Documented, [home page](https://www.pokernow.com/).
- **No clear way to end a game.** User-reported, [feedback](https://www.pokernow.com/feedback/5031617155).

## 7. Mixed games

- **Variants:** No Limit Hold'em, Pot Limit Omaha Hi, and Pot Limit Omaha Hi/Lo. Documented, [home page](https://www.pokernow.com/).
- **5-card Omaha** also exists. User-reported, [request 1](https://www.pokernow.com/feedback/4305670885), [request 2](https://www.pokernow.com/feedback/3180863077).
- **Extras:** bomb pots, double board, 7-2 bounty, straddle, Nit Game. Documented, [home page](https://www.pokernow.com/). Several are paid.
- **Not offered:** stud, razz, draw, badugi and limit games. Players keep asking for them. User-reported, [mixed games](https://www.pokernow.com/feedback/0807356254), [HORSE](https://www.pokernow.com/feedback/9573701079), [stud and draw](https://www.pokernow.com/feedback/2683166361).
- **Rotation:** some rotation between its Hold'em and Omaha games seems to exist. One group complains it always restarts at Hold'em after a break. Inferred from [feedback](https://www.pokernow.com/feedback/9035044373). I found no official description of how it works.
- **Rotation requests:** a set number of hands per game, and dealer's choice. User-reported, [rotation](https://www.pokernow.com/feedback/5106692823), [dealer's choice](https://www.pokernow.com/feedback/1553087430).
- **Which game is this?** Players find Omaha and Omaha Hi/Lo hard to tell apart, and ask for a different felt colour. User-reported, [felt](https://www.pokernow.com/feedback/1716277959), [name](https://www.pokernow.com/feedback/0729607503).

This is our opening. Real rotation, a loud "game changed" moment, and a rotation that survives a break are all things its users ask for.

---

# Proposals for us

These are design choices, not findings.

## (a) Join state machine

**Rules**
1. The link only lets you ask. It never shows the table.
2. The host approves every new person. A timer, a full queue or a missing host never approves anyone.
3. The server decides what each person receives. Before approval that is only the table name, the host's name and your own request status.
4. A person is a server-side membership, not a nickname. The browser holds a random secret in a Secure, HttpOnly cookie. The server stores only its hash.

| State | Sees | Moves to |
|---|---|---|
| **Visitor** | Table name, host name, form for name, stack and a short note | Pending |
| **Pending** | "Waiting for the host", own request, cancel button | Approved, Declined, Expired, Visitor (cancel) |
| **Approved** | Table, public cards, seat map. No hole cards | Seated, Left, Removed |
| **Seated** | Own cards and public state | Away, Disconnected, Left, Removed |
| **Away** | Same as seated | Seated, Left, Removed |
| **Disconnected** | Nothing until reconnect | Seated, Away, Left |
| **Left** | Nothing live | Approved, by returning with the same cookie. The host still approves chips |
| **Declined** | "The host did not let you in" | Pending, once, after 2 minutes |
| **Expired** | "Nobody answered. Ask again?" | Pending |
| **Removed** | "You were removed from this table" | Nothing, unless the host undoes it |

**Host's side**
- A quiet card at the edge of the table, never over the cards or buttons. It shows name, note, asked stack, and "New" or "Played here before".
- Three actions: Approve, Approve with a different stack, Decline. Decline has a "do not ask again" choice.
- If the host changes the stack, the player sees the new amount and accepts it before sitting.
- The server picks a random open seat for late arrivals by default. The host can allow choosing.
- Names must be unique at the table. Lookalike letters count as the same name.

**Reconnect**
- Same browser: straight back to the seat, no approval.
- In a hand, the normal clock runs. When it ends the server checks if it can, otherwise folds.
- After one timeout while disconnected, the player becomes Away. Later turns are check/fold at once.
- Seat held 15 minutes, then the player is stood up. Their chips stay recorded.

**Second device**
- The seated device shows a one-time QR code. It works once, for 2 minutes. No host approval, because the player already proved who they are.
- Both devices show the same seat. The first valid action wins. The player can sign out other devices.

**Cleared browser or lost phone**
- The person picks "I was already playing", which sends a special request naming the seat.
- The host sees a clear warning: "This gives them Sam's seat and chips. Check with Sam first."
- If the old device is still connected, the request is refused and the old device is told.
- Approval starts at the next hand, so a wrong approval never exposes cards in play. All old devices are signed out.
- The host's own way back is a recovery code, shown once when the table is created.

**Request spam**
- One live request per browser. Asking again edits it.
- Declined twice means blocked for that table from that browser.
- Cookies can be cleared, so also limit requests by network address: 5 per 10 minutes. Friends in one house share an address, so slow them down instead of banning them.
- At most 20 waiting requests per table. Further visitors see "The waiting list is full".
- Sound plays for the first waiting request only, at most once every 30 seconds.
- The host can lock the table to new requests, or replace the link. A new link does not affect people already approved.

**Absent host**
- Requests wait, and expire after 30 minutes. The visitor sees "The host is away".
- The host can name co-hosts in advance. Co-hosts can approve.
- With no co-host, the game goes on for people already seated. After 5 minutes the longest-seated player may pause, resume and end the game. They cannot approve anyone or change chips.
- The host gets full control back on return.

**Must pass before launch**
- Visitor, Pending, Declined, Expired and Removed sessions receive no player names, stacks, cards, chat or log, on any endpoint or socket.
- Removing someone closes their open sockets immediately.
- A used or expired QR code fails. A guessed table ID gives the same answer as a table that does not exist.

## (b) Sound list

These are original recipes. They do not imitate PokerNow, whose sounds I have not heard. They are untested starting points and need tuning by ear.

**Shared setup:** every sound goes through a group volume, then a master volume, then a gentle limiter (DynamicsCompressor). Attack 2 to 5 ms to avoid clicks. "Noise" is one second of generated white noise, reused. Vary pitch by up to 4% each time so repeats do not grate.

| # | Event | Recipe | Default |
|---|---|---|---|
| 1 | Your turn | Two sine notes, 587 then 880 Hz, 90 ms each, 60 ms apart, 250 ms fade, peak 0.25 | On |
| 2 | Time nearly out | Triangle 440 Hz, 60 ms, played twice 150 ms apart. Once, at 5 seconds left | On |
| 3 | Check | Two knocks 90 ms apart: sine falling 180 to 110 Hz over 50 ms, plus 10 ms of noise low-passed at 900 Hz | On |
| 4 | Bet or call | Three chip clicks 35 ms apart: noise band-passed near 3.5 kHz (Q 8), 25 ms, plus a quiet 2.1 kHz sine, 30 ms | On |
| 5 | Raise | Sound 4 with five clicks, each 5% higher in pitch, then a 140 Hz sine thump, 60 ms | On |
| 6 | Fold | Noise low-passed, sweeping 1.8 kHz to 500 Hz over 120 ms, peak 0.08 | On, quiet |
| 7 | Card dealt | Noise band-passed at 2.5 kHz (Q 1), 40 ms, peak 0.08. At most one every 70 ms | On, quiet |
| 8 | Pot won | Eight chip clicks over 350 ms, slowing down, then a soft 523 Hz sine, 200 ms | On |
| 9 | Game changed | Triangle notes 392, 494 and 587 Hz, 110 ms each, 300 ms fade. Pair with a banner | On |
| 10 | Seat request (host only) | Two sine notes, 660 then 550 Hz, 80 ms each, peak 0.15 | On |
| 11 | Chat message | One sine at 1 kHz, 40 ms, peak 0.06 | **Off** |
| 12 | Someone joins or leaves | Sine sliding 330 to 440 Hz to join, reversed to leave, 120 ms, peak 0.08 | **Off** |

**Controls**
- One mute button always visible on the table. It silences everything, with no exceptions.
- One volume slider, and three switches: alerts (1, 2, 10), table (3 to 9), social (11, 12).
- Browsers block sound until the user clicks something. Start audio on the "Ask to join" or "Sit" press.
- Restart audio when the tab returns. Drop missed sounds, never play them in a burst.
- Every sound also has a visual cue. Turn alerts also change the tab title.

## (c) Copy five, cut five

**Copy in spirit**
1. A link opens in the browser, with no account and no download. Ours opens a request page.
2. Few, large, clear action buttons that show their keys, with obvious seat states.
3. Alerts kept separate from table sounds, so you can keep "your turn" and silence the rest.
4. The live ledger of buy-ins, buy-outs and net.
5. Anything unusual is visible and agreed: the red felt for spectators, everyone's yes for run it twice.

**Cut**
1. Ads, coins, paid tiers and paid gestures.
2. Popups and windows over the cards, and repeated confirmations.
3. Loud emoji sounds and chat beeps.
4. The wider site menu: clubs, rankings, highlights, themes, AI commentary.
5. Live hole-card spectating. It is a leak risk by design, and we want nothing private to leave the server.

**Fix, do not copy**
- Confirm-raise must never appear where Fold was.
- A missing host must not freeze the table.
- Hosts must see who is asking.
- Offline players must not hold up every hand.

## Open checks

Someone should open their own PokerNow table with two browsers and note:
1. What an unapproved visitor sees.
2. What pending and rejected people see.
3. How the host is alerted.
4. Whether the host can edit a requested stack.
5. How the sounds actually sound, especially the ones the owner likes.
6. Pre-actions, 4-colour deck and phone layout.
7. How its rotation setting works.
