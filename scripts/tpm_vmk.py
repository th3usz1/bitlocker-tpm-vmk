#!/usr/bin/env python3
"""
tpm_vmk.py — Locate the TPM2_Unseal response in a reconstructed TPM response
stream and extract the BitLocker VMK (Volume Master Key).

BitLocker unseals the VMK as a "key datum": a 12-byte header
    2C 00 00 00 | 01 00 00 00 | 03 20 00 00
(size=0x2C, type, value-type KEY, cipher 0x2003 = VMK/AES-256) followed by the
32-byte AES-256 key. In TPM-only mode this crosses the SPI bus in clear inside
the TPM2_Unseal response.
"""
import argparse
import numpy as np

AP = argparse.ArgumentParser()
AP.add_argument("stream")
AP.add_argument("--conf", help="per-bit confidence .npy from dsl_decode.py")
AP.add_argument("--out", default="vmk.bin")
A = AP.parse_args()

buf = open(A.stream, "rb").read()
print(f"stream: {len(buf)} bytes")

# --- TPM2 response framing: tag(2) size(4) responseCode(4), rc=SUCCESS ---
frames, i, n = [], 0, len(buf)
while i + 10 <= n:
    tag = (buf[i] << 8) | buf[i + 1]
    if tag in (0x8001, 0x8002):
        size = int.from_bytes(buf[i + 2:i + 6], "big")
        rc = int.from_bytes(buf[i + 6:i + 10], "big")
        if rc == 0 and 10 <= size <= n - i:
            frames.append((i, tag, size)); i += size; continue
    i += 1
n8002 = sum(1 for _, t, _ in frames if t == 0x8002)
print(f"TPM2 frames (rc=SUCCESS): {len(frames)}  (tag 8002 / sessions: {n8002})")
for off, tag, size in frames[:6]:
    tagname = "8002 (w/ session - TPM2_Unseal candidate)" if tag == 0x8002 else "8001"
    print(f"  @{off:<6} tag={tag:04x} size={size:<4} head={buf[off:off+12].hex(' ')}")

# --- BitLocker VMK datum: 12-byte header + 32-byte AES-256 key ---
SIG = bytes.fromhex("2c000000" "01000000" "03200000")
hits, start = [], 0
while (j := buf.find(SIG, start)) >= 0:
    hits.append(j); start = j + 1
print(f"\nVMK datum signature: {len(hits)} hit(s) at {hits}")

if not hits:
    print("No VMK datum found in stream."); raise SystemExit(1)

off = hits[0]
vmk = buf[off + 12:off + 12 + 32]
open(A.out, "wb").write(vmk)
print(f"VMK @offset {off+12}: {vmk.hex()}")
print(f"wrote {A.out}")

# --- per-bit confidence of the 256 VMK bits (robustness, report step 6) ---
if A.conf:
    conf = np.load(A.conf)
    if conf.size == 8 * len(buf):
        bitslice = conf[(off + 12) * 8:(off + 12 + 32) * 8]
        vals, cnts = np.unique(np.round(bitslice, 3), return_counts=True)
        print("\nper-bit confidence histogram (256 bits):",
              {float(v): int(c) for v, c in zip(vals, cnts)})
        print(f"  bits < 1.0 : {int(np.count_nonzero(bitslice < 1.0))}")
        print(f"  bits < 0.5 : {int(np.count_nonzero(bitslice < 0.5))}  (indeterminate)")
