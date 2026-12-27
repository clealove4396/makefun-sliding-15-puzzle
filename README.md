# Sliding 15-Puzzle Blitz: Fastest Solver

[![make.fun · u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/clealove4396/makefun-sliding-15-puzzle/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
# Sliding 15-Puzzle Blitz — Final Solver (v8_4P_ba)

Exact optimal solver for the 4x4 sliding 15-puzzle (pure Python 3.13 standard library, MIT license).

## Method
- Parity-compressed Bucket A* with `best_g` tracking (allows reopenings; proves exact minimum single-tile slides, no early stops or approximate bounds).
- Four disjoint additive 6-6-3 partitions built from only **two** 6-tile PDBs (926,685 B `tables.txt`, raw LZMA2 `lc=4, lp=0, pb=1, dict=8 MiB`, base64) plus two 3-tile PDBs:
  - `G0 = (4, 8, 3, 7, 2, 6)` (top-right 3x2, rows 0..1 only; horizontal mirror `MH` leaves blank=15 and blank=12 0-cost connected along row 3)
  - `G1 = (13, 14, 15, 10, 11, 12)` (bottom locked band; locks blank=15)
  - `G2A = (1, 5, 9)`, `G2B = (4, 8, 9)`
  - `P1 = G0 + G1 + G2A`, `P2 = T(G0) + T(G1) + T(G2A)`, `P3 = MH(G0) + G1 + G2B`, `P4 = T(MH(G0)) + T(G1) + T(G2B)`
- Unrolled partition updates sharing `G1` (`P1`/`P3`) and `T(G1)` (`P2`/`P4`) with zero inner loops.
- Direct-indexed `bytearray(1 << 24)` memo caches for `G0` and `G1` (32 MiB total, `v+1` zero-initialized; eliminates dict hashing and resizing).

## Colab Linux Python 3.13.18 Benchmarks (rotated interleaved, min wall)
- **Hard (5x12, top-M up to opt=61)**: sum `5.892s`, max `1.920s` (vs baseline v1 `11.014s` / `5.185s` — **2.70x faster** on hardest file)
- **Practice (5x12, walks 45-70)**: sum `1.827s`, max `0.616s` (vs baseline v1 `2.229s` / `0.968s`)
- **SimHidden (10x12, walks 48-68)**: sum `3.001s`, max `0.415s` (vs baseline v1 `3.357s` / `0.416s`)
- **Correctness**: 240/240 byte-identical vs baseline v1, sample=9, solved=0, 2-run deterministic.
