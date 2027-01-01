"""Stage 6 error analysis (design doc 06): where the quantization error comes from and where it sits.

Variants A (pc) and B (iso) only. Both use the same INT4 weights, so only the output scale differs.
The RTL matches gemv_int bit for bit on all 175 vectors, so these golden-model errors are the RTL's too.
Nothing here runs a simulation. Writes results/stage6_error.log, stage6_error.md and four stage6_*.png.
Run: make results.
"""
import os
import platform

import matplotlib

matplotlib.use("Agg")  # files only, no window
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FormatStrFormatter, NullFormatter

from check_golden import NPZ_PATH, SPLITS, evaluate, rms_form
from golden import REQUANT_ROUND, REQUANT_SHIFT, Y_MAX, Y_MIN

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
TAGS = ("pc", "iso")  # A and B. pt is the joint exploratory scheme and stays out of this stage
NAME = {"pc": "A per-channel", "iso": "B per-tensor out"}
COLOR = {"pc": "#257de0", "iso": "#f47230"}  # A blue, B orange, in every figure
SHARED = "#8c8c8c"  # things that are the same for A and B
REF = "#555555"  # reference lines (predictions)
TERMS = ("weight", "act", "requant", "clip")
TERM_LABEL = {"weight": "Weight rounding", "act": "Activation rounding", "requant": "Requant rounding", "clip": "Clipping"}
LEAD_CHANNELS = [247, 371, 308]  # from the throwaway probe, checked below before anything uses them
N_CONTROL = 200  # random channel triples for the A1 control

LOG: list[str] = []  # every printed line, becomes stage6_error.log
MD: list[str] = []  # the tables, become stage6_error.md


def say(text: str = "") -> None:
    print(text)
    LOG.append(text)


def table(title: str, header: list[str], rows: list[list]) -> None:
    """One markdown table, into both the .md and the log."""
    lines = [f"### {title}", "", "| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    MD.extend(lines + [""])
    for line in [""] + lines:
        say(line)


def note(text: str) -> None:
    """A sentence that belongs under a table in the .md as well as in the log."""
    MD.extend([text, ""])
    say(text)


def rms(a: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(a))))


def share(term: np.ndarray, e: np.ndarray) -> float:
    """Share of MSE: sum(term * e) / sum(e^2). Shares of terms that add to e add to 1. Can be negative."""
    return float((term * e).sum() / (e * e).sum())


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    rank = lambda v: np.argsort(np.argsort(v))  # ties don't matter here, these are floats
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


