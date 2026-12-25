#!/usr/bin/env python3
"""Creates app/vectors.[ch]: real firmware pair, heatshrink patch, ML-DSA-44 signature."""
import hashlib, io, struct, urllib.request, pathlib, detools
from dilithium_py.ml_dsa import ML_DSA_44
URL = "https://github.com/arendst/Tasmota/releases/download/v{}/tasmota-minimal.bin"
old, new = (urllib.request.urlopen(URL.format(v)).read() for v in ("14.5.0", "14.6.0"))
p = io.BytesIO()
detools.create_patch(io.BytesIO(old), io.BytesIO(new), p, compression="heatshrink")
patch, H = p.getvalue(), lambda b: hashlib.sha256(b).digest()
m = struct.pack(">16sIII32s32s32s", b"nrf52840dk", 2, len(new), len(patch), H(old), H(new), H(patch))
pk, sk = ML_DSA_44.keygen()
sig = ML_DSA_44.sign(sk, m)
arrays = dict(old_fw=old, patch_data=patch, manifest=m, signature=sig, public_key=pk,
              old_hash=H(old), new_hash=H(new))
h = "#pragma once\n#include <stdint.h>\n"
h += "".join(f"#define {k} {v}U\n" for k, v in dict(OLD_LEN=len(old), NEW_LEN=len(new),
     PATCH_LEN=len(patch), MANIFEST_LEN=len(m), SIG_LEN=len(sig)).items())
h += "".join(f"extern const uint8_t {k}[];\n" for k in arrays)
c = '#include "vectors.h"\n' + "".join(
    f"const uint8_t {k}[] = {{{','.join(map(str, v))}}};\n" for k, v in arrays.items())
pathlib.Path("app/vectors.h").write_text(h); pathlib.Path("app/vectors.c").write_text(c)
print("old", len(old), "new", len(new), "patch", len(patch))
