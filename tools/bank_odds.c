/* Blackjack as poker/house.py deals it, written a second time on its own. tools/bank_odds.py compiles, runs and explains it.
   exact: the best play for every hand and bank card, by the cards that are left, without looking at other players' cards. The two hands of a split are worked out one by one,
          which leaves out only that they draw from the same deck.
   book:  every hand somebody can have before 21, with what is best, second best and so on. value: the same count as `exact`, but by the moves read from stdin and not the best ones.
   sim:   rounds with a fixed way to play, several players and a cap.   same: plays decks given on stdin, so it can be held against the real code. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { int decks, hit17, das, hands, aces, surrender; } Rules; /* hands: most after splits. aces: 0 one card each, 1 split aces play on */
static Rules R;
static double max2(double a, double b) { return a > b ? a : b; }

/* ---- exact. Cards are 0 = ace, 1..8 = 2..9, 9 = ten ---- */
static int shoe[10], left_;
static double bankP[6]; /* 17..21, bust */
static void bank_draw(int hard, int ace, double p) {
  int soft = ace && hard <= 11, t = hard + 10 * soft;
  if (t > 17 || (t == 17 && !(soft && R.hit17))) { bankP[t > 21 ? 5 : t - 17] += p; return; }
  for (int c = 0; c < 10; c++) if (shoe[c]) {
    double q = p * shoe[c] / left_; shoe[c]--; left_--; bank_draw(hard + c + 1, ace || !c, q); shoe[c]++; left_++;
  }
}
static double stand(int t, int up) { /* the bank has looked: no blackjack */
  memset(bankP, 0, sizeof bankP);
  int no = up == 0 ? 9 : up == 9 ? 0 : -1, n = left_ - (no < 0 ? 0 : shoe[no]);
  for (int c = 0; c < 10; c++) if (c != no && shoe[c]) {
    double q = (double)shoe[c] / n; shoe[c]--; left_--; bank_draw(up + 1 + c + 1, !up || !c, q); shoe[c]++; left_++;
  }
  double e = bankP[5];
  for (int i = 0; i < 5; i++) e += bankP[i] * (t > 17 + i ? 1 : t < 17 + i ? -1 : 0);
  return e;
}
static double draw_p(int c, int up) { /* that the next card is c, the bank's second one being no blackjack */
  int no = up == 0 ? 9 : up == 9 ? 0 : -1, n = left_;
  if (no < 0) return (double)shoe[c] / n;
  if (c == no) return (double)shoe[c] / (n - 1);
  return (double)shoe[c] / (n - shoe[no]) * (n - shoe[no] - 1) / (n - 1);
}
#define SLOTS (1 << 20)
typedef struct { uint64_t key; double hit, stand; } Memo;
static Memo *memo;
static uint64_t handkey(const int *h, int tag) { uint64_t k = 1 + tag; for (int i = 0; i < 10; i++) k = k * 23 + h[i]; return k; }
static Memo *play(int *h, int hard, int up, int tag);
static double go_on(int *h, int hard, int up, int tag) { Memo *m = play(h, hard, up, tag); return hard + 10 * (h[0] && hard <= 11) == 21 ? m->stand : max2(m->stand, m->hit); }
static double twice(int *h, int hard, int up) {
  double e = 0;
  for (int c = 0; c < 10; c++) if (shoe[c]) {
    double q = draw_p(c, up); int t = hard + c + 1;
    if (t > 21) { e -= q; continue; }
    shoe[c]--; left_--; e += q * stand(t + 10 * ((h[0] || !c) && t <= 11), up); shoe[c]++; left_++;
  }
  return 2 * e;
}
static Memo *play(int *h, int hard, int up, int tag) {
  uint64_t k = handkey(h, tag); size_t i = (k * 0x9E3779B97F4A7C15ull) >> 44;
  while (memo[i].key && memo[i].key != k) i = (i + 1) & (SLOTS - 1);
  if (memo[i].key) return memo + i;
  double e = 0, s = stand(hard + 10 * (h[0] && hard <= 11), up);
  for (int c = 0; c < 10; c++) if (shoe[c]) {
    double q = draw_p(c, up); int t = hard + c + 1;
    if (t > 21) { e -= q; continue; }
    shoe[c]--; left_--; h[c]++; e += q * go_on(h, t, up, tag); h[c]--; shoe[c]++; left_++;
  }
  i = (k * 0x9E3779B97F4A7C15ull) >> 44;
  while (memo[i].key) i = (i + 1) & (SLOTS - 1);
  memo[i] = (Memo){k, e, s};
  return memo + i;
}
static double split_ev(int *h, int a, int up);
static double exact(int verbose) {
  double all = 0;
  memo = malloc(SLOTS * sizeof *memo);
  for (int up = 0; up < 10; up++) {
    for (int i = 0; i < 10; i++) shoe[i] = R.decks * (i == 9 ? 16 : 4);
    int total = 52 * R.decks; left_ = total; memset(memo, 0, SLOTS * sizeof *memo);
    double pu = (double)shoe[up] / left_; shoe[up]--; left_--;
    for (int a = 0; a < 10; a++) for (int b = a; b < 10; b++) {
      double p = pu * shoe[a] / left_ * (shoe[b] - (a == b)) / (left_ - 1) * (a == b ? 1 : 2);
      shoe[a]--; shoe[b]--; left_ -= 2;
      int no = up == 0 ? 9 : up == 9 ? 0 : -1; double bj = no < 0 ? 0 : (double)shoe[no] / left_, e;
      int h[10] = {0}; h[a]++; h[b]++;
      if (!a && b == 9) e = 1.5 * (1 - bj);
      else {
        int hard = a + b + 2; Memo *m = play(h, hard, up, 0);
        double best = m->stand; char w = 'S';
        if (m->hit > best) best = m->hit, w = 'H';
        double d = twice(h, hard, up); if (d > best) best = d, w = 'D';
        if (R.surrender && -.5 > best) best = -.5, w = 'R';
        if (a == b && R.hands > 1) {
          double s = split_ev(h, a, up); if (s > best) best = s, w = 'P';
        }
        if (verbose) printf("%d %d %d %c\n", up + 1, a + 1, b + 1, w);
        e = -bj + (1 - bj) * best;
      }
      all += p * e; shoe[a]++; shoe[b]++; left_ += 2;
    }
  }
  free(memo);
  return all;
}

