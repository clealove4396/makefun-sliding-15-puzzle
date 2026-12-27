"""Sliding 15-puzzle: exact minimum number of single-tile slides, per board.

Method: Bucket A* search guided by disjoint additive 6-6-3 pattern databases
(Korf 2002 partition LK3), maximized over two partitions via main-diagonal
reflection.

  Group 0: (1, 5, 6, 9, 10, 13)
  Group 1: (7, 8, 11, 12, 14, 15)  -- locks the goal blank at cell 15
  Group 2: (2, 3, 4)

Each group's pattern database is computed offline by exact 0-1 BFS seeded
strictly from the true goal configuration with the blank at cell 15 (moving a
non-group tile costs 0; moving a group tile costs 1). For each placement of
the group's tiles, the stored value is the minimum abstract cost over all
blank positions (base-only PDB). Because every real move slides exactly one
tile belonging to exactly one group, the sum of the three group values is a
strictly admissible lower bound.

The same three tables also bound the board reflected across the main diagonal
(cells and tile labels transposed; the goal board with blank at cell 15 is
invariant under this reflection). The heuristic h = max(sum1, sum2) is the
maximum of two admissible bounds and is therefore strictly admissible. A*
with best_g tracking (allowing node reopenings) proves the exact optimum
returned; no early termination or approximate bounds are used.

Table encoding: for every placement, (base - manhattan) is a non-negative even
integer, so half-deltas d = (base - manhattan) // 2 fit in 4 bits (max 6).
Packed 4-bit half-deltas for groups 0, 1, and 2 are compressed together with
raw LZMA2 (lc=4, lp=0, pb=1, dict=8 MiB) and base64-encoded in tables.txt.
Base values are reconstructed lazily on memo misses and shared across all
boards in a file. Group 2 has only P(16, 3) = 3360 placements and is expanded
into a 4096-entry lookup list at load time.

Search details: boards and group keys are nibble-packed ints updated by xor.
When a tile slides, only the group containing it changes in each partition,
so h updates with one lookup per partition. Nodes are stored in flat buckets
indexed by (f << 6) | h, popping smallest h first within each f layer.

Input: the single *.in file in MAKEFUN_INPUT_DIR (default /input) holds
1..14 boards back to back (4 lines of 4 space-separated ints; 0 = blank).
Output: one decimal integer per board written to the matching *.out file in
MAKEFUN_OUTPUT_DIR (default /output), using LF newlines.
"""

import base64
import lzma
import os
import sys

GROUPS = (
    (1, 5, 6, 9, 10, 13),
    (7, 8, 11, 12, 14, 15),
    (2, 3, 4),
)

GROUP_OF = [0] * 16
for _gi, _g in enumerate(GROUPS):
    for _t in _g:
        GROUP_OF[_t] = _gi

