#!/usr/bin/env python3
"""Delta sizes on WLED releases. Files ./<version>_<target>, from
https://github.com/wled/WLED/releases/download/v<v>/WLED_<v>_<target>.bin"""
import csv, io, lzma, math, os, statistics as st
import detools
V = "0.14.0 0.14.1 0.14.2 0.14.3 0.14.4 0.15.0 0.15.1 0.15.2 0.15.3".split()
rows = []
for t in ("ESP8266", "ESP32"):
    have = [v for v in V if os.path.exists(f"{v}_{t}")]
    for a, b in zip(have, have[1:]):
        o, n = open(f"{a}_{t}", "rb").read(), open(f"{b}_{t}", "rb").read()
        r = dict(target=t, old=a, new=b, size=len(n))
        k = math.ceil(len(n)/1024)
        r["changed_pct"] = round(100*sum(o[i*1024:(i+1)*1024] != n[i*1024:(i+1)*1024] for i in range(k))/k, 1)
        r["lzma_image"] = len(lzma.compress(n, preset=9))
        for c in ("lzma", "heatshrink"):
            p, out = io.BytesIO(), io.BytesIO()
            detools.create_patch(io.BytesIO(o), io.BytesIO(n), p, compression=c); p.seek(0)
            detools.apply_patch(io.BytesIO(o), p, out); assert out.getvalue() == n
            r[c] = len(p.getvalue())
        rows.append(r); print(*r.values())
for t in ("ESP8266", "ESP32"):
    s = [r for r in rows if r["target"] == t]
    print(t, len(s), {k: st.median(r[k] for r in s) for k in ("size","changed_pct","lzma_image","lzma","heatshrink")},
          "patch% median", round(st.median(100*r["lzma"]/r["size"] for r in s), 1))
with open("wled_firmware.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
