# Table design brief

Private online table for friends, play chips, up to 6 seats, rotating through 8 games:
2-7 Triple Draw, Limit Hold'em, Omaha 8, Razz, Stud, Stud 8, No Limit Hold'em, PLO.
Used on phones (portrait, 390x844) as much as laptops (1440x900).

## Deliverable
One self-contained file per design: `design/tables/NN-slug.html` (inline CSS/JS, no external requests, no libraries).
Each file shows the SAME two scenes, picked by `?scene=stud` (default) or `?scene=plo`, so designs can be compared.
A header comment gives: name, one-line idea, what it borrows from which real sites, its biggest weakness.

### Scene stud (Seven Card Stud, limit 20/40, fifth street, pot 210)
- Maya 1,840: down down Ks 9d 9c, bets 40
- Leo 2,205: folded (showed 4h Jc)
- Priya 960: down down Ah 6h 2s, calls 40
- Sam 3,120: folded (showed 8d 5s)
- Noor: seat empty, "sit here"
- You 1,515: Qs Qd (your down cards, visible only to you) 7s Ts 3s, to act: Fold / Call 40 / Raise to 80
### Scene plo (Pot Limit Omaha, blinds 10/20, turn, pot 460, board Jh Td 4s 8c)
- Maya 1,620 bets 180; Leo folded; Priya 740 all in for 180; Sam folded; Noor seat empty
- You 1,515: Ah Kh Qs 9d, to act: Fold / Call 180 / Raise (min 360, pot-size max 1,180; needs a size control with presets)

## Must have
- The current game, limits, and what is next in the rotation, always visible. This is the product's signature.
- Whose turn and time left; pot; dealer button; stacks; last action per player.
- Up cards vs down cards unmistakable, including which of your OWN cards others can see.
- Buttons stay in the same place in every game. Touch targets at least 44px. No horizontal scroll at 390px.
- Suits distinguishable without colour alone; text contrast at least 4.5:1; visible focus; honours prefers-reduced-motion.
- Theme values as CSS custom properties on :root (--felt, --surface, --text, --accent, --card-face, --card-back, ...),
  because each player will be able to customise felt, card back, deck colours.

## Avoid
- Copying any site's logo, name or artwork. Borrow ideas only.
- Generic AI look: purple gradients, glassmorphism everywhere, glow, emoji as icons.
- Em dashes or filler in copy.
