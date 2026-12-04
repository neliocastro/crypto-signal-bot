# Revisão de segurança 2026-12-04 — crypto-signal-bot

> Feita numa sessão do Claude Code na nuvem (D-051): só o repositório, sem segredo e sem acesso ao servidor.
> O que depende do servidor ou do GitHub (configurações) ficou marcado como **não verificado**.
> Repositório público (D-041): este relatório não traz valor de segredo, identificador pessoal nem detalhe
> de exploração.

## 1. Escopo: o que este projeto é (e o que não é)

Não é um app web com usuários. É um bot com quatro partes:

| Parte | Onde roda | Entrada externa |
|---|---|---|
| Scan Python (`bot/`) | GitHub Actions | dados públicos da Gate.io; comandos do Telegram |
| Relay `server/execute.php` | cPanel, pasta pública | POST da internet, aceito só com HMAC-SHA256 válido |
| Scripts do servidor (`trigger`, `watchdog`, `agent_gate`, `gate_cleanup`) | cPanel, terminal/cron | nenhuma pela web |
| Telegram (`bot/commander.py`) | dentro do scan | mensagens; só o chat autorizado executa comando |

Por isso vários itens de um checklist de app web **não se aplicam**: não há login, senha, sessão, cookie,
formulário web, upload, banco de dados SQL, CORS, pagamento nem link de redefinição de senha.

## 2. Checklist pedido × situação

| Item | Situação | Evidência / ação |
|---|---|---|
| Autenticação adequada | OK | Relay: HMAC-SHA256 do corpo com `hash_equals` (tempo constante); recusa se o segredo estiver vazio. Telegram: só `ALLOWED_CHAT_ID`. Servidor: SSH com `restrict,command=` (D-042). |
| Chaves de API escondidas | OK | Segredos só no `.env` fora da web root e nos Secrets do GitHub; `.gitignore` cobre `.env*`, chaves e `secrets/`. |
| Banco de dados / consultas parametrizadas | N/A | Não há banco; o estado é JSON/JSONL em `state/`. Nenhum SQL no código. |
| Exigir HTTPS | OK (código) | `EXECUTION_RELAY_URL` é `https://`; `urllib` e `curl` verificam o certificado (nenhum `verify=False`/`CURLOPT_SSL_VERIFYPEER=false`). Redirecionamento HTTP→HTTPS e HSTS no servidor: **não verificado**. |
| Senhas com hash | N/A | Não há senhas de usuário. |
| Validação no servidor | OK | O relay valida whitelist de símbolos, teto de US$ 10, TP/SL obrigatório (exceto DCA), precisão e idempotência por `signal_id`. |
| XSS / injeção | **Corrigido** (1) e (2) | Sem páginas HTML. Ver achados A1 e A3. |
| Registrar e monitorar atividade suspeita | OK | Relay grava `execution_log.jsonl`; `agent_gate.log`; comandos recusados do Telegram são registrados; watchdog e trigger alertam no Telegram. |
| Restringir rotas de administrador | OK | `.htaccess` libera só o `execute.php` (D-040); scripts de servidor checam `PHP_SAPI === 'cli'`. **Corrigido**: faltava em `gate_cleanup.php` (A4). |
| Variáveis de ambiente | OK | `.env.example` só com nomes; ambiente de nuvem sem variáveis (D-051). |
| Limite de requisições | Parcial | Sem rate limit no relay, mas sem o HMAC nada é processado (custo de 1 hash por pedido). Os limites de negócio existem: 1 posição viva e 2 ordens/dia por ativo, perda diária. Ver R3. |
| CORS | N/A | O relay não é chamado por navegador; não envia cabeçalhos CORS (o padrão do navegador já bloqueia). |
| Cabeçalhos de segurança | Parcial | O relay responde JSON com `Content-Type` certo. Ver R4. |
| Cookies de sessão / CSRF | N/A | Não há sessão nem cookie. A assinatura HMAC já impede pedidos forjados. |
| Expiração de link de redefinição | N/A | Não existe. |
| Tipos e tamanhos de upload | N/A | Não há upload. O relay limita `oco_sync` a 20 pares. |
| Preços e pagamentos | OK | Teto por ordem no Python **e** no PHP (D-024); o PHP confere `base × fill ≤ notional + 5%` antes do TP/SL; whitelist no PHP alinhada por teste (`test_whitelist_php.py`). |
| Modo de depuração em produção | OK | Logging em INFO; nenhum `DEBUG`, `var_dump` ou `display_errors` no código. `display_errors` do PHP no servidor: **não verificado** (o `error_log` fica bloqueado pelo `.htaccess`). |
| Dependências vulneráveis | **Corrigido** (direta) + R1 | `pip-audit`: `requests` 2.32.3 tinha 2 CVEs → 2.33.1. Transitiva: `aiohttp` 3.10.11 (8 CVEs), presa pelo `ccxt` 4.4.50; não é importada (o bot usa o `ccxt` síncrono). Ver R1. |
| Pacotes sem uso | **Corrigido** | `ta` não é importado por nenhum arquivo (já anotado no `CLOUD_SETUP.md`); saiu do `requirements.txt`. |
| Arquivos expostos | OK (repo) | Nenhum `.env`, chave, dump ou backup no índice nem no histórico. Pasta pública do servidor: D-040 (conferido em 2026-10-21; não reconferido hoje). Ver A2 (dados no repositório público). |
| Segredos no histórico do Git | OK | Varredura de **todas** as versões de todos os arquivos (25.988 commits, ~80 mil objetos) com padrões de token do GitHub, do Telegram, chave privada, AWS, Slack e atribuições `*_KEY/_SECRET/_TOKEN/PASSWORD=`. Só apareceram os tokens **falsos** do `tests/test_agent_gate.php` e hashes sha256 de arquivos de deploy. |
| Revogar e substituir chaves comprometidas | Nada a revogar pela evidência | Nenhuma chave vazou no Git. Ver R5 (token antigo do `trigger_scan.sh`). |

