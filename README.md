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

## Design notes

This document explains how the solver in this repository works, why its answers are exact, and
how its data tables are stored. It is written for a reader who wants to audit the approach,
reproduce the reasoning, or adapt the ideas to another puzzle. No part of the argument depends
on approximation or luck. Every board is solved to proven optimality before its answer is
written to the output file.

### Overview

The entry point is `main.py`, written in pure Python 3.13. Only the standard library is used,
and no third-party package is required at run time. The heuristic tables live in `tables.txt`,
a text file of 926,685 bytes that ships alongside the code. The repository is released under
the MIT license in `LICENSE`. The solver reads a small batch of 4x4 sliding-tile boards,
computes the minimum number of single-tile slides for each, and writes one integer answer per
board, in input order.

Three ideas carry almost all of the performance. First, the heuristic is a set of disjoint
additive pattern databases, which give a much stronger lower bound than the plain Manhattan
distance. Second, the search is a bucket form of A* that exploits the parity structure of the
puzzle to compress its frontier. Third, the inner loop updates every heuristic component
incrementally, with unrolled code and packed integer keys, so that expanding a node costs as
little Python work as possible.

### Problem statement

The 15-puzzle is played on a 4x4 grid holding fifteen numbered tiles and one blank cell,
written as 0 in the input. A move slides one tile that is orthogonally adjacent to the blank
into the blank cell. Equivalently, the blank swaps places with one neighbour. Each such slide
costs exactly one, regardless of direction. The goal board is the tiles in increasing order,
row by row, with the blank in the bottom-right corner, cell 15. Given a starting board, the
task is to report the length of the shortest sequence of slides that reaches the goal.

That shortest length is a single integer per board. The solver does not need to output the
move sequence itself. It only needs the optimal distance, but it must be certain. An answer
that is one too large is simply wrong, and an answer that is one too small is also wrong.
There is no partial credit for being close.

### Why exactness matters

Heuristic search is often presented as a way to find good solutions quickly, at the price of
giving up optimality. This solver takes the opposite trade. It spends effort on a strong
admissible heuristic precisely so that A* can prove optimality while still expanding a
manageable number of nodes. The search never stops early on a merely plausible answer. It
stops only when the goal is removed from the frontier in an order that certifies no shorter
path can exist. That certificate is the whole point of the design.

Exactness also makes the output deterministic and testable. Two runs on the same input produce
byte-identical output. Independent implementations can be cross-checked board by board, and
any disagreement is a bug in one of them. For a competition entry, that property is worth
more than a small constant-factor speedup obtained by guessing.

### Additive pattern databases explained

A pattern database, or PDB, precomputes exact distances for a reduced version of the puzzle.
Choose a subset of tiles and ignore the positions of all other tiles, treating them as
indistinguishable filler. In that abstract space, a move slides the blank past either a
tracked tile or an untracked tile. Sliding a tracked tile costs one, because that move must
be paid for in the real puzzle as well. Sliding an untracked tile costs zero in the
abstraction, because its cost will be accounted for by another group. The abstract distance
to bring the tracked tiles home is therefore a lower bound on the number of moves of those
tiles in any real solution.

A single PDB already improves on Manhattan distance, because it captures interactions between
the tracked tiles. Tiles that block each other, or that must move out of the way and come
back, cost extra moves that Manhattan distance cannot see. The abstract search sees those
detours exactly.

The additive refinement partitions the fifteen tiles into disjoint groups. Each group gets
its own PDB, built with the zero-cost rule for tiles outside the group. Because every real
move slides exactly one tile, and that tile belongs to exactly one group, the total cost of
a real solution is the sum over groups of the moves charged to each group. Each group's
abstract distance lower-bounds its own share. Summing the group values therefore
lower-bounds the total. This is the disjoint additive PDB heuristic, and it is admissible by
construction, not by empirical tuning.

Larger groups give stronger bounds but cost more memory. A group of six tiles, together with
the blank position, has a key space that fits comfortably in a few megabytes after
compression, as described below. A group of three tiles is tiny and essentially free. The
partition shape used here is 6-6-3: two large groups and one small group covering all fifteen
tiles exactly once.

