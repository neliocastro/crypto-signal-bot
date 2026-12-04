"""
Configuração central do bot.
Para adicionar/remover moedas: edite WATCHLIST e dê git push.
"""

# ============ EXCHANGE ============
# Agnóstico: troque por 'binance', 'kraken', 'okx', 'bybit', etc.
# A sintaxe ccxt é idêntica para todas.
EXCHANGE_ID = "gateio"

# ============ WATCHLIST ============
# Formato ccxt: BASE/QUOTE
#
# FONTE DE VERDADE UNICA (2026-08-24): esta lista define o universo de scan.
# Antes state/runtime_config.json sobrescrevia isto e vencia - DUPLA FONTE DE
# VERDADE. A divergencia era silenciosa: o PAXG havia sumido do runtime e o
# fast-path de acumulo virou codigo morto por ~2 meses sem ninguem notar.
# runtime_config._static_watchlist() agora forca esta lista.
#
# CORRECAO: a versao anterior deste comentario justificava a mudanca dizendo
# que "o job commita state/ por cima, entao watchlist editada la se perdia em
# ~5min". FALSO - mark_scan_ran() faz load()->save() e regrava a watchlist
# intacta (verificado: o scan das 02:07Z preservou o que foi commitado as
# 01:04Z). O motivo valido e a fonte unica, nao a nao-persistencia.
#
# EFEITO COLATERAL: /add e /rm da watchlist no Telegram Commander ficaram
# INERTES. Mudar o universo = editar esta lista e dar push.
# Ver docs/historico/watchlist_runtime_2026-08-24.md
#
# ETH e XRP REMOVIDOS (2026-08-24): fora do universo do Mare Alta D1 desde
# 2026-08-23 (PF 0.43 e 0.55 no backtest fiel) e sem fast-path proprio ->
# nenhuma rota ate ordem real. Ficavam so para diagnostico MTF no Telegram, ao
# custo de ~6 fetches/scan. Trade-off assumido: perde-se a visibilidade deles
# no resumo. ROLLBACK: reinserir as duas linhas aqui e dar push.
WATCHLIST = [
    "BTC/USDT",
    "SOL/USDT",
    "TRX/USDT",
    "BNB/USDT",
    "HYPE/USDT",       # breakout / tendencia (fast-path)
]

# ============ TIMEFRAME ============
TIMEFRAME = "1h"
CANDLES_LIMIT = 300  # histórico suficiente para EMA200 + buffer

# ============ PERFIL DE RISCO ============
PROFILE = {
    "nome": "Moderado",
    "confianca_minima": 6,        # 1-10
    "rr_minimo": 2.0,             # Risco/Retorno 1:2
    "atr_multiplier_sl": 1.5,     # Stop = 1.5 * ATR
    "tp1_rr": 2.0,                # TP1 em R:R 1:2
    "tp2_rr": 3.0,                # TP2 em R:R 1:3
}

# ============ INDICADORES ============
INDICATORS = {
    "ema_curto": 9,
    "ema_medio": 21,
    "ema_longo": 50,
    "ema_tendencia": 200,
    "rsi_periodo": 14,
    "macd_fast": 12,
    "macd_slow": 26,
    "macd_signal": 9,
    "atr_periodo": 14,
}

# ============ MULTI-TIMEFRAME (Fase 2b) ============
# True = aplica filtros 4h (tendencia) + 15m (pullback) no evaluate_signal
# False = comportamento legado (so 1h). Kill switch seguro.
MTF_ENABLED = True
# Fase 2c.1: paralelizacao dos 3 timeframes via ThreadPoolExecutor.
# Reduz tempo de fetch_multi_tf de ~15s para ~5-6s por ativo.
# Desligue (False) se observar rate-limit ou bugs intermitentes.
MTF_PARALLEL_FETCH = True

# ============ SCAN PARALELO (Fase D) ============
# Paraleliza o scan dos ATIVOS (nao so dos timeframes). Maior ganho de
# velocidade: scan de ~3min (10+ ativos sequenciais) cai p/ ~30-45s.
# SCAN_PARALLEL=False -> volta ao loop sequencial (kill switch seguro).
# SCAN_MAX_WORKERS    -> ativos simultaneos. Cuidado: cada ativo dispara
#   ate 3 fetches (MTF), entao workers altos podem gerar rate-limit na
#   exchange. 5 e um equilibrio seguro p/ a watchlist atual.
SCAN_PARALLEL = True
SCAN_MAX_WORKERS = 5