## 3. Achados e correções deste PR

**A1 (média) Injeção de comando no `backtest.yml`.** Os campos `script` e `args` do *Run workflow* eram
interpolados com `${{ }}` dentro do `run:`; o texto do campo virava código de shell no runner (com
`contents: write`). Só quem tem escrita no repositório dispara o workflow, então não é explorável de fora, mas é
o padrão que o GitHub desaconselha. **Correção:** os campos chegam por `env:` (`BT_SCRIPT`, `BT_ARGS`) e `BT_ARGS`
só aceita `[A-Za-z0-9 ._=,-]`. Testado: `--rsi 25 --bb-std 2.5` passa; `;`, `$( )`, crase e `&&` são recusados.

**A2 (baixa, privacidade) Log de comandos público com identificadores.** `state/command_log.jsonl` é versionado
num repositório público e gravava o `chat_id` (o mesmo valor do Secret `TELEGRAM_CHAT_ID`) e o @usuário a cada
comando, além do texto livre de quem fosse recusado. O `chat_id` sozinho não dá acesso (o Telegram não deixa
falsificar o chat de origem), mas contraria o D-041. **Correção:** `COMMAND_LOG_ANONIMIZAR = True`
(`bot/config.py`): comando autorizado grava `"chat": "autorizado"`; recusado grava um hash curto do chat e só o
nome do comando. Rollback: `False`. Teste novo em `tests/test_telegram_mensagens.py`.
**Não corrigido aqui:** as 6 linhas antigas do arquivo e o histórico do Git continuam com o valor (um PR não
toca em `state/`, e reescrever o histórico é bloqueado pelo ruleset e quebraria o bot). Ver R6.

**A3 (baixa) HTML não escapado na resposta do Telegram.** "Comando desconhecido" devolvia o comando sem escapar,
com `parse_mode: HTML`. Só o chat autorizado recebe resposta, então o efeito era só quebrar a formatação.
**Correção:** `_esc(cmd)`. Teste novo.

