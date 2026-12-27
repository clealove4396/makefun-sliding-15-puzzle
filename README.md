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

## Detailed design notes

This section is a self-contained explanation of the ideas behind
the solver. It is written for readers who want to understand why
the search is fast, what guarantees it keeps, and how to check a
result without trusting the program blindly.

### 1. The problem in one paragraph

The 15-puzzle is played on a 4 by 4 board.
Fifteen numbered tiles and one blank occupy the sixteen cells.
A move slides a tile that is orthogonally adjacent to the blank
into the blank cell.
Equivalently, the blank moves up, down, left, or right.
Every move costs one.
The task is to reach the ordered goal arrangement in as few
moves as possible, or to report that the start is unsolvable.
Half of all permutations are unreachable from the goal, so a
parity test should always be applied before searching.
Searching blindly is hopeless: the reachable state space has
about ten trillion states, and optimal solutions are often
dozens of moves long.
The whole game is therefore to guide the search with a strong,
admissible heuristic, meaning a lower bound on the remaining
number of moves that never overestimates the true optimum.

### 2. Why Manhattan distance is not enough

The classic beginner heuristic adds, for every tile, the
Manhattan distance from its current cell to its goal cell.
It is admissible because one move changes that sum by at most
one, and the goal has sum zero.
It is also weak, because it pretends tiles can pass through
each other for free.
In a crowded board, tiles constantly block one another, and
resolving those conflicts costs many extra moves that the
Manhattan sum cannot see.
A solver using only Manhattan distance expands far too many
nodes on hard instances and effectively never finishes.
Pattern databases fix exactly this weakness by remembering
real interaction costs inside small groups of tiles.

### 3. Pattern databases in general

A pattern database, or PDB, is built by abstraction.
Choose a subset of the tiles and forget everything else.
The abstract state records only where the chosen tiles are,
together with where the blank is.
All other tiles are treated as indistinguishable filler.
In this abstract space we can afford to compute, by a backward
breadth-first search from the abstract goal, the exact optimal
cost of solving the chosen tiles while ignoring the rest.
That precomputed table is the pattern database.
During the real search, a concrete board is projected onto the
abstract space, the table is consulted, and the stored value
is a lower bound on the moves still needed, because any real
solution, when projected, is also an abstract solution, and
the table stores the cheapest possible abstract solution.
The larger the chosen subset, the more interactions the table
captures, and the stronger the bound becomes.
The price is memory and precomputation time, both of which
grow combinatorially with the size of the subset.

### 4. The 6-6-3 additive partition

This solver splits the fifteen tiles into three disjoint
groups containing six, six, and three tiles respectively.
Disjointness is the key word.
Each group gets its own pattern database.
The heuristic for a board is the sum of the three table values.
Summing lower bounds is normally dangerous, because the same
move might be counted twice, which would break admissibility.
Additive PDBs avoid that trap through cost partitioning.
When a tile moves, that move is charged to the group that owns
the tile, and charged zero to the other two groups.
In the abstract search for one group, sliding a foreign tile
is therefore a zero-cost move, while sliding one of its own
tiles costs one.
Because every real move belongs to exactly one group, the sum
of the three abstract costs can never exceed the real cost.
Formally, take an optimal real solution and project it into
each abstract space.
The projected costs add up to exactly the real solution length,
since each move is charged once across the three projections.
Each table value is at most the corresponding projected cost,
so the sum of table values is at most the optimum.
That is the admissibility proof, and it is why the partition
must be disjoint and why zero-cost moves must be handled
carefully during table construction, typically with a 0-1 BFS
or an equivalent layered expansion.
The 6-6-3 split is a pragmatic sweet spot.
A 7-8 split is stronger per node but its tables are much
larger, slower to build, and heavier to load.
A 5-5-5 split is smaller but noticeably weaker.
Six-tile groups already capture the local congestion around a
tile and its neighbours, which is where most of the hidden
cost lives, while the leftover three-tile group still adds a
useful correction instead of being thrown away.
Grouping also matters: tiles whose goal cells are close to
each other interact often, so keeping neighbours in the same
group usually yields a stronger table than a random grouping
of the same sizes.

### 5. Indexing an abstract state

A table is only useful if a board can be turned into an index
quickly.
An abstract state is an arrangement of a few distinguished
tiles plus the blank on sixteen cells.
Such arrangements can be ranked combinatorially: choose the
cells for the distinguished items one at a time and combine
the choices with binomial coefficients, or use a factorial
number system style ranking over the occupied positions.
The exact ranking scheme is an implementation detail, but it
must be a bijection onto a dense range of integers so the
table can be a flat array with no wasted slots and no hash
collisions.
Dense arrays give constant-time lookup, good cache behaviour,
and a predictable memory footprint.
They also make the stored table file simple: entry number i
is the heuristic value of the abstract state whose rank is i.