# ============ ANTI-SPAM ============
# Não reenvia o mesmo sinal antes desse cooldown (em horas).
SIGNAL_COOLDOWN_HOURS = 4

# ============ ARQUIVOS DE ESTADO ============
STATE_FILE = "state/last_signals.json"

# ============ ALIASES DE COMPATIBILIDADE ============
SYMBOLS          = WATCHLIST
EXCHANGE         = EXCHANGE_ID
CANDLE_LIMIT     = CANDLES_LIMIT
INTERVAL         = TIMEFRAME          # caso main use INTERVAL
COOLDOWN_HOURS   = SIGNAL_COOLDOWN_HOURS
RISK_PROFILE     = PROFILE
INDICATOR_CONFIG = INDICATORS

# ============ PERFIS DE RISCO — REMOVIDO em 2026-08-24 ============
# RISK_PROFILES / ACTIVE_PROFILE / MACD_ONLY_EXCLUDE foram REMOVIDOS junto com
# a estrategia MACD-only (_check_aggressive_macd) e o caminho legado
# (Integrada / Tendencia MACD / Confluencia) em bot/strategies.py.
#
# MOTIVO: o perfil "agressivo" (approved_symbols=None) fazia BTC/ETH/SOL/XRP/
# TRX/BNB rodarem MACD-only a cada scan, e 100% desses sinais eram descartados
# pelo INTRADAY_EXEC_ALLOWLIST do main.py. Custo de CPU e rate-limit sem
# nenhuma ordem possivel. O caminho legado, por sua vez, era inalcancavel.
#
# ROTEAMENTO ATUAL (unico):
#   Mare Alta D1 (bot/mare_alta.py) -> BTC, SOL, TRX, BNB
#   Breakout / Tendencia            -> HYPE (BREAKOUT_SYMBOLS)
#   Acumulo (RSI sobrevenda)        -> PAXG (ACCUMULATION_SYMBOLS)
#   Demais ativos no scan 1h        -> apenas diagnostico no Telegram
#
# Ver docs/historico/limpeza_estrategias_2026-08-24.md. Rollback: git revert do commit.

# ============ BREAKOUT / TREND-FOLLOWING (HYPE) ============
# Estrategia de tendencia validada por teste de robustez (2026-05-28):
#   HYPE/USDT lb=30 atr=2.5 -> PF 2.55, +67% em ~150d, MDD -16.9%.
#   Robusto a parametros (9/9 configs PF>1.3); 2/3 janelas lucrativas.
#   Risco: retorno concentrado em 2-3 trades grandes (natureza trend-following).
# Entrada: EMA9>EMA21>EMA50 + rompe maxima de `lookback` velas + RSI>50.
# Saida: stop largo atr_mult*ATR + trailing stop manual (deixa correr).
#
# BREAKOUT_SHADOW_MODE=True -> sinal marcado [SHADOW] para observacao
#   (2-4 semanas) antes de confiar 100%. Troque para False para operar valendo.
# BREAKOUT_ENABLED=False    -> kill switch: desliga o breakout (HYPE fica sem sinal).
#
# DESEMPENHO REAL (2026-08-23, state/positions.jsonl): 12 trades, WR 25%,
#   PF 0.60 - MUITO abaixo do backtest (2.55). Diagnostico: o stop de 2.0xATR
#   aplicado pelo executor estava dentro do ruido intraday. Ver mudanca em
#   EXECUTION_ATR_MULT_SL abaixo e docs/historico/ajuste_stop_2026-08.md.
BREAKOUT_ENABLED = False  # desligado em 13/10/2026 (decisao do usuario apos reconciliacao 11/10)
BREAKOUT_SHADOW_MODE = False
BREAKOUT_SYMBOLS = {
    "HYPE/USDT": {"lookback": 30, "atr_mult": 2.5},
}

# REAVALIACAO DE REENTRADA (2026-08-12) - LINK e SOL REPROVADOS:
#   Backtest 165d (01/03-13/08, 3961 candles 1h, fee 0.1% i/v, split de robustez):
#     SOL  breakout PF 0.44 (-25.7%) | MACD PF 0.79 (-10.8%) -> sem edge em nenhuma
#     LINK breakout PF 0.77 (-9.8%)  | MACD PF 1.08 total, MAS decaiu: H1 2.24 -> H2 0.60
#   O edge historico do LINK (PF 3.26 no backtest de maio) MORREU na metade recente.
#   Controle HYPE breakout: PF 1.49 total, positivo nas 2 metades (1.64/2.06).
#   Decisao do usuario: NAO reentrar nenhum dos dois; concentrar no que tem edge.

