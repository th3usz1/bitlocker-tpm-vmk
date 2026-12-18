#!/usr/bin/env bash
# install.sh — set up the Python venv for the bitlocker-tpm-vmk skill, and
# optionally link the skill into ~/.claude/skills so Claude Code can load it.
#
#   ./install.sh           create the venv (numpy + cryptography)
#   ./install.sh --link    also symlink this repo into ~/.claude/skills/
#   VENV=/path ./install.sh use a custom venv path (default: ~/.venvs/btlk)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${VENV:-$HOME/.venvs/btlk}"
SKILLS_DIR="$HOME/.claude/skills"
LINK=0
[ "${1:-}" = "--link" ] && LINK=1

echo "[*] creating venv at $VENV"
python3 -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r "$HERE/scripts/requirements.txt"
chmod +x "$HERE"/scripts/*.py "$HERE"/scripts/*.sh 2>/dev/null || true
echo "[+] venv ready: $VENV/bin/python"

if [ "$LINK" = 1 ]; then
    mkdir -p "$SKILLS_DIR"
    TARGET="$SKILLS_DIR/bitlocker-tpm-vmk"
    if [ -e "$TARGET" ] && [ ! -L "$TARGET" ]; then
        echo "[!] $TARGET already exists and is not a symlink; skipping link."
    else
        ln -sfn "$HERE" "$TARGET"
        echo "[+] linked skill: $TARGET -> $HERE"
    fi
fi

cat <<EOF

[✓] Done.
    Python (use for the scripts):  $VENV/bin/python
    Skill dir (for Claude Code):   $SKILLS_DIR/bitlocker-tpm-vmk
                                   $([ "$LINK" = 1 ] || echo "(run with --link, or clone the repo directly into this path)")

Quick test of the scripts:
    $VENV/bin/python "$HERE/scripts/dsl_recon.py" --help 2>/dev/null || \
    $VENV/bin/python "$HERE/scripts/dsl_recon.py" /ruta/a/captura.dsl

Then restart Claude Code and ask it to recover a BitLocker VMK from your .dsl capture.
EOF
