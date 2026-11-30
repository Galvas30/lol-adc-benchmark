"""
Análise final: benchmark de ADC (eu vs. jogadores de referência).

Lê os CSVs gerados pelo pipeline e produz:
    figures/fig1_gold_curve.png      diferença de ouro minuto a minuto
    figures/fig2_decomposition.png   de onde vem a diferença de ouro aos 15 min (cascata)
    figures/fig3_early_game.png      primeiras trocas
    figures/fig4_per_player.png      espalhamento por jogador (a média esconde muita coisa)
    results.json                     todos os números citados no README e na página

Entradas (geradas por build_db.py e deep_dive.py):
    data/matches_BOTTOM.csv
    data/deep_15.csv

Uso:
    python analysis.py
    python analysis.py --data-dir data --out-dir figures

Decisões de análise (explicadas no README):
  - Partidas "espelhadas" (dois jogadores de referência um contra o outro) saem da
    comparação: as linhas são o espelho uma da outra e distorcem a média.
  - Incerteza = intervalo de confiança de 95% por bootstrap, reamostrando partidas.
    Métricas resumidas por mediana usam bootstrap da mediana (não da média).
  - Decomposição do ouro: regressão linear (diferença de ouro aos 15 min ~ CS, ouro de
    abates, assistências, placas) + decomposição tipo Oaxaca-Blinder:
    contribuição = coeficiente x diferença média entre os grupos.
"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

SEED = 7
N_BOOT = 3000
MINUTES = list(range(1, 16))
MEDIAN_METRICS = ("first_kill_s", "first_back_s")

# Paleta: "eu" em azul, referência em âmbar (ouro). Par seguro para daltonismo.
SURFACE, INK, INK2, MUTED = "#ffffff", "#16161a", "#4a4a52", "#6c6c75"
GRID, AXIS = "#e3e6ea", "#c2c6cc"
C_EU, C_REF, C_REST = "#2f5bd3", "#c7880f", "#a3a7ae"

plt.rcParams.update({
    "font.family": ["Segoe UI", "DejaVu Sans"],
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
    "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False,
})


def pt(v, dec=0, sign=False):
    """Formata número no padrão brasileiro (1.234,5)."""
    s = f"{abs(v):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if v < 0 and s.strip("0,") != "":
        return "−" + s
    return ("+" + s) if sign else s


def ref_label(player):
    return "Eu" if player == "eu" else player.replace("Ref_", "Ref. ")


# ---------------------------------------------------------------- dados
def load(data_dir):
    deep = pd.read_csv(data_dir / "deep_15.csv")
    matches = pd.read_csv(data_dir / "matches_BOTTOM.csv", dtype={"patch": str})
    extra = matches[["player", "match_id", "cs_per_min", "cs_15", "damage_per_min",
                     "vision_score", "kill_participation", "gold_per_min"]]
    deep = deep.merge(extra, on=["player", "match_id"], how="left").copy()  # copy: evita fragmentação
    deep["kg_diff"] = deep.killgold_me_15 - deep.killgold_opp_15
    deep["a_diff"] = deep.assists_me_15 - deep.assists_opp_15
    deep["pl_diff"] = deep.plates_me_15 - deep.plates_opp_15
    deep["tpl_diff"] = deep.botplates_team_15 - deep.botplates_enemy_15
    deep["kill_by_5"] = (deep.kills_me_5 >= 1) * 100.0
    deep["death_by_5"] = (deep.deaths_me_5 >= 1) * 100.0
    deep["kd_net_15"] = deep.kills_me_15 - deep.deaths_me_15
    deep["kp_pct"] = deep.kill_participation * 100
    return deep


# ---------------------------------------------------------------- estatística
def _clean(x):
    x = np.asarray(x, float)
    return x[~np.isnan(x)]


def boot_means(arr, rng):
    """Médias bootstrap por coluna (ignora NaN). arr: (n, k) -> (N_BOOT, k)."""
    n = arr.shape[0]
    idx = rng.integers(0, n, size=(N_BOOT, n))
    return np.nanmean(arr[idx], axis=1)


def boot_diff(a, b, rng, stat=np.mean):
    """IC 95% de stat(a) - stat(b), reamostrando cada grupo."""
    a, b = _clean(a), _clean(b)
    diffs = [stat(rng.choice(a, len(a))) - stat(rng.choice(b, len(b))) for _ in range(N_BOOT)]
    return np.percentile(diffs, [2.5, 97.5])


def boot_ci(a, rng, stat=np.mean):
    a = _clean(a)
    return np.percentile([stat(rng.choice(a, len(a))) for _ in range(N_BOOT)], [2.5, 97.5])


def auc(x, y):
    """Área sob a curva ROC via soma de postos (Mann-Whitney)."""
    s = pd.DataFrame({"x": x, "y": y}).dropna()
    r = s.x.rank()
    n1, n0 = (s.y == 1).sum(), (s.y == 0).sum()
    return float((r[s.y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


FEATS = ["cd_15", "kg_diff", "a_diff", "pl_diff", "tpl_diff"]
FEAT_LABELS = {
    "cd_15": "CS",
    "kg_diff": "Ouro de abates",
    "pl_diff": "Placas (minhas)",
    "a_diff": "Assistências",
    "tpl_diff": "Placas do time",
}


def decompose(e, r):
    d = pd.concat([e, r])
    X = np.column_stack([np.ones(len(d))] + [d[f] for f in FEATS])
    y = d.gd_15.values
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    r2 = 1 - ((y - X @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    contrib = {f: beta[k] * (r[f].mean() - e[f].mean()) for k, f in enumerate(FEATS, 1)}
    gap = r.gd_15.mean() - e.gd_15.mean()
    return beta, r2, contrib, gap - sum(contrib.values()), gap


# ---------------------------------------------------------------- gráficos
def base_fig(figsize, title, subtitle, note):
    fig = plt.figure(figsize=figsize, dpi=160, facecolor=SURFACE)
    fig.text(0.055, 0.955, title, fontsize=16, fontweight="bold", color=INK, va="top")
    fig.text(0.055, 0.895, subtitle, fontsize=10.5, color=INK2, va="top")
    fig.text(0.055, 0.025, note, fontsize=8.5, color=MUTED, va="bottom")
    return fig


def style_axes(ax, grid="y"):
    ax.set_facecolor(SURFACE)
    ax.grid(axis=grid, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=9.5)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)


def fig_curve(res, out):
    c, n = res["curve"], res["n"]
    x = np.array(MINUTES)
    fc = res["first_clear_minute"]
    fig = base_fig(
        (10, 5.8),
        f"Até o minuto {fc - 1} a rota é equilibrada. Depois, a diferença só cresce",
        "Ouro a mais que o ADC inimigo, média por minuto · faixas = IC 95%",
        f"{n['eu']} partidas minhas · {n['ref']} partidas de 5 ADCs de elite do BR (sem partidas espelhadas) · Riot API",
    )
    ax = fig.add_axes([0.085, 0.12, 0.80, 0.68])
    style_axes(ax)
    ax.axvspan(fc - 0.5, 15.2, color=GRID, alpha=0.28, lw=0, zorder=0)
    ax.text(fc - 0.35, -830, f"a partir do min {fc}, a diferença é clara (IC 95% exclui o zero)",
            fontsize=8.8, color=INK2, va="bottom")
    ends = {}
    for key, color, name in (("eu", C_EU, "Eu"), ("ref", C_REF, "Referência")):
        m, lo, hi = (np.array(c[f"{key}_{s}"]) for s in ("mean", "lo", "hi"))
        ax.fill_between(x, lo, hi, color=color, alpha=0.12, lw=0)
        ax.plot(x, m, color=color, lw=2.4, zorder=3, solid_capstyle="round")
        ax.plot(x[-1], m[-1], "o", color=color, ms=6, zorder=4)
        ax.text(15.35, m[-1], f"{name}  {pt(m[-1], 0, True)}", color=color, fontsize=10.5,
                fontweight="bold", va="center")
        ends[key] = m[-1]
    # colchete com a diferença aos 15 min
    bx = 17.9
    ax.annotate("", xy=(bx, ends["ref"]), xytext=(bx, ends["eu"]),
                arrowprops=dict(arrowstyle="|-|,widthA=0.35,widthB=0.35", color=INK2, lw=1))
    ax.text(bx + 0.2, (ends["ref"] + ends["eu"]) / 2, f"{pt(c['gap'][-1])}\nde diferença",
            fontsize=10, color=INK, fontweight="bold", va="center")
    ax.axhline(0, color=AXIS, lw=1.2, zorder=2)
    ax.set_xlim(0.6, 19.8)
    ax.set_ylim(-900, 1600)
    ax.set_xticks(MINUTES)
    ax.spines["bottom"].set_bounds(1, 15)
    ax.set_xlabel("Minuto de jogo", fontsize=10)
    ax.yaxis.set_major_formatter(lambda v, _: pt(v, 0, v > 0))
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)


def fig_decomp(res, out):
    d = res["decomposition"]
    parts = sorted(d["parts"], key=lambda p: (p["key"] == "rest", -p["value"]))
    gap = d["gap_total"]
    cs_kill = sum(p["value"] for p in d["parts"] if p["key"] in ("cd_15", "kg_diff"))
    fig = base_fig(
        (10, 5.6),
        f"CS e abates explicam {round(100 * cs_kill / gap)}% da diferença de ouro aos 15 minutos",
        f"Como se somam os {pt(gap)} de ouro a mais da referência · entre colchetes, IC 95%",
        f"Regressão linear (R² = {pt(d['r2'], 2)}, n = {d['n_rows']}) + decomposição das médias. "
        "Mostra associação, não causa.",
    )
    ax = fig.add_axes([0.07, 0.17, 0.90, 0.63])
    style_axes(ax)
    labels = [("Não explicado" if p["key"] == "rest" else FEAT_LABELS[p["key"]]) for p in parts] + ["Total"]
    bottom = 0.0
    for i, p in enumerate(parts):
        v = p["value"]
        color = C_REST if p["key"] == "rest" else C_REF
        ax.bar(i, v, bottom=bottom, width=0.62, color=color, zorder=3)
        if i:
            ax.plot([i - 1 + 0.31, i - 0.31], [bottom, bottom], color=MUTED, lw=0.8, ls=(0, (2, 2)), zorder=2)
        top = bottom + max(v, 0)
        ax.text(i, top + 25, f"{pt(v, 0, True)}", ha="center", va="bottom", fontsize=11,
                fontweight="bold", color=INK)
        ax.text(i, top + 110, f"{round(100 * v / gap)}%", ha="center", va="bottom", fontsize=9, color=INK2)
        ax.text(i, -95, f"[{pt(p['lo'])}; {pt(p['hi'])}]", ha="center", va="top", fontsize=8.3, color=MUTED)
        bottom += v
    n = len(parts)
    ax.plot([n - 1 + 0.31, n - 0.31], [bottom, bottom], color=MUTED, lw=0.8, ls=(0, (2, 2)), zorder=2)
    ax.bar(n, gap, width=0.62, color=INK, zorder=3)
    ax.text(n, gap + 25, pt(gap), ha="center", va="bottom", fontsize=11, fontweight="bold", color=INK)
    ax.axhline(0, color=AXIS, lw=1.2, zorder=2)
    ax.set_xticks(range(n + 1))
    ax.set_xticklabels(labels, fontsize=10, color=INK)
    ax.tick_params(axis="x", pad=26)
    ax.set_ylim(-160, gap * 1.22)
    ax.yaxis.set_major_formatter(lambda v, _: pt(v))
    ax.spines["bottom"].set_visible(False)
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)


def fig_early(res, out):
    e, n = res["early"], res["n"]
    panels = [("kill_by_5", "Partidas com abate\naté o min 5", "%"),
              ("death_by_5", "Partidas com morte\naté o min 5", "%"),
              ("cd_5", "CS à frente do\nadversário no min 5", ""),
              ("wards_me_15", "Sentinelas colocadas\naté o min 15", "")]
    fig = base_fig(
        (10, 6.0),
        "Eles trocam mais cedo, saem na frente no CS e usam o dobro de sentinelas",
        "Primeiros minutos da rota, eu vs. referência · traço = IC 95% da média",
        f"{n['eu']} partidas minhas · {n['ref']} de referência. Diferenças com IC no README.",
    )
    axes = fig.subplots(1, 4, gridspec_kw={"left": 0.05, "right": 0.97, "top": 0.72, "bottom": 0.14, "wspace": 0.35})
    for ax, (key, title, unit) in zip(axes, panels):
        style_axes(ax)
        ax.grid(axis="y", visible=False)
        m = e[key]
        vals = [m["eu"], m["ref"]]
        los, his = [m["eu_lo"], m["ref_lo"]], [m["eu_hi"], m["ref_hi"]]
        ax.bar([0, 1], vals, width=0.6, color=[C_EU, C_REF], zorder=3)
        ax.errorbar([0, 1], vals, yerr=[np.subtract(vals, los), np.subtract(his, vals)],
                    fmt="none", ecolor=INK2, elinewidth=1.1, capsize=0, zorder=4)
        lo, hi = min(0, *los), max(0, *his)
        pad = (hi - lo) * 0.16
        ax.set_ylim(lo - (pad if lo < 0 else 0), hi + pad)
        ax.axhline(0, color=AXIS, lw=1.2, zorder=2)
        for xi, v, h, l in zip([0, 1], vals, his, los):
            txt = pt(v, 0 if unit else 1, key == "cd_5") + unit
            if v >= 0:
                ax.text(xi, h + pad * 0.15, txt, ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=INK)
            else:
                ax.text(xi, l - pad * 0.15, txt, ha="center", va="top", fontsize=11.5, fontweight="bold", color=INK)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["Eu", "Referência"], fontsize=9.5, color=INK2)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.set_title(title, fontsize=10.5, color=INK, loc="center", pad=12)
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)


def fig_per_player(res, data, out):
    pp = res["per_player"]
    order = sorted(pp, key=lambda k: pp[k]["mean"])
    refs = [pp[k]["mean"] for k in pp if k != "eu"]
    fig = base_fig(
        (10, 5.4),
        f"Entre as referências, a vantagem média aos 15 min vai de {pt(min(refs), 0, True)} a {pt(max(refs), 0, True)}",
        "Diferença de ouro contra o ADC inimigo aos 15 min · ponto = partida, losango = média com IC 95%",
        "Partidas espelhadas removidas. A média da referência é uma mistura de estilos bem diferentes.",
    )
    ax = fig.add_axes([0.10, 0.14, 0.86, 0.66])
    style_axes(ax, grid="x")
    ax.grid(axis="y", visible=False)
    rng = np.random.default_rng(SEED)
    for yi, player in enumerate(order):
        color = C_EU if player == "eu" else C_REF
        vals = _clean(data.loc[data.player == player, "gd_15"])
        ax.scatter(vals, yi + rng.uniform(-0.18, 0.18, len(vals)), s=11, color=color, alpha=0.35, lw=0, zorder=3)
        p = pp[player]
        ax.plot([p["lo"], p["hi"]], [yi, yi], color=INK, lw=2, zorder=4, solid_capstyle="round")
        ax.plot(p["mean"], yi, "D", color=color, mec=INK, mew=1.2, ms=8, zorder=5)
        ax.text(6900, yi, f"{pt(p['mean'], 0, True)}  (n={p['n']})", va="center", fontsize=9.5,
                color=INK, fontweight="bold" if player == "eu" else "normal")
    ax.axvline(0, color=AXIS, lw=1.2, zorder=2)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([ref_label(p) for p in order], fontsize=10.5, color=INK)
    for lbl, player in zip(ax.get_yticklabels(), order):
        if player == "eu":
            lbl.set_color(C_EU); lbl.set_fontweight("bold")
    ax.set_xlim(-5800, 8600)
    ax.set_xticks(range(-4000, 6001, 2000))
    ax.spines["bottom"].set_bounds(-5000, 6800)
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_formatter(lambda v, _: pt(v, 0, v > 0))
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)


# ---------------------------------------------------------------- principal
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out-dir", default="figures")
    args = parser.parse_args()
    data_dir, out_dir = Path(args.data_dir), Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    deep = load(data_dir)
    eu = deep[deep.group == "eu"]
    ref_all = deep[deep.group == "referencia"]
    ref = ref_all[ref_all.opp_is_tracked == 0]
    res = {"n": {"eu": len(eu), "ref": len(ref), "ref_total": len(ref_all),
                 "ref_mirrored_rows": int(ref_all.opp_is_tracked.sum()),
                 "mirrored_matches": int(ref_all.opp_is_tracked.sum() // 2)}}

    # 1) curva minuto a minuto
    gd_e = eu[[f"gd_{m}" for m in MINUTES]].values.astype(float)
    gd_r = ref[[f"gd_{m}" for m in MINUTES]].values.astype(float)
    be, br = boot_means(gd_e, rng), boot_means(gd_r, rng)
    gap_b = br - be
    gap = np.nanmean(gd_r, axis=0) - np.nanmean(gd_e, axis=0)
    gap_lo, gap_hi = np.percentile(gap_b, 2.5, axis=0), np.percentile(gap_b, 97.5, axis=0)
    first_clear = next(m for m in MINUTES if all(gap_lo[k] > 0 for k in range(m - 1, 15)))
    res["curve"] = {
        "eu_mean": np.nanmean(gd_e, axis=0).round(1).tolist(), "ref_mean": np.nanmean(gd_r, axis=0).round(1).tolist(),
        "eu_lo": np.percentile(be, 2.5, axis=0).round(1).tolist(), "eu_hi": np.percentile(be, 97.5, axis=0).round(1).tolist(),
        "ref_lo": np.percentile(br, 2.5, axis=0).round(1).tolist(), "ref_hi": np.percentile(br, 97.5, axis=0).round(1).tolist(),
        "gap": gap.round(1).tolist(), "gap_lo": gap_lo.round(1).tolist(), "gap_hi": gap_hi.round(1).tolist(),
        "eu_median": np.nanmedian(gd_e, axis=0).round(0).tolist(), "ref_median": np.nanmedian(gd_r, axis=0).round(0).tolist(),
    }
    res["first_clear_minute"] = int(first_clear)
    res["gold_growth_per_min_5_to_15"] = round(float((gap[14] - gap[4]) / 10), 1)

    # 2) decomposição aos 15 min
    d = pd.concat([eu, ref]).dropna(subset=["gd_15"] + FEATS)
    e_, r_ = d[d.group == "eu"], d[d.group == "referencia"]
    beta, r2, contrib, rest, gap_total = decompose(e_, r_)
    boots = {f: [] for f in FEATS}
    boots["rest"] = []
    for _ in range(1500):
        be_i = e_.iloc[rng.integers(0, len(e_), len(e_))]
        br_i = r_.iloc[rng.integers(0, len(r_), len(r_))]
        _, _, c_i, rest_i, _ = decompose(be_i, br_i)
        for f in FEATS:
            boots[f].append(c_i[f])
        boots["rest"].append(rest_i)
    parts = []
    for f in FEATS + ["rest"]:
        v = rest if f == "rest" else contrib[f]
        lo, hi = np.percentile(boots[f], [2.5, 97.5])
        parts.append({"key": f, "label": "Não explicado" if f == "rest" else FEAT_LABELS[f],
                      "value": round(float(v), 1), "lo": round(float(lo), 1), "hi": round(float(hi), 1),
                      "share_pct": round(100 * float(v) / gap_total, 1)})
    res["decomposition"] = {"gap_total": round(float(gap_total), 1), "r2": round(float(r2), 3), "n_rows": len(d),
                            "gold_per_cs": round(float(beta[1]), 1), "gold_per_killgold": round(float(beta[2]), 2),
                            "gold_per_assist_diff": round(float(beta[3]), 1), "gold_per_plate_diff": round(float(beta[4]), 1),
                            "parts": parts}

    # 3) primeiras trocas e hábitos de rota
    early_specs = {"kill_by_5": "Abate até o min 5 (% das partidas)", "death_by_5": "Morte até o min 5 (% das partidas)",
                   "cd_5": "CS à frente do adversário no min 5", "xd_5": "XP à frente do adversário no min 5",
                   "wards_me_15": "Sentinelas colocadas até o min 15", "wardkills_me_15": "Sentinelas destruídas até o min 15",
                   "kd_net_15": "Abates − mortes até o min 15", "pl_diff": "Placas: eu − adversário (até o min 15)",
                   "first_kill_s": "Primeiro abate, em segundos (mediana, só partidas com abate)",
                   "first_back_s": "Primeiro back, em segundos (mediana)"}
    early = {}
    for k, label in early_specs.items():
        a, b = eu[k].astype(float), ref[k].astype(float)
        stat = np.median if k in MEDIAN_METRICS else np.mean  # IC da mesma estatística que é mostrada
        lo, hi = boot_diff(b, a, rng, stat)
        (elo, ehi), (rlo, rhi) = boot_ci(a, rng, stat), boot_ci(b, rng, stat)
        va, vb = float(stat(_clean(a))), float(stat(_clean(b)))
        early[k] = {"label": label, "stat": stat.__name__, "eu": round(va, 2), "ref": round(vb, 2),
                    "eu_lo": round(float(elo), 2), "eu_hi": round(float(ehi), 2),
                    "ref_lo": round(float(rlo), 2), "ref_hi": round(float(rhi), 2),
                    "diff_ref_minus_eu": round(vb - va, 2),
                    "ci_lo": round(float(lo), 2), "ci_hi": round(float(hi), 2), "clear": bool(lo > 0 or hi < 0)}
    res["early"] = early

    # 4) tabela geral de métricas (partida inteira / 15 min)
    table_specs = {"cs_per_min": "CS por minuto", "cs_15": "CS aos 15 min", "gd_15": "Diferença de ouro aos 15 min",
                   "xd_15": "Diferença de XP aos 15 min", "kills_me_15": "Abates até o min 15",
                   "deaths_me_10": "Mortes até o min 10", "deaths_me_15": "Mortes até o min 15",
                   "kp_pct": "Participação em abates (%)", "damage_per_min": "Dano por minuto",
                   "gold_per_min": "Ouro por minuto", "vision_score": "Pontuação de visão"}
    table = {}
    for k, label in table_specs.items():
        a, b = eu[k].astype(float), ref[k].astype(float)
        lo, hi = boot_diff(b, a, rng)
        table[k] = {"label": label, "eu": round(float(a.mean()), 2), "ref": round(float(b.mean()), 2),
                    "diff_ref_minus_eu": round(float(b.mean() - a.mean()), 2),
                    "ci_lo": round(float(lo), 2), "ci_hi": round(float(hi), 2), "clear": bool(lo > 0 or hi < 0)}
    res["table"] = table

    # 5) o que prevê a vitória (1 linha por partida)
    d1 = deep.drop_duplicates("match_id")
    res["auc_gold_diff_by_minute"] = {str(m): round(auc(d1[f"gd_{m}"], d1.win), 3) for m in (3, 5, 8, 10, 12, 15)}
    res["n_unique_matches"] = len(d1)
    ahead, behind = d1[d1.gd_8 > 300], d1[d1.gd_8 < -300]
    res["lane_lead_min8"] = {
        "ahead_300": {"n": len(ahead), "winrate": round(float(ahead.win.mean()), 3)},
        "behind_300": {"n": len(behind), "winrate": round(float(behind.win.mean()), 3)},
        "share_games_ahead": {"eu": round(float((eu.gd_8 > 300).mean()), 3), "ref": round(float((ref.gd_8 > 300).mean()), 3)},
        "share_games_behind": {"eu": round(float((eu.gd_8 < -300).mean()), 3), "ref": round(float((ref.gd_8 < -300).mean()), 3)},
    }
    res["winrate"] = {"eu": round(float(eu.win.mean()), 3), "ref": round(float(ref.win.mean()), 3)}

    # 6) espalhamento por jogador (gd_15, sem partidas espelhadas)
    both = pd.concat([eu, ref])
    res["per_player"] = {}
    for player, g in both.groupby("player"):
        lo, hi = boot_ci(g.gd_15, rng)
        res["per_player"][player] = {"n": int(g.gd_15.notna().sum()), "mean": round(float(g.gd_15.mean()), 1),
                                     "median": round(float(g.gd_15.median()), 1), "lo": round(float(lo), 1),
                                     "hi": round(float(hi), 1), "winrate": round(float(g.win.mean()), 3)}

    Path("results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    fig_curve(res, out_dir / "fig1_gold_curve.png")
    fig_decomp(res, out_dir / "fig2_decomposition.png")
    fig_early(res, out_dir / "fig3_early_game.png")
    fig_per_player(res, both, out_dir / "fig4_per_player.png")

    print(f"Figuras em {out_dir}/ e números em results.json")
    print(f"Diferença clara a partir do minuto {first_clear}; R² da decomposição = {r2:.2f}")


if __name__ == "__main__":
    main()
