#!/usr/bin/env bash
# Fetches the Nangate45 std cell lib and the SRAM macro stub from OpenROAD-flow-scripts, pinned so reruns get the same files.
set -euo pipefail

ORFS_SHA=81d3e8f335dfeac866a6e60726a3b3be13dd0e12  # pinned 2026-12-31, see the decision log
BASE="https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/${ORFS_SHA}/flow/platforms/nangate45"
DEST="$(dirname "$0")/pdk"
mkdir -p "$DEST"

# lefs and setRC.tcl (calibrated wire R/C per layer) are for make place
for f in lib/NangateOpenCellLibrary_typical.lib lib/fakeram45_1024x32.lib \
         lef/NangateOpenCellLibrary.tech.lef lef/NangateOpenCellLibrary.macro.lef lef/fakeram45_1024x32.lef \
         setRC.tcl; do
    out="$DEST/$(basename "$f")"
    [ -s "$out" ] && continue  # already fetched, skip so make synth works offline after the first time
    curl -fsSL "$BASE/$f" -o "$out.tmp" && mv "$out.tmp" "$out"  # tmp then mv, so a cut-off download isn't kept as done
    echo "fetched $f"
done