### 6. Reflection and taking the maximum

The board has symmetries, and a good solver exploits them
instead of paying for bigger tables.
Reflecting the board across its main diagonal maps rows to
columns.
Under this reflection, a legal move stays legal, the goal
arrangement maps to a corresponding reflected goal, and tile
groups map to reflected groups.
So the same tables can be queried a second time on the
reflected board, with tile identities relabelled according to
the reflection.
That second query produces another admissible lower bound,
often a different number, because the grouping that was
favourable in the original orientation may be unfavourable in
the reflected one, and vice versa.
The solver takes the maximum of the two bounds.
Taking a maximum of admissible heuristics is always safe:
each one is at most the true optimum, so their maximum is
also at most the true optimum.
Taking their sum would not be safe, because both bounds may
charge for the same moves.
Reflection is cheap compared with expanding a node, and it
effectively doubles the information extracted from tables
that were already paid for in memory.
Other symmetries exist, such as rotations, but each extra
symmetry costs extra lookups per node, so there is a real
trade-off between a stronger bound and a slower node rate.
The reflection maximum is the point where the gain is large
and the overhead stays modest.

### 7. Bucket A-star search

The search itself is A-star: every node carries g, the cost
already spent from the start, and h, the heuristic estimate
of the remaining cost, and nodes are expanded in order of
f = g + h.
With an admissible and consistent heuristic, the first time
the goal is removed from the frontier, its g value is optimal.
A textbook implementation uses a binary heap as the frontier,
which costs a logarithmic factor on every insertion and
removal.
Here all costs are small integers, so a bucket queue is a
better fit.
The frontier is an array of buckets indexed by f value.
Inserting a node means appending it to bucket f.
Removing the best node means taking from the lowest non-empty
bucket, advancing a current-f pointer as buckets empty out.
Both operations are essentially constant time.
This is the same idea as Dial's algorithm for integer weights.
Inside one bucket, the order still matters a lot in practice.
Among nodes with equal f, preferring larger g, equivalently
smaller h, behaves more like depth-first search toward the
goal and usually reaches a solution with far fewer expansions.
A last-in-first-out discipline inside a bucket gives much of
that effect for free.
Bucket storage also avoids the pointer chasing and comparisons
of a heap, which matters when millions of nodes are generated.
The number of buckets needed is bounded by the largest f value
encountered, which for this puzzle stays within a few hundred,
so the bucket array itself is tiny.

### 8. Incremental heuristic updates

Recomputing the heuristic from scratch for every generated
child would waste most of the search time.
A move changes very little: the blank swaps with one tile.
Only the group that owns the moved tile can change its table
value in the original orientation, and likewise only one
reflected group changes in the reflected orientation.
The other groups keep their previous values.
So each node can carry its per-group values, and a child
updates just the affected entries and recomputes the two sums
and their maximum.
This turns a full evaluation into a couple of table lookups.
It also interacts well with move pruning: the move that simply
undoes the previous move is never useful in an optimal
solution, so the generator skips reversing the blank's last
step, cutting the branching factor noticeably.
Care is needed to keep the carried values consistent after
every swap, because a stale group value would silently corrupt
the bound and could even break optimality.
The validation routine described below exists largely to catch
exactly that class of bug.

### 9. Table storage and compression

Precomputed tables are shipped as data rather than rebuilt on
every run, because building them takes far longer than loading
them.
The values stored are small non-negative integers: a six-tile
group cannot need an enormous number of its own moves, so each
entry fits comfortably in a single byte, and in practice in
far less than eight bits.
That small range invites compression.
Common tricks include packing two four-bit values into one
byte when the maximum fits in a nibble, storing differences
between neighbouring entries, or using a plain text encoding
that trades size for portability and easy inspection.
Whatever the encoding, three properties matter.
First, decoding must be exact; a lossy scheme would risk
overestimating and destroying optimality.
Second, random access after loading must be fast, so the
in-memory form is a flat array even if the on-disk form is
packed.
Third, the file must be treated as read-only data: hand edits
invalidate the admissibility argument, and a corrupted table
can produce wrong answers that still look plausible.
If the table file is missing or truncated, the correct
behaviour is to stop with a clear error, not to fall back to a
weaker heuristic silently.

### 10. How to run

You need a Python 3 interpreter and the files from this
repository in one directory, including the table data file,
which the program expects to find next to the code.
A typical invocation looks like this:

    python3 main.py

or, when the instance is supplied through standard input:

    python3 main.py < instance.txt

Run it from the repository directory so the relative path to
the table file resolves.
The first run after checkout may spend a moment loading and
decoding the tables before the search starts; that delay is
normal and is not part of the search time.
Hard instances can take a long time and a lot of memory even
with a strong heuristic, so start with an easy scramble, for
example a board a handful of moves from the goal, and confirm
the output makes sense before feeding a worst-case instance.

