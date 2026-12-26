# Sliding 15-Puzzle Blitz: Fastest Solver

[![make.fun · u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)

An exact solver for the 15-puzzle, built for the make.fun bounty
[Sliding 15-Puzzle Blitz: Fastest Solver](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012).

## Algorithm

The solver proves the optimal number of single-tile slides for every board;
it never stops the search early or guesses.

- **Disjoint additive pattern databases (PDBs).** The 15 tiles are split into
  three groups, {1-5}, {6-10} and {11-15}. For each group, a precomputed table
  gives, for every placement of the blank plus the group's five tiles, the
  minimum number of moves of group tiles needed to bring them home (sliding a
  non-group tile is free, via 0-1 BFS offline). Every slide moves exactly one
  tile belonging to exactly one group, so the sum of the three table values is
  an admissible lower bound.
- **Compact tables.** Each group value is stored as a base part that depends
  only on the five tile positions (minimum over blank positions) plus a small
  blank-dependent extra in {0, 2, 4}. The base tables are LZMA-compressed, the
  extra tables zlib-compressed, both base64-encoded one per line in
  `tables.txt`, so the whole repository stays under 1 MiB.
- **Reflected partition.** The same tables also bound the board reflected
  across the main diagonal (cells and tile labels transposed; the goal is
  invariant), which is a second, different tile partition at no extra
  storage. The bound is the maximum of the two partition sums.
- **A\* search.** Nodes sit in flat buckets indexed by (f, h) and expand
  lowest-h first within an f. Boards and group keys are packed into
  integers (one nibble per cell) and children are produced by xor updates
  from precomputed move tables. When a tile slides, only its own group's
  table value can change (in the other groups the move is a reversible
  zero-cost blank move), so each child's bound updates with one table
  lookup per partition. Group values are memoized by key and shared across
  boards in the same file, and a state can be reopened if a smaller g is
  found, so the result stays exact.

## Running

```sh
python3 -P -s main.py
```

The program reads the single `<id>.in` file in the directory named by the
`MAKEFUN_INPUT_DIR` environment variable (default `/input`) and writes
`<id>.out` in `MAKEFUN_OUTPUT_DIR` (default `/output`). The input file holds
one or more boards back to back with no count and no separator: each board is
4 lines of 4 space-separated integers, with 0 for the blank. The output is
one line per board, in the same order, giving the minimum number of
single-tile slides needed to solve it. Only the Python standard library is
used.

## Files

- `main.py` — the solver (entrypoint)
- `tables.txt` — precomputed additive pattern-database tables (base64)
- `LICENSE` — MIT

Competition: https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012
