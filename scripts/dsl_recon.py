#!/usr/bin/env python3
"""
dsl_recon.py — Reconnaissance of a DSLogic/DSView .dsl capture.

Prints capture metadata and, per channel, the idle level and transition density,
then proposes which channel is SCK / MISO / MOSI / flash-CS#. Run this first to
confirm the channel map before a full decode.

A .dsl is a ZIP: `header` (ini), `session` (json), and per-channel packed bit
blocks `L-<ch>/<n>` (1 bit/sample, 8 samples/byte, LSB = earliest sample).
"""
import sys, zipfile, configparser
import numpy as np

PATH = sys.argv[1]
z = zipfile.ZipFile(PATH)
names = set(z.namelist())
cp = configparser.ConfigParser(); cp.read_string(z.read("header").decode("utf-8", "replace"))
h = cp["header"]
nprobes = int(h["total probes"])
print(f"samplerate = {h['samplerate'].strip()}")
print(f"total samples = {int(h['total samples']):,}")
print(f"probes = {nprobes}   blocks/ch = {h['total blocks']}\n")

POP = np.array([bin(i).count("1") for i in range(256)], np.int64)
TR = np.array([bin((b ^ (b >> 1)) & 0x7F).count("1") for b in range(256)], np.int64)

def raw(ch):
    i, out = 0, []
    while f"L-{ch}/{i}" in names:
        out.append(z.read(f"L-{ch}/{i}")); i += 1
    return np.frombuffer(b"".join(out), dtype=np.uint8)

stats = {}
print(f"{'ch':>3}  {'idle':>6}  {'transitions':>12}  {'density':>9}")
for ch in range(nprobes):
    r = raw(ch)
    mean = int(POP[r].sum()) / (r.size * 8)
    tr = int(TR[r].sum()) + int(np.count_nonzero(((r[:-1] >> 7) & 1) != (r[1:] & 1)))
    stats[ch] = (mean, tr)
    ns = r.size * 8
    print(f"{ch:>3}  {mean:>6.3f}  {tr:>12,}  {tr/ns:>9.5f}")

active = {c: v for c, v in stats.items() if 0.0001 < v[0] < 0.9999}
if active:
    sck = max(active, key=lambda c: active[c][1])
    rest = [c for c in active if c != sck]
    # two highest-transition lines = data pair (MISO/MOSI); MOSI idles lower than
    # MISO (holds even with no MISO pull-up); the rest are CS#.
    data = sorted(rest, key=lambda c: -stats[c][1])[:2]
    cs = [c for c in rest if c not in data]
    miso = mosi = None
    if len(data) == 2:
        mosi = min(data, key=lambda c: stats[c][0])
        miso = max(data, key=lambda c: stats[c][0])
    elif len(data) == 1:
        d = data[0]
        miso, mosi = (d, None) if stats[d][0] > 0.5 else (None, d)
    csf = min(cs, key=lambda c: stats[c][1]) if cs else None
    hi = "idle high" if (miso is not None and stats[miso][0] > 0.5) else "idle low (no pull-up)"
    print("\nproposed map:")
    print(f"  SCK      = ch{sck}   (most transitions = the clock)")
    print(f"  MISO     = ch{miso}  ({hi}; TPM->CPU, VMK travels here)")
    print(f"  MOSI     = ch{mosi}  (idles lower; CPU->TPM commands/addresses)")
    print(f"  FLASH_CS = ch{csf}   (few asserts; used to exclude flash)")
    print(f"\n  dsl_decode.py '{PATH}' --sck {sck} --miso {miso} --mosi {mosi} --flash-cs {csf}")
    print("  (or run dsl_decode.py with no channel flags: it autodetects the same way,")
    print("   auto-swaps MISO/MOSI if needed, and prints whether this chip is the TPM.)")
