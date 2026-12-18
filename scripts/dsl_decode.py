#!/usr/bin/env python3
"""
dsl_decode.py — Decode SPI/TPM traffic from a DSLogic/DSView .dsl capture and
reconstruct the TPM response stream (concatenated DATA_FIFO reads).

The TPM (TCG PTP) shares SCK/MISO/MOSI with the SPI boot flash. The TPM's own
CS# is frequently NOT probed, so transactions are segmented by SCK idle gaps and
flash traffic is excluded by requiring the flash CS# to stay de-asserted (high).

Each PTP-SPI transaction: byte0 = R/W(bit7) | (size-1); bytes1..3 = 24-bit reg
address (TIS space 0xD4xxxx); wait-state bytes; then `size` data bytes. Reads of
DATA_FIFO (0xD40024) carry the TPM response, which is concatenated here.

Outputs: <out>.bin (TPM response stream) and <out>.conf.npy (per-byte min bit
confidence in [0,1], for --sample integrate).
"""
import argparse, zipfile, configparser, sys
import numpy as np

AP = argparse.ArgumentParser()
AP.add_argument("dsl")
AP.add_argument("-o", "--out", default="tpm_stream")
AP.add_argument("--sck", type=int, default=None)
AP.add_argument("--miso", type=int, default=None)
AP.add_argument("--mosi", type=int, default=None)
AP.add_argument("--flash-cs", type=int, default=None, help="flash CS# channel (idle high)")
AP.add_argument("--tpm-cs", type=int, default=None, help="TPM CS# channel if probed")
AP.add_argument("--bitorder", choices=["little", "big", "auto"], default="auto")
AP.add_argument("--sample", choices=["edge", "integrate"], default="integrate")
AP.add_argument("--gap", type=int, default=0, help="SCK-gap samples to split transactions (0=auto)")
AP.add_argument("--fifo-addr", type=lambda s: int(s, 0), default=0xD40024)
AP.add_argument("--edge", choices=["rising", "falling"], default="rising")
A = AP.parse_args()

z = zipfile.ZipFile(A.dsl)
names = set(z.namelist())
cp = configparser.ConfigParser(); cp.read_string(z.read("header").decode("utf-8", "replace"))
num, unit = cp["header"]["samplerate"].split()
SR = float(num) * {"Hz":1, "kHz":1e3, "MHz":1e6, "GHz":1e9}[unit]
NPROBES = int(cp["header"]["total probes"])
print(f"samplerate={SR/1e6:.0f} MHz  probes={NPROBES}")

def raw(ch):
    i, out = 0, []
    while f"L-{ch}/{i}" in names:
        out.append(z.read(f"L-{ch}/{i}")); i += 1
    return np.frombuffer(b"".join(out), dtype=np.uint8)

POP = np.array([bin(i).count("1") for i in range(256)], np.int64)
# intra-byte transitions for little-endian time order (bits 0..7 = time order)
TR_INTRA = np.array([bin((b ^ (b >> 1)) & 0x7F).count("1") for b in range(256)], np.int64)

def bits(ch, order):
    return np.unpackbits(raw(ch), bitorder=order)

def _shift(idx, order):
    return (idx & 7) if order == "little" else (7 - (idx & 7))

def gather_bits(r, idx, order):
    """Read sample bits at global indices directly from the packed bytes, with no
    full unpack — memory stays ~O(packed size) regardless of capture length."""
    return ((r[idx >> 3] >> _shift(idx, order)) & 1).astype(np.uint8)

def edges_from_packed(r, order, kind="rising", chunk_bytes=1 << 25):
    """SCK edge indices, unpacking only small chunks of packed bytes at a time so
    boolean temporaries stay small (handles multi-gigasample captures)."""
    want = 1 if kind == "rising" else 0
    parts, prev = [], None
    for b0 in range(0, r.size, chunk_bytes):
        seg = np.unpackbits(r[b0:b0 + chunk_bytes], bitorder=order)
        g = b0 * 8
        if kind == "rising":
            e = np.flatnonzero((seg[1:] == 1) & (seg[:-1] == 0)) + (g + 1)
        else:
            e = np.flatnonzero((seg[1:] == 0) & (seg[:-1] == 1)) + (g + 1)
        parts.append(e)
        if prev is not None and prev != want and int(seg[0]) == want:
            parts.append(np.array([g], dtype=e.dtype))
        prev = int(seg[-1])
    if not parts:
        return np.empty(0, np.int64)
    out = np.concatenate(parts); out.sort()
    return out