### The four partitions

One partition gives one lower bound. Several different partitions give several lower bounds,
and the maximum of admissible bounds is still admissible. This solver evaluates four
partitions on every node and takes the maximum of their sums as the heuristic value h. The
four partitions are related by symmetry, which keeps the number of distinct tables small.

The building blocks are four groups. G0 is the tile set (4, 8, 3, 7, 2, 6). In the goal board
these tiles occupy a 3x2 region in the top-right of the grid, spanning only rows 0 and 1.
G1 is the tile set (13, 14, 15, 10, 11, 12). These tiles form a locked band along the bottom
of the board, and the group includes tile 15, whose goal cell is also the goal cell of the
blank. G2A is the small group (1, 5, 9), a vertical strip on the left side of the board.
G2B is the small group (4, 8, 9), used by the mirrored partitions described below.

The first partition, P1, is G0 plus G1 plus G2A. Together they cover all fifteen tiles with
no overlap. The second partition, P2, applies the main-diagonal transpose T to every group
of P1. Transposing the board swaps rows and columns, turning the top-right region into a
bottom-left region, and so on. The third partition, P3, mirrors G0 horizontally, written
MH(G0), keeps G1 unchanged, and uses G2B as its small group. The fourth partition, P4,
transposes the mirrored groups: T(MH(G0)) plus T(G1) plus T(G2B).

Only two 6-tile tables and two 3-tile tables are stored. Every other group value is obtained
by transforming the board coordinates before looking into one of those tables. Symmetry
therefore multiplies the strength of the heuristic without multiplying the size of
`tables.txt`.

### Symmetry: transpose and mirror

The 15-puzzle has the symmetry group of the square. Rotating or reflecting the whole board
maps legal moves to legal moves and preserves solution length, provided the goal board is
transformed along with the start board. The transpose across the main diagonal is the
reflection that fixes the top-left to bottom-right diagonal. Under this reflection the goal
blank cell 15 stays fixed, because it lies on that diagonal. A PDB built for a group can
therefore be reused for the transposed group by transposing tile positions in the key.

The horizontal mirror needs more care, because it moves the goal blank cell from 15 to 12,
the bottom-left corner. In general, a mirrored table would measure distance to a mirrored
goal, which is not the goal we are solving for. The special structure of G0 saves the
argument here. G0 occupies only the first two rows in the goal board. Its tiles never need
the bottom row to be home. The blank cells 15 and 12 are connected along the bottom row by
slides of bottom-row tiles, and those tiles belong to other groups, so in the G0 abstraction
those slides cost zero. The blank can therefore move between 15 and 12 for free as far as
the G0 table is concerned. Consequently the G0 table remains strictly admissible under
horizontal mirroring, even though the mirror moves the nominal goal cell of the blank. This
is the one non-obvious step in the design, and it is what allows P3 and P4 to exist without
extra tables.

### Admissibility argument

The proof that h never overestimates is short. Fix any board and any one of the four
partitions. Consider an optimal solution from that board, of length L. Each of its L moves
slides exactly one tile. That tile belongs to exactly one group of the partition. Charge the
move to that group. The charges over the three groups sum to exactly L. For a single group,
the charged moves form a walk in the group's abstract space from the abstract start state to
the abstract goal state, where tracked slides cost one and all other slides cost zero. The
PDB value for the group is the minimum possible cost of such a walk, so it is at most the
charged amount. Summing over the three groups, the partition sum is at most L. This holds
for each partition separately, including the mirrored ones by the argument in the previous
section. The maximum of the four sums is therefore also at most L. So h is a lower bound on
the true remaining distance, which is exactly the admissibility condition A* needs.

### Table format and compression

Storing raw distance tables would make the repository large and slow to load. Instead,
`tables.txt` stores the tables in a compact form that is decoded once at start-up. The file
is base64 text, so it survives tools that handle text better than binary. Decoding the
base64 gives a raw LZMA2 stream with parameters lc=4, lp=0, pb=1 and an 8 MiB dictionary.
Those parameters were chosen because they compress these particular tables well while
decoding quickly with the standard library `lzma` module.

