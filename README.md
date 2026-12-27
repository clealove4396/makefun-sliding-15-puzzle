# Sliding 15-Puzzle Blitz: Fastest Solver

[![make.fun · u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)

# Sliding 15-Puzzle Blitz: Exact Optimal Solver (6-6-3 Additive PDB)

Exact minimum single-tile slide solver for the 4×4 sliding 15-puzzle, built purely with the Python standard library.

## Algorithm

- **Disjoint Additive 6-6-3 Pattern Database (Korf 2002 partition LK3)**:
  - Group 0: `{1, 5, 6, 9, 10, 13}`
  - Group 1: `{7, 8, 11, 12, 14, 15}` (locks goal blank at cell 15)
  - Group 2: `{2, 3, 4}`
- Each table is computed offline via exact 0-1 BFS seeded strictly from the true goal blank cell (`15`), taking the minimum over all blank positions (`base` PDB).
- **Diagonal reflection**: The same three tables bound the main-diagonal reflection of the board (cells and tile labels transposed; goal board with blank at `15` is invariant), taking `max(sum1, sum2)`.
- **Compact storage**: For every state, `base - manhattan` is a non-negative even integer, so half-deltas `d = (base - manhattan) // 2` fit in 4 bits (max 6). Packed 4-bit half-deltas for all three groups are compressed with raw LZMA2 (`lc=4, lp=0, pb=1, dict=8 MiB`) and base64-encoded into `tables.txt` (974,909 bytes; decode ~39 ms).
- **Exact search**: Flat-bucket A* ordered by `(f, h)` (smallest `h` first within each `f` layer) with nibble-packed boards/keys, incremental heuristic updates (one lookup per partition per move), shared per-group memoization, and `best_g` reopening. Proves exact optimality with zero shortcuts.

## Performance vs Previous 5-5-5 Submission

Measured end-to-end with `python -P -s main.py` (12 boards/file, includes Python startup + table decode):

| Benchmark | Previous 5-5-5 (`tables.txt` 1,015 KB) | New 6-6-3 LK3 (`tables.txt` 975 KB) | Speedup |
|---|---:|---:|---:|
| Practice (5×12, min-of-5) | 1.727s (max 0.481s) | **0.967s (max 0.226s)** | **1.79×** |
| Hard `ans ≤ 60` (5×12, min-of-5) | 6.493s (max 1.787s) | **3.112s (max 0.958s)** | **2.09×** |
| 80-walk worst 5 (5×12) | 59.325s (max 20.893s) | **18.047s (max 7.210s)** | **3.29×** |
| Full `hard_boards_80` (20×12) | 126.91s (`>1.92s`: 19/20) | **41.60s (`>1.92s`: 9/20)** | **3.05×** |

## Verification

- 242/242 exact match against the previous solver (goal, official sample `9`, 20 random short, 60 practice, 60 hard `ans ≤ 60`, 100 random 35–65 walk boards).
- Deterministic byte-identical outputs across repeated runs.
- Standard library only (`base64`, `lzma`, `os`, `sys`), MIT licensed, total repository size under 1 MiB.