/* ---- the book. A line is: bank card, split card or 0, how many of each card, the moves from the best to the worst: S H D P ---- */
static uint64_t bookkey(const int *h, int up, int tag) { return handkey(h, tag) * 10 + up; }
typedef struct { uint64_t key; char move; } Said;
static Said *said;
static Said *find(uint64_t k) { size_t i = (k * 0x9E3779B97F4A7C15ull) >> 44; while (said[i].key && said[i].key != k) i = (i + 1) & (SLOTS - 1); return said + i; }
static void line(int *h, int hard, int up, int tag, int n) {
  Memo *m = play(h, hard, up, tag);
  double e[4] = {m->stand, m->hit, 0, 0}; char w[5] = "SHDP"; int k = 2;
  if (n == 2) { e[k++] = twice(h, hard, up); if (!tag) for (int a = 0; a < 10; a++) if (h[a] == 2) e[k++] = split_ev(h, a, up); }
  w[k] = 0;
  for (int i = 1; i < k; i++) for (int j = i; j && e[j] > e[j - 1]; j--) { double x = e[j]; char y = w[j]; e[j] = e[j - 1]; w[j] = w[j - 1]; e[j - 1] = x; w[j - 1] = y; }
  printf("%d %d ", up + 1, tag);
  for (int i = 0; i < 10; i++) printf("%d%s", h[i], i < 9 ? "," : " ");
  puts(w);
}
static void lines(int *h, int hard, int up, int tag, int n, int from) {
  if (n >= 2 && hard + 10 * (h[0] && hard <= 11) < 21) line(h, hard, up, tag, n);
  for (int c = from; c < 10; c++) if (shoe[c] && hard + c + 1 < 21) { shoe[c]--; left_--; h[c]++; lines(h, hard + c + 1, up, tag, n + 1, c); h[c]--; shoe[c]++; left_++; }
}
static void book(void) {
  memo = malloc(SLOTS * sizeof *memo);
  for (int up = 0; up < 10; up++) {
    for (int i = 0; i < 10; i++) shoe[i] = R.decks * (i == 9 ? 16 : 4);
    left_ = 52 * R.decks - 1; shoe[up]--; memset(memo, 0, SLOTS * sizeof *memo);
    int h[10] = {0};
    lines(h, 0, up, 0, 0, 0);
    for (int a = 0; a < 10; a++) { shoe[a] -= 2; left_ -= 2; h[a] = 1; lines(h, a + 1, up, a + 1, 1, 0); h[a] = 0; shoe[a] += 2; left_ += 2; }
  }
}
/* What a hand is worth when every move is the one that was read. */
static double follow(int *h, int hard, int up, int tag, int n) {
  if (hard + 10 * (h[0] && hard <= 11) == 21) return stand(21, up);
  char w = find(bookkey(h, up, tag))->move;
  if (w == 'S') return stand(hard + 10 * (h[0] && hard <= 11), up);
  if (w == 'D') return twice(h, hard, up);
  if (w == 'P') for (int a = 0; a < 10; a++) if (h[a] == 2) return split_ev(h, a, up);
  if (w != 'H') { fprintf(stderr, "no move for a hand\n"); exit(1); }
  double e = 0;
  for (int c = 0; c < 10; c++) if (shoe[c]) {
    double q = draw_p(c, up); int t = hard + c + 1;
    if (t > 21) { e -= q; continue; }
    shoe[c]--; left_--; h[c]++; e += q * follow(h, t, up, tag, n + 1); h[c]--; shoe[c]++; left_++;
  }
  return e;
}
static int following;
/* Both hands of a split pair. `h` holds the pair. */
static double split_ev(int *h, int a, int up) {
  double s = 0; h[a]--;
  for (int c = 0; c < 10; c++) if (shoe[c]) {
    double q = draw_p(c, up), x; int t = a + 1 + c + 1; shoe[c]--; left_--; h[c]++;
    if (following) x = follow(h, t, up, 1 + a, 2);
    else {
      x = !a && !R.aces ? stand(t + 10 * (t <= 11), up) : go_on(h, t, up, 1 + a);
      if ((a || R.aces) && R.das && t + 10 * (h[0] && t <= 11) != 21) x = max2(x, twice(h, t, up));
    }
    s += q * x; h[c]--; shoe[c]++; left_++;
  }
  h[a]++;
  return 2 * s;
}
static double value(void) {
  said = calloc(SLOTS, sizeof *said); following = 1;
  int up, tag, h[10]; char w[8];
  while (scanf("%d %d %d,%d,%d,%d,%d,%d,%d,%d,%d,%d %7s", &up, &tag, h, h + 1, h + 2, h + 3, h + 4, h + 5, h + 6, h + 7, h + 8, h + 9, w) == 13) { uint64_t k = bookkey(h, up - 1, tag); Said *x = find(k); x->key = k; x->move = w[0]; }
  double all = 0;
  for (up = 0; up < 10; up++) {
    for (int i = 0; i < 10; i++) shoe[i] = R.decks * (i == 9 ? 16 : 4);
    left_ = 52 * R.decks; double pu = (double)shoe[up] / left_; shoe[up]--; left_--;
    for (int a = 0; a < 10; a++) for (int b = a; b < 10; b++) {
      double p = pu * shoe[a] / left_ * (shoe[b] - (a == b)) / (left_ - 1) * (a == b ? 1 : 2);
      shoe[a]--; shoe[b]--; left_ -= 2;
      int no = up == 0 ? 9 : up == 9 ? 0 : -1; double bj = no < 0 ? 0 : (double)shoe[no] / left_;
      int c[10] = {0}; c[a]++; c[b]++;
      all += p * (!a && b == 9 ? 1.5 * (1 - bj) : -bj + (1 - bj) * follow(c, a + b + 2, up, 0, 2));
      shoe[a]++; shoe[b]++; left_ += 2;
    }
  }
  return all;
}