# Diagonal reflection: cell (r, c) <-> (c, r); tile relabelled to match goal.
TCELL = tuple((c % 4) * 4 + c // 4 for c in range(16))
TTILE = (0,) + tuple(TCELL[t - 1] + 1 for t in range(1, 16))

NEIGH = []
for _c in range(16):
    _r, _col = divmod(_c, 4)
    _ns = []
    if _r > 0:
        _ns.append(_c - 4)
    if _r < 3:
        _ns.append(_c + 4)
    if _col > 0:
        _ns.append(_c - 1)
    if _col < 3:
        _ns.append(_c + 1)
    NEIGH.append(tuple(_ns))
NEIGH = tuple(NEIGH)

LT = tuple((1 << p) - 1 for p in range(16))
BIT = tuple(1 << p for p in range(16))

# Rank-prefix table for 3 distinct cells packed in 12 bits (c0 | c1<<4 | c2<<8).
PREFIX = [0] * 4096
PMASK = [0] * 4096
for _a in range(16):
    for _b in range(16):
        if _b == _a:
            continue
        _bb = _b - (_a < _b)
        for _c in range(16):
            if _c == _a or _c == _b:
                continue
            _cc = _c - (_a < _c) - (_b < _c)
            _i = _a | (_b << 4) | (_c << 8)
            PREFIX[_i] = (_a * 15 + _bb) * 14 + _cc
            PMASK[_i] = BIT[_a] | BIT[_b] | BIT[_c]
PREFIX = tuple(PREFIX)
PMASK = tuple(PMASK)


def _make_md12(tiles3):
    goals = [t - 1 for t in tiles3]
    md = [
        tuple(abs(c // 4 - g // 4) + abs(c % 4 - g % 4) for c in range(16))
        for g in goals
    ]
    out = [0] * 4096
    m0, m1, m2 = md
    for a in range(16):
        ma = m0[a]
        for b in range(16):
            mab = ma + m1[b]
            for c in range(16):
                out[a | (b << 4) | (c << 8)] = mab + m2[c]
    return tuple(out)


MD0_LO = _make_md12(GROUPS[0][:3])
MD0_HI = _make_md12(GROUPS[0][3:])
MD1_LO = _make_md12(GROUPS[1][:3])
MD1_HI = _make_md12(GROUPS[1][3:])
MD2_ALL = _make_md12(GROUPS[2])

LO_NIB2 = tuple((b & 15) << 1 for b in range(256))
HI_NIB2 = tuple((b >> 4) << 1 for b in range(256))

# Bit offsets inside a 60-bit packed partition key word:
#   group 0: bits 0..23   (6 nibbles)
#   group 1: bits 24..47  (6 nibbles)
#   group 2: bits 48..59  (3 nibbles)
G_KOFF = (0, 24, 48)
KEYOFF = [0] * 16
for _gi, _g in enumerate(GROUPS):
    for _si, _t in enumerate(_g):
        KEYOFF[_t] = G_KOFF[_gi] + 4 * _si

# Precomputed moves per (blank, prev_blank); the immediate reverse move is excluded.
# Packed node word layout (6-bit fields for group values & sums, 4-bit prev blank):
#   v0: 0..5, v1: 6..11, v2: 12..17
#   rv0: 18..23, rv1: 24..29, rv2: 30..35
#   h1: 36..41, h2: 42..47, prev: 48..51
MOVES = []
for _blank in range(16):
    _ms = []
    for _cell in NEIGH[_blank]:
        _d = _blank ^ _cell
        _d2 = TCELL[_blank] ^ TCELL[_cell]
        _bdm = tuple((t << (4 * _blank)) | (t << (4 * _cell)) for t in range(16))
        _km = tuple(_d << KEYOFF[t] for t in range(16))
        _km2 = tuple(_d2 << KEYOFF[TTILE[t]] for t in range(16))
        _vs = tuple(6 * GROUP_OF[t] for t in range(16))
        _vs2 = tuple(18 + 6 * GROUP_OF[TTILE[t]] for t in range(16))
        _g1 = tuple(GROUP_OF[t] for t in range(16))
        _g2 = tuple(GROUP_OF[TTILE[t]] for t in range(16))
        _ms.append((_cell, 4 * _cell, _bdm, _km, _km2, _vs, _vs2, _g1, _g2))
    MOVES.append(tuple(tuple(m for m in _ms if m[0] != _prev) for _prev in range(16)))
MOVES = tuple(MOVES)

D6_LEN = 2882880  # P(16, 6) // 2
D3_LEN = 1680     # P(16, 3) // 2
LZMA_FILTERS = [{"id": lzma.FILTER_LZMA2, "lc": 4, "lp": 0, "pb": 1, "dict_size": 1 << 23}]


def load_tables():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "tables.txt"), "rb") as fh:
        raw = lzma.decompress(
            base64.b64decode(fh.read().strip()),
            format=lzma.FORMAT_RAW,
            filters=LZMA_FILTERS,
        )
    d0 = raw[:D6_LEN]
    d1 = raw[D6_LEN:2 * D6_LEN]
    d2 = raw[2 * D6_LEN:2 * D6_LEN + D3_LEN]
    t2 = [0] * 4096
    md2 = MD2_ALL
    for a in range(16):
        for b in range(16):
            if b == a:
                continue
            for c in range(16):
                if c == a or c == b:
                    continue
                i = a | (b << 4) | (c << 8)
                r = PREFIX[i]
                byte = d2[r >> 1]
                t2[i] = md2[i] + (HI_NIB2[byte] if (r & 1) else LO_NIB2[byte])
    return d0, d1, t2


class Solver:
    """Bucket A* with LK3 6-6-3 additive PDB and diagonal reflection."""

    def __init__(self, d0, d1, t2):
        self.d0 = d0
        self.d1 = d1
        self.t2 = t2
        self.memo0 = {}
        self.memo1 = {}

    def _lookup(self, gi, key):
        memo = self.memo0 if gi == 0 else self.memo1
        v = memo.get(key)
        if v is None:
            lo = key & 0xFFF
            hi = key >> 12
            mask = PMASK[lo]
            p3 = hi & 15
            p4 = (hi >> 4) & 15
            p5 = hi >> 8
            b3 = p3 - (mask & LT[p3]).bit_count()
            mask |= BIT[p3]
            b4 = p4 - (mask & LT[p4]).bit_count()
            mask |= BIT[p4]
            b5 = p5 - (mask & LT[p5]).bit_count()
            r = ((PREFIX[lo] * 13 + b3) * 12 + b4) * 11 + b5
            if gi == 0:
                byte = self.d0[r >> 1]
                v = MD0_LO[lo] + MD0_HI[hi] + (HI_NIB2[byte] if (r & 1) else LO_NIB2[byte])
            else:
                byte = self.d1[r >> 1]
                v = MD1_LO[lo] + MD1_HI[hi] + (HI_NIB2[byte] if (r & 1) else LO_NIB2[byte])
            memo[key] = v
        return v

    def _initial(self, pos):
        k0 = k1 = k2 = 0
        for si, t in enumerate(GROUPS[0]):
            k0 |= pos[t] << (4 * si)
        for si, t in enumerate(GROUPS[1]):
            k1 |= pos[t] << (4 * si)
        for si, t in enumerate(GROUPS[2]):
            k2 |= pos[t] << (4 * si)
        v0 = self._lookup(0, k0)
        v1 = self._lookup(1, k1)
        v2 = self.t2[k2]
        return k0 | (k1 << 24) | (k2 << 48), (v0, v1, v2)

    def answer(self, board):
        """Return exact minimum single-tile slides to solve board (0 = blank)."""
        bd = 0
        pos = [0] * 16
        blank = 0
        for cell, tile in enumerate(board):
            bd |= tile << (4 * cell)
            pos[tile] = cell
            if tile == 0:
                blank = cell
        keys, vals = self._initial(pos)
        rpos = [0] * 16
        for tile in range(16):
            rpos[TTILE[tile]] = TCELL[pos[tile]]
        rkeys, rvals = self._initial(rpos)
        h1 = vals[0] + vals[1] + vals[2]
        h2 = rvals[0] + rvals[1] + rvals[2]
        h = h1 if h1 > h2 else h2
        if h == 0:
            return 0
        packed = (
            vals[0] | (vals[1] << 6) | (vals[2] << 12)
            | (rvals[0] << 18) | (rvals[1] << 24) | (rvals[2] << 30)
            | (h1 << 36) | (h2 << 42) | (blank << 48)
        )
        buckets = [[] for _ in range(4608)]
        cursor = (h << 6) | h
        buckets[cursor].append((bd, keys, rkeys, blank, packed))
        best_g = {bd: 0}
        bg_get = best_g.get
        memo0 = self.memo0
        memo1 = self.memo1
        m0_get = memo0.get
        m1_get = memo1.get
        d0 = self.d0
        d1 = self.d1
        t2 = self.t2
        MOVES_ = MOVES
        PREFIX_ = PREFIX
        PMASK_ = PMASK
        LT_ = LT
        BIT_ = BIT
        MD0_LO_ = MD0_LO
        MD0_HI_ = MD0_HI
        MD1_LO_ = MD1_LO
        MD1_HI_ = MD1_HI
        LO_ = LO_NIB2
        HI_ = HI_NIB2
        while True:
            while cursor < len(buckets) and not buckets[cursor]:
                cursor += 1
            if cursor >= len(buckets):
                return -1
            bd, keys, rkeys, blank, packed = buckets[cursor].pop()
            hh = cursor & 63
            g = (cursor >> 6) - hh
            if bg_get(bd, -1) < g:
                continue
            if hh == 0:
                return g
            ng = g + 1
            h1 = (packed >> 36) & 63
            h2 = (packed >> 42) & 63
            prev = (packed >> 48) & 15
            for cell, shift, bdm, km, km2, vs, vs2, g1_t, g2_t in MOVES_[blank][prev]:
                tile = (bd >> shift) & 15
                nb = bd ^ bdm[tile]
                if bg_get(nb, 99) <= ng:
                    continue
                nkeys = keys ^ km[tile]
                nrkeys = rkeys ^ km2[tile]

                gi = g1_t[tile]
                if gi == 0:
                    qk = nkeys & 0xFFFFFF
                    nv = m0_get(qk)
                    if nv is None:
                        lo = qk & 0xFFF
                        hi = qk >> 12
                        mask = PMASK_[lo]
                        p3 = hi & 15
                        p4 = (hi >> 4) & 15
                        p5 = hi >> 8
                        b3 = p3 - (mask & LT_[p3]).bit_count()
                        mask |= BIT_[p3]
                        b4 = p4 - (mask & LT_[p4]).bit_count()
                        mask |= BIT_[p4]
                        b5 = p5 - (mask & LT_[p5]).bit_count()
                        r = ((PREFIX_[lo] * 13 + b3) * 12 + b4) * 11 + b5
                        byte = d0[r >> 1]
                        nv = MD0_LO_[lo] + MD0_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        memo0[qk] = nv
                elif gi == 1:
                    qk = (nkeys >> 24) & 0xFFFFFF
                    nv = m1_get(qk)
                    if nv is None:
                        lo = qk & 0xFFF
                        hi = qk >> 12
                        mask = PMASK_[lo]
                        p3 = hi & 15
                        p4 = (hi >> 4) & 15
                        p5 = hi >> 8
                        b3 = p3 - (mask & LT_[p3]).bit_count()
                        mask |= BIT_[p3]
                        b4 = p4 - (mask & LT_[p4]).bit_count()
                        mask |= BIT_[p4]
                        b5 = p5 - (mask & LT_[p5]).bit_count()
                        r = ((PREFIX_[lo] * 13 + b3) * 12 + b4) * 11 + b5
                        byte = d1[r >> 1]
                        nv = MD1_LO_[lo] + MD1_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        memo1[qk] = nv
                else:
                    nv = t2[nkeys >> 48]
                s = vs[tile]
                ov = (packed >> s) & 63
                nh1 = h1 - ov + nv

                gi2 = g2_t[tile]
                if gi2 == 0:
                    qk = nrkeys & 0xFFFFFF
                    nv2 = m0_get(qk)
                    if nv2 is None:
                        lo = qk & 0xFFF
                        hi = qk >> 12
                        mask = PMASK_[lo]
                        p3 = hi & 15
                        p4 = (hi >> 4) & 15
                        p5 = hi >> 8
                        b3 = p3 - (mask & LT_[p3]).bit_count()
                        mask |= BIT_[p3]
                        b4 = p4 - (mask & LT_[p4]).bit_count()
                        mask |= BIT_[p4]
                        b5 = p5 - (mask & LT_[p5]).bit_count()
                        r = ((PREFIX_[lo] * 13 + b3) * 12 + b4) * 11 + b5
                        byte = d0[r >> 1]
                        nv2 = MD0_LO_[lo] + MD0_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        memo0[qk] = nv2
                elif gi2 == 1:
                    qk = (nrkeys >> 24) & 0xFFFFFF
                    nv2 = m1_get(qk)
                    if nv2 is None:
                        lo = qk & 0xFFF
                        hi = qk >> 12
                        mask = PMASK_[lo]
                        p3 = hi & 15
                        p4 = (hi >> 4) & 15
                        p5 = hi >> 8
                        b3 = p3 - (mask & LT_[p3]).bit_count()
                        mask |= BIT_[p3]
                        b4 = p4 - (mask & LT_[p4]).bit_count()
                        mask |= BIT_[p4]
                        b5 = p5 - (mask & LT_[p5]).bit_count()
                        r = ((PREFIX_[lo] * 13 + b3) * 12 + b4) * 11 + b5
                        byte = d1[r >> 1]
                        nv2 = MD1_LO_[lo] + MD1_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        memo1[qk] = nv2
                else:
                    nv2 = t2[nrkeys >> 48]
                s2 = vs2[tile]
                ov2 = (packed >> s2) & 63
                nh2 = h2 - ov2 + nv2

                nh = nh1 if nh1 > nh2 else nh2
                npacked = (
                    packed ^ ((ov ^ nv) << s) ^ ((ov2 ^ nv2) << s2)
                    ^ ((h1 ^ nh1) << 36) ^ ((h2 ^ nh2) << 42)
                    ^ ((prev ^ blank) << 48)
                )
                best_g[nb] = ng
                idx = ((ng + nh) << 6) | nh
                if idx >= len(buckets):
                    buckets.extend([] for _ in range(idx - len(buckets) + 4096))
                buckets[idx].append((nb, nkeys, nrkeys, cell, npacked))
                if idx < cursor:
                    cursor = idx


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = []
    if os.path.isdir(in_dir):
        names = [n for n in os.listdir(in_dir) if n.endswith(".in")]
    if names:
        name = names[0]
        with open(os.path.join(in_dir, name), "rb") as fh:
            data = fh.read()
    else:
        name = None
        data = sys.stdin.buffer.read()
    nums = list(map(int, data.split()))
    engine = Solver(*load_tables())
    answers = []
    for i in range(0, len(nums) - 15, 16):
        answers.append(str(engine.answer(nums[i:i + 16])))
    out = ("\n".join(answers) + "\n").encode()
    if name is not None:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, name[:-3] + ".out"), "wb") as fh:
            fh.write(out)
    else:
        sys.stdout.buffer.write(out)


if __name__ == "__main__":
    main()