# ---- auto-detect channel roles if not given ----
def autodetect():
    stats = {}
    for ch in range(NPROBES):
        r = raw(ch)
        mean = int(POP[r].sum()) / (r.size * 8)
        intra = int(TR_INTRA[r].sum())
        inter = int(np.count_nonzero(((r[:-1] >> 7) & 1) != (r[1:] & 1)))  # byte boundaries
        stats[ch] = (mean, intra + inter)
    active = {c: v for c, v in stats.items() if 0.0001 < v[0] < 0.9999}
    sck = max(active, key=lambda c: active[c][1])          # most transitions
    rest = [c for c in active if c != sck]
    # the two highest-transition lines are the data pair (MISO/MOSI); the rest
    # are CS#(s). MOSI idles lower than MISO (works even if MISO doesn't idle
    # high, e.g. no pull-up). Which data line truly carries the address is only
    # certain after decode (look for 0xD4xxxx); override with --miso/--mosi.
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
    print("autodetect:", {c: (round(m, 3), t) for c, (m, t) in stats.items()})
    return sck, miso, mosi, csf

sck_ch, miso_ch, mosi_ch, csf_ch = A.sck, A.miso, A.mosi, A.flash_cs
if None in (sck_ch, miso_ch, mosi_ch):
    a_sck, a_miso, a_mosi, a_csf = autodetect()
    sck_ch = a_sck if sck_ch is None else sck_ch
    miso_ch = a_miso if miso_ch is None else miso_ch
    mosi_ch = a_mosi if mosi_ch is None else mosi_ch
    csf_ch = a_csf if csf_ch is None else csf_ch
print(f"channels -> SCK={sck_ch} MISO={miso_ch} MOSI={mosi_ch} FLASH_CS={csf_ch} TPM_CS={A.tpm_cs}")

# ---- bit order ----
order = A.bitorder
if order == "auto":
    r = raw(sck_ch)
    re = edges_from_packed(r, "little", "rising")
    d = np.diff(re)
    reg_l = np.count_nonzero(d < 40) / max(1, d.size)
    del r
    order = "little" if reg_l > 0.5 else "big"
    print(f"bitorder auto -> {order}")

# ---- SCK edges (from packed bytes: bounded memory on huge captures) ----
r_sck = raw(sck_ch)
NS = r_sck.size * 8
edge_idx = edges_from_packed(r_sck, order, A.edge)
del r_sck
print(f"SCK {A.edge} edges: {edge_idx.size}")

# bit period from the typical in-transaction edge spacing (diagnostic only)
gaps = np.diff(edge_idx)
bitper = int(np.median(gaps[gaps < 40])) if np.any(gaps < 40) else 8