# ============ ACUMULACAO (PAXG - ouro digital) ============
# Estrategia de ACUMULO por sobrevenda (BUY only, sem stop nem alvo de venda).
# Dispara quando o RSI CRUZA p/ baixo do threshold no timeframe definido
# (entrada na zona de sobrevenda). Cooldown evita spam enquanto o RSI fica
# preso na zona. Pensado p/ ativo de reserva de valor: DCA inteligente.
#   rsi_extreme -> destaque "sobrevenda extrema" (oportunidade rara).
# ACCUMULATION_ENABLED=False -> kill switch (PAXG fica sem sinal de acumulo).
#
# CORRIGIDO (2026-08-24): a nota anterior dizia "ZERO disparos em ~2 meses (o
# RSI 4h nao cruzou 30). Mantido: e uma estrategia rara por design." ERRADO -
# o PAXG estava FORA da watchlist efetiva (runtime), entao evaluate_signal
# nunca era chamado para ele e este fast-path era INALCANCAVEL. Nao era
# raridade estatistica, era codigo morto. Com a watchlist unificada em
# config.py, a estrategia passa a ser avaliada de fato pela primeira vez.
# ATENCAO: acumulo compra SEM stop-loss (BUY only). Travas de capital abaixo
# (teto $10/ordem, max 10/dia, stop $20/dia) continuam valendo.
# DESLIGADO 2026-09-04: PAXG fora da watchlist (2 stops seguidos em 28/08 e
# 01/09 + reprovado em 3 backtests: sem edge). Rollback: True + reinserir
# "PAXG/USDT" na WATCHLIST.
ACCUMULATION_ENABLED = False
ACCUMULATION_SYMBOLS = {
    "PAXG/USDT": {
        "timeframe":      "4h",
        "rsi_threshold":  30.0,
        "rsi_extreme":    20.0,
        "cooldown_hours": 12,
    },
}
ACCUMULATION_STATE_FILE = "state/accumulation_signals.json"

# ============ DASHBOARD (Fase C2) ============
# Kill switch para gerar docs/data/latest.json a cada scan.
DASHBOARD_ENABLED = False

# ============ EXECUCAO (Fase 1 - DRY-RUN / paper trading) ============
# Camada de execucao agnostica de estrategia. Em Fase 1 NADA e executado de
# verdade: executor.py monta a "intencao", assina com HMAC e (se houver relay)
# envia ao PHP, que tambem esta em dry-run. Sem relay configurado, so registra
# a intencao em state/paper_trades.jsonl. Cinto duplo de seguranca:
#   EXECUTION_DRY_RUN=True  +  EXECUTION_RELAY_URL vazio  -> ordem real impossivel.
#
# Kill switches:
#   EXECUTION_ENABLED       -> liga/desliga a camada inteira (False = inerte).
#   EXECUTION_DRY_RUN       -> True na Fase 1 (jamais envia ordem real).
#   EXECUTION_PCT           -> fracao do saldo USDT por ordem (0.10 = 10%).
#   EXECUTION_RELAY_URL     -> URL https do braco PHP (vazio = so loga local).
#   EXECUTION_PAPER_BALANCE -> saldo USDT assumido p/ dimensionar no dry-run.
EXECUTION_ENABLED       = True
EXECUTION_DRY_RUN       = False     # GO-LIVE: ordens REAIS (teto $10/ordem, stop $20/dia, max 10/dia)
EXECUTION_PCT           = 0.02   # go-live minimo: 2% do saldo por ordem
EXECUTION_RELAY_URL     = "https://ineo.com.br/cryptosignals/execute.php"  # relay live (HMAC+IP whitelist)
EXECUTION_PAPER_BALANCE = 1000.0    # USDT hipoteticos (sizing do paper trading)

