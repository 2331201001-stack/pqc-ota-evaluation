#!/usr/bin/env python3
"""Patch-based signed update: fault tests on real firmware + airtime data.
Run in a directory containing fw/ (see real_fw.py)."""
import hashlib, io, math, random, struct, statistics as st
import numpy as np, detools
from dilithium_py.ml_dsa import ML_DSA_44
from net_sim import LINKS, fec_multicast, arq_multicast

H = lambda b: hashlib.sha256(b).digest()
MF = ">16sIII32s32s32s"   # class, seq, new length, patch length, H(old), H(new), H(patch)
BLOCK = 4096
V = "13.4.0 14.0.0 14.1.0 14.2.0 14.3.0 14.4.1 14.5.0 14.6.0".split()
fw = lambda v, t: open(f"fw/{v}_{t}", "rb").read()

def mkpatch(old, new, comp="lzma"):
    p = io.BytesIO()
    detools.create_patch(io.BytesIO(old), io.BytesIO(new), p, compression=comp)
    return p.getvalue()

class PowerCut(Exception): pass

class Device:
    def __init__(s, pk, img, seq=1):
        s.pk, s.slot, s.state, s.cut, s.steps = pk, [img, b""], (0, seq), None, 0
    def tick(s):
        if s.steps == s.cut: raise PowerCut
        s.steps += 1
    def update(s, m, sig, patch):
        if len(m) != struct.calcsize(MF) or not ML_DSA_44.verify(s.pk, m, sig): return "bad-signature"
        cls, seq, n, pn, ho, hn, hp = struct.unpack(MF, m)
        act, cur = s.state
        if seq <= cur: return "rollback"
        if len(patch) != pn or H(patch) != hp: return "bad-patch"   # before the decoder sees it
        if H(s.slot[act]) != ho: return "wrong-base"
        out = io.BytesIO()
        detools.apply_patch(io.BytesIO(s.slot[act]), io.BytesIO(patch), out)
        img, t = out.getvalue(), 1-act
        s.slot[t] = b""
        for i in range(0, len(img), BLOCK):
            s.tick(); s.slot[t] += img[i:i+BLOCK]
        if len(s.slot[t]) != n or H(s.slot[t]) != hn: return "bad-image"
        s.tick(); s.tick(); s.state = (t, seq)      # trial boot, then atomic commit
        return "ok"

def tests(trials=100):
    rng = random.Random(1); pk, sk = ML_DSA_44.keygen()
    old, new = fw("14.5.0", "tasmota.bin"), fw("14.6.0", "tasmota.bin")
    p = mkpatch(old, new)
    m = struct.pack(MF, b"esp8266", 2, len(new), len(p), H(old), H(new), H(p))
    sig = ML_DSA_44.sign(sk, m)
    def flip(x):
        i = rng.randrange(len(x)); return x[:i] + bytes([x[i] ^ 1 << rng.randrange(8)]) + x[i+1:]
    res = {}
    def attack(name, m_, s_, p_, seq=1, base=old):
        d = Device(pk, base, seq); r = d.update(m_, s_, p_)
        a = res.setdefault(name, [0, 0]); a[1] += 1
        a[0] += r != "ok" and d.state == (0, seq) and d.slot[0] == base
    for _ in range(trials):
        attack("patch bit flip", m, sig, flip(p))
        attack("truncated patch", m, sig, p[:rng.randrange(len(p))])
        attack("manifest bit flip", flip(m), sig, p)
        attack("signature bit flip", m, flip(sig), p)
        attack("replay or rollback", m, sig, p, seq=rng.randrange(2, 99))
        attack("wrong base", m, sig, p, base=flip(old))
    d = Device(pk, old); assert d.update(m, sig, p) == "ok" and d.slot[d.state[0]] == new
    ok = 0
    for cut in range(d.steps):
        x = Device(pk, old); x.cut = cut
        try: x.update(m, sig, p)
        except PowerCut: pass
        kept = x.state == (0, 1) and x.slot[0] == old; x.cut = None
        ok += kept and x.update(m, sig, p) == "ok" and x.slot[x.state[0]] == new
    res["power cut"] = [ok, d.steps]
    return res

SIG = {"ECDSA P-256": 64, "LMS": 1456, "ML-DSA-44": 2420, "SLH-DSA-128s": 7856}

if __name__ == "__main__":
    for k, v in tests().items(): print(k, v)
    ms = struct.calcsize(MF); rng = np.random.default_rng(7)
    for t in ("tasmota.bin", "tasmota32.bin"):
        pairs = [(fw(a, t), fw(b, t)) for a, b in zip(V, V[1:])]
        full = st.median(len(n) for _, n in pairs)
        lz = st.median(len(mkpatch(a, b)) for a, b in pairs)
        hs = st.median(len(mkpatch(a, b, "heatshrink")) for a, b in pairs)
        print(t, "full", full, "lzma-patch", lz, "heatshrink-patch", hs, "manifest", ms)
        for name, sb in SIG.items():
            tm = []
            for body in (full, lz):
                frag, a = LINKS["LoRa SF7"]; k = math.ceil((body+sb+ms)/frag)
                tm.append(round(fec_multicast(k, .1, 100, rng)*a, 1))
            print("  sig", name, "full,patch mc100", tm)
        frag, a = LINKS["LoRa SF7"]
        for label, body in (("full", full), ("patch", lz), ("hs", hs)):
            k = math.ceil((body+2420+ms)/frag)
            print(" ", label, "uni", [round(N*k/.9*a) for N in (1, 10, 100, 1000)],
                  "mcfec", [round(fec_multicast(k, .1, N, rng)*a) for N in (1, 10, 100, 1000)],
                  "mcarq", [round(arq_multicast(k, .1, N)*a) for N in (1, 10, 100, 1000)],
                  "loss", [round(fec_multicast(k, q, 100, rng)*a) for q in (0, .1, .2, .3)])