/* ---- rounds. A way to play: action = way(total, soft, pair card or 0, may double, may split, bank card) with aces as 1 ---- */
static uint64_t S[4];
static uint64_t rnd(void) { uint64_t r = ((S[1] * 5) << 7 | (S[1] * 5) >> 57) * 9, t = S[1] << 17; S[2] ^= S[0]; S[3] ^= S[1]; S[1] ^= S[2]; S[0] ^= S[3]; S[2] ^= t; S[3] = S[3] << 45 | S[3] >> 19; return r; }
static int below(int n) { return (int)(((rnd() >> 32) * (uint64_t)n) >> 32); }
typedef struct { int n, hard, ace, first, second, bet, end, natural, split; } Hand; /* end: 1 stands, 2 bust */
static int total_of(const Hand *h) { return h->hard + 10 * (h->ace && h->hard <= 11); }
static int up_; /* 2..11 */
/* The usual chart for two packs, bank stands on 17, double after a split. */
static char chart(int t, int soft, int pair, int d, int sp) {
  int u = up_;
  if (sp) {
    int p = pair;
    if (p == 1 || p == 8) return 'P';
    if ((p == 2 || p == 3) && u <= 7) return 'P';
    if (p == 4 && (u == 5 || u == 6)) return 'P';
    if (p == 6 && u <= 7) return 'P';
    if (p == 7 && u <= 8) return 'P';
    if (p == 9 && u != 7 && u <= 9) return 'P';
  }
  if (soft) {
    if (t >= 19) return 'S';
    if (t == 18) return d && u >= 3 && u <= 6 ? 'D' : u <= 8 ? 'S' : 'H';
    if (d && ((t == 17 && u >= 3 && u <= 6) || ((t == 15 || t == 16) && u >= 4 && u <= 6) || ((t == 13 || t == 14) && (u == 5 || u == 6)))) return 'D';
    return 'H';
  }
  if (t >= 17) return 'S';
  if (t >= 13) return u <= 6 ? 'S' : 'H';
  if (t == 12) return u >= 4 && u <= 6 ? 'S' : 'H';
  if (d && (t == 11 || (t == 10 && u <= 9) || (t == 9 && u <= 6))) return 'D';
  return 'H';
}
/* A sensible friend: no chart. Never hits 12 or more against 2 to 6, stands on 16, doubles 10 and 11 only, never soft hands, stands on soft 18, splits aces and eights. */
static char friend_(int t, int soft, int pair, int d, int sp) {
  int u = up_;
  if (sp && (pair == 1 || pair == 8)) return 'P';
  if (soft) return t >= 18 ? 'S' : 'H';
  if (t >= 16) return 'S';
  if (t >= 12) return u <= 6 ? 'S' : 'H';
  if (d && (t == 10 || t == 11) && u <= 9) return 'D';
  return 'H';
}
static char like_bank(int t, int soft, int pair, int d, int sp) { (void)soft; (void)pair; (void)d; (void)sp; return t >= 17 ? 'S' : 'H'; }
typedef char (*Way)(int, int, int, int, int);