# ============ PROTECOES DE CAPITAL (go-live minimo / canario) ============
# Travas RIGIDAS aplicadas no executor.py ANTES de qualquer envio ao relay.
# Pensadas para "testar o mundo real" com perda insignificante.
#   EXECUTION_MAX_NOTIONAL_USDT -> teto absoluto por ordem (igual ao do PHP).
#   EXECUTION_MAX_OPEN          -> maximo de posicoes live simultaneas.
#   EXECUTION_MAX_TRADES_DAY    -> maximo de ordens enviadas por dia (UTC).
#   EXECUTION_DAILY_LOSS_STOP   -> se a perda do dia (USDT) atingir isto, PARA.
EXECUTION_MAX_NOTIONAL_USDT = 10.0   # DEGRAU 2 (2026-08-12): $5 -> $10 apos infra provada em 9 trades; proximo degrau ($20) SO no 20o trade com P&L>0 e PF>=1 ex-ETH. AUDITORIA 23/08: 3 de 3 criterios FALHAM (14 trades, P&L -$0.23 ex-ETH, PF 0.60) -> NAO subir.
EXECUTION_MIN_NOTIONAL_USDT = 3.0    # piso: Gate.io rejeita ordem < $3 (too small)
# --- Saida automatica (TP/SL nativos na Gate.io, anexados a cada compra) ---
#
# EXECUTION_ATR_MULT_SL: 2.0 -> 2.5 em 2026-08-23. DUAS razoes:
#   (a) ALINHAMENTO: o mare_alta.py sempre documentou stop de 2.5xATR, mas quem
#       calcula o stop da ordem REAL e este parametro (que estava em 2.0). O D1
#       operava mais apertado que a estrategia validada. Agora bate.
#   (b) EVIDENCIA: backtest fiel (stop + TP1 +10% 50% + BE + trailing 3xATR),
#       ~1400 candles D1 por ativo -> 2.5x supera 3.0x em 5 dos 6 ativos
#       (BTC 1.28 vs 1.07 | SOL 4.51 vs 3.77 | TRX 2.21 vs 2.13 | BNB 2.15 vs 1.79).
#       No HYPE 1h (180d): PF 1.18 (2.0x) -> 1.31 (2.5x) -> 1.50 (3.0x).
#   Escolha: 2.5x melhora os DOIS trilhos. O otimo do HYPE (3.0x) exigiria um
#   override por simbolo no executor.build_order() - commit isolado, ainda nao
#   feito. Ver docs/historico/decisao_stop_e_universo_2026-08-23.md.
#   ROLLBACK: volte para 2.0.
EXECUTION_ATR_MULT_SL = 2.5    # Stop-Loss = entrada - (mult * ATR)
#
# OVERRIDE POR SIMBOLO (2026-09-16): fecha a pendencia registrada no comentario
# acima ("o otimo do HYPE (3.0x) exigiria um override por simbolo no
# executor.build_order() - commit isolado, ainda nao feito").
# Vazio = todos usam EXECUTION_ATR_MULT_SL. ROLLBACK: {} (uma linha).
# Evidencia HYPE 1h 180d: PF 1.18 (2.0x) -> 1.31 (2.5x) -> 1.50 (3.0x).
# NAO mexe nos 4 ativos do Mare Alta D1, que seguem em 2.5x.
# Ver docs/historico/override_stop_por_simbolo.md.
EXECUTION_ATR_MULT_SL_BY_SYMBOL = {
    "HYPE/USDT": 3.0,
}
EXECUTION_TP_RR       = 2.0    # Take-Profit = entrada + (RR * risco). RR 2.0 = alvo 2x o risco
EXECUTION_TPSL_ENABLED = True  # kill-switch: False = volta a comprar sem TP/SL
EXECUTION_MIN_STOP_PCT = 0.8   # piso de afastamento do stop (% do preco). Bug TRX: ATR baixo (0.25%) gerava stop coladissimo (-0.5%) -> ruido estopava
EXECUTION_MAX_OPEN          = 10      # no maximo 10 posicoes live ao mesmo tempo
EXECUTION_MAX_TRADES_DAY    = 10      # no maximo 10 ordens/dia
EXECUTION_DAILY_LOSS_STOP   = 20.0   # kill-switch: para tudo se perder $20 no dia
# 2026-10-15 (D-035): ate aqui a trava acima era INERTE (nada alimentava
# realized_loss_today). Agora a perda do dia e DERIVADA de state/positions.jsonl:
# max(0, -soma do pnl_usdt_est das posicoes fechadas no dia UTC). So bloqueia
# NOVAS compras. Rollback: False (volta ao contador inerte).
EXECUTION_DAILY_LOSS_FROM_POSITIONS = True
EXECUTION_STATE_FILE        = "state/execution_guard.json"  # contadores diarios

# Arquivo da "intencao" (lado cerebrod). O HMAC secret vem de env
# (GitHub Secret EXECUTION_HMAC_SECRET); NUNCA fica no codigo.
PAPER_TRADES_FILE = "state/paper_trades.jsonl"

