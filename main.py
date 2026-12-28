"""Exact optimal 15-puzzle solver (pure Python, standard library only).

Method, in short:
  * Two ways of splitting the fifteen tiles into three groups of five.
    For every group a pattern table was built offline by reverse search
    from the goal (blank on its goal cell), charging one for a move of a
    group tile and zero for any other blank move.  A table entry stores,
    for the blank in the left and in the right half of the board, half of
    (pattern cost - Manhattan distance of the group).  That excess is
    always even, so halving loses nothing.  Keeping the blank's goal
    cell in the reverse search matters: a group holding both neighbours
    of that cell, 12 and 15, then proves extra moves that Manhattan
    distance cannot see.
  * Each split is read directly and transposed (rows swapped with
    columns, tile labels transposed to match), giving four readings.
    A reading sums its three group excesses; the largest reading is a
    lower bound on half of (optimal moves - Manhattan distance).
  * Search runs in rounds of growing bound.  Inside a round a depth
    first stack expands every board whose cost so far plus reading fits
    the bound; a move that overshoots is only noted down and evaluated
    when the next round picks it up, so most overshooting moves are
    never priced at all.  The first goal board met is optimal because
    every smaller bound was exhausted first.
  * A board on the stack carries the twelve table indices of its
    groups; sliding one tile adds a precomputed constant to four of
    them, and the four readings are updated one at a time with an early
    exit as soon as one of them overshoots.
"""

import base64
import gc
import os
import sys
import zlib

# The two tile splits, chosen by enumerating connected groups and then
# local search (single tile swaps between groups) against the mean
# initial bound on practice and random-walk boards.
SPLITS = (
    ((1, 2, 3, 4, 7), (8, 11, 12, 14, 15), (5, 6, 9, 10, 13)),
    ((1, 5, 6, 9, 13), (2, 3, 4, 7, 8), (10, 11, 12, 14, 15)),
)

GOAL = sum(tile << (4 * (tile - 1)) for tile in range(1, 16))
LOW = tuple(v & 15 for v in range(256))   # blank in the first half
HIGH = tuple(v >> 4 for v in range(256))  # blank in the second half


def transposed_cell(cell):
    return (cell % 4) * 4 + cell // 4


def transposed_tile(tile):
    return transposed_cell(tile - 1) + 1


# SLOT[reading][tile] = (index slot, table base, nibble shift).  Readings
# 0 and 2 read splits 0 and 1 directly; readings 1 and 3 read them
# transposed, reusing the same six tables.
SLOT = [[None] * 16 for _ in range(4)]
for split_no, split in enumerate(SPLITS):
    for kind in (0, 1):
        reading = split_no * 2 + kind
        for group_no, group in enumerate(split):
            for place, tile in enumerate(group):
                owner = tile if kind == 0 else transposed_tile(tile)
                SLOT[reading][owner] = (
                    reading * 3 + group_no,
                    (split_no * 3 + group_no) << 20,
                    place * 4,
                )