static uint8_t deck[52 * 8]; static int at, size_;
static int fixed;
static int next(void) {
  if (!fixed) { int j = at + below(size_ - at); uint8_t c = deck[j]; deck[j] = deck[at]; deck[at] = c; }
  return deck[at++];
}
static void put(Hand *h) { int c = next(); if (h->n == 0) h->first = c; if (h->n == 1) h->second = c; h->n++; h->hard += c; h->ace |= c == 1; }
static long refused, wanted;
/* One round. bets in even units. net: per player. cap 0: none. */
static void round_(int np, const int *bets, long cap, Way way, long *net) {
  static Hand H[10][8]; int count[10]; Hand bank = {0};
  at = 0;
  for (int i = 0; i < np; i++) { memset(H[i], 0, sizeof H[i]); H[i][0].bet = bets[i]; count[i] = 1; }
  for (int k = 0; k < 2; k++) { for (int i = 0; i < np; i++) put(&H[i][0]); put(&bank); }
  int natural = total_of(&bank) == 21, alive = 0;
  up_ = bank.first == 1 ? 11 : bank.first;
  for (int i = 0; i < np; i++) if (total_of(&H[i][0]) == 21) H[i][0].natural = H[i][0].end = 1;
  if (!natural) {
    for (int i = 0; i < np; i++) for (int j = 0; j < count[i]; j++) while (!H[i][j].end) {
      Hand *h = &H[i][j]; int t = total_of(h);
      if (h->split && h->first == 1 && !R.aces && h->n == 2) { h->end = 1; break; }
      if (t == 21) { h->end = 1; break; }
      long risk = 0;
      for (int a = 0; a < np; a++) for (int b = 0; b < count[a]; b++) risk += H[a][b].end == 2 ? 0 : H[a][b].natural ? H[a][b].bet * 3L / 2 : H[a][b].bet;
      int two = h->n == 2, room = !cap || risk + h->bet <= cap, d = two && (R.das || !h->split), sp = two && h->first == h->second && count[i] < R.hands;
      char w = way(t, h->ace && h->hard <= 11, h->first, d, sp);
      if (w == 'D' || w == 'P') { wanted++; if (!room) { refused++; w = way(t, h->ace && h->hard <= 11, h->first, 0, 0); } }
      if (w == 'S') h->end = 1;
      else if (w == 'P') {
        Hand *o = &H[i][count[i]++]; memset(o, 0, sizeof *o);
        o->first = h->first; o->n = 1; o->hard = h->first; o->ace = h->first == 1; o->bet = h->bet; o->split = 1; *h = *o;
        put(h); put(o);
      } else { if (w == 'D') h->bet *= 2; put(h); if (h->hard > 21) h->end = 2; else if (w == 'D') h->end = 1; }
    }
    for (int i = 0; i < np; i++) for (int j = 0; j < count[i]; j++) alive |= H[i][j].end == 1 && !H[i][j].natural;
    if (alive) while (total_of(&bank) < 17 || (R.hit17 && total_of(&bank) == 17 && bank.ace && bank.hard <= 11)) put(&bank);
  }
  int bt = total_of(&bank);
  for (int i = 0; i < np; i++) {
    net[i] = 0;
    for (int j = 0; j < count[i]; j++) {
      Hand *h = &H[i][j]; int t = total_of(h);
      if (h->natural) net[i] += natural ? 0 : h->bet * 3L / 2;
      else if (h->end == 2 || natural || (bt <= 21 && t < bt)) net[i] -= h->bet;
      else if (bt > 21 || t > bt) net[i] += h->bet;
    }
  }
}
static void fresh(void) { size_ = 52 * R.decks; for (int i = 0; i < size_; i++) { int v = i % 13 + 1; deck[i] = v > 10 ? 10 : v; } }

