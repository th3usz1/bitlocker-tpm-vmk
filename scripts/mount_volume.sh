#!/usr/bin/env bash
# mount_volume.sh — unlock a BitLocker volume (image or device) with a recovered
# VMK and mount it READ-ONLY. Verification/analysis must always run on a forensic
# COPY; never re-attach the original disk to its host.
#
# Usage: mount_volume.sh <image_or_device> <vmk.bin> [mountpoint]
set -euo pipefail

IMG="${1:?image or device}"
VMK="${2:?vmk.bin (32 raw bytes)}"
MNT="${3:-/mnt/bitlocker}"
WORK="$(mktemp -d /tmp/dislocker.XXXXXX)"

[ "$(stat -c%s "$VMK")" -eq 32 ] || { echo "VMK must be exactly 32 bytes"; exit 1; }

echo "[*] dislocker (VMK file) -> $WORK/dislocker-file"
sudo dislocker -V "$IMG" -K "$VMK" -r -- "$WORK"   # -r = read-only

sudo mkdir -p "$MNT"
echo "[*] mounting decrypted volume read-only at $MNT"
sudo mount -o ro,loop "$WORK/dislocker-file" "$MNT"

echo "[+] mounted. browse: ls -la $MNT"
echo "[i] to unmount:  sudo umount $MNT && sudo umount $WORK && rmdir $WORK"
