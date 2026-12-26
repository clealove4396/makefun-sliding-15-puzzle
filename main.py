"""Sliding 15-puzzle: exact minimum number of single-tile slides, per board.

Method: A* search guided by disjoint additive pattern databases, maximized
over two partitions. The 15 tiles are partitioned into three groups of
five. For each group a precomputed table gives, for every placement of
the blank and the group's five tiles, the minimum number of moves of
those tiles needed to bring them home (blank moves that slide a
non-group tile are free in the table's abstract puzzle). Each real move
slides exactly one tile, which belongs to exactly one group, so the
three table values sum to a lower bound on the moves still needed.

The same three tables also bound the board reflected across the main
diagonal (cells and tile labels transposed; the goal board is invariant
under this reflection), which amounts to a second, different partition
of the tiles at no extra storage. The bound used is the maximum of the
two partition sums; a maximum of admissible bounds is admissible, and
A* with it proves the optimum it returns.

Tables are stored in tables.txt in factored form: each group's value is
a base value depending only on the five tiles' cells, plus a small
correction depending also on the blank's cell. The base tables are
LZMA-compressed and the correction tables zlib-compressed, both
base64-encoded, one per line. Group values are memoised by the packed
cells of blank and tiles, shared across the boards of a file.

Search details: boards and group keys are nibble-packed ints updated by
xor. When a tile slides, only its own group's table value can change:
in the other two groups the move is a reversible zero-cost blank move,
so their values are unchanged. The bound therefore updates with one
table lookup per partition instead of three. The frontier is a flat
list of buckets indexed by (f, h), smallest h first within an f.

Input: the single file in the input directory holds 1..14 boards back
to back, four lines of four integers each (0 is the blank). One answer
line per board is written to the matching file in the output directory.
"""

import base64
import lzma
import os
import sys
import zlib

# Tile groups of the partition.
GROUPS = ((1, 2, 3, 4, 5), (6, 7, 8, 9, 10), (11, 12, 13, 14, 15))
GROUP_OF = [0] * 16
for _gi, _group in enumerate(GROUPS):
    for _tile in _group:
        GROUP_OF[_tile] = _gi

# Neighbour cells of each cell (blank moves).
NEIGH = []
for _cell in range(16):
    _row, _col = divmod(_cell, 4)
    _near = []
    if _row > 0:
        _near.append(_cell - 4)
    if _row < 3:
        _near.append(_cell + 4)
    if _col > 0:
        _near.append(_cell - 1)
    if _col < 3:
        _near.append(_cell + 1)
    NEIGH.append(tuple(_near))
NEIGH = tuple(NEIGH)

# Diagonal reflection: cell (r, c) <-> (c, r); a tile is relabelled to
# the tile whose goal cell is the reflection of its own goal cell.
TCELL = tuple((c % 4) * 4 + c // 4 for c in range(16))
TTILE = (0,) + tuple(TCELL[t - 1] + 1 for t in range(1, 16))

BASE_SIZE = 524160    # P(16, 5): placements of five tiles
EXTRA_SIZE = 5765760  # P(16, 6): placements of blank and five tiles

LT = tuple((1 << p) - 1 for p in range(16))
BIT = tuple(1 << p for p in range(16))

# Bit offset, inside the packed group keys, of each tile's cell nibble.
KEYOFF = [0] * 16
for _gi, _group in enumerate(GROUPS):
    for _si, _tile in enumerate(_group):
        KEYOFF[_tile] = 24 * _gi + 4 * (_si + 1)

# Rank-prefix table for three distinct cells packed in 12 bits:
# PREFIX[i] = (a*15 + b)*14 + c where a, b, c are the cells adjusted
# for earlier cells; PMASK[i] is the occupied-cell mask. This speeds
# up the permutation ranks needed on memo misses.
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

# Precomputed moves. Group keys are stored with the blank nibble
# cleared (the blank is inserted only when a group value is queried),
# so a move xors only the slid tile's nibble in its group's key.
# MOVES[blank] holds, per neighbour cell: the cell, the bit shift of
# its tile in the packed board, and per-tile tuples of xor masks for
# the board and for both partitions' keys, plus the bit shifts of the
# affected group values inside the packed value word of a node.
MOVES = []
for _blank in range(16):
    _ms = []
    for _cell in NEIGH[_blank]:
        _d = _blank ^ _cell
        _d2 = TCELL[_blank] ^ TCELL[_cell]
        _bdm = tuple((t << (4 * _blank)) | (t << (4 * _cell))
                     for t in range(16))
        _km = tuple(_d << KEYOFF[t] for t in range(16))
        _km2 = tuple(_d2 << KEYOFF[TTILE[t]] for t in range(16))
        _vs = tuple(7 * GROUP_OF[t] for t in range(16))
        _vs2 = tuple(21 + 7 * GROUP_OF[TTILE[t]] for t in range(16))
        _ms.append((_cell, 4 * _cell, _bdm, _km, _km2, _vs, _vs2))
    # Indexed by previous blank cell as well: the move straight back
    # to the parent board is never useful and is excluded outright.
    MOVES.append(tuple(tuple(m for m in _ms if m[0] != _prev)
                       for _prev in range(16)))
MOVES = tuple(MOVES)


def load_tables():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "tables.txt"), "rb") as fh:
        base_line, extra_line = fh.read().split()
    base = lzma.decompress(base64.b64decode(base_line))
    extra = zlib.decompress(base64.b64decode(extra_line))
    bases = tuple(base[i * BASE_SIZE:(i + 1) * BASE_SIZE] for i in range(3))
    extras = tuple(extra[i * EXTRA_SIZE:(i + 1) * EXTRA_SIZE]
                   for i in range(3))
    return bases, extras


