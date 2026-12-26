"""Sliding 15-puzzle: exact minimum number of single-tile slides, per board.

Method: A* search guided by disjoint additive pattern databases.
The 15 tiles are partitioned into three groups of five. For each group a
precomputed table gives, for every placement of the blank and the group's
five tiles, the minimum number of moves of those tiles needed to bring
them home (blank moves that slide a non-group tile are free in the table's
abstract puzzle). Each real move slides exactly one tile, which belongs to
exactly one group, so the three table values sum to a lower bound on the
moves still needed; A* with that bound proves the optimum it returns.

The tables are stored in tables.txt in a factored form: each group's value
is a base value depending only on the five tiles' cells, plus a small
correction (0, 2 or 4) depending also on the blank's cell. The base tables
are LZMA-compressed and the correction tables zlib-compressed, both
base64-encoded, one per line. Group values are memoised by the packed
cells of blank and tiles, shared across the boards of a file.

Input: the single file in the input directory holds 1..14 boards back to
back, four lines of four integers each (0 is the blank). One answer line
per board is written to the matching file in the output directory.
"""

import base64
import lzma
import os
import sys
import zlib

# Tile groups of the partition.
GROUPS = ((1, 2, 3, 4, 5), (6, 7, 8, 9, 10), (11, 12, 13, 14, 15))

# Neighbour cells of each cell (blank moves).
NEIGH = []
for cell in range(16):
    row, col = divmod(cell, 4)
    near = []
    if row > 0:
        near.append(cell - 4)
    if row < 3:
        near.append(cell + 4)
    if col > 0:
        near.append(cell - 1)
    if col < 3:
        near.append(cell + 1)
    NEIGH.append(tuple(near))
NEIGH = tuple(NEIGH)

BASE_SIZE = 524160    # P(16, 5): placements of five tiles
EXTRA_SIZE = 5765760  # P(16, 6): placements of blank and five tiles

LT = tuple((1 << p) - 1 for p in range(16))
BIT = tuple(1 << p for p in range(16))

# Bit offset, inside the packed group keys, of each tile's cell nibble.
KEYOFF = [0] * 16
for _gi, _group in enumerate(GROUPS):
    for _si, _tile in enumerate(_group):
        KEYOFF[_tile] = 24 * _gi + 4 * (_si + 1)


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


def rank5(p0, p1, p2, p3, p4):
    """Rank of five distinct cells among 16, in P(16,5) order."""
    mask = BIT[p0]
    r = p0 * 32760
    r += (p1 - (mask & LT[p1]).bit_count()) * 2184
    mask |= BIT[p1]
    r += (p2 - (mask & LT[p2]).bit_count()) * 156
    mask |= BIT[p2]
    r += (p3 - (mask & LT[p3]).bit_count()) * 12
    mask |= BIT[p3]
    r += p4 - (mask & LT[p4]).bit_count()
    return r


def rank6(p0, p1, p2, p3, p4, p5):
    """Rank of six distinct cells among 16, in P(16,6) order."""
    mask = BIT[p0]
    r = p0 * 360360
    r += (p1 - (mask & LT[p1]).bit_count()) * 24024
    mask |= BIT[p1]
    r += (p2 - (mask & LT[p2]).bit_count()) * 1716
    mask |= BIT[p2]
    r += (p3 - (mask & LT[p3]).bit_count()) * 132
    mask |= BIT[p3]
    r += (p4 - (mask & LT[p4]).bit_count()) * 11
    mask |= BIT[p4]
    r += p5 - (mask & LT[p5]).bit_count()
    return r