# ============ AVALIACAO DO DRY-RUN (paper_evaluator) ============
# Mede o que TERIA acontecido (P&L hipotetico, win-rate, slippage) ESPELHANDO
# a estrategia de cada sinal. Relatorio automatico no Telegram a cada N dias.
#   PAPER_EVAL_ENABLED         -> kill switch da avaliacao.
#   PAPER_REPORT_INTERVAL_DAYS -> cadencia do relatorio (dias).
PAPER_EVAL_ENABLED         = False  # D-046 (2026-10-21): desligado; simulava estrategias removidas (D-011) e as
                                    # posicoes-papel sao obsoletas (D-028). Rollback: True
PAPER_REPORT_INTERVAL_DAYS = 7
PAPER_POSITIONS_FILE       = "state/paper_positions.json"

# ============ MARE ALTA - TRAILING D1 (bot/mare_alta_trailing.py) ============
# Trailing sintetico por ATR no diario: sobe o stop (CATRACA, nunca rebaixa)
# via acao "update_trailing" no relay PHP (cria novo stop -> confirma -> deleta
# o antigo; se falhar, o antigo e MANTIDO). Ligado em 2026-07-04.
MARE_ALTA_TRAILING_ENABLED = True   # kill-switch do trailing D1
MARE_ALTA_SL_ATR_MULT      = 3.0    # stop = close_D1 - 3.0 * ATR(D1)
MARE_ALTA_ATR_PERIOD       = 14     # periodo do ATR diario
MARE_ALTA_SYMBOLS          = []     # vazio = qualquer posicao aberta registrada
# 2026-10-15: trailing so com velas D1 FECHADAS (aprovado pelo usuario). Antes a
# vela do dia em formacao entrava no calculo e o stop subia com picos intradia
# (stops de 08/10 bateram com a MAXIMA do dia; BTC teria sobrevivido por $7).
# Ver docs/historico/trailing_vela_fechada_2026-10-15.md. Rollback: False.
MARE_ALTA_TRAILING_CLOSED_ONLY = True
# 2026-10-15: SAIDA VALIDADA do Mare Alta (aprovada pelo usuario): TP1 +10% vende
# 50% -> SL vai ao breakeven (preco de entrada) c/ o restante -> trailing 3x ATR
# so DEPOIS do TP1 (antes, o stop inicial 2.5x ATR fica fixo). Sem TP no restante.
# EXIGE o execute.php com FIX 10 no servidor (campos tp_frac / tp_partial).
# Ligar SO depois do deploy do PHP. Desligado = TP unico 2.0R na base inteira.
# Ver docs/historico/saida_tp1_breakeven_2026-10-15.md. Rollback: False.
MARE_ALTA_PARTIAL_TP_ENABLED = True   # ligado 15/10 apos deploy do PHP FIX 10 (sha256 6e3da8cb conferido no servidor)
# 2026-10-15 (D-033): os gatilhos da Gate expiram em 30 dias (expiration 2592000
# no execute.php). Antes do TP1 o stop fica fixo e nada o recriava: a posicao
# ficaria NUA no dia 30. A renovacao recria o SL no MESMO preco e qty via acao
# "update_trailing" (cria novo -> confirma -> deleta antigo; falhou = antigo
# mantido). Sem mudanca no PHP. Rollback: SL_RENEW_ENABLED = False.
SL_RENEW_ENABLED     = True
SL_RENEW_AFTER_DAYS  = 25     # idade do SL (sl_set_at, senao opened_at) p/ renovar
# Alerta no Telegram (1x por posicao) se o SL de uma posicao aberta vier
# expired/cancelled/failed, ou se o TP1 expirar antes de executar. So avisa:
# nao cria nem cancela ordem. Rollback: False.
SL_EXPIRED_ALERT_ENABLED = True
# 2026-10-23 (D-050): o TP1 da Tendencia Diaria tambem expira em 30 dias. Com 25 dias ou mais
# (tp_set_at, senao opened_at) ele e renovado no MESMO preco e qty pela acao renew_tp do relay
# (FIX 12b), que APAGA o antigo antes de criar o novo. EXIGE o execute.php com FIX 12 no servidor.
# Ligar SO depois do deploy conferido. Rollback: False.
TP_RENEW_ENABLED = True   # ligado 2026-10-23 apos deploy conferido do FIX 12 (sha256 809cb3cc). Rollback: False

