"""Sliding 15-puzzle: exact minimum number of single-tile slides, per board.

Method: Parity-compressed Bucket A* guided by 4 disjoint additive 6-6-3
partitions built from only TWO 6-tile PDBs plus two tiny 3-tile PDBs:
  P1 = G0 + G1 + G2A
  P2 = T(G0) + T(G1) + T(G2A)
  P3 = MH(G0) + G1 + G2B
  P4 = T(MH(G0)) + T(G1) + T(G2B)

G0 occupies only rows 0..1, so blank=15 (3,3) and MH(15)=12 (3,0) are 0-cost
connected along row 3 at the goal; G0's PDB (seeded at blank=15) is strictly
admissible under horizontal reflection MH. A* with best_g tracking proves the
exact minimum distance.
"""

import base64
import lzma
import os
import sys

G0 = (4, 8, 3, 7, 2, 6)
G1 = (13, 14, 15, 10, 11, 12)
G2A = (1, 5, 9)
G2B = (4, 8, 9)
TCELL = tuple((c % 4) * 4 + c // 4 for c in range(16))
TTILE = (0,) + tuple(TCELL[t - 1] + 1 for t in range(1, 16))
MH_CELL = tuple((c // 4) * 4 + (3 - c % 4) for c in range(16))
MIR = MH_CELL
MIR_D = tuple(MIR[TCELL[c]] for c in range(16))
G0_M = (1, 5, 2, 6, 3, 7)
G0_D = tuple(TTILE[t] for t in G0)
G0_MD = tuple(TTILE[t] for t in G0_M)
G1_D = tuple(TTILE[t] for t in G1)
G2A_D = tuple(TTILE[t] for t in G2A)
G2B_D = tuple(TTILE[t] for t in G2B)
IDENT = tuple(range(16))

BLOCKS = (
    (0, IDENT, G0),
    (0, TCELL, G0_D),
    (0, MIR, G0_M),
    (0, MIR_D, G0_MD),
    (1, IDENT, G1),
    (1, TCELL, G1_D),
    (2, IDENT, G2A),
    (2, TCELL, G2A_D),
    (3, IDENT, G2B),
    (3, TCELL, G2B_D),
)
_KOFF = tuple([24 * i for i in range(6)] + [144 + 12 * i for i in range(4)])
_TI = [[] for _ in range(16)]
for _bi, (_kd, _cm, _ord) in enumerate(BLOCKS):
    for _si, _t in enumerate(_ord):
        _TI[_t].append((_bi, _si))

# Precomputed per-tile bit-shift in packed 60-bit vals word (pa) for P1..P4:
#   b0:0, b1:6, b2:12, b3:18, b4:24, b5:30, b6:36, b7:42, b8:48, b9:54
# In P3, shift 24 means tile belongs to shared G1 (b4), reusing nv1.
# In P4, shift 30 means tile belongs to shared T(G1) (b5), reusing nv2.
_VOFF = (0, 6, 12, 18, 24, 30, 36, 42, 48, 54)
_S1 = [0] * 16
_S2 = [0] * 16
_S3 = [0] * 16
_S4 = [0] * 16
for _t in range(1, 16):
    for _bi, _si in _TI[_t]:
        if _bi in (0, 4, 6): _S1[_t] = _VOFF[_bi]
        if _bi in (1, 5, 7): _S2[_t] = _VOFF[_bi]
        if _bi in (2, 4, 8): _S3[_t] = _VOFF[_bi]
        if _bi in (3, 5, 9): _S4[_t] = _VOFF[_bi]
S1 = tuple(_S1)
S2 = tuple(_S2)
S3 = tuple(_S3)
S4 = tuple(_S4)

NEIGH = []
for _c in range(16):
    _r, _col = divmod(_c, 4)
    _ns = []
    if _r > 0: _ns.append(_c - 4)
    if _r < 3: _ns.append(_c + 4)
    if _col > 0: _ns.append(_c - 1)
    if _col < 3: _ns.append(_c + 1)
    NEIGH.append(tuple(_ns))
NEIGH = tuple(NEIGH)
LT = tuple((1 << p) - 1 for p in range(16))
BIT = tuple(1 << p for p in range(16))
PREFIX = [0] * 4096
PMASK = [0] * 4096
for _a in range(16):
    for _b in range(16):
        if _b == _a: continue
        _bb = _b - (_a < _b)
        for _c in range(16):
            if _c == _a or _c == _b: continue
            _cc = _c - (_a < _c) - (_b < _c)
            _i = _a | (_b << 4) | (_c << 8)
            PREFIX[_i] = (_a * 15 + _bb) * 14 + _cc
            PMASK[_i] = BIT[_a] | BIT[_b] | BIT[_c]
PREFIX = tuple(PREFIX)
PMASK = tuple(PMASK)
P1716 = tuple(p * 1716 for p in PREFIX)
M132 = tuple(i * 132 for i in range(16))
M11 = tuple(i * 11 for i in range(16))


def _make_md12(tiles3):
    m0, m1, m2 = (
        [abs(c // 4 - (t - 1) // 4) + abs(c % 4 - (t - 1) % 4) for c in range(16)]
        for t in tiles3
    )
    return tuple(m0[a] + m1[b] + m2[c] for c in range(16) for b in range(16) for a in range(16))


MD0_LO = _make_md12(G0[:3])
MD0_HI = _make_md12(G0[3:])
MD1_LO = _make_md12(G1[:3])
MD1_HI = _make_md12(G1[3:])
MD2A = _make_md12(G2A)
MD2B = _make_md12(G2B)
LO_NIB2 = tuple((b & 15) << 1 for b in range(256))
HI_NIB2 = tuple((b >> 4) << 1 for b in range(256))

MOVES = []
for _blank in range(16):
    _ms = []
    for _cell in NEIGH[_blank]:
        _bdm = tuple((t << (4 * _blank)) | (t << (4 * _cell)) for t in range(16))
        _km = [0] * 16
        for _t in range(1, 16):
            _m = 0
            for _bi, _si in _TI[_t]:
                _cm = BLOCKS[_bi][1]
                _m |= (_cm[_blank] ^ _cm[_cell]) << (_KOFF[_bi] + 4 * _si)
            _km[_t] = _m
        _ms.append((_cell, 4 * _cell, _bdm, tuple(_km)))
    MOVES.append(tuple(tuple(m for m in _ms if m[0] != _prev) for _prev in range(16)))
MOVES = tuple(MOVES)

D6 = 2882880
D3 = 1680
LZMA_FILTERS = [{"id": lzma.FILTER_LZMA2, "lc": 4, "lp": 0, "pb": 1, "dict_size": 1 << 23}]


def _exp3(d, md):
    t = [0] * 4096
    for a in range(16):
        for b in range(16):
            if b == a: continue
            for c in range(16):
                if c == a or c == b: continue
                i = a | (b << 4) | (c << 8)
                r = PREFIX[i]
                byte = d[r >> 1]
                t[i] = md[i] + (HI_NIB2[byte] if (r & 1) else LO_NIB2[byte])
    return t


def load_tables():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "tables.txt"), "rb") as fh:
        raw = lzma.decompress(base64.b64decode(fh.read().strip()), format=lzma.FORMAT_RAW, filters=LZMA_FILTERS)
    d0 = raw[:D6]
    d1 = raw[D6:2 * D6]
    ta = _exp3(raw[2 * D6:2 * D6 + D3], MD2A)
    tb = _exp3(raw[2 * D6 + D3:2 * D6 + 2 * D3], MD2B)
    return d0, d1, ta, tb


class Solver:
    def __init__(self, d0, d1, ta, tb):
        self.d0 = d0
        self.d1 = d1
        self.ta = ta
        self.tb = tb
        self.memo0 = bytearray(1 << 24)
        self.memo1 = bytearray(1 << 24)

    def _lk(self, kd, k):
        if kd == 2: return self.ta[k]
        if kd == 3: return self.tb[k]
        memo = self.memo0 if kd == 0 else self.memo1
        v = memo[k]
        if v:
            return v - 1
        lo = k & 0xFFF
        hi = k >> 12
        mask = PMASK[lo]
        p3 = hi & 15
        p4 = (hi >> 4) & 15
        p5 = hi >> 8
        b3 = p3 - (mask & LT[p3]).bit_count()
        mask |= BIT[p3]
        b4 = p4 - (mask & LT[p4]).bit_count()
        mask |= BIT[p4]
        r = P1716[lo] + M132[b3] + M11[b4] + p5 - (mask & LT[p5]).bit_count()
        if kd == 0:
            byte = self.d0[r >> 1]
            v = MD0_LO[lo] + MD0_HI[hi] + (HI_NIB2[byte] if (r & 1) else LO_NIB2[byte])
        else:
            byte = self.d1[r >> 1]
            v = MD1_LO[lo] + MD1_HI[hi] + (HI_NIB2[byte] if (r & 1) else LO_NIB2[byte])
        memo[k] = v + 1
        return v

    def answer(self, board):
        bd = 0
        pos = [0] * 16
        blank = 0
        for c, t in enumerate(board):
            bd |= t << (4 * c)
            pos[t] = c
            if t == 0: blank = c
        keys = 0
        vals = [0] * 10
        for bi, (kd, cm, ord_) in enumerate(BLOCKS):
            k = 0
            for si, t in enumerate(ord_):
                k |= cm[pos[t]] << (4 * si)
            keys |= k << _KOFF[bi]
            vals[bi] = self._lk(kd, k)
        h1 = vals[0] + vals[4] + vals[6]
        h2 = vals[1] + vals[5] + vals[7]
        h3 = vals[2] + vals[4] + vals[8]
        h4 = vals[3] + vals[5] + vals[9]
        h0 = max(h1, h2, h3, h4)
        if h0 == 0: return 0
        pa = 0
        for bi in range(10):
            pa |= vals[bi] << _VOFF[bi]
        ph = h1 | (h2 << 6) | (h3 << 12) | (h4 << 18)
        h0p = h0 & 1
        buckets = [[] for _ in range(2304)]
        cursor = ((h0 >> 1) << 6) | h0
        buckets[cursor].append((bd, keys, blank, blank, pa, ph))
        best_g = {bd: 0}
        bg_get = best_g.get
        m0 = self.memo0
        m1 = self.memo1

        d0 = self.d0
        d1 = self.d1
        ta = self.ta
        tb = self.tb
        S1_ = S1; S2_ = S2; S3_ = S3; S4_ = S4
        MOVES_ = MOVES
        P1716_ = P1716; M132_ = M132; M11_ = M11; PMASK_ = PMASK; LT_ = LT; BIT_ = BIT
        MD0_LO_ = MD0_LO; MD0_HI_ = MD0_HI; MD1_LO_ = MD1_LO; MD1_HI_ = MD1_HI
        LO_ = LO_NIB2; HI_ = HI_NIB2
        while True:
            while not buckets[cursor]: cursor += 1
            bd, keys, blank, prev, pa, ph = buckets[cursor].pop()
            hh = cursor & 63
            g = (((cursor >> 6) << 1) | h0p) - hh
            if bg_get(bd, -1) < g: continue
            if hh == 0: return g
            ng = g + 1
            h1 = ph & 63
            h2 = (ph >> 6) & 63
            h3 = (ph >> 12) & 63
            h4 = ph >> 18
            for cell, shift, bdm, km in MOVES_[blank][prev]:
                tile = (bd >> shift) & 15
                nb = bd ^ bdm[tile]
                if bg_get(nb, 99) <= ng: continue
                nkeys = keys ^ km[tile]
                # P1: b0 (0), shared b4 (24), b6 (36)
                s1 = S1_[tile]
                if s1 == 0:
                    qk = nkeys & 0xFFFFFF
                    nv1 = m0[qk]
                    if nv1:
                        nv1 -= 1
                    else:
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
                        r = P1716_[lo] + M132_[b3] + M11_[b4] + p5 - (mask & LT_[p5]).bit_count()
                        byte = d0[r >> 1]
                        nv1 = MD0_LO_[lo] + MD0_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        m0[qk] = nv1 + 1
                elif s1 == 24:
                    qk = (nkeys >> 96) & 0xFFFFFF
                    nv1 = m1[qk]
                    if nv1:
                        nv1 -= 1
                    else:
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
                        r = P1716_[lo] + M132_[b3] + M11_[b4] + p5 - (mask & LT_[p5]).bit_count()
                        byte = d1[r >> 1]
                        nv1 = MD1_LO_[lo] + MD1_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        m1[qk] = nv1 + 1
                else:
                    nv1 = ta[(nkeys >> 144) & 0xFFF]
                ov1 = (pa >> s1) & 63
                nh1 = h1 - ov1 + nv1
                xp = (ov1 ^ nv1) << s1

                # P2: b1 (6), shared b5 (30), b7 (42)
                s2 = S2_[tile]
                if s2 == 6:
                    qk = (nkeys >> 24) & 0xFFFFFF
                    nv2 = m0[qk]
                    if nv2:
                        nv2 -= 1
                    else:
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
                        r = P1716_[lo] + M132_[b3] + M11_[b4] + p5 - (mask & LT_[p5]).bit_count()
                        byte = d0[r >> 1]
                        nv2 = MD0_LO_[lo] + MD0_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        m0[qk] = nv2 + 1
                elif s2 == 30:
                    qk = (nkeys >> 120) & 0xFFFFFF
                    nv2 = m1[qk]
                    if nv2:
                        nv2 -= 1
                    else:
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
                        r = P1716_[lo] + M132_[b3] + M11_[b4] + p5 - (mask & LT_[p5]).bit_count()
                        byte = d1[r >> 1]
                        nv2 = MD1_LO_[lo] + MD1_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                        m1[qk] = nv2 + 1
                else:
                    nv2 = ta[(nkeys >> 156) & 0xFFF]
                ov2 = (pa >> s2) & 63
                nh2 = h2 - ov2 + nv2
                xp ^= (ov2 ^ nv2) << s2

                # P3: b2 (12), shared b4 (24 -> reuse nv1), b8 (48)
                s3 = S3_[tile]
                if s3 == 24:
                    nh3 = h3 - ov1 + nv1
                else:
                    if s3 == 12:
                        qk = (nkeys >> 48) & 0xFFFFFF
                        nv3 = m0[qk]
                        if nv3:
                            nv3 -= 1
                        else:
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
                            r = P1716_[lo] + M132_[b3] + M11_[b4] + p5 - (mask & LT_[p5]).bit_count()
                            byte = d0[r >> 1]
                            nv3 = MD0_LO_[lo] + MD0_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                            m0[qk] = nv3 + 1
                    else:
                        nv3 = tb[(nkeys >> 168) & 0xFFF]
                    ov3 = (pa >> s3) & 63
                    nh3 = h3 - ov3 + nv3
                    xp ^= (ov3 ^ nv3) << s3

                # P4: b3 (18), shared b5 (30 -> reuse nv2), b9 (54)
                s4 = S4_[tile]
                if s4 == 30:
                    nh4 = h4 - ov2 + nv2
                else:
                    if s4 == 18:
                        qk = (nkeys >> 72) & 0xFFFFFF
                        nv4 = m0[qk]
                        if nv4:
                            nv4 -= 1
                        else:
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
                            r = P1716_[lo] + M132_[b3] + M11_[b4] + p5 - (mask & LT_[p5]).bit_count()
                            byte = d0[r >> 1]
                            nv4 = MD0_LO_[lo] + MD0_HI_[hi] + (HI_[byte] if (r & 1) else LO_[byte])
                            m0[qk] = nv4 + 1
                    else:
                        nv4 = tb[nkeys >> 180]
                    ov4 = (pa >> s4) & 63
                    nh4 = h4 - ov4 + nv4
                    xp ^= (ov4 ^ nv4) << s4

                nh = nh1 if nh1 > nh2 else nh2
                if nh3 > nh: nh = nh3
                if nh4 > nh: nh = nh4
                npa = pa ^ xp
                nph = nh1 | (nh2 << 6) | (nh3 << 12) | (nh4 << 18)
                best_g[nb] = ng
                idx = (((ng + nh) >> 1) << 6) | nh
                if idx >= len(buckets):
                    buckets.extend([] for _ in range(idx - len(buckets) + 512))
                buckets[idx].append((nb, nkeys, cell, blank, npa, nph))
                if idx < cursor: cursor = idx


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = [n for n in os.listdir(in_dir) if n.endswith(".in")] if os.path.isdir(in_dir) else []
    if names:
        name = names[0]
        data = open(os.path.join(in_dir, name), "rb").read()
    else:
        name = None
        data = sys.stdin.buffer.read()
    nums = list(map(int, data.split()))
    engine = Solver(*load_tables())
    out = ("\n".join(str(engine.answer(nums[i:i + 16])) for i in range(0, len(nums) - 15, 16)) + "\n").encode()
    if name is not None:
        os.makedirs(out_dir, exist_ok=True)
        open(os.path.join(out_dir, name[:-3] + ".out"), "wb").write(out)
    else:
        sys.stdout.buffer.write(out)


if __name__ == "__main__":
    main()