int main(int argc, char **argv) {
  if (argc < 8) return 2;
  R = (Rules){atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), atoi(argv[6]), atoi(argv[7])};
  if (!strcmp(argv[1], "exact")) { printf("%.6f\n", 100 * exact(argc > 8)); return 0; }
  if (!strcmp(argv[1], "book")) { book(); return 0; }
  if (!strcmp(argv[1], "value")) { printf("%.6f\n", 100 * value()); return 0; }
  Way way = argv[8][0] == 'c' ? chart : argv[8][0] == 'f' ? friend_ : like_bank;
  int np = atoi(argv[9]), bets[10]; long net[10], cap = atol(argv[10]);
  for (int i = 0; i < np; i++) bets[i] = 100;
  if (!strcmp(argv[1], "same")) { /* lines of card values */
    size_ = 52 * R.decks; fixed = 1;
    for (;;) {
      for (int i = 0; i < size_; i++) { int v; if (scanf("%d", &v) != 1) return 0; deck[i] = v; }
      round_(np, bets, cap, way, net);
      for (int i = 0; i < np; i++) printf("%ld ", net[i]);
      puts("");
    }
  }
  long n = atol(argv[11]); S[0] = atol(argv[12]) * 0x9E3779B97F4A7C15ull + 1; S[1] = 7; S[2] = 99; S[3] = 12345; for (int i = 0; i < 50; i++) rnd();
  fresh();
  double sum = 0, sq = 0;
  for (long k = 0; k < n; k++) { round_(np, bets, cap, way, net); double x = 0; for (int i = 0; i < np; i++) x += net[i]; x /= 100. * np; sum += x; sq += x * x; }
  double m = sum / n;
  printf("%.5f %.5f %.3f\n", 100 * m, 100 * sqrt((sq / n - m * m) / n), wanted ? 100. * refused / wanted : 0);
  return 0;
}
