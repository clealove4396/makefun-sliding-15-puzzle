# Sliding 15-Puzzle Blitz: Fastest Solver

[![make.fun · u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)

Exact optimal solver for the 4x4 sliding 15-puzzle, pure Python
standard library. `python3 main.py` reads boards (four lines of four
integers each, several boards per file) from the input directory or
standard input and writes the minimum number of single-tile slides
for each board, one per line.

## How it works

Two splits of the fifteen tiles into three groups of five:

- `(1, 2, 3, 4, 7) / (8, 11, 12, 14, 15) / (5, 6, 9, 10, 13)`
- `(1, 5, 6, 9, 13) / (2, 3, 4, 7, 8) / (10, 11, 12, 14, 15)`

For each of the six groups, `tables.txt` holds a pattern table built
offline by reverse search from the goal state with the blank on its
goal cell. Moving a group tile costs one, moving any other tile costs
zero, so a table entry is the fewest group-tile moves that bring the
group home. Entries store half of (pattern cost − Manhattan distance)
for the blank in the left and in the right half of the board; the
excess is always even, so nothing is lost by halving.

Each split is read directly and transposed, for four readings in all.
The largest reading bounds half of (optimal moves − Manhattan
distance) from below. Search proceeds in rounds of growing bound:
inside a round, a depth-first stack expands every board that fits the
bound, while moves that overshoot are only noted down and priced when
the next round takes them up. Exhausting a round proves no solution
fits it, so the first goal board reached is optimal.

Boards on the stack carry their twelve group table indices; sliding a
tile adds a precomputed constant to four of them, and the readings
are updated incrementally with an early exit on the first overshoot.

The splits were picked by local search over single-tile swaps between
groups, scoring the mean initial bound on the practice boards and on
random-walk boards. Groups that keep both neighbours of the goal
blank (12 and 15) together turned out to matter most, because the
reverse search then charges for unblocking the goal cell.

## Checking it

On the kit's seven public files every answer matches the reference
output, and on 100 random-walk boards the answers agree with an
independent three-split variant of the same solver. Locally the seven
public files take about 1.25 s in total including interpreter and
table loading, against about 2.3 s for the previous 6-6-3 version
entered from this repository.

MIT license; see `LICENSE`.