**A4 (baixa) `gate_cleanup.php` sem trava de terminal.** O script cancela ordens reais e, ao contrário dos
outros scripts do servidor, não checava `PHP_SAPI`. Hoje ele fica fora da pasta pública, mas se fosse copiado para
lá (a classe do P-19), rodaria pela web. **Correção:** recusa com 403 fora do CLI, antes de ler o `.env`.
Exige deploy manual (`docs/operacao.md`); até lá o servidor segue com a versão antiga.

**A5 (baixa) `checks.yml` sem `permissions`.** O `GITHUB_TOKEN` herdava o padrão do repositório.
**Correção:** `permissions: contents: read`.

**A6 (baixa) Dependências.** `requests` 2.32.3 → 2.33.1 (vazamento de credencial do `.netrc` e arquivo temporário
previsível; nenhum dos dois é acionado pelo uso do bot, mas a atualização é compatível). `ta` removido.

## 4. Recomendações que exigem aprovação (não implementadas)

Pela regra do `CLAUDE.md` ("Proibido sem aprovação explícita"), nada abaixo foi alterado.

- **R1 (média): atualizar o `ccxt`** para uma versão que aceite `aiohttp ≥ 3.14.4`. Recomendação: **adotar**, em PR
  próprio, comparando os candles/sinais da versão nova com os da atual antes do merge (o `ccxt` alimenta as
  decisões de compra).
- **R2 (média): proteção contra replay no relay.** A assinatura cobre só o corpo: um pedido assinado capturado
  poderia ser reenviado. A compra já é idempotente por `signal_id`, mas `update_trailing` e `renew_tp`, não.
  Capturar o pedido exige quebrar o TLS ou acessar o runner, e a assinatura nunca é gravada em log ou em `state/`,
  por isso o risco é baixo. Correção sugerida: incluir `ts` no corpo assinado e recusar no PHP se `|agora − ts| > 300 s`,
  e também recusar `signal_id` vazio. Recomendação: **adotar**, junto com a próxima mudança do `execute.php` (exige
  Python e PHP juntos, deploy conferido e flag de rollback).
- **R3 (baixa): limite de tamanho do corpo no relay** (ex.: recusar acima de 64 KB antes do HMAC). Recomendação:
  **adotar em parte**, junto com o R2.
- **R4 (baixa): cabeçalhos no relay** (`X-Content-Type-Options: nosniff`, `Cache-Control: no-store`) e HSTS no
  domínio. Recomendação: **adotar** junto com o R2; HSTS é configuração do cPanel (usuário).
- **R5 (conferir): token do `trigger_scan.sh` antigo.** O P-18 registra que o script aposentado tinha um token
  "de junho" escrito dentro dele. Confirmar no GitHub (Settings → Developer settings → Fine-grained tokens) que esse
  token está revogado, e que o script antigo não existe mais no servidor (`ls -la` no caminho antigo).
  Recomendação: **adotar** (5 minutos, só o usuário pode fazer).
- **R6 (decidir): o `chat_id` no histórico.** Não é credencial; trocar exigiria outro chat. Recomendação:
  **não adotar** reescrita de histórico. Se quiser, limpar as 6 linhas antigas de `state/command_log.jsonl` num
  commit direto no `main` (o arquivo é só auditoria).
- **R7 (baixa): fixar as actions por SHA** (`actions/checkout@<sha>` etc.) e habilitar o Dependabot para
  `github-actions` e `pip`. Recomendação: **adotar em parte**: só o Dependabot (alerta sem mudar nada sozinho).
- **R8 (conferir): configurações do GitHub** que esta sessão não vê: *secret scanning* e *push protection*
  ligados (Settings → Code security), ruleset do `main` ainda ativo (P-22), Claude GitHub App só neste repositório.

## 5. Como foi testado

- Todos os checks do `CLAUDE.md`: `py_compile`, os 11 testes Python, `php -l` em `server/*.php`, os 3 testes PHP e
  `scripts/check_workflows.py`: todos passaram.
- Testes novos: log de comandos sem `chat_id`, usuário ou texto livre; HTML escapado.
- Guarda do `backtest.yml` simulada em bash com entradas maliciosas (seção 3, A1).
- `pip-audit` antes (4 alertas diretos em `requests`) e depois (nenhum alerta direto).