class Solver:
    """A* over packed boards, bound = sum of the three group table values.

    Boards and tile positions are packed four bits per cell into ints.
    Each group's key packs the blank's cell and its five tiles' cells,
    four bits each; the three keys are packed into one int and updated
    with xor when a tile slides. Group values are memoised by key.
    The frontier is bucketed by f = g + h; inside a bucket the smallest
    h (deepest node) expands first.
    """

    def __init__(self, bases, extras):
        self.bases = bases
        self.extras = extras
        self.memo = ({}, {}, {})

    def group_value(self, gi, key):
        v = self.memo[gi].get(key)
        if v is None:
            p0 = key & 15
            p1 = (key >> 4) & 15
            p2 = (key >> 8) & 15
            p3 = (key >> 12) & 15
            p4 = (key >> 16) & 15
            p5 = (key >> 20) & 15
            v = (self.bases[gi][rank5(p1, p2, p3, p4, p5)]
                 + self.extras[gi][rank6(p0, p1, p2, p3, p4, p5)])
            self.memo[gi][key] = v
        return v

    def bound(self, keys):
        k0 = keys & 0xFFFFFF
        k1 = (keys >> 24) & 0xFFFFFF
        k2 = keys >> 48
        memo = self.memo
        try:
            return memo[0][k0] + memo[1][k1] + memo[2][k2]
        except KeyError:
            return (self.group_value(0, k0) + self.group_value(1, k1)
                    + self.group_value(2, k2))

    def answer(self, board):
        """board: list of 16 ints, row-major, 0 = blank. Returns min moves."""
        bd = 0    # tile at each cell, four bits per cell
        pos = 0   # cell of each tile, four bits per tile
        blank = 0
        for cell, tile in enumerate(board):
            bd |= tile << (4 * cell)
            pos |= cell << (4 * tile)
            if tile == 0:
                blank = cell
        keys = 0
        for gi, group in enumerate(GROUPS):
            key = blank
            for si, tile in enumerate(group):
                key |= ((pos >> (4 * tile)) & 15) << (4 * (si + 1))
            keys |= key << (24 * gi)
        h = self.bound(keys)
        if h == 0:
            return 0
        # buckets[f] maps h to a stack of (board, pos, keys, blank) nodes.
        buckets = {h: {h: [(bd, pos, keys, blank)]}}
        best_g = {bd: 0}
        f = h
        while True:
            while f not in buckets or not buckets[f]:
                f += 1
            bucket = buckets[f]
            hh = min(bucket)
            stack = bucket[hh]
            bd, pos, keys, blank = stack.pop()
            if not stack:
                del bucket[hh]
            g = f - hh
            if best_g.get(bd, -1) < g:
                continue  # stale entry; a cheaper path to this board won
            if hh == 0:
                return g
            ng = g + 1
            memo0, memo1, memo2 = self.memo
            group_value = self.group_value
            for cell in NEIGH[blank]:
                tile = (bd >> (4 * cell)) & 15
                nb = bd ^ (tile << (4 * blank)) ^ (tile << (4 * cell))
                if best_g.get(nb, 99) <= ng:
                    continue
                d = blank ^ cell
                npos = pos ^ (d << (4 * tile)) ^ d
                # Blank's nibble changes in every key; the slid tile's
                # nibble changes in its own group's key.
                nkeys = (keys ^ d ^ (d << 24) ^ (d << 48)
                         ^ (d << KEYOFF[tile]))
                k0 = nkeys & 0xFFFFFF
                k1 = (nkeys >> 24) & 0xFFFFFF
                k2 = nkeys >> 48
                try:
                    nh = memo0[k0] + memo1[k1] + memo2[k2]
                except KeyError:
                    nh = (group_value(0, k0) + group_value(1, k1)
                          + group_value(2, k2))
                best_g[nb] = ng
                nf = ng + nh
                bucket = buckets.get(nf)
                if bucket is None:
                    buckets[nf] = {nh: [(nb, npos, nkeys, cell)]}
                else:
                    stack = bucket.get(nh)
                    if stack is None:
                        bucket[nh] = [(nb, npos, nkeys, cell)]
                    else:
                        stack.append((nb, npos, nkeys, cell))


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
