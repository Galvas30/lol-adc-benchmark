# Onde eu perco a rota contra ADCs de elite

Joguei no tier 3 brasileiro (Liga GG, Empoliga) e já passei por Grão-Mestre e Desafiante. Sempre tive a sensação de que perdia a rota, mas nunca soube dizer em que minuto nem por quê. Hoje trabalho com dados, então resolvi medir.

Baixei pela Riot API 36 partidas minhas de ADC e 157 de cinco ADCs de elite do servidor BR e comparei a fase de rota (0 a 15 min), minuto a minuto, contra o ADC inimigo.

**[Relatório interativo](https://galvas30.github.io/lol-adc-benchmark/)** · Python, pandas, SQLite, matplotlib

![Diferença de ouro minuto a minuto](figures/fig1_gold_curve.png)

## O que eu descobri

Aos 15 minutos, eles estão 1.152 de ouro na frente do ADC inimigo. Eu estou 150 atrás. São 1.302 de diferença (IC 95%: 682 a 1.917).

1. **Não tem um "momento do erro".** Até o minuto 6 as curvas são iguais. Depois a diferença cresce uns 115 de ouro por minuto, sem parar. A partir do minuto 7 ela já é estatisticamente clara.
2. **Três quartos vêm de CS e abates.** CS explica 45% e ouro de abates, 31%. Placas de torre somam mais 11%.
3. **Eles trocam cedo e eu espero.** Eles têm abate até o minuto 5 em 67% das partidas (eu, 39%). O primeiro abate deles sai, na mediana, às 3:16; o meu, às 5:56. Eles também morrem mais cedo, e mesmo assim o saldo de abates menos mortes aos 15 min não é diferente do meu.
4. **O dobro de sentinelas.** 8,9 contra 4,2 até o minuto 15.

## De onde vêm os 1.302 de ouro

![Decomposição da diferença de ouro aos 15 minutos](figures/fig2_decomposition.png)

| Fator | Ouro | Parcela | IC 95% |
|---|---|---|---|
| CS | +584 | 45% | 339 a 861 |
| Ouro de abates | +408 | 31% | 54 a 793 |
| Placas (minhas vs. do adversário) | +144 | 11% | 39 a 262 |
| Assistências | +52 | 4% | −58 a 165 |
| Placas do time na rota inferior | +32 | 2% | −12 a 95 |
| Não explicado | +82 | 6% | −48 a 213 |

Regressão linear com R² = 0,95 (n = 191). Cada CS de diferença anda junto com uns 28 de ouro, o que é mais que o ouro do minion: o CS carrega junto prioridade de wave, placas e XP. O intervalo do ouro de abates é largo, então dá para dizer que CS e abates são os dois fatores grandes, mas não qual pesa mais.

## A "referência" não é uma pessoa só

![Diferença de ouro aos 15 min por jogador](figures/fig4_per_player.png)

A média deles junta estilos bem diferentes: a Ref. C fica em +1.902 e a Ref. D em +751. Mesmo o mais fraco dos cinco termina a rota claramente na frente. Eu termino no zero.

## Os primeiros minutos

![Primeiros minutos da rota](figures/fig3_early_game.png)

| Métrica | Eu | Referência | Diferença [IC 95%] | Clara? |
|---|---|---|---|---|
| Partidas com abate até o min 5 | 38,9% | 66,9% | +28,0 pp [9,6; 44,8] | sim |
| Partidas com morte até o min 5 | 30,6% | 60,5% | +30,0 pp [13,1; 46,8] | sim |
| CS à frente do adversário no min 5 | −2,2 | +4,9 | +7,1 [4,1; 10,2] | sim |
| XP à frente do adversário no min 5 | −51 | +97 | +148 [52; 241] | sim |
| Primeiro abate (mediana, só partidas com abate) | 5:56 | 3:16 | −160 s [−304; −15] | sim |
| Sentinelas colocadas até o min 15 | 4,2 | 8,9 | +4,7 [3,7; 5,7] | sim |
| Sentinelas destruídas até o min 15 | 0,94 | 1,81 | +0,87 [0,43; 1,31] | sim |
| Placas: eu − adversário até o min 15 | −0,23 | +1,32 | +1,55 [0,45; 2,60] | sim |
| Abates − mortes até o min 15 | +0,40 | +1,06 | +0,66 [−0,62; 1,85] | não |
| Primeiro back (mediana) | 3:37 | 3:16 | −21 s [−50; 3] | não |

### A partida inteira

| Métrica | Eu | Referência | Diferença [IC 95%] | Clara? |
|---|---|---|---|---|
| CS por minuto | 7,80 | 8,82 | +1,03 [0,69; 1,38] | sim |
| CS aos 15 min | 111,7 | 126,3 | +14,6 [9,7; 19,8] | sim |
| Diferença de XP aos 15 min | −162 | +446 | +608 [262; 960] | sim |
| Abates até o min 15 | 3,60 | 4,73 | +1,13 [0,15; 2,05] | sim |
| Mortes até o min 10 | 1,51 | 2,09 | +0,57 [0,12; 1,01] | sim |
| Mortes até o min 15 | 3,20 | 3,67 | +0,47 [−0,09; 1,01] | não |
| Participação em abates | 47,4% | 55,4% | +8,0 pp [2,4; 13,5] | sim |
| Dano por minuto | 919 | 1.160 | +240 [102; 381] | sim |
| Ouro por minuto | 494 | 569 | +76 [42; 107] | sim |
| Pontuação de visão | 15,9 | 24,9 | +9,1 [5,6; 12,3] | sim |
| Winrate | 55,6% | 56,7% | — | sem diferença |

### Vantagem de rota prevê vitória?

Em parte. A AUC da diferença de ouro como preditor de vitória sobe de 0,61 no minuto 3 para 0,74 no minuto 15 (232 partidas únicas). Com mais de 300 de ouro de vantagem aos 8 minutos, o ADC vence 73% das vezes (n = 103). Com mais de 300 de desvantagem, 38,5% (n = 65). Ajuda bastante, mas não decide sozinha.

## O que eu vou mudar no meu jogo

Os números mostram o quê. O porquê eu só descubro jogando, então isso aqui são hipóteses:

- **Forçar a primeira troca.** Eu jogo a rota esperando o adversário errar. Isso não vira vantagem: só deixa a rota parada enquanto eles somam CS, XP e placas.
- **Aceitar morrer cedo.** A referência morre mais até o minuto 5 e não sai perdendo por isso. O risco de trocar parece valer.
- **Sentinela no primeiro back.** O dobro de sentinelas deles pode ser controle de arbusto para trocar com segurança ou só hábito de compra. Vou testar.

Plano: jogar mais 40 partidas com essas mudanças e rodar o pipeline de novo.

## Como fiz

| Etapa | Script | O que faz |
|---|---|---|
| 1. Coleta | `collect.py` | Baixa partidas Solo/Duo e timelines de cada jogador em `players.json`, respeitando o limite da chave da API. Pula o que já foi baixado. |
| 2. Tabela | `build_db.py` | Uma linha por jogador e partida em SQLite e CSV. Descarta remakes (< 5 min). |
| 3. Fase de rota | `deep_dive.py` | Lê a timeline e extrai, contra o adversário da mesma posição, ouro, XP, CS e nível por minuto, abates, placas, sentinelas e primeiro back. |
| 4. Análise | `analysis.py` | Bootstrap, regressão, gráficos e `results.json`. |
| Extra | `queries.sql` + `run_queries.py` | 9 consultas SQL sobre o `lol.db`: winrate por faixa de ouro, campeões por grupo com `ROW_NUMBER`, winrate móvel com janela deslizante, desempenho por horário etc. |
| Relatório | `index.html` | Página interativa que lê o `results.json`. |

Decisões que fazem diferença no resultado:

- **Adversário direto** é o jogador da mesma `teamPosition` no time inimigo.
- **Partidas espelhadas saem.** Em 39 partidas duas referências jogaram uma contra a outra, e o ouro de uma é o negativo da outra. Ficar com elas puxaria a média para zero, então a comparação usa 157 das 235 linhas.
- **Incerteza por bootstrap** (IC 95% percentil, reamostrando partidas). Métricas mostradas como mediana usam bootstrap da mediana.
- **Decomposição:** regressão da diferença de ouro aos 15 min sobre diferença de CS, ouro de abates, assistências e placas. A contribuição de cada fator é o coeficiente vezes a diferença média entre os grupos (estilo Oaxaca-Blinder). Mostra associação, não causa.
- **"Clara"** quer dizer que o IC 95% não passa pelo zero. Não corrigi para múltiplas comparações.

## Limites

- 36 partidas minhas e cinco jogadores de referência. É um estudo de caso.
- Jogador de elite enfrenta lobby mais forte. A comparação mistura habilidade com nível do lobby.
- Joguei 12 campeões; eles, 25. Minhas partidas vão do patch 16.8 ao 16.19 (quatro de abril, a maioria de setembro); as deles, do 16.18 ao 16.20.
- CS, abates e ouro se alimentam. A regressão descreve como as partes se somam, não o que causa o quê.

Próximos passos: mais partidas minhas, um grupo de referência do meu elo (Mestre) para separar habilidade de lobby, e o mesmo estudo para jungle.

## Rodando

```bash
pip install -r requirements.txt

# chave de desenvolvimento em https://developer.riotgames.com (vale 24h)
export RIOT_API_KEY="RGAPI-..."          # PowerShell: $env:RIOT_API_KEY="RGAPI-..."

cp players.example.json players.json     # coloque os Riot IDs
python collect.py                        # partidas e timelines
python build_db.py --role BOTTOM         # data/lol.db e data/matches_BOTTOM.csv
python deep_dive.py                      # data/deep_15.csv
python analysis.py                       # figures/ e results.json
python run_queries.py                    # consultas SQL no terminal

python -m pytest                         # testes
python -m http.server                    # relatório em http://localhost:8000
```

`players.json` e `data/` ficam fora do repositório. A chave da API nunca vai no código. As referências aparecem como Ref. A a E, sem nick.

---

*Este projeto não é endossado pela Riot Games e não reflete as opiniões da Riot Games nem de ninguém oficialmente envolvido na produção ou gestão de League of Legends. Riot Games e todas as propriedades associadas são marcas registradas da Riot Games, Inc.*