### 11. Input and output format

The input describes one board: the sixteen cells in row-major
order, using the numbers 1 through 15 for the tiles and 0 for
the blank.
Whitespace and line breaks between numbers should not matter;
a four-by-four grid of numbers is the natural way to write it.
The goal board is the tiles in increasing order with the blank
in the bottom-right corner.
The output reports the solution as a sequence of moves.
Depending on presentation, a move may be named by the direction
the blank travels or by the tile that slides; when checking a
result by hand, first confirm which convention is in use by
replaying a short known example.
The output also states the solution length, which must equal
the number of moves printed.
For an unsolvable board, detected by the parity test, the
program should say so explicitly instead of searching forever.
Remember the parity rule: count inversions among the tiles,
add the row of the blank counted from the bottom, and compare
the parity with that of the goal; a mismatch means unsolvable.

### 12. How to validate a result

Never trust a solver just because it prints a number.
Validation has three independent layers.
First, replay: apply the printed moves to the input board one
by one, checking that every move is legal, and confirm the
final board is exactly the goal.
Second, length: count the moves and compare with the reported
optimum, and confirm no shorter solution is claimed anywhere.
Third, optimality evidence: for small scrambles, compare
against a plain breadth-first search from the goal, which is
unquestionably correct at shallow depth.
For deeper instances, check heuristic sanity on random boards
reached by scrambling the goal with a known number of random
moves: the heuristic value must never exceed that scramble
length, because the scramble itself is a solution of that
length when reversed.
A single violation of that inequality proves a bug in the
tables, the reflection mapping, or the incremental update.
It is also worth testing edge cases deliberately: the goal
board itself, which needs zero moves; a board one move away;
an unsolvable board made by swapping two adjacent tiles in
the goal; and a board with the blank in each corner.

### 13. Performance notes

Performance is governed by three quantities: how strong the
heuristic is, how many nodes per second the implementation
can expand, and how much memory the frontier consumes.
The 6-6-3 additive bound with reflection is far stronger than
Manhattan distance, so node counts drop by orders of magnitude
on hard instances.
Bucket queues and incremental updates keep the per-node cost
low, which is essential in Python, where interpreter overhead
dominates unless the inner loop is kept lean.
Memory is the usual limiting factor: A-star keeps its frontier,
and on the hardest instances the frontier can grow to millions
of nodes.
If memory becomes a problem, the standard alternatives are
IDA-star, which trades repeated work for tiny memory, or a
weighted search that gives up optimality for speed; both are
different contracts and should not be confused with the exact
solver described here.
Timing comparisons should always state the instance, because
difficulty varies wildly between boards of the same scramble
length, and should separate table loading time from search
time.
Node counts are a more portable measure than wall-clock seconds
when comparing heuristic variants.

### 14. Common questions

Why not just use a bigger pattern database?
Because table size grows combinatorially; beyond a point the
memory and build time explode, and cache misses eat the gain
from the stronger bound.
Why sum three tables but only maximise over reflection?
Because the three groups partition the moves, so summing is
safe, while the reflected bound charges for the same moves as
the original, so only the maximum is safe.
Is the answer guaranteed optimal?
Yes, provided the tables are exact, the heuristic is used as
described, and the search expands in f order until the goal
is removed from the frontier.
Why does an easy-looking board sometimes take long?
Scramble length is not difficulty; a board can be far from the
goal in heuristic terms even after few random moves, and the
number of nodes with f below the optimum decides the runtime.
What if the program seems to hang?
Check solvability first, then check that the table file loaded
correctly, then try a shallower scramble to confirm the setup.
Can the grouping be changed?
Yes, but the tables must be rebuilt for the new grouping, and
the reflection mapping must match the new groups; mixing
tables from one grouping with code expecting another is a
classic source of silent wrong answers.
Does the blank belong to a group?
The blank is part of every abstract state, because its position
determines which moves are possible, but moves are charged to
the tile that slides, which is what makes the partition work.
What should be reported when filing a bug?
The exact input board, the full output, the Python version,
and whether the replay check passes; with those, the failure
is reproducible and the faulty layer can be isolated quickly.

### 15. Summary

The solver is a chain of small, provable ideas.
Partition the tiles so move costs are charged exactly once.
Precompute exact abstract costs for each part.
Add the parts for a strong admissible bound.
Reflect the board and take the maximum for free extra strength.
Search with integer buckets instead of a heap.
Update only what a move actually changes.
Validate by replay, by parity, and by heuristic sanity checks.
Each idea is simple on its own; together they turn an
intractable-looking puzzle into one that can be solved
optimally on realistic hardware.