# MOVES[blank][previous blank] = tuple of (tile cell, updates by tile).
# An update is (away, slot0, delta0, slot1, delta1, slot2, delta2, slot3,
# delta3): "away" is 1 when the sliding tile moves away from its goal
# cell, which is exactly when the round cost grows; the deltas move the
# tile's nibble inside its four group indices.
_STEP = {}
for blank in range(16):
    for cell in (blank - 4, blank - 1, blank + 1, blank + 4):
        if not 0 <= cell < 16:
            continue
        if abs(cell % 4 - blank % 4) + abs(cell // 4 - blank // 4) != 1:
            continue
        updates = [None] * 16
        for tile in range(1, 16):
            home = tile - 1
            before = abs(cell // 4 - home // 4) + abs(cell % 4 - home % 4)
            after = abs(blank // 4 - home // 4) + abs(blank % 4 - home % 4)
            parts = [1 if after > before else 0]
            for reading in range(4):
                slot, _base, shift = SLOT[reading][tile]
                step = blank - cell
                if reading % 2:
                    step = transposed_cell(blank) - transposed_cell(cell)
                parts += [slot, step << shift]
            updates[tile] = tuple(parts)
        _STEP[blank, cell] = (cell, tuple(updates))
MOVES = []
for blank in range(16):
    cells = [cell for cell in (blank - 4, blank - 1, blank + 1, blank + 4)
             if (blank, cell) in _STEP]
    MOVES.append(tuple(
        tuple(_STEP[blank, cell] for cell in cells if cell != previous)
        for previous in range(17)))
del _STEP


def load_table():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "tables.txt"), "rb") as handle:
        packed = base64.b64decode(handle.read())
    return zlib.decompress(packed)


def solve(table, cells):
    position = [0] * 16
    board = 0
    for cell, tile in enumerate(cells):
        board |= tile << (4 * cell)
        position[tile] = cell
    if board == GOAL:
        return 0
    blank = position[0]
    index = [0] * 12
    for split_no, split in enumerate(SPLITS):
        for kind in (0, 1):
            reading = split_no * 2 + kind
            for group_no, group in enumerate(split):
                value = (split_no * 3 + group_no) << 20
                for place, tile in enumerate(group):
                    if kind == 0:
                        cell = position[tile]
                    else:
                        cell = transposed_cell(position[transposed_tile(tile)])
                    value |= cell << (place * 4)
                index[reading * 3 + group_no] = value
    v0 = table[index[0]] + table[index[1]] + table[index[2]]
    v1 = table[index[3]] + table[index[4]] + table[index[5]]
    v2 = table[index[6]] + table[index[7]] + table[index[8]]
    v3 = table[index[9]] + table[index[10]] + table[index[11]]
    across = LOW if blank % 4 < 2 else HIGH
    down = LOW if blank // 4 < 2 else HIGH
    bound = max(across[v0], down[v1], across[v2], down[v3])
    # Stack items: board, blank, previous blank, depth, round cost, the
    # four readings, and the twelve group indices.
    stack = [(board, blank, 16, 0, 0, v0, v1, v2, v3, index)]
    deferred = [[] for _ in range(82)]  # this round's overshoots, by depth
    waiting = []                        # last round's overshoots
    seen = {GOAL: -1}
    while True:
        if stack:
            board, blank, previous, depth, cost, v0, v1, v2, v3, index = stack.pop()
            if seen.get(board, 999) <= depth:
                if board == GOAL:
                    return depth
                continue
            seen[board] = depth
            moves = MOVES[blank][previous]
        elif waiting:
            bucket = waiting[-1]
            if not bucket:
                waiting.pop()
                continue
            item, move = bucket.pop()
            board, blank, previous, depth, cost, v0, v1, v2, v3, index = item
            moves = (move,)
        else:
            bound += 1
            waiting = deferred
            deferred = [[] for _ in range(82)]
            continue
        room = bound - cost
        for move in moves:
            cell, updates = move
            tile = (board >> (4 * cell)) & 15
            away, s0, d0, s1, d1, s2, d2, s3, d3 = updates[tile]
            left = room - away
            across = LOW if cell % 4 < 2 else HIGH
            down = LOW if cell // 4 < 2 else HIGH
            i0 = index[s0] + d0
            w0 = v0 - table[index[s0]] + table[i0]
            if across[w0] <= left:
                i1 = index[s1] + d1
                w1 = v1 - table[index[s1]] + table[i1]
                if down[w1] <= left:
                    i2 = index[s2] + d2
                    w2 = v2 - table[index[s2]] + table[i2]
                    if across[w2] <= left:
                        i3 = index[s3] + d3
                        w3 = v3 - table[index[s3]] + table[i3]
                        if down[w3] <= left:
                            moved = board + (tile << (4 * blank)) - (tile << (4 * cell))
                            if moved == GOAL:
                                return depth + 1
                            nxt = index.copy()
                            nxt[s0] = i0
                            nxt[s1] = i1
                            nxt[s2] = i2
                            nxt[s3] = i3
                            stack.append((moved, cell, blank, depth + 1,
                                          cost + away, w0, w1, w2, w3, nxt))
                            continue
            deferred[depth].append(
                ((board, blank, previous, depth, cost,
                  v0, v1, v2, v3, index), move))



def main():
    gc.disable()
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = []
    if os.path.isdir(in_dir):
        names = [name for name in os.listdir(in_dir) if name.endswith(".in")]
    table = load_table()
    if names:
        for name in names:
            with open(os.path.join(in_dir, name), "rb") as handle:
                numbers = list(map(int, handle.read().split()))
            answers = [str(solve(table, numbers[i:i + 16]))
                       for i in range(0, len(numbers) - 15, 16)]
            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, name[:-3] + ".out"), "w") as handle:
                handle.write("\n".join(answers) + "\n")
    else:
        numbers = list(map(int, sys.stdin.buffer.read().split()))
        answers = [str(solve(table, numbers[i:i + 16]))
                   for i in range(0, len(numbers) - 15, 16)]
        sys.stdout.write("\n".join(answers) + "\n")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
