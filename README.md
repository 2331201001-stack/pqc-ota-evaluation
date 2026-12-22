# Post-quantum firmware update evaluation

Code and result files for the manuscript.

## Run
    pip install -r requirements.txt
    sh download_firmware.sh
    python pqc_ota_sim.py                 # Merkle cost model (Table 1)
    python net_sim.py                     # airtime for synthetic sizes
    python real_fw.py                     # Tasmota delta sizes
    python patch_ota.py                   # fault injection and airtime
    (cd wled && python ../wled_fw.py)     # WLED delta sizes, writes wled/wled_firmware.csv

Timing and airtime are analytical estimates, not hardware measurements.
The two-project airtime table was computed from the CSV files with the model in net_sim.py
(see two_project_airtime.py).