def float_out(pre: np.ndarray, s_out: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Requant in float with the ideal multiplier (not the integer M_r): round half up, then clip.

    Used only for ablations, where the integer datapath can't run (float weights or float activations).
    Returns (raw LSB before clipping, dequantized output).
    """
    raw = np.floor(pre / s_out + 0.5)
    return raw, np.clip(raw, Y_MIN, Y_MAX) * s_out


def load_weights(d) -> dict:
    q, s_r = d["q_pc"].astype(np.int64), d["s_r_pc"]
    wh = q * s_r[:, None]  # weights as the datapath sees them
    return {"w": d["w_float"], "q": q, "s_r": s_r, "s_x": float(d["s_x"]), "wh": wh, "dw": wh - d["w_float"]}


def load_case(d, wt: dict, tag: str, split: str) -> dict:
    """One variant on one split: float answer, golden output before and after the clip, and the four signed terms."""
    x, x_int = d[f"x_{split}"], d[f"x_{split}_int"].astype(np.int64)
    s_out, m = d[f"s_out_{tag}"], d[f"m_{tag}"].astype(np.int64)
    xh = x_int * wt["s_x"]  # activations as the datapath sees them
    acc = x_int @ wt["q"].T  # exact integer dot products, same as gemv_int
    raw = (acc * m + REQUANT_ROUND) >> REQUANT_SHIFT  # same order as gemv_int; >> on int64 is an arithmetic shift
    y = np.clip(raw, Y_MIN, Y_MAX)
    yf = x @ wt["w"].T  # float reference
    terms = {
        "weight": xh @ wt["dw"].T,
        "act": (xh - x) @ wt["w"].T,
        "requant": raw * s_out - acc * wt["s_x"] * wt["s_r"],  # includes the M_r rounding
        "clip": (y - raw) * s_out,
    }
    return {"x": x, "xh": xh, "x_int": x_int, "s_out": s_out, "acc": acc, "raw": raw, "yf": yf,
            "e": y * s_out - yf, "terms": terms, "sat": raw != y}


def run_checks(cases: dict, ev: dict) -> None:
    """The five checks from the design doc. Any failure stops the run."""
    for tag in TAGS:
        for split in SPLITS:
            c, r = cases[tag][split], ev[tag][split]
            e, t = c["e"], c["terms"]
            resid = np.abs(sum(t.values()) - e).max()
            assert resid < 1e-9, f"{tag} {split}: four terms miss the error by {resid}"
            assert np.allclose(np.abs(e), r["err"], rtol=0, atol=1e-12), f"{tag} {split}: |e| differs from evaluate()"
            assert int(c["sat"].sum()) == r["sats"], f"{tag} {split}: saturation count differs from evaluate()"
            assert abs(sum(share(t[k], e) for k in TERMS) - 1) < 1e-9, f"{tag} {split}: shares do not add to 1"
            say(f"check {tag} {split}: terms add up (residual {resid:.1e}), max err {np.abs(e).max():.6g}, "
                f"RMSE {rms(e):.6g}, saturations {int(c['sat'].sum())}, all equal to evaluate()")
    for split in SPLITS:
        for k in ("weight", "act"):
            assert np.array_equal(cases["pc"][split]["terms"][k], cases["iso"][split]["terms"][k]), f"{k} term differs A vs B"
    say("check: weight and activation terms are the same arrays for A and B")
    for tag in TAGS:  # check 5: on cal the float answer is inside the INT8 range, so a clip can only help
        c = cases[tag]["cal"]
        unclipped = np.abs(c["e"] - c["terms"]["clip"])
        assert np.all(np.abs(c["e"]) <= unclipped + 1e-12), f"{tag}: a calibration clip made the error bigger"
    say("check: on calibration, no clip increases |e|, either variant")


def source_section(cases: dict, wt: dict) -> dict:
    """Four-term split. Returns the shares for F1."""
    rows, shares = [], {}
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            e, t = c["e"], c["terms"]
            shares[tag, split] = [share(t[k], e) for k in TERMS]
            rows.append([NAME[tag], split, f"{rms(e):.4f}"] + [f"{rms(t[k]):.4f}" for k in TERMS]
                        + [f"{100 * s:.2f}%" for s in shares[tag, split]])
    table("Four-term split: RMS of each term, and its share of MSE",
          ["Variant", "Split", "RMSE"] + [f"RMS {TERM_LABEL[k].lower()}" for k in TERMS] + [f"Share {k}" for k in TERMS], rows)
    note("Share of MSE is `sum(term * e) / sum(e^2)`. The four shares add to 1. A negative share means the term removes error.")

    rows = []
    for split in SPLITS:
        a, b = cases["pc"][split], cases["iso"][split]
        floor = rms(a["terms"]["weight"] + a["terms"]["act"])  # the linear part, same for A and B
        cross = rms((a["xh"] - a["x"]) @ wt["dw"].T)  # the bilinear cross term, to show the split choice doesn't matter
        rows.append([split, f"{floor:.4f}", f"{rms(a['e']):.4f}", f"{rms(b['e']):.4f}", f"{cross:.5f}"])
    table("Shared floor: RMSE with a perfect output stage (weight + activation terms only)",
          ["Split", "Floor RMSE(L)", "A RMSE", "B RMSE", "RMS of cross term"], rows)

    rows = []
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            uniform = float(np.sqrt(np.mean(c["s_out"] ** 2) / 12))  # plain rounding to a step of s_out
            got = rms(c["terms"]["requant"])
            rows.append([NAME[tag], split, f"{got:.5f}", f"{uniform:.5f}", f"{got / uniform:.3f}"])
    table("Requant rounding against plain uniform rounding, sqrt(mean(s_out^2)/12)",
          ["Variant", "Split", "Measured RMS", "Uniform", "Ratio"], rows)
    return shares


def saturation_section(cases: dict, wt: dict) -> None:
    rows, counts = [], {}
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            pre = {"ff": c["yf"], "w_only": c["x"] @ wt["wh"].T, "x_only": c["xh"] @ wt["w"].T, "both": c["xh"] @ wt["wh"].T}
            n = {}
            for key, p in pre.items():
                raw, _ = float_out(p, c["s_out"])
                n[key] = int(np.count_nonzero((raw > Y_MAX) | (raw < Y_MIN)))
            _, out = float_out(pre["both"], c["s_out"])
            assert abs(rms(out - c["yf"]) - rms(c["e"])) < 1e-3, f"{tag} {split}: float path is off the golden RMSE"
            counts[tag, split] = n
            rows.append([NAME[tag], split, n["ff"], n["w_only"], n["x_only"], n["both"], int(c["sat"].sum())])
    table("Saturation cause, 2x2 ablation: outputs outside [-128, 127]",
          ["Variant", "Split", "Nothing quantized", "INT4 weights only", "INT8 activations only", "Both (float path)", "Golden"], rows)
    note("Float path: ideal multiplier `s_x*s_r/s_out`, not the integer `M_r`. 'Nothing quantized' on test counts float outputs "
         "that are already outside the calibrated range.")

    a_cal, a_test = cases["pc"]["cal"], cases["pc"]["test"]
    beyond = int(np.count_nonzero(np.abs(a_test["yf"]) > np.abs(a_cal["yf"]).max(axis=0)))  # float only, no quantization anywhere
    n_cal = len(a_cal["yf"])
    note(f"Test float outputs larger than their row's calibration max: {beyond} of {a_test['yf'].size} "
         f"({100 * beyond / a_test['yf'].size:.2f}%). If the {n_cal} calibration vectors and the test vectors were exchangeable, "
         f"a new value would beat the max of {n_cal} with probability 1/{n_cal + 1} = {100 / (n_cal + 1):.2f}%.")

    rows, weight_share = [], {}
    for split in SPLITS:  # A only: B has 1 and 0 saturations
        c = cases["pc"][split]
        sat = c["sat"]
        sgn = np.sign(c["raw"][sat])
        lsb = np.broadcast_to(c["s_out"], sat.shape)[sat]
        limit = np.where(sgn > 0, Y_MAX, -Y_MIN)
        margin = limit - sgn * c["yf"][sat] / lsb  # room the float answer had before the limit, in LSB. Below 0: already outside
        push = {k: sgn * c["terms"][k][sat] / lsb for k in ("weight", "act", "requant")}  # each term's shove toward the limit
        total = sum(push.values())
        ok = total > 0
        weight_share[split] = float(np.median(push["weight"][ok] / total[ok]))
        rows.append([split, int(sat.sum()), int(np.count_nonzero(margin < -1e-9)), f"{np.median(margin):.2f}",
                     f"{np.median(push['weight']):.2f}", f"{np.median(push['act']):.2f}", f"{np.median(push['requant']):.2f}",
                     f"{100 * weight_share[split]:.0f}%", f"{100 * np.mean(np.abs(push['weight']) > np.abs(push['act'])):.0f}%",
                     f"{(total - margin).max():.1f}"])
    table("Variant A, on the saturated outputs: what pushed them past the limit (LSB, signed toward the limit)",
          ["Split", "Saturated", "Float already outside", "Median room", "Median weight push", "Median activation push",
           "Median requant push", "Median weight share of push", "Weight push larger than activation push", "Max overshoot"], rows)

    n = counts["pc", "cal"]
    supersede = n["w_only"] >= n["x_only"] and weight_share["cal"] > 0.5
    note(f"Decision rule (fixed in the design doc): weights-only count {n['w_only']} vs. activations-only count {n['x_only']} on "
         f"A cal, median weight share of the push {100 * weight_share['cal']:.0f}%. "
         + ("Both conditions hold, so the 2026-10-09 explanation (activation quantization error) is superseded."
            if supersede else "The conditions do not both hold, so the 2026-10-09 explanation stands."))

    c = cases["pc"]["cal"]  # E6: every row's cal max sits on the limit under A, so does it tip over?
    rows_idx = np.arange(c["yf"].shape[1])
    peak = np.abs(c["yf"]).argmax(axis=0)  # the vector that set each row's s_out
    peak_pos = c["yf"][peak, rows_idx] > 0
    peak_sat = c["sat"][peak, rows_idx]
    table("Variant A, calibration: does a row saturate on the vector that set its own output scale?",
          ["Sign of the row's calibration max", "Rows", "Saturate on that vector", "Fraction"],
          [[name, int(mask.sum()), int(peak_sat[mask].sum()), f"{100 * peak_sat[mask].mean():.0f}%"]
           for name, mask in (("positive (limit +127)", peak_pos), ("negative (limit -128)", ~peak_pos),
                              ("all", np.ones_like(peak_pos)))])

    raw = c["raw"]
    lsb_both = (c["xh"] @ wt["wh"].T) / c["s_out"]  # before rounding
    lsb_x = (c["xh"] @ wt["w"].T) / c["s_out"]  # quantized activations, float weights
    lsb_w = (c["x"] @ wt["wh"].T) / c["s_out"]
    defs = [
        ("golden raw outside [-128, 127], either side (a saturation)", (raw > Y_MAX) | (raw < Y_MIN), np.abs(raw) - Y_MAX),
        ("golden raw > 127 (positive side only)", raw > Y_MAX, raw - Y_MAX),
        ("golden raw < -128 (negative side only)", raw < Y_MIN, -raw - Y_MAX),
        ("golden |raw| > 127 (counts -128 as past the limit)", np.abs(raw) > Y_MAX, np.abs(raw) - Y_MAX),
        ("golden |raw| >= 129 (at least 2 LSB past 127)", np.abs(raw) >= Y_MAX + 2, np.abs(raw) - Y_MAX),
        ("before rounding, |xh @ wh / s_out| > 127", np.abs(lsb_both) > Y_MAX, np.abs(lsb_both) - Y_MAX),
        ("quantized activations, float weights, |xh @ w / s_out| > 127", np.abs(lsb_x) > Y_MAX, np.abs(lsb_x) - Y_MAX),
        ("float activations, quantized weights, |x @ wh / s_out| > 127", np.abs(lsb_w) > Y_MAX, np.abs(lsb_w) - Y_MAX),
    ]
    table("Variant A, calibration: rows with at least one overshoot, by definition (the 2026-10-09 log says 447 rows, up to 50 LSB)",
          ["Definition", "Rows", "Outputs", "Max overshoot past 127 (LSB)"],
          [[name, int(mask.any(axis=0).sum()), int(mask.sum()), f"{over.max():.1f}"] for name, mask, over in defs])


def rows_section(cases: dict, ev: dict, wt: dict) -> dict:
    """Per-row error. Returns what F2 draws."""
    w_max = np.abs(wt["w"]).max(axis=1)
    out, rows, gap_rows = {"w_max": w_max}, [], []
    for split in SPLITS:
        p = np.mean(cases["pc"][split]["xh"] ** 2, axis=0)  # activation energy per input channel
        k_eff = float(p.sum() ** 2 / (p**2).sum())  # how many channels the energy is really spread over
        for tag in TAGS:
            e = cases[tag][split]["e"]
            row_rmse = np.sqrt(np.mean(e**2, axis=0))
            form = np.sqrt(np.mean(ev[tag][split]["sigma"] ** 2, axis=0))  # the spec's RMS form, per row
            ratio = row_rmse / form
            out[tag, split] = {"rmse": row_rmse, "max": np.abs(e).max(axis=0)}
            rows.append([NAME[tag], split, f"{spearman(row_rmse, w_max):.3f}", f"{np.median(ratio):.3f}",
                         f"{np.percentile(ratio, 5):.3f}", f"{np.percentile(ratio, 95):.3f}",
                         f"{np.percentile(ratio, 95) / np.percentile(ratio, 5):.2f}", f"{k_eff:.1f}"])
        a, b = cases["pc"][split], cases["iso"][split]
        gap = np.mean(b["e"] ** 2, axis=0) - np.mean(a["e"] ** 2, axis=0)  # per row, MSE_B - MSE_A. Post hoc metric
        pred = (b["s_out"] ** 2 - a["s_out"] ** 2) / 12  # what requant rounding alone would give
        out["gap", split] = {"gap": gap, "pred": pred, "s_out_a": a["s_out"], "s_out_b": float(b["s_out"][0])}
        lin = a["terms"]["weight"] + a["terms"]["act"]  # L, shared
        n_a, n_b = a["e"] - lin, b["e"] - lin  # each variant's output stage (requant + clip)
        stage = np.mean(n_b**2, axis=0) - np.mean(n_a**2, axis=0)  # gap from the output stage alone
        cross = gap - stage  # 2*mean(L*(N_B - N_A)): the output stage lining up with the weight error by chance
        gap_rows.append([split, f"{np.corrcoef(gap, pred)[0, 1]:.3f}", f"{np.corrcoef(stage, pred)[0, 1]:.3f}",
                         f"{spearman(gap, a['s_out']):.3f}", f"{100 * np.mean(gap > 0):.0f}%", f"{gap.mean():.6f}",
                         f"{pred.mean():.6f}", f"{pred.std():.6f}", f"{cross.std():.6f}"])
    table("Error by row: row RMSE against max|w_r| and against the spec's RMS form",
          ["Variant", "Split", "Rank corr. with max\\|w_r\\|", "Median measured / RMS form", "5th pct", "95th pct",
           "95th / 5th", "Effective input channels (of 576)"], rows)
    table("Per-row gap MSE_B - MSE_A (post hoc metric) against the requant-only prediction (s_out_B^2 - s_out_A,r^2)/12",
          ["Split", "Corr. gap vs. prediction", "Corr. output-stage-only gap vs. prediction", "Rank corr. gap vs. s_out_A,r",
           "Rows where B is worse", "Mean gap", "Mean prediction", "SD of prediction across rows",
           "SD of cross term across rows"], gap_rows)
    note("Gap = output-stage-only part `mean(N_B^2) - mean(N_A^2)` + cross term `2*mean(L*(N_B - N_A))`, where L is the shared "
         "weight + activation error and N is a variant's requant + clipping error.")
    err_pc = np.concatenate([ev["pc"][s]["err"] for s in SPLITS])
    err_iso = np.concatenate([ev["iso"][s]["err"] for s in SPLITS])
    stage1_corr = np.corrcoef(err_iso.mean(axis=0) - err_pc.mean(axis=0), w_max)[0, 1]  # same formula as check_golden P1
    note(f"Stage 1 gap correlation (mean abs error gap vs. max|w_r|, all vectors): {stage1_corr:.3f}. "
         f"Rank correlation of A's row output scale s_out_A,r with max|w_r|: {spearman(cases['pc']['cal']['s_out'], w_max):.3f}. "
         f"s_out_B = {out['gap', 'cal']['s_out_b']:.5f}; s_out_A,r min / median / max = "
         f"{cases['pc']['cal']['s_out'].min():.5f} / {np.median(cases['pc']['cal']['s_out']):.5f} / {cases['pc']['cal']['s_out'].max():.5f}.")
    return out


def magnitude_section(cases: dict, ev: dict, wt: dict) -> dict:
    """Error against activation size (per vector) and weight size (per INT4 code). Returns what F3 draws."""
    out, rows = {}, []
    for split in SPLITS:
        for tag in TAGS:
            c = cases[tag][split]
            vec_rmse = np.sqrt(np.mean(c["e"] ** 2, axis=1))
            x_rms = np.sqrt(np.mean(c["xh"] ** 2, axis=1))
            form = np.sqrt(np.mean(ev[tag][split]["sigma"] ** 2, axis=1))  # RMS form, per vector
            out[tag, split] = {"rmse": vec_rmse, "x_rms": x_rms, "form": form}
            rows.append([NAME[tag], split, len(x_rms), f"{x_rms.min():.3f}", f"{np.median(x_rms):.3f}", f"{x_rms.max():.3f}",
                         f"{spearman(vec_rmse, x_rms):.3f}", f"{np.median(vec_rmse / form):.3f}"])
    table("Error by activation magnitude: per-vector RMSE against the vector's rms(xh)",
          ["Variant", "Split", "Vectors", "Min rms(xh)", "Median", "Max", "Rank corr. RMSE vs. rms(xh)",
           "Median measured / RMS form"], rows)

    low = {s: np.flatnonzero(out["pc", s]["x_rms"] < 0.5 * np.median(out["pc", s]["x_rms"])) for s in SPLITS}
    note(f"Vectors with rms(xh) under half the median: cal {low['cal'].tolist()}, test {low['test'].tolist()}. "
         f"That is {len(low['cal'])} and {len(low['test'])} vectors, the same as the number of prompts (8 and 4), and cal starts "
         "at index 0, so these look like the first token of each prompt. The export does not store prompt ids, so this is an inference.")
    note("RMSE on those low-activation vectors: " + ", ".join(
        f"{NAME[tag]} {split} {rms(cases[tag][split]['e'][low[split]]):.4f}" for split in SPLITS for tag in TAGS)
        + f". Shared floor (weight + activation terms) on them: cal "
        f"{rms((cases['pc']['cal']['terms']['weight'] + cases['pc']['cal']['terms']['act'])[low['cal']]):.4f}, test "
        f"{rms((cases['pc']['test']['terms']['weight'] + cases['pc']['test']['terms']['act'])[low['test']]):.4f}.")

    codes = np.abs(wt["q"])
    unit_err = wt["dw"] / wt["s_r"][:, None]  # rounding error in units of the row's step
    step2 = np.broadcast_to(wt["s_r"][:, None] ** 2, codes.shape)  # a weight's rounding error scales with its row's step
    weight2 = step2 * np.mean(cases["pc"]["cal"]["xh"] ** 2, axis=0)[None, :]  # ...and it is multiplied by its channel's activation
    rows = []
    for code in range(int(codes.max()) + 1):
        mask = codes == code
        row = [code, f"{100 * mask.mean():.2f}%", f"{rms(unit_err[mask]):.3f}"]
        for split in SPLITS:
            c = cases["pc"][split]  # weight term is the same for A and B
            part = c["xh"] @ (wt["dw"] * mask).T  # the weight-rounding error that comes from weights at this code
            row.append(f"{100 * share(part, c['terms']['weight']):.2f}%")
            out["code", split, code] = (float(mask.mean()), share(part, c["terms"]["weight"]))
        row += [f"{100 * (step2 * mask).sum() / step2.sum():.2f}%", f"{100 * (weight2 * mask).sum() / weight2.sum():.2f}%"]
        rows.append(row)
    table("Error by weight magnitude: INT4 code |q|, its share of the weights and of the weight-rounding MSE",
          ["\\|q\\|", "Share of weights", "RMS rounding error / s_r", "Share of weight MSE, cal", "Share of weight MSE, test",
           "Share of sum(s_r^2)", "Share of sum(s_r^2 * channel energy), cal"], rows)
    note(f"Uniform rounding would give 0.289 (1/sqrt(12)) at every code. All weights together: {rms(unit_err):.3f}. "
         f"Codes run {int(wt['q'].min())}..{int(wt['q'].max())}.")
    out["n_codes"] = int(codes.max()) + 1
    return out


def channel_shares(c: dict, wt: dict) -> np.ndarray:
    """Share of MSE that enters through each input channel. c_i = xh_i*dw_i + (xh - x)_i*w_i, summed against e."""
    e = c["e"]
    num = (c["xh"] * (e @ wt["dw"])).sum(axis=0) + ((c["xh"] - c["x"]) * (e @ wt["w"])).sum(axis=0)
    return num / (e * e).sum()


def channels_section(d, cases: dict, wt: dict) -> dict:
    """Outlier input channels: resolution cost, share of the error, and two ablations. Returns what F4 draws."""
    x_cal = d["x_cal"]
    ch_max = {s: np.abs(d[f"x_{s}"]).max(axis=0) for s in SPLITS}
    top3 = np.argsort(ch_max["cal"])[::-1][:3]
    assert top3.tolist() == LEAD_CHANNELS, f"largest channels on cal are {top3.tolist()}, the probe said {LEAD_CHANNELS}"
    levels = ch_max["cal"] / wt["s_x"]  # INT8 levels a channel ever uses on cal, out of 127
    table("Largest input channels by max |x|",
          ["Channel", "Max \\|x\\| cal", "Max \\|x\\| test", "RMS x cal", "Levels used cal (of 127)"],
          [[int(i), f"{ch_max['cal'][i]:.3f}", f"{ch_max['test'][i]:.3f}", f"{rms(x_cal[:, i]):.3f}", f"{levels[i]:.0f}"]
           for i in np.argsort(ch_max["cal"])[::-1][:6]])
    note(f"Top three on test: {np.argsort(ch_max['test'])[::-1][:3].tolist()}. Median channel: max |x| {np.median(ch_max['cal']):.3f} "
         f"on cal, {np.median(levels):.1f} levels used. Channels using under 16 levels (4 bits): "
         f"{int(np.count_nonzero(levels < 16))} of {len(levels)}. Under 32 levels: {int(np.count_nonzero(levels < 32))}.")

    out, rows = {"levels": levels, "top3": top3}, []
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            sh = channel_shares(c, wt)
            total = sh.sum() + share(c["terms"]["requant"], c["e"]) + share(c["terms"]["clip"], c["e"])
            assert abs(total - 1) < 1e-9, f"{tag} {split}: channel shares + requant + clip = {total}"
            energy = np.mean(c["xh"] ** 2, axis=0)
            energy_share = energy / energy.sum()
            order = np.sort(sh)[::-1].cumsum() / sh.sum()
            out[tag, split] = {"share": sh, "x_rms": np.sqrt(energy), "energy_share": energy_share}
            rows.append([NAME[tag], split, f"{100 * sh[top3].sum():.1f}%", f"{100 * energy_share[top3].sum():.1f}%",
                         np.argsort(sh)[::-1][:3].tolist(), int(np.searchsorted(order, 0.5) + 1),
                         int(np.searchsorted(order, 0.9) + 1), int(np.count_nonzero(sh <= 0)),
                         f"{np.corrcoef(np.log(sh[sh > 0]), np.log(energy_share[sh > 0]))[0, 1]:.3f}"])
    table(f"Outlier channels {top3.tolist()}: share of MSE against share of activation energy",
          ["Variant", "Split", "MSE share of the three", "Their share of activation energy", "Top three by MSE share",
           "Channels for 50% of the channel-borne MSE", "Channels for 90%", "Channels with share <= 0", "Corr. log share vs. log energy share"], rows)

    rng = np.random.default_rng(0)  # fixed seed so the control repeats
    others = np.setdiff1d(np.arange(len(levels)), top3)
    triples = [rng.choice(others, 3, replace=False) for _ in range(N_CONTROL)]
    s_x2 = np.abs(x_cal[:, others]).max() / 127  # A2: the activation step if the three outliers did not set it
    rows_a1, rows_a2 = [], []
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            pre = c["xh"] @ wt["wh"].T

            def rmse_exact(cols: np.ndarray) -> float:  # A1: float weights in these columns, INT4 everywhere else
                return rms(float_out(pre - c["xh"][:, cols] @ wt["dw"][:, cols].T, c["s_out"])[1] - c["yf"])

            base = rms(float_out(pre, c["s_out"])[1] - c["yf"])
            ctrl = np.array([rmse_exact(t) for t in triples])
            got = rmse_exact(top3)
            rows_a1.append([NAME[tag], split, f"{base:.4f}", f"{got:.4f}", f"{100 * (got / base - 1):+.1f}%",
                            f"{np.median(ctrl):.4f}", f"{ctrl.min():.4f}..{ctrl.max():.4f}"])
            xh2 = c["xh"].copy()  # A2: requantize the other 573 channels with the finer step, leave the three alone
            xh2[:, others] = np.clip(np.rint(c["x"][:, others] / s_x2), -127, 127) * s_x2
            got2 = rms(float_out(xh2 @ wt["wh"].T, c["s_out"])[1] - c["yf"])
            rows_a2.append([NAME[tag], split, f"{rms(c['terms']['act']):.4f}", f"{rms((xh2 - c['x']) @ wt['w'].T):.4f}",
                            f"{base:.4f}", f"{got2:.4f}", f"{100 * (got2 / base - 1):+.1f}%"])
    table(f"Ablation A1: exact (float) weights in columns {top3.tolist()} only. Control: {N_CONTROL} random triples of other channels",
          ["Variant", "Split", "RMSE, float path", "RMSE, three exact", "Change", "Control median", "Control range"], rows_a1)
    table("Ablation A2: activation step set by the other 573 channels (diagnostic only, not in the RTL)",
          ["Variant", "Split", "Activation term RMS", "After", "RMSE, float path", "RMSE after", "Change"], rows_a2)
    note(f"A2 step: s_x {wt['s_x']:.5f} becomes {s_x2:.5f} ({wt['s_x'] / s_x2:.2f}x finer) for the 573 channels. "
         "The three outlier channels keep the original step.")
    return out


def predictions_section(cases: dict, ev: dict, wt: dict) -> None:
    rows = []
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            e, t = c["e"], c["terms"]
            top = np.argsort(np.abs(e), axis=None)[::-1][:100]  # the 100 largest errors
            et = e.ravel()[top]
            rows.append([NAME[tag], split, f"{np.abs(e).max():.4f}", f"{np.abs(e - t['clip']).max():.4f}",
                         f"{100 * c['sat'].ravel()[top].mean():.0f}%"]
                        + [f"{100 * share(t[k].ravel()[top], et):.0f}%" for k in TERMS])
    table("P1: max abs error with and without the clipping term, and what the 100 largest errors are made of",
          ["Variant", "Split", "Max abs error", "Max with clipping removed", "Top 100 saturated"] + [f"Top-100 share {k}" for k in TERMS], rows)

    k = wt["w"].shape[1]
    zero_r = np.zeros_like(wt["s_r"])
    rows = []
    for tag in TAGS:
        for split in SPLITS:
            c = cases[tag][split]
            form = {  # rms_form() with the other scales set to 0 leaves one term
                "weight": rms_form(c["xh"], wt["wh"], 0.0, wt["s_r"], zero_r, k),
                "act": rms_form(c["xh"], wt["wh"], wt["s_x"], zero_r, zero_r, k),
                "requant": rms_form(c["xh"], wt["wh"], 0.0, zero_r, c["s_out"], k),
            }
            row = [NAME[tag], split]
            for key in ("weight", "act", "requant"):
                row += [f"{rms(c['terms'][key]):.4f}", f"{rms(form[key]):.4f}", f"{rms(c['terms'][key]) / rms(form[key]):.2f}"]
            rows.append(row + [f"{(ev[tag][split]['err'] / ev[tag][split]['bound']).max():.3f}"])
    table("P2: each term against its own RMS-form term, and the worst-case bound",
          ["Variant", "Split", "Weight RMS", "RMS form", "Ratio", "Activation RMS", "RMS form", "Ratio",
           "Requant RMS", "RMS form", "Ratio", "Largest \\|e\\| / E_r"], rows)

    rows = []
    for split in SPLITS:
        c = cases["pc"][split]  # acc does not depend on the variant
        acc_max = int(np.abs(c["acc"]).max())
        no_cancel = int((np.abs(c["x_int"]) @ np.abs(wt["q"]).T).max())  # same operands, every product the same sign
        rows.append([split, acc_max, acc_max.bit_length() + 1, no_cancel, no_cancel.bit_length() + 1,
                     f"{acc_max / no_cancel:.3f}", 2**17])
    table("P3: accumulator size on the real layer",
          ["Split", "Max \\|acc\\|", "Signed bits needed", "Max sum of \\|q\\|*\\|x_int\\| (no cancellation)",
           "Signed bits needed", "Max \\|acc\\| / no-cancellation", "18-bit limit"], rows)


def concentration_section(cases: dict) -> None:
    rows = []
    for split in SPLITS:
        a, b = cases["pc"][split], cases["iso"][split]
        clip_energy = np.sort((a["terms"]["clip"] ** 2).sum(axis=1))[::-1]  # per vector, largest first
        half = int(np.searchsorted(clip_energy.cumsum(), 0.5 * clip_energy.sum()) + 1)
        worse = int(np.count_nonzero(np.mean(a["e"] ** 2, axis=1) > np.mean(b["e"] ** 2, axis=1)))
        rows.append([split, len(clip_energy), int(np.count_nonzero(a["sat"].any(axis=1))), half, worse])
    table("How few tokens drive the A vs. B difference",
          ["Split", "Vectors", "Vectors with a saturation under A", "Vectors holding half of A's clipping energy",
           "Vectors where A's RMSE is above B's"], rows)


# ---- figures ----

def style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",  # ships with matplotlib, so the text is the same on every machine
        "font.size": 9, "axes.titlesize": 9.5, "axes.titlecolor": "#191919", "axes.titleweight": "bold",
        "axes.edgecolor": "#c2c2c2", "axes.labelcolor": "#666666", "xtick.color": "#666666", "ytick.color": "#666666",
        "axes.grid": True, "axes.axisbelow": True, "grid.color": "#e7e7e7", "grid.linewidth": 0.6,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False, "figure.dpi": 100, "savefig.dpi": 150,
    })


def save(fig, name: str) -> None:
    fig.savefig(os.path.join(RESULTS_DIR, name), metadata={"Software": None})  # no matplotlib version in the file
    plt.close(fig)


def plain_log(axis, ticks: list[float]) -> None:
    """Log axis with a few plain-number ticks, instead of matplotlib's 4x10^-1 style labels."""
    axis.set_ticks(ticks)
    axis.set_major_formatter(FormatStrFormatter("%g"))
    axis.set_minor_formatter(NullFormatter())


def variant_handles(marker: str = "s") -> list:
    return [plt.Line2D([], [], color=COLOR[t], marker=marker, linestyle="", markersize=6, label=NAME[t]) for t in TAGS]


def fig_source(shares: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, split in zip(axes, SPLITS):
        for j, tag in enumerate(TAGS):
            vals = [100 * s for s in shares[tag, split]]
            pos = np.arange(len(TERMS)) + (j - 0.5) * 0.36
            ax.bar(pos, vals, width=0.32, color=COLOR[tag])
            for p, v in zip(pos, vals):  # the small bars can't be read off the axis, so label all eight
                ax.text(p, max(v, 0) + 1.5, f"{v:.1f}" if abs(v) >= 1 else f"{v:.2f}".replace("-0.00", "0.00"), ha="center", va="bottom",
                        fontsize=8, color="#191919")
        ax.axhline(0, color="#c2c2c2", linewidth=0.8)
        ax.set_xticks(np.arange(len(TERMS)), [TERM_LABEL[k].replace(" ", "\n") for k in TERMS])
        ax.set_title("Calibration (118 vectors)" if split == "cal" else "Test (57 vectors)", loc="left")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Share of MSE (%)")
    axes[0].set_ylim(-8, 108)
    fig.legend(handles=variant_handles(), loc="upper right", ncols=2, bbox_to_anchor=(0.99, 1.0))
    fig.suptitle("Error by source: share of mean squared error from each rounding step", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save(fig, "stage6_source.png")


def fig_rows(r: dict, cases: dict, wt: dict) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.6))
    k = wt["w"].shape[1]
    for i, split in enumerate(SPLITS):
        xs = np.array([r["w_max"].min(), r["w_max"].max()])
        line = xs / 7 * np.sqrt(k / 12) * rms(cases["pc"][split]["xh"])  # weight term of the spec's RMS form
        for col, key, label in ((0, "rmse", "Row RMSE"), (1, "max", "Row max abs error")):
            ax = axes[i, col]
            for tag in TAGS[::-1]:  # B first, A on top: where they overlap the errors are equal anyway
                ax.scatter(r["w_max"], r[tag, split][key], s=5, color=COLOR[tag], alpha=0.55, linewidths=0)
            if col == 0:
                ax.plot(xs, line, color=REF, linewidth=1.2)
                ax.annotate("RMS form,\nweight term", (xs[1], line[1]), xytext=(-4, -22), textcoords="offset points",
                            ha="right", fontsize=8, color=REF)
            ax.set_xscale("log")
            ax.set_yscale("log")
            plain_log(ax.xaxis, [0.4, 0.6, 1, 2, 3])
            plain_log(ax.yaxis, [0.05, 0.1, 0.2, 0.4] if col == 0 else [0.1, 0.2, 0.4, 0.8, 1.6])
            ax.set_xlabel("max|w_r| (row's largest weight)")
            ax.set_ylabel(label)
            ax.set_title(f"{label}, {split}", loc="left")
        ax, g = axes[i, 2], r["gap", split]
        order = np.argsort(g["s_out_a"])
        ax.scatter(g["s_out_a"], g["gap"], s=5, color="#191919", alpha=0.45, linewidths=0)
        ax.plot(g["s_out_a"][order], g["pred"][order], color=REF, linewidth=1.2)
        ax.axhline(0, color="#c2c2c2", linewidth=0.8)
        ax.set_xscale("log")
        ax.set_yscale("symlog", linthresh=1e-4)  # a few test rows clip hard under A, symlog keeps the rest visible
        ax.set_xlabel("A's row output scale s_out_A,r")
        ax.set_ylabel("MSE_B − MSE_A (above 0: B worse)")
        ax.set_title(f"B − A gap per row, {split}", loc="left")
        ax.annotate("requant rounding\nalone", (g["s_out_a"][order][-1], g["pred"][order][-1]), xytext=(0, 34),
                    textcoords="offset points", ha="right", fontsize=8, color=REF)
    fig.legend(handles=variant_handles("o"), loc="upper right", ncols=2, bbox_to_anchor=(0.99, 1.0))
    fig.suptitle("Error by row: 1536 output rows, both variants", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    save(fig, "stage6_rows.png")


def fig_magnitude(m: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for ax, split in zip(axes[:2], SPLITS):
        for tag in TAGS[::-1]:
            v = m[tag, split]
            ax.scatter(v["x_rms"], v["rmse"], s=16, color=COLOR[tag], alpha=0.75, linewidths=0.6, edgecolors="white")
        v = m["pc", split]
        order = np.argsort(v["x_rms"])
        ax.plot(v["x_rms"][order], v["form"][order], color=REF, linewidth=1.2)
        ax.annotate("RMS form (A)", (0.05, np.interp(0.05, v["x_rms"][order], v["form"][order])), xytext=(6, -10),
                    textcoords="offset points", fontsize=8, color=REF)
        ax.annotate("first token of each\nprompt (inferred)", (v["x_rms"][order][0], v["rmse"][order][0]), xytext=(12, -4),
                    textcoords="offset points", fontsize=8, color="#191919")
        ax.set_xscale("log")
        ax.set_yscale("log")
        plain_log(ax.xaxis, [0.02, 0.05, 0.1, 0.2])
        plain_log(ax.yaxis, [0.025, 0.05, 0.1])
        ax.set_xlabel("rms of the vector's activations, rms(xh)")
        ax.set_ylabel("RMSE over the 1536 rows")
        ax.set_title(f"Activation magnitude, {split} (one point per vector)", loc="left")
    ax, codes = axes[2], np.arange(m["n_codes"])
    ax.bar(codes - 0.19, [100 * m["code", "cal", c][0] for c in codes], width=0.34, color="#c2c2c2", label="Share of weights")
    ax.bar(codes + 0.19, [100 * m["code", "cal", c][1] for c in codes], width=0.34, color="#555555",
           label="Share of weight-rounding MSE")
    ax.set_xticks(codes)
    ax.set_xlabel("INT4 code magnitude |q|")
    ax.set_ylabel("Share (%)")
    ax.set_title("Weight magnitude, cal (A and B share weights)", loc="left")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")
    fig.legend(handles=variant_handles("o"), loc="upper right", ncols=2, bbox_to_anchor=(0.66, 1.0))
    fig.suptitle("Error by magnitude", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save(fig, "stage6_magnitude.png")


def fig_channels(ch: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    top3, levels = ch["top3"], ch["levels"]
    ax, order = axes[0], np.argsort(ch["levels"])[::-1]
    ax.plot(np.arange(1, len(levels) + 1), levels[order], color=SHARED, linewidth=1.5)
    ax.scatter([1, 2, 3], levels[top3], s=22, color="#191919", zorder=3)  # the three that set s_x
    ax.annotate("channels " + ", ".join(str(i) for i in top3), (1, levels[top3[0]]), xytext=(2, -40),
                textcoords="offset points", fontsize=8, color="#191919")
    ax.set_xscale("log")
    ax.set_yscale("log")
    plain_log(ax.xaxis, [1, 10, 100, 576])
    plain_log(ax.yaxis, [2, 5, 10, 20, 50, 127])
    ax.set_xlabel("Input channels, sorted by calibration max |x|")
    ax.set_ylabel("INT8 levels used, max|x_i| / s_x")
    ax.set_title("Activation range per channel (shared)", loc="left")

    ax = axes[1]
    for tag in TAGS[::-1]:
        v = ch[tag, "cal"]
        keep = v["share"] > 0  # a log axis can't show the few channels with a negative share, the table counts them
        ax.scatter(v["x_rms"][keep], 100 * v["share"][keep], s=9, color=COLOR[tag], alpha=0.65, linewidths=0)
    v = ch["pc", "cal"]
    order = np.argsort(v["x_rms"])
    ax.plot(v["x_rms"][order], 100 * v["energy_share"][order], color=REF, linewidth=1.2)
    ax.annotate("share of\nactivation energy", (v["x_rms"][order][0], 100 * v["energy_share"][order][0]), xytext=(4, -2),
                textcoords="offset points", va="top", fontsize=8, color=REF)
    for i in top3:
        ax.annotate(f"ch {i}", (v["x_rms"][i], 100 * v["share"][i]), xytext=(-7, 0), textcoords="offset points",
                    ha="right", va="center", fontsize=8, color="#191919")
    ax.set_xscale("log")
    ax.set_yscale("log")
    plain_log(ax.xaxis, [0.02, 0.05, 0.1, 0.2, 0.5, 1])
    plain_log(ax.yaxis, [0.0001, 0.001, 0.01, 0.1, 1, 10])
    ax.set_xlabel("Channel RMS activation, cal")
    ax.set_ylabel("Share of MSE through the channel (%)")
    ax.set_title("Error share per input channel, cal", loc="left")

    ax = axes[2]
    for tag in TAGS[::-1]:
        cum = 100 * np.sort(ch[tag, "cal"]["share"])[::-1].cumsum()
        ax.plot(np.arange(1, len(cum) + 1), cum, color=COLOR[tag], linewidth=2, linestyle="-" if tag == "pc" else (0, (4, 2)))
    n = len(levels)
    ax.plot([1, n], [100 / n, 100], color=REF, linewidth=1.2)
    ax.annotate("every channel equal", (n / 2, 50), xytext=(6, -10), textcoords="offset points", fontsize=8, color=REF)
    ax.set_xlabel("Channels, largest share first")
    ax.set_ylabel("Cumulative share of MSE (%)")
    ax.set_title("How concentrated the error is, cal", loc="left")
    fig.legend(handles=variant_handles("o"), loc="upper right", ncols=2, bbox_to_anchor=(0.99, 1.0))
    fig.suptitle("Outlier input channels", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save(fig, "stage6_channels.png")


def main() -> None:
    d = np.load(NPZ_PATH)
    wt = load_weights(d)
    say(f"Stage 6 error analysis. python {platform.python_version()}, numpy {np.__version__}, matplotlib {matplotlib.__version__}")
    say(f"layer {wt['w'].shape[0]} x {wt['w'].shape[1]}, cal {len(d['x_cal'])} vectors, test {len(d['x_test'])} vectors, s_x {wt['s_x']:.6g}")
    MD.extend([
        "# Stage 6 error analysis: tables",
        "",
        "Written by `model/error_analysis.py` (`make results`). Log with the checks and versions: `results/stage6_error.log`.",
        "",
        "**Read this first.** One layer of one model, 12 short prompts (8 calibration, 4 test). Each vector is one token, and "
        "tokens from the same prompt are correlated, so there are far fewer independent samples than 118 and 57. These vectors "
        "were already measured in Stages 1 and 4, so every metric chosen here is post hoc. There are no intervals or "
        "significance tests in this file. Differences between A and B are described, not tested.",
        "",
        "Variant A = per-channel output scale (`pc`). Variant B = per-tensor output scale (`iso`). Same INT4 weights in both.",
        "",
    ])
    ev = {tag: evaluate(d, "pc", tag) for tag in TAGS}  # the slow part: the pure-Python golden model on all 175 vectors, twice
    cases = {tag: {split: load_case(d, wt, tag, split) for split in SPLITS} for tag in TAGS}
    run_checks(cases, ev)

    shares = source_section(cases, wt)
    saturation_section(cases, wt)
    rows = rows_section(cases, ev, wt)
    mags = magnitude_section(cases, ev, wt)
    chans = channels_section(d, cases, wt)
    predictions_section(cases, ev, wt)
    concentration_section(cases)

    style()
    fig_source(shares)
    fig_rows(rows, cases, wt)
    fig_magnitude(mags)
    fig_channels(chans)
    for name, lines in (("stage6_error.md", MD), ("stage6_error.log", LOG)):
        with open(os.path.join(RESULTS_DIR, name), "w", encoding="utf-8", newline="\n") as f:  # LF on Windows too
            f.write("\n".join(lines).rstrip("\n") + "\n")
    print("wrote results/stage6_error.md, stage6_error.log, stage6_{source,rows,magnitude,channels}.png")


if __name__ == "__main__":
    main()