# ---- sample each data line AT the clock edge (SPI data is valid at the edge) ----
# Value = level at the edge. Confidence (integrate mode) = agreement across the
# local neighbourhood [edge-1, edge, +1 .. +span]; this flags bits whose window
# is unstable under undersampling, without needing a single global bit period.
span = 1 if A.sample == "edge" else max(1, bitper // 2)
nbr = list(range(-1, span + 1))

def sample(ch):
    r = raw(ch)
    val = gather_bits(r, edge_idx, order)
    agree = np.ones(edge_idx.size, np.float64)
    if A.sample != "edge":
        acc = np.zeros(edge_idx.size, np.float64)
        for o in nbr:
            acc += gather_bits(r, np.clip(edge_idx + o, 0, NS - 1), order)
        frac = acc / len(nbr)                 # fraction of neighbourhood that is 1
        agree = np.where(val == 1, frac, 1 - frac)  # agreement with the edge value
    del r
    return val, agree

# ---- sample both data lines (keep both agreements for an auto-swap retry) ----
d1_b, d1_ag = sample(miso_ch)                       # autodetected MISO
if mosi_ch is not None:
    d2_b, d2_ag = sample(mosi_ch)                   # autodetected MOSI
else:
    d2_b, d2_ag = np.zeros(edge_idx.size, np.uint8), None
csf_m = sample(csf_ch)[0] if csf_ch is not None else np.ones(edge_idx.size, np.uint8)
tcs_m = sample(A.tpm_cs)[0] if A.tpm_cs is not None else None

# ---- segment into transactions ----
GAP = A.gap if A.gap else max(32, bitper * 4)
starts = np.concatenate(([0], np.flatnonzero(gaps > GAP) + 1))
ends = np.concatenate((starts[1:], [edge_idx.size]))
print(f"bit period ~{bitper} samples (~{SR/bitper/1e6:.1f} MHz)  gap={GAP}  transactions={starts.size}")

W = (1 << np.arange(7, -1, -1)).astype(np.uint8)
def to_bytes(bitarr):
    n = (bitarr.size // 8) * 8
    if n == 0:
        return np.empty(0, np.uint8), 0
    return (bitarr[:n].reshape(-1, 8) * W).sum(1).astype(np.uint8), n

TIS_LO, TIS_HI = 0xD40000, 0xD4FFFF   # TPM TIS/PTP register window (how we know
#                                       a chip is the TPM and not another SPI device)

def decode_stream(miso_b, miso_conf, mosi_b):
    """Rebuild the TPM response stream for one MISO/MOSI assignment."""
    stream, conf_bits = bytearray(), []
    addr_hist, fifo_lens = {}, {}
    n_flash = n_tpm = n_fifo = n_tis = 0
    for st, en in zip(starts.tolist(), ends.tolist()):
        if en - st < 32:
            continue
        if tcs_m is not None:
            if np.any(tcs_m[st:en] == 1):      # TPM CS# de-asserted -> not a TPM xfer
                n_flash += 1; continue
        elif csf_ch is not None and np.any(csf_m[st:en] == 0):  # flash CS# asserted
            n_flash += 1; continue
        mo, n = to_bytes(mosi_b[st:en])
        mi, _ = to_bytes(miso_b[st:en])
        if mo.size < 4:
            continue
        n_tpm += 1
        rw = "R" if (mo[0] & 0x80) else "W"
        size = (int(mo[0]) & 0x3F) + 1
        addr = (int(mo[1]) << 16) | (int(mo[2]) << 8) | int(mo[3])
        addr_hist[(rw, addr)] = addr_hist.get((rw, addr), 0) + 1
        if TIS_LO <= addr <= TIS_HI:
            n_tis += 1
        if rw == "R" and addr == A.fifo_addr and mi.size >= 4 + size:
            n_fifo += 1
            stream += bytes(mi[-size:])
            fifo_lens[size] = fifo_lens.get(size, 0) + 1
            conf_bits.extend(miso_conf[st + n - size * 8: st + n].tolist())
    return dict(stream=stream, conf_bits=conf_bits, addr_hist=addr_hist,
                fifo_lens=fifo_lens, n_flash=n_flash, n_tpm=n_tpm,
                n_fifo=n_fifo, n_tis=n_tis)

forced = A.miso is not None and A.mosi is not None
res = decode_stream(d1_b, d1_ag.astype(np.float32), d2_b)
# Auto-swap MISO<->MOSI if this looks nothing like a TPM bus and we guessed the map
# (when both data lines idle low, idle level alone can't tell MISO from MOSI).
if res["n_tis"] == 0 and res["n_fifo"] == 0 and not forced and d2_ag is not None:
    alt = decode_stream(d2_b, d2_ag.astype(np.float32), d1_b)
    if alt["n_tis"] > 0 or alt["n_fifo"] > 0:
        print(f"auto-swap MISO<->MOSI: TIS reads {res['n_tis']}->{alt['n_tis']} "
              f"(now MISO={mosi_ch} MOSI={miso_ch})")
        res = alt

stream, conf_bits, addr_hist = res["stream"], res["conf_bits"], res["addr_hist"]
print(f"flash skipped={res['n_flash']}  TPM xfers={res['n_tpm']}  "
      f"FIFO reads={res['n_fifo']}  stream={len(stream)} bytes")
print(f"payload-len hist: {sorted(res['fifo_lens'].items())}")
top = sorted(addr_hist.items(), key=lambda kv: -kv[1])[:10]
print("top addrs:", [(rw, hex(a), c) for (rw, a), c in top])

# ---- TPM-bus verdict (two-chip identification helper) ----
if res["n_fifo"] > 0 and res["n_tis"] > 0:
    print(f"VERDICT: TPM bus CONFIRMED (TIS reads={res['n_tis']}, FIFO reads="
          f"{res['n_fifo']}) -> run tpm_vmk.py on {A.out}.bin")
elif res["n_tis"] > 0:
    print(f"VERDICT: looks like a TPM bus (TIS reads={res['n_tis']}) but 0 FIFO "
          f"reads -> check --fifo-addr / CS# mapping")
else:
    print("VERDICT: NOT a TPM bus (no 0xD4xxxx TIS registers seen) -> this chip is "
          "a different SPI device (e.g. BIOS/EC flash); no BitLocker VMK here")

open(A.out + ".bin", "wb").write(stream)
np.save(A.out + ".conf.npy", np.array(conf_bits, np.float32))  # len = 8*len(stream)
print(f"wrote {A.out}.bin ({len(stream)} B) and {A.out}.conf.npy ({len(conf_bits)} bits)")