Inside the compressed stream, each 6-tile table is stored as half-differences in nibbles.
For any abstract state, the PDB value minus the Manhattan distance of the tracked tiles is a
non-negative even number. It is non-negative because Manhattan distance is itself a lower
bound that the PDB refines. It is even because of the parity structure of sliding tiles:
extra detours come in pairs of moves. Dividing by two gives a small integer that fits in
four bits, one nibble, for every state in these tables. Two states are packed per byte. The
3-tile tables use the same half-difference nibble encoding at a much smaller scale.

At run time the solver precomputes Manhattan component tables, so recovering a group value
from its stored half-difference is a couple of array lookups and an add. The decompression
and unpacking cost is paid once per process, not once per board, and not once per node. For
a batch of hard boards it is negligible next to the search itself.

### Incremental heuristic updates

Recomputing h from scratch for every generated child would waste most of the time in
Python-level loops. Instead, each node carries the current group values and the packed keys
of its groups. When one tile slides, exactly one group in each partition contains that
tile. Only that group's key changes, and only its value needs a fresh table lookup. The
other groups keep their previous values untouched.

The update code is fully unrolled. There is no loop over partitions and no loop over groups
in the inner path. P1 and P3 share the G1 group, so a slide of a G1 tile updates both
partition sums from a single lookup. Likewise P2 and P4 share the transposed group T(G1).
Sharing is detected structurally in the code layout, not by a run-time check.

The board itself is packed into a single integer, four bits per cell, sixteen cells,
sixty-four bits in total. Each group key is also a nibble-packed integer holding the
positions of its tiles and of the blank. Generating a child is then a handful of integer xor
and shift operations: xor out the old tile position, xor in the new one, and do the same for
the blank. Packed integers hash fast, compare fast, and avoid the allocation of lists or
tuples per node.

### Bucket A* with parity compression

A* orders the frontier by f = g + h, where g is the cost already paid from the start and h
is the lower bound. In this puzzle f has a parity constraint. Every move flips the parity of
the blank's checkerboard colour and changes g by one, while h changes by an odd amount along
any edge, so f values of generated nodes share the parity of the start node's f. Half of the
conceivable f values can therefore never occur, and the frontier can be stored in buckets
indexed by a compressed f that steps by two. This is the parity compression in the bucket A*
design.

Buckets are simple lists used as stacks. Pushing a child appends it to the bucket for its f.
Popping takes from the lowest non-empty bucket, which is exactly the minimum-f node A*
requires. No heap comparisons and no per-node priority tuples are needed, which matters in
Python.

The search keeps a best_g record for visited boards. If a board is reached again with a
strictly smaller g, it is reopened: the new, better entry is pushed and the old entry
becomes stale. Stale entries are recognised and skipped when popped, by comparing against
the recorded best_g. Reopening is what keeps the search correct even though the heuristic,
while admissible, is not assumed to be consistent in every detail of its incremental form.

Termination is the optimality certificate. The goal board has h equal to zero. When the goal
is popped from the bucket order, its f equals its g, and every other node in the frontier
has f at least as large. Any alternative solution would have to pass through one of those
frontier nodes and would cost at least its f. So no shorter solution exists, and the popped
g is the exact optimal distance that gets written out.

### Memoization design

Table lookups for the two 6-tile groups are memoized in direct-indexed byte arrays. G0 and
G1 each get a `bytearray` of size 1<<24, indexed directly by the packed group key. Together
they occupy 32 MiB, which is acceptable for the target environment and buys the removal of
dictionary hashing from the hottest path. A stored byte holds the group value plus one. Zero
therefore means "not computed yet", and any non-zero byte decodes by subtracting one. On a
miss, the value is computed from the nibble table and the Manhattan components, then stored
for next time.

The memos are shared across all boards in the input file. Later boards reuse entries warmed
up by earlier boards, so the hit rate climbs as the batch progresses. The small 3-tile
groups are cheap enough to look up directly without a memo layer.

### Input and output format

