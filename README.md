# OTA update benchmark, nRF52840DK (RIOT 2025.07)

Ready binary: otabench_nrf52840dk.elf (5 rounds, starts 20 s after reset, then re-prints results every 60 s).

Output: CSV,round,operation,time_us,peak_stack_bytes,ok   (ok must be 1)

Measured: SHA-256 of old image, ML-DSA-44 verify and bad-signature rejection (PQClean "clean" code,
not the pqm4 m4f code cited in the paper), heatshrink patch decode, patch to flash, flash
erase+write time, SHA-256 read-back. Test data: tasmota-minimal 14.5.0 -> 14.6.0, throwaway key.
The flash_erase_write line is part of patch_to_flash, not additional.

## Rebuild
Needs arm-none-eabi-gcc, `pip install detools==0.53.1 dilithium-py`, and clones of RIOT (tag 2025.07),
PQClean and detools next to app/. The third-party sources are copied into app/ (see their licences).
    python gen_vectors.py
    make -C app RIOTBASE=$PWD/RIOT

## Rebuild note
Also copy the detools, heatshrink and PQClean ml-dsa-44 sources into app/ (with fips202.c, fips202.h, randombytes.h) and prefix the sha3_* names in fips202.h to avoid a clash with RIOT.

## Status
Run on an nRF52840DK in FIT IoT-LAB; see hardware_results.csv.
