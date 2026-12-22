#!/usr/bin/env python3
"""Delta sizes on real Tasmota release binaries. Put files in ./fw as <version>_<target>.
Source: https://github.com/arendst/Tasmota/releases/download/v<version>/<target>"""
import csv, io, lzma, math, statistics as st
import detools
from net_sim import LINKS, fec_multicast
from pqc_ota_sim import MF, SIGS
import struct, numpy as np

V = "13.4.0 14.0.0 14.1.0 14.2.0 14.3.0 14.4.1 14.5.0 14.6.0".split()
rows = []
for tgt in ("tasmota.bin", "tasmota32.bin"):
    for a, b in zip(V, V[1:]):
        old, new = (open(f"fw/{v}_{tgt}", "rb").read() for v in (a, b))
        r = dict(target=tgt, old=a, new=b, size=len(new))
        for c in (1024, 4096):
            n = math.ceil(len(new)/c)
            ch = [i for i in range(n) if old[i*c:(i+1)*c] != new[i*c:(i+1)*c]]
            r[f"changed_pct_{c}"] = round(100*len(ch)/n, 1)
            r[f"chunk_bytes_{c}"] = sum(len(new[i*c:(i+1)*c]) + 4 for i in ch)
        patch = io.BytesIO()
        detools.create_patch(io.BytesIO(old), io.BytesIO(new), patch, compression="lzma")
        out = io.BytesIO(); patch.seek(0)
        detools.apply_patch(io.BytesIO(old), patch, out)
        assert out.getvalue() == new
        r["patch_bytes"] = len(patch.getvalue())
        r["lzma_full_bytes"] = len(lzma.compress(new, preset=9))
        rows.append(r); print(*r.values())
with open("real_firmware.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)

rng = np.random.default_rng(7); over = SIGS["ML-DSA-44"][0] + struct.calcsize(MF)
for tgt in ("tasmota.bin", "tasmota32.bin"):
    s = [r for r in rows if r["target"] == tgt]
    print("\n", tgt)
    for k in ("size", "changed_pct_1024", "changed_pct_4096", "chunk_bytes_1024", "lzma_full_bytes", "patch_bytes"):
        x = [r[k] for r in s]; print(k, "median", st.median(x), "range", min(x), max(x))
    for k in ("size", "lzma_full_bytes", "patch_bytes"):
        by = st.median(r[k] for r in s) + over
        for link in ("LoRa SF7", "802.15.4"):
            frag, t = LINKS[link]; m = math.ceil(by/frag)
            print(k, link, "uni1", round(m/.9*t, 1), "uni100", round(100*m/.9*t, 1),
                  "mc100", round(fec_multicast(m, .1, 100, rng)*t, 1))