class Solver:
    """Bucket A* over packed boards; bound = max of two partition sums.

    A node is (board, keys, reflected_keys, blank, packed) where the
    packed word holds the six current group values (three per
    partition) and the two partition sums, seven bits each, so the
    bound of a child is updated from its parent's with one memo lookup
    per partition.
    """

    def __init__(self, bases, extras):
        self.bases = bases
        self.extras = extras
        self.memo = ({}, {}, {})

    def group_value(self, gi, key):
        """Table value for group gi; key packs blank then tile cells."""
        v = self.memo[gi].get(key)
        if v is None:
            p4 = (key >> 16) & 15
            p5 = (key >> 20) & 15
            # Base rank: five tile cells (key nibbles 1..5).
            i = (key >> 4) & 0xFFF
            mask = PMASK[i]
            a4 = p4 - (mask & LT[p4]).bit_count()
            mask |= BIT[p4]
            a5 = p5 - (mask & LT[p5]).bit_count()
            rank5 = (PREFIX[i] * 13 + a4) * 12 + a5
            # Extra rank: blank plus five tile cells (nibbles 0..5).
            i = key & 0xFFF
            mask = PMASK[i]
            p3 = (key >> 12) & 15
            b3 = p3 - (mask & LT[p3]).bit_count()
            mask |= BIT[p3]
            b4 = p4 - (mask & LT[p4]).bit_count()
            mask |= BIT[p4]
            b5 = p5 - (mask & LT[p5]).bit_count()
            rank6 = ((PREFIX[i] * 13 + b3) * 12 + b4) * 11 + b5
            v = self.bases[gi][rank5] + self.extras[gi][rank6]
            self.memo[gi][key] = v
        return v

    def _initial(self, pos, blank):
        """Packed keys (blank nibble cleared) and group values."""
        keys = 0
        vals = []
        for gi, group in enumerate(GROUPS):
            key = 0
            for si, tile in enumerate(group):
                key |= pos[tile] << (4 * (si + 1))
            keys |= key << (24 * gi)
            vals.append(self.group_value(gi, key | blank))
        return keys, vals

    def answer(self, board):
        """board: list of 16 ints, row-major, 0 = blank. Min moves."""
        bd = 0    # tile at each cell, four bits per cell
        pos = [0] * 16
        blank = 0
        for cell, tile in enumerate(board):
            bd |= tile << (4 * cell)
            pos[tile] = cell
            if tile == 0:
                blank = cell
        keys, vals = self._initial(pos, blank)
        rpos = [0] * 16
        for tile in range(16):
            rpos[TTILE[tile]] = TCELL[pos[tile]]
        rkeys, rvals = self._initial(rpos, TCELL[blank])
        h1 = sum(vals)
        h2 = sum(rvals)
        h = h1 if h1 > h2 else h2
        if h == 0:
            return 0
        # Bits 56..59 of the packed word hold the previous blank cell.
        packed = h1 << 42 | h2 << 49 | blank << 56
        for i, x in enumerate(vals + rvals):
            packed |= x << (7 * i)
        # Flat buckets indexed by (f << 6) | h; f and h stay below 128
        # and 64 for boards within the stated optimum bound, and the
        # list is grown on demand regardless.
        buckets = [[] for _ in range(128 * 64)]
        cursor = (h << 6) | h
        buckets[cursor].append((bd, keys, rkeys, blank, packed))
        best_g = {bd: 0}
        bg_get = best_g.get
        group_value = self.group_value
        memo = self.memo
        while True:
            while cursor < len(buckets) and not buckets[cursor]:
                cursor += 1
            if cursor >= len(buckets):
                # Only reachable if the board were unsolvable; the
                # input guarantees solvable boards.
                return -1
            bd, keys, rkeys, blank, packed = buckets[cursor].pop()
            f = cursor >> 6
            hh = cursor & 63
            g = f - hh
            if bg_get(bd, -1) < g:
                continue  # stale entry; a cheaper path to this board won
            if hh == 0:
                return g
            ng = g + 1
            h1 = (packed >> 42) & 127
            h2 = (packed >> 49) & 127
            for cell, shift, bdm, km, km2, vs, vs2 in MOVES[blank][(packed >> 56) & 15]:
                tile = (bd >> shift) & 15
                nb = bd ^ bdm[tile]
                if bg_get(nb, 99) <= ng:
                    continue
                nkeys = keys ^ km[tile]
                nrkeys = rkeys ^ km2[tile]
                gi = GROUP_OF[tile]
                qkey = ((nkeys >> (24 * gi)) & 0xFFFFF0) | cell
                nv = memo[gi].get(qkey)
                if nv is None:
                    nv = group_value(gi, qkey)
                s = vs[tile]
                ov = (packed >> s) & 127
                nh1 = h1 - ov + nv
                gi2 = GROUP_OF[TTILE[tile]]
                qkey = ((nrkeys >> (24 * gi2)) & 0xFFFFF0) | TCELL[cell]
                nv2 = memo[gi2].get(qkey)
                if nv2 is None:
                    nv2 = group_value(gi2, qkey)
                s2 = vs2[tile]
                ov2 = (packed >> s2) & 127
                nh2 = h2 - ov2 + nv2
                nh = nh1 if nh1 > nh2 else nh2
                npacked = (packed ^ ((ov ^ nv) << s) ^ ((ov2 ^ nv2) << s2)
                           ^ ((h1 ^ nh1) << 42) ^ ((h2 ^ nh2) << 49)
                           ^ ((((packed >> 56) & 15) ^ blank) << 56))
                best_g[nb] = ng
                nf = ng + nh
                idx = (nf << 6) | nh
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
        # Local sample check only: the grader always provides the file.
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