# ============ OCO GUARD - emulacao de OCO (bot/oco_guard.py) ============
# A Gate.io NAO tem OCO nativo no spot: TP e SL sao price_orders INDEPENDENTES,
# e quando uma perna dispara a outra fica orfa (casos reais: TPs do HYPE 27/07,
# SL do ETH 11/08). O guard reconcilia pares TP<->SL a cada scan via acao
# "oco_sync" do relay: consulta o status REAL na API e, se uma perna disparou
# (finish) e a oposta segue open, cancela a sobrevivente e fecha a posicao
# local (closed_tp/closed_sl). EM PRODUCAO desde 2026-08-11, validado por
# smoke test (ver docs/historico/gateio_limitacoes.md, secao 7).
# LIMITE: so reconcilia pares registrados em state/positions.jsonl (ordens do
# bot). Ordens MANUAIS criadas na corretora NAO sao cobertas.
# Degradacao segura: falha nunca derruba o scan; nunca cria ordem.
OCO_GUARD_ENABLED = True   # kill-switch do OCO emulado
# 2026-10-15 (D-034): ao fechar uma posicao, o oco_guard grava exit_price (preco
# do gatilho executado, ESTIMATIVA: o relay nao devolve o fill), exit_qty e o
# P&L estimado (pnl_usdt_est / pnl_pct_est), somando a perna do TP1 parcial.
# So escreve no positions.jsonl: nao cria nem cancela ordem. Rollback: False.
EXIT_RECORD_ENABLED = True
EXIT_FEE_RATE       = 0.001   # taxa estimada por ponta (0,1% na compra e na venda)

# ============ TELEGRAM: MENOS MENSAGENS + COMANDOS NO SCAN (D-046, 2026-10-21) ============
# Antes: um resumo a CADA scan (~288 mensagens/dia), com um diagnostico de MACD de
# estrategias removidas (D-011). Agora o Telegram recebe so eventos (sinal, ordem, TP/SL,
# TP1, trailing, falhas e alertas) + o resumo diario + /status sob demanda.
SCAN_SUMMARY_ENABLED = False      # resumo a cada scan. Rollback: True
# Os comandos do Telegram (/pausar, /status...) passam a ser lidos no inicio de CADA scan
# (~5 min), antes da checagem de pausa/intervalo. Antes dependiam do commander.yml, que o
# cron do GitHub rodava a cada 3-5 h (P-17). Rollback: False (e religar o schedule do
# commander.yml).
TELEGRAM_COMMANDS_IN_SCAN = True
# Revisao de seguranca 2026-12-04: o state/command_log.jsonl e versionado num repositorio
# PUBLICO (D-041) e gravava o chat_id e o @usuario do dono em cada comando, e o texto livre
# de quem fosse recusado. Com True, o log grava so "autorizado" ou um hash curto do chat
# recusado, mais o nome do comando. Rollback: False.
COMMAND_LOG_ANONIMIZAR = True

# ============ DCA SEMANAL (bot/dca.py, D-049, 2026-10-23) ============
# Substitui o acumulo por RSI (nao aprovado, D-048) e o cron do PAXG (D-032). Compra
# um valor fixo por semana, a mercado, SEM TP nem SL: o bot nunca vende o DCA.
# Fica num registro proprio (state/dca.jsonl), FORA do positions.jsonl: nao conta na
# trava de "1 posicao viva por ativo" (D-022) nem entra no trailing/OCO/renovacao de SL.
# Conta, sim, nas travas de ordens por dia e no teto por ordem (D-024).
# EXIGE o execute.php com o FIX 11 no servidor (compra DCA sem TP/SL). Ligar SO depois do
# deploy conferido por hash. Rollback: False.
DCA_ENABLED = True   # ligado 2026-10-23 apos deploy conferido do FIX 11 (sha256 945b2015). Rollback: False
DCA_ASSETS = {"BTC/USDT": 10.0, "PAXG/USDT": 10.0}   # US$ por semana (<= teto por ordem, D-024)
DCA_WEEKDAY = 0                 # 0 = segunda-feira (UTC)
DCA_HOUR_UTC = 13               # a partir das 13:00 UTC (10:00 em Salvador)
DCA_MONTHLY_CAP_USDT = 50.0     # teto por ativo por mes (5 semanas x US$ 10)
DCA_START_DATE = "2026-10-26"   # nenhuma compra antes (UTC): ligado numa sexta, a 1a compra fica para segunda
DCA_FILE = "state/dca.jsonl"
