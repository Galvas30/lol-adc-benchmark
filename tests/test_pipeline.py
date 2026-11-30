"""Testes do pipeline com dados sintéticos (não precisam da Riot API nem de data/)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import analysis  # noqa: E402
import deep_dive  # noqa: E402


def test_pt_formata_no_padrao_brasileiro():
    assert analysis.pt(1302.25) == "1.302"
    assert analysis.pt(-150) == "−150"
    assert analysis.pt(4.9, 1, sign=True) == "+4,9"
    assert analysis.pt(-0.04, 1) == "0,0"  # não mostra "−0,0"


def test_auc_casos_extremos():
    assert analysis.auc([1, 2, 3, 4], [0, 0, 1, 1]) == 1.0
    assert analysis.auc([4, 3, 2, 1], [0, 0, 1, 1]) == 0.0
    assert analysis.auc([1, 1, 1, 1], [0, 1, 0, 1]) == 0.5


def test_boot_diff_usa_a_estatistica_pedida():
    rng = np.random.default_rng(0)
    a = np.array([100.0] * 30)
    b = np.array([0.0] * 29 + [3000.0])  # média puxada por um valor extremo, mediana = 0
    lo, hi = analysis.boot_diff(a, b, rng, stat=np.median)
    assert lo == hi == 100.0


def test_decompose_recupera_coeficientes_conhecidos():
    rng = np.random.default_rng(1)

    def grupo(n, shift):
        df = pd.DataFrame({f: rng.normal(shift, 1, n) for f in analysis.FEATS})
        df["gd_15"] = 30 * df.cd_15 + 1.0 * df.kg_diff + 10 * df.a_diff + 50 * df.pl_diff + 5 * df.tpl_diff
        return df

    e, r = grupo(200, 0), grupo(200, 2)
    beta, r2, contrib, rest, gap = analysis.decompose(e, r)
    assert r2 > 0.999
    assert abs(beta[1] - 30) < 1e-6
    assert abs(sum(contrib.values()) + rest - gap) < 1e-6  # as partes somam o total
    assert abs(rest) < 1e-6


def _partida_sintetica():
    """Partida mínima: participante 1 (eu, BOTTOM) contra 6 (BOTTOM inimigo)."""
    participants = [
        {"puuid": "eu", "participantId": 1, "teamId": 100, "teamPosition": "BOTTOM",
         "championName": "Jinx", "win": True},
        {"puuid": "opp", "participantId": 6, "teamId": 200, "teamPosition": "BOTTOM",
         "championName": "Caitlyn", "win": False},
    ]
    match = {"metadata": {"matchId": "BR1_1"},
             "info": {"participants": participants, "gameVersion": "16.19.1", "gameDuration": 1500}}
    frames = []
    for m in range(17):
        pf = {"1": {"totalGold": 500 + 400 * m, "xp": 100 * m, "level": 1 + m // 3, "minionsKilled": 8 * m},
              "6": {"totalGold": 500 + 350 * m, "xp": 90 * m, "level": 1 + m // 3, "minionsKilled": 7 * m}}
        frames.append({"participantFrames": pf, "events": []})
    frames[3]["events"] = [{"type": "CHAMPION_KILL", "timestamp": 170_000, "killerId": 1, "victimId": 6,
                            "bounty": 300, "assistingParticipantIds": []}]
    frames[4]["events"] = [{"type": "ITEM_PURCHASED", "timestamp": 200_000, "participantId": 1}]
    frames[8]["events"] = [{"type": "TURRET_PLATE_DESTROYED", "timestamp": 450_000, "killerId": 1,
                            "teamId": 200, "laneType": "BOT_LANE"}]
    return match, {"info": {"frames": frames}}


def test_deep_dive_extrai_rota_contra_adversario_direto():
    match, timeline = _partida_sintetica()
    player = {"puuid": "eu", "label": "eu", "group": "eu"}
    row = deep_dive.analyze(match, timeline, player, {"eu": player}, "BOTTOM")
    assert row["opp_champion"] == "Caitlyn"
    assert row["gd_10"] == 500 and row["cd_10"] == 10
    assert row["kills_me_5"] == 1 and row["deaths_opp_5"] == 1 and row["killgold_me_5"] == 300
    assert row["first_kill_s"] == 170 and row["first_back_s"] == 200
    assert row["plates_me_5"] == 0 and row["plates_me_10"] == 1 and row["botplates_team_15"] == 1
    assert row["opp_is_tracked"] == 0


def test_deep_dive_ignora_outra_role():
    match, timeline = _partida_sintetica()
    player = {"puuid": "eu", "label": "eu", "group": "eu"}
    assert deep_dive.analyze(match, timeline, player, {"eu": player}, "JUNGLE") is None
