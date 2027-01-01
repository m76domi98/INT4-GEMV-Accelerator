"""Builds results/stage5_synth.md from the Yosys stat and the OpenSTA log. Run from the repo root: make sta."""
from __future__ import annotations  # lets the dict[...] hints work on the older python3 in the eda env

import re
import sys
from pathlib import Path

STAT = Path("results/stage5_stat.txt")
STA = Path("results/stage5_sta.log")
MACRO_LIB = Path("synth/pdk/fakeram45_1024x32.lib")
OUT = Path("results/stage5_synth.md")
MODULES = ("layer_ctrl", "w_store", "requant", "pe_tile", "pe")  # the names inside yosys's $paramod\<name>\<params> strings


def module_areas(stat_text: str) -> dict[str, float]:
    """Own area per module, keyed by plain module name. Yosys wraps parameterized ones, e.g. $paramod\\w_store\\WORDS=s32'..."""
    areas = {}
    # non-greedy up to "': " because the w_store name itself has a ' in it (s32'000...)
    for name, area in re.findall(r"Chip area for module '(.+?)': ([\d.]+)", stat_text):
        short = next(part for part in name.split("\\") if part in MODULES)
        areas[short] = float(area)
    return areas


def hierarchy_count(stat_text: str, cell: str) -> int:
    """How many of one cell the whole design has, from the design hierarchy block at the end of stat."""
    tail = stat_text.split("=== design hierarchy ===")[-1]
    m = re.search(rf"^\s+{cell}\s+(\d+)", tail, re.M)
    return int(m.group(1)) if m else 0


def last_worst_slack(text: str) -> float:
    return float(re.findall(r"worst slack (-?[\d.]+)", text)[-1])


def worst_slacks(sta_text: str) -> tuple[float, float]:
    """(all-paths WNS, core WNS). The core section starts at its marker line."""
    all_part, _, core_part = sta_text.partition("---- core ----")
    return last_worst_slack(all_part), last_worst_slack(core_part)


def main() -> None:
    stat_text, sta_text = STAT.read_text(), STA.read_text()
    areas = module_areas(stat_text)
    total = float(re.search(r"Chip area for top module '[^']+': ([\d.]+)", stat_text).group(1))
    macro_each = float(re.search(r"area\s*:\s*([\d.]+)", MACRO_LIB.read_text()).group(1))
    n_macros = hierarchy_count(stat_text, "fakeram45_1024x32")
    n_pe = hierarchy_count(stat_text, r"\S*\\pe")  # 4 PE instances, one module
    macros = n_macros * macro_each
    period = float(re.search(r"clock_period_ns: ([\d.]+)", sta_text).group(1))
    wns_all, wns_core = worst_slacks(sta_text)
    if n_macros == 0 or n_pe == 0:
        sys.exit("report.py: macro or PE count not found in stat, the stat format changed")

    # own area of each module; w_store's own number includes its macros, so take them out for the logic line
    rows = [
        ("SRAM macros, w_mem", f"{n_macros} × fakeram45_1024x32", macros),
        ("layer_ctrl own cells", "m_mem + out_mem + x_mem as flops, FSM, counters", areas["layer_ctrl"]),
        ("w_store logic", "108:1 bank mux, address split", areas["w_store"] - macros),
        ("requant", "one unit, 21×16 multiply", areas["requant"]),
        ("PEs + tile counter", f"{n_pe} × pe + pe_tile", n_pe * areas["pe"] + areas["pe_tile"]),
    ]
    # each module is assumed instantiated once (pe 4x). If that changes, the rows stop adding up and this catches it
    parts = sum(a for *_, a in rows)
    if abs(parts - total) > 1:
        sys.exit(f"report.py: rows add to {parts:,.0f} but the total is {total:,.0f}, an instance count changed")
    lines = [
        "# Stage 5 synthesis results",
        "",
        "Nangate45 typical, Yosys + OpenSTA, pre-layout. One run covers variants A and B (same RTL).",
        f"Made by `synth/report.py` from [{STAT.name}]({STAT.name}) and [{STA.name}]({STA.name}).",
        "",
        "## Area",
        "",
        "| Part | What | Area (µm²) | Share |",
        "| --- | --- | ---: | ---: |",
    ]
    lines += [f"| {p} | {w} | {a:,.0f} | {100 * a / total:.1f}% |" for p, w, a in rows]
    lines += [
        f"| **Total** | | **{total:,.0f}** | |",
        "",
        f"Standard cells alone: {total - macros:,.0f} µm². The macro area comes from the stub's .lib, not a memory compiler.",
        "",
        "## Timing",
        "",
        f"Target clock {period} ns.",
        "",
        "| Paths | WNS (ns) | fmax (MHz) |",
        "| --- | ---: | ---: |",
        f"| Core, memory-interface nets left out | {wns_core:.3f} | {1000 / (period - wns_core):.0f} |",
        f"| All paths | {wns_all:.3f} | not meaningful |",
        "",
        "The all-paths number is set by nets that fan out to all macros and have no buffer tree before placement.",
        "The core fmax is the one to quote until the place-and-repair flow replaces it.",
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