The solver follows the competition file convention. It reads the environment variable
`MAKEFUN_INPUT_DIR`, defaulting to `/input`, and looks for the single `.in` file in that
directory. It writes the answer to `MAKEFUN_OUTPUT_DIR`, defaulting to `/output`, under the
same base name with a `.out` extension. If no input file is found, it falls back to reading
from standard input and writing to standard output, which is convenient for local testing.

Each input file contains between 1 and 14 boards, placed back to back with no separators. A
board is four lines, each line holding four space-separated integers. The integers are the
tile numbers 1 to 15 and 0 for the blank, in row-major order. The output contains one line
per board, in the same order, each line holding the minimum number of single-tile slides
needed to solve that board.

### How to run

Run the solver from the repository root with:

    python3 -P -s main.py

The `-P` flag keeps the current directory off the module search path, and `-s` skips the user
site-packages directory. Together they make the run depend only on the standard library and
the files in this repository. To test locally without the competition directories, pipe a
board on standard input and read the answer from standard output. For example, the
already-solved board, tiles 1 to 15 in order with 0 last, produces the answer 0.

### Verification and testing

Correctness was checked at several levels. The public example board, ex1, produces the
expected answer 9. The solved board produces 0, as it must. Random boards were solved both
by this implementation and by an independent implementation, and the answers agreed on every
board tested. Running the solver twice on the same input produces byte-identical output
files, confirming determinism. The admissibility argument above is the theoretical
guarantee; these tests guard against implementation mistakes such as a wrong tile in a group
definition or an off-by-one error in the nibble unpacking.

### Performance notes

For hard boards, the search itself dominates the run time. The strength of the four-partition
lower bound is what keeps the number of expanded nodes down: every extra point of h near the
start prunes whole subtrees whose f would exceed the optimal solution length. Table decoding
is a fixed one-time cost per process. Memo hit rates improve across a batch, so the marginal
cost per additional board tends to fall. The unrolled incremental update keeps the per-node
cost close to the minimum achievable in pure Python: a few integer operations, at most a few
array lookups, and one bucket append per surviving child. No attempt is made to use multiple
processes; the batch sizes involved do not justify the coordination overhead.

### Limitations

The solver is specialised for the 4x4 puzzle and for the standard goal arrangement. It does
not solve other board sizes, other goal patterns, or variants with weighted moves. Memory
use includes the 32 MiB of memo arrays plus the frontier and best_g records, which grow with
the number of expanded nodes on the hardest boards. Unsolvable boards, those in the wrong
parity class, are outside the competition input contract; the solver is written for solvable
inputs. Finally, only the optimal distance is reported. Recovering an explicit optimal move
sequence would require storing parent pointers, which the current design deliberately omits
to save memory and time.

### FAQ

Why four partitions instead of one bigger table? Because symmetry gives extra bounds almost
for free. A single larger group would need a much bigger table, while transposed and
mirrored copies reuse stored data.

Why is the heuristic not simply Manhattan distance? Manhattan distance ignores tile
interactions and is far too weak for hard 15-puzzle boards. The additive PDB bound is
dramatically stronger, which translates directly into fewer expanded nodes.

Why store half-differences instead of raw values? Because the difference from Manhattan
distance is an even number that halves into a single nibble. That halves the table size
before compression even starts.

Why bucket A* instead of a binary heap? Because f values are small integers with a fixed
parity. Buckets turn priority handling into list appends and pops, which are about as cheap
as Python operations get.

Why reopen nodes instead of closing them permanently? Because a board can first be reached
by a suboptimal path. Reopening on a strictly smaller g keeps the optimality proof intact
without extra assumptions.

### Glossary

Admissible: a heuristic that never overestimates the true remaining cost, so A* remains
exact.
Bucket A*: A* with the frontier stored in lists indexed by f value rather than in a
priority heap.
Disjoint additive PDB: a set of pattern databases over non-overlapping tile groups whose
values may be summed.
Group: a subset of tiles tracked by one pattern database.
Key: a nibble-packed integer encoding tile positions.
Memo: a cache from group key to computed group value.
Partition: a division of all fifteen tiles into groups.
Pattern database: precomputed exact abstract distances for a subset of tiles.
Reopening: pushing a board again after reaching it with a smaller g than previously
recorded.
