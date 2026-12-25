#!/usr/bin/env python3
"""Incremental Merkle OTA with anti-rollback: host-side simulation.
Needs: pip install dilithium-py  (research code, not for production)."""
import csv, hashlib, random, struct
from dilithium_py.ml_dsa import ML_DSA_44

H = lambda b: hashlib.sha256(b).digest()
split = lambda img, c: [img[i:i+c] for i in range(0, len(img), c)]
leaf = lambda i, d: H(b"\x00" + struct.pack(">I", i) + d)   # domain separated

def root(leaves):
    lv = list(leaves)
    while len(lv) > 1:
        nx = [H(b"\x01" + lv[i] + lv[i+1]) for i in range(0, len(lv)-1, 2)]
        if len(lv) % 2: nx.append(lv[-1])
        lv = nx
    return lv[0]

img_root = lambda img, c: root(leaf(i, d) for i, d in enumerate(split(img, c)))

MF = ">16sIII32s32s"   # device class, seq, length, chunk, base root, new root
def make_update(sk, old, new, chunk, seq, cls=b"sensor-v1"):
    m = struct.pack(MF, cls, seq, len(new), chunk, img_root(old, chunk), img_root(new, chunk))
    o = split(old, chunk)
    delta = {i: d for i, d in enumerate(split(new, chunk)) if i >= len(o) or o[i] != d}
    return m, ML_DSA_44.sign(sk, m), delta

class PowerCut(Exception): pass

class Device:
    def __init__(s, pk, img, chunk, seq=1):
        s.pk, s.chunk = pk, chunk
        s.slot = [bytes(img), b""]
        s.state = (0, seq)          # (active slot, seq): ONE atomic record (assumption)
        s.steps, s.cut_at = 0, None
    def tick(s):
        if s.steps == s.cut_at: raise PowerCut
        s.steps += 1
    def image(s): return s.slot[s.state[0]]
    def update(s, m, sig, delta, boot_ok=True):
        if len(m) != struct.calcsize(MF) or not ML_DSA_44.verify(s.pk, m, sig): return "bad-signature"
        cls, seq, n, c, base, new = struct.unpack(MF, m)
        act, cur = s.state
        if cls.rstrip(b"\0") != b"sensor-v1" or c != s.chunk: return "wrong-target"
        if seq <= cur: return "rollback"
        if img_root(s.slot[act], c) != base: return "wrong-base"
        old, t, buf = split(s.slot[act], c), 1-act, bytearray()
        count = (n + c - 1)//c
        if any(i < 0 or i >= count for i in delta): return "bad-index"
        s.slot[t] = b""
        for i in range(count):
            d = delta.get(i, old[i] if i < len(old) else b"")
            s.tick(); buf += d; s.slot[t] = bytes(buf)      # one flash write
        if len(s.slot[t]) != n or img_root(s.slot[t], c) != new: return "root-mismatch"
        s.tick()                                            # before trial boot
        if not boot_ok: return "boot-failed"
        s.tick(); s.state = (t, seq)                        # confirm + counter together
        return "ok"

def mutate(img, chunk, ratio, rng):
    b = bytearray(img); n = len(split(img, chunk))
    for i in rng.sample(range(n), max(1, round(n*ratio))):
        b[i*chunk] ^= 1 + rng.randrange(255)
    return bytes(b)

