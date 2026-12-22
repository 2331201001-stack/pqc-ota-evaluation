import csv, math, statistics as st
import numpy as np
from net_sim import LINKS, fec_multicast

rng, over, sets = np.random.default_rng(7), 2420 + 124, {}
for proj, f, key in (("Tasmota", "real_firmware.csv", "patch_bytes"), ("WLED", "wled_firmware.csv", "lzma")):
    for r in csv.DictReader(open(f)):
        t = r["target"].replace("tasmota32.bin", "ESP32").replace("tasmota.bin", "ESP8266")
        sets.setdefault((proj, t), []).append((int(r["size"]), int(r[key])))
for name, v in sets.items():
    for link in ("LoRa SF7", "802.15.4"):
        frag, a = LINKS[link]
        k = [math.ceil((st.median(x[i] for x in v) + over)/frag) for i in (0, 1)]
        full, patch = (fec_multicast(m, .1, 100, rng)*a for m in k)
        print(*name, link, round(full, 1), round(patch, 1), "N*", round(full/(k[1]/.9*a), 1))
