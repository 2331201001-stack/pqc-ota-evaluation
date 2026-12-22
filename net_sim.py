#!/usr/bin/env python3
"""Airtime of an OTA update under i.i.d. packet loss. Needs pqc_ota_sim.py.
Data-frame airtime only: no ACKs, join, class switching, gaps or duty cycle."""
import csv, math
import numpy as np
from pqc_ota_sim import costs, SIGS

def lora(sf, app_payload, bw=125e3):
    ts = 2**sf/bw; de = 1 if sf >= 11 else 0
    pl = app_payload + 13                                   # LoRaWAN MAC overhead
    n = 8 + max(math.ceil((8*pl - 4*sf + 44)/(4*(sf-2*de)))*5, 0)
    return (12.25 + n)*ts

# name: (useful bytes per fragment, seconds per frame)
LINKS = {
  "LoRa SF7":  (222-3, lora(7, 222)),     # IN865 max app payload, 3 B fragment header
  "LoRa SF9":  (115-3, lora(9, 115)),
  "LoRa SF12": (51-3,  lora(12, 51)),
  "802.15.4":  (80, (127+6)*8/250e3),     # ASSUMPTION: 80 B useful per max frame
}

def arq_multicast(k, p, N):
    """Expected frames: each fragment repeated until all N devices have it."""
    if p == 0: return k
    return k*sum(1-(1-p**t)**N for t in range(200))

def fec_multicast(k, p, N, rng, runs=200):
    """Ideal erasure code (any k frames decode): frames until the worst device has k."""
    if p == 0: return k
    return float(np.mean(k + rng.negative_binomial(k, 1-p, (runs, N)).max(axis=1)))

if __name__ == "__main__":
    rng, rows = np.random.default_rng(7), []
    for sig in SIGS:
        for label, ratio in (("full", None), ("delta 1%", .01), ("delta 10%", .10)):
            c = costs(256*1024, 1024, ratio or .01, sig)
            size = c["full_bytes"] if ratio is None else c["delta_bytes"]
            for link, (frag, t) in LINKS.items():
                k = math.ceil(size/frag)
                for p in (0, .1, .3):
                    for N in (1, 100, 1000):
                        rows.append(dict(sig=sig, update=label, link=link, loss=p, devices=N, bytes=size,
                            unicast_s=round(N*k/(1-p)*t, 1),
                            mc_arq_s=round(arq_multicast(k, p, N)*t, 1),
                            mc_fec_s=round(fec_multicast(k, p, N, rng)*t, 1)))
    with open("network_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
    print("ML-DSA-44, loss 10%")
    for r in rows:
        if r["sig"] == "ML-DSA-44" and r["loss"] == .1:
            print(r["link"], r["update"], r["devices"], r["unicast_s"], r["mc_arq_s"], r["mc_fec_s"])
    print("\nSignature effect: LoRa SF7, delta 1%, loss 10%, 100 devices")
    for r in rows:
        if (r["link"], r["update"], r["loss"], r["devices"]) == ("LoRa SF7", "delta 1%", .1, 100):
            print(r["sig"], r["bytes"], r["mc_fec_s"])