# ---------------- functional, attack and power-cut tests ----------------
def tests(trials=200, size=16*1024, c=512):
    rng = random.Random(1)
    pk, sk = ML_DSA_44.keygen()
    old = rng.randbytes(size); new = mutate(old, c, .25, rng)
    m, sig, delta = make_update(sk, old, new, c, 2)
    d = Device(pk, old, c); assert d.update(m, sig, delta) == "ok" and d.image() == new
    res = {}
    def attack(name, m_, s_, dl, seq=1, base=old):
        dev = Device(pk, base, c, seq); before = (dev.state, dev.image())
        r = dev.update(m_, s_, dl)
        ok = r != "ok" and (dev.state, dev.image()) == before
        a = res.setdefault(name, [0, 0]); a[0] += ok; a[1] += 1
    flip = lambda x, i: x[:i] + bytes([x[i] ^ (1 << rng.randrange(8))]) + x[i+1:]
    for _ in range(trials):
        k = rng.choice(list(delta))
        attack("flipped chunk bit", m, sig, {**delta, k: flip(delta[k], rng.randrange(c))})
        attack("dropped changed chunk", m, sig, {i: v for i, v in delta.items() if i != k})
        attack("truncated chunk", m, sig, {**delta, k: delta[k][:-1]})
        attack("tampered manifest", flip(m, rng.randrange(len(m))), sig, delta)
        attack("replay / rollback", m, sig, delta, seq=rng.randrange(2, 100))
        attack("wrong base image", m, sig, delta, base=mutate(old, c, .1, rng))
    total = Device(pk, old, c); total.update(m, sig, delta)
    safe = 0
    for cut in range(total.steps):          # exhaustive: every write/commit step
        dev = Device(pk, old, c); dev.cut_at = cut
        try: dev.update(m, sig, delta)
        except PowerCut: pass
        kept = dev.state == (0, 1) and dev.image() == old
        dev.cut_at = None
        safe += kept and dev.update(m, sig, delta) == "ok" and dev.image() == new
    res["power cut (every step)"] = [safe, total.steps]
    dev = Device(pk, old, c)
    res["failed trial boot"] = [int(dev.update(m, sig, delta, boot_ok=False) == "boot-failed" and dev.state == (0, 1)), 1]
    return res

# ---------------- analytical cost model ----------------
CLOCK_HZ = 64e6         # nRF52840
SHA_CYC = 5608          # measured on nRF52840 (RIOT software SHA-256)
comp = lambda n: (n + 9 + 63)//64
# name: (signature bytes, verify cycles)
SIGS = {
  "ML-DSA-44":   (2420, 3_248_256),                 # measured on nRF52840, PQClean clean
  "SLH-DSA-128s": (7856, 7_471_794),                # pqm4 sphincs-sha2-128s-simple, clean (pre-FIPS 205)
  "LMS-H10-W8":  (1456, (34*128 + 20)*SHA_CYC),     # ESTIMATE from approximate hash count
}
def costs(size, c, ratio, sig):
    sb, vc = SIGS[sig]; n = size//c; k = max(1, round(n*ratio))
    mlen = struct.calcsize(MF)
    inner = (n-1)*comp(65)
    ms = lambda h: (vc + h*SHA_CYC)/CLOCK_HZ*1000
    return dict(size_KB=size//1024, chunk=c, delta_pct=ratio*100, sig=sig,
        full_bytes=size+sb+mlen, delta_bytes=k*(c+4)+sb+mlen,
        full_ms=round(ms(comp(size)), 1),
        # new root from cached old leaf hashes (cache must be integrity protected)
        cached_ms=round(ms(k*comp(c+5)+inner), 1),
        # rehash base (wrong-base check) AND read back the whole new slot
        rehash_ms=round(ms(2*(n*comp(c+5)+inner)), 1),
        cache_RAM_or_flash_B=32*n)

if __name__ == "__main__":
    for k, (a, b) in tests().items(): print(f"{k:26s} {a}/{b} handled safely")
    rows = [costs(s*1024, c, r, g) for s in (64, 256, 1024) for c in (512, 1024, 4096)
            for r in (.01, .05, .10, .25, 1.0) for g in SIGS]
    with open("results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
    print("\n256 KB, 1 KB chunks")
    for r in rows:
        if r["size_KB"] == 256 and r["chunk"] == 1024:
            print(r["sig"], r["delta_pct"], r["full_bytes"], r["delta_bytes"], r["full_ms"], r["cached_ms"], r["rehash_ms"])
    # shift effect: 4 bytes inserted mid-image, same total length
    old = random.Random(2).randbytes(256*1024)
    new = old[:131072] + b"ABCD" + old[131072:-4]
    a, b = split(old, 1024), split(new, 1024)
    print("\n4-byte insertion changes", sum(x != y for x, y in zip(a, b)), "of", len(a), "chunks")
