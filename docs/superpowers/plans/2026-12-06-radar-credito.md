# Radar de crédito privado Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Página `/radar` que lista debêntures, CRA e CRI com taxa, prêmio sobre o Tesouro, IR e alertas, guarda histórico diário e mostra o que mudou.

**Architecture:** Parsers puros por fonte (`app/data/anbima_debentures.py`, `snd.py`, `cvm.py`) produzem modelos de `app/domain/radar_models.py`. `RadarService` (`app/data/radar.py`) baixa as fontes (timer do systemd chamando `POST /api/radar/atualizar`) e grava fotos comprimidas em SQLite (`app/data/radar_repo.py`). `app/domain/radar.py` (puro) junta as fontes, calcula prêmio/IR/alertas/diferenças. Frontend filtra no cliente.

**Acesso:** a página fica no próprio Liquido, que já serve o frontend (`frontend/dist`) pelo backend: `https://<maquina>.<rede>.ts.net/radar` (Tailscale) ou `http://192.168.0.33:8456/radar` na rede de casa, no PC e no iPhone, com o item `Radar` na navegação. Antes de publicar, o usuário vê a página no ambiente de desenvolvimento (Checkpoint A, depois da Task 8). A publicação é a Task 11.

**Tech Stack:** FastAPI, pydantic, httpx, SQLite (`zlib` para fotos), bizdays (calendário existente), React + TS + Tailwind, Vitest, Playwright. Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-06-radar-credito-design.md`

## Global Constraints

- Regras do `CLAUDE.md` valem todas: Decimal no backend, **taxas como fração** (`IPCA + 6,3104%` → `Decimal("0.063104")`; `% do DI` 114,65% → `Decimal("1.1465")`), conversão de `%` só nos parsers, Decimal como string na API, limites em `Settings`, **testes sem rede**, TDD, UI 100% pt-BR, código em inglês e termos do domínio em português.
- Nenhuma API paga. Nenhum acesso ao `data.anbima.com.br` / `data-api.prd.anbima.com.br` (reCAPTCHA; não contornar).
- User-Agent das buscas: `Liquido/1.0 (uso pessoal)`. Nada de dados do usuário em requisições.
- Fixtures reais recortadas já estão em `backend/tests/fixtures/radar/` (não regravar): `db261203.txt`, `db261204.txt`, `snd.txt`, `inf_mensal_cra_2026.zip`, `inf_mensal_cri_2026.zip`, `oferta_distribuicao.zip`. Todos latin-1.
- URLs: ANBIMA `https://www.anbima.com.br/informacoes/merc-sec-debentures/arqs/db{YYMMDD}.txt`; SND `https://www.debentures.com.br/exploreosnd/consultaadados/emissoesdedebentures/caracteristicas_e.asp?tip_deb=publicas`; CVM `https://dados.cvm.gov.br/dados/SECURIT/DOC/INF_MENSAL_{CRA|CRI}/DADOS/inf_mensal_{cra|cri}_{ano}.zip`; ofertas `https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip` (arquivo `oferta_resolucao_160.csv`).
- Chaves de fonte (`fonte`): `anbima_deb`, `snd`, `cvm_cra`, `cvm_cri`, `cvm_ofertas`, `anbima_cri_cra` (upload, Task 10).
- Não fazer push. Não tocar no Unsloth. Commits `tipo(radar): ...` com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Primeira execução** (sem foto anterior): nada aparece como "novo" nem como "saiu"; sem selos. (Task 6)
2. **Virada de ano**: em janeiro o zip `inf_mensal_cra_2027.zip` ainda não existe (404) ou tem menos de 2 meses → usar também o do ano anterior. (Task 4)
3. **ANBIMA ainda não publicou o dia** (404 às 8h para o D0) ou feriado: não é erro, só pula; o painel não fica vermelho. (Task 4)
4. **Arquivo baixado igual ao anterior** (mesmo sha256): não reprocessa nem duplica histórico; `ok_em` atualiza. (Task 4)
5. **Sem Tesouro em cache / sem Selic**: lista abre, prêmio fica vazio (`null`) para IPCA/PRE/%DI, sem 500. (Tasks 5 e 7)

---

### Task 1: Taxa em texto, arquivo diário da ANBIMA e cadastro do SND

**Files:**
- Create: `backend/app/domain/radar_models.py`, `backend/app/domain/radar_taxa.py`, `backend/app/data/anbima_debentures.py`, `backend/app/data/snd.py`
- Test: `backend/tests/domain/test_radar_taxa.py`, `backend/tests/data/test_anbima_debentures.py`, `backend/tests/data/test_snd.py`

**Interfaces (Produces):**
- `radar_models.py`: `Indexador = Literal["IPCA", "DI_SPREAD", "DI_PCT", "PRE", "IGPM", "OUTRO"]`; `class Taxa(BaseModel): indexador: Indexador; valor: Decimal | None`; `class DebentureAnbima(BaseModel)`: `codigo: str`, `emissor: str` (sem `(*)`/`(**)`), `vencimento: date`, `indexador_texto: str`, `taxa: Taxa` (indexador vem do texto; valor = Taxa Indicativa), `taxa_compra`, `taxa_venda`, `desvio_padrao`, `intervalo_min`, `intervalo_max`, `pu`, `pct_par`, `duration_du`, `pct_reune: Decimal | None`, `referencia_ntnb: str | None`, `resgate_antecipado: bool`, `clausula_em_exercicio: bool`; `class ArquivoAnbima(BaseModel): data: date; titulos: list[DebentureAnbima]`.
- `radar_taxa.parse_taxa(texto: str) -> Taxa`
- `anbima_debentures.parse_debentures(texto: str, data: date) -> ArquivoAnbima` (o arquivo não traz a data; vem do nome pedido). `decode(raw: bytes) -> str` (latin-1).
- `snd.parse_incentivadas(texto: str) -> dict[str, bool]`

- [ ] **Step 1: testes que falham.** `test_radar_taxa.py`, parametrizado (texto → indexador, valor):

```python
CASOS = [
    ("IPCA + 6,3104% a.a.", "IPCA", "0.063104"), ("IPCA+ 7,5% a.a", "IPCA", "0.075"),
    ("6,5 a.a + IPCA", "IPCA", "0.065"), ("IPCA + 3%", "IPCA", "0.03"),
    ("IGP-M + 11,0%", "IGPM", "0.11"), ("IGP-M", "IGPM", None),
    ("100,0000% CDI", "DI_PCT", "1"), ("110% do CDI", "DI_PCT", "1.1"), ("114,65% do DI", "DI_PCT", "1.1465"),
    ("CDI + 1,5000% a.a.", "DI_SPREAD", "0.015"), ("DI + 2%", "DI_SPREAD", "0.02"), ("DI + 1,6%", "DI_SPREAD", "0.016"),
    ("100% CDI + 8% a.a.", "DI_SPREAD", "0.08"), ("CDI 100% + 3,51 % a.a.", "DI_SPREAD", "0.0351"),
    ("120% CDI + 1% a.a.", "OUTRO", None),
    ("PRÉ 12% a.a", "PRE", "0.12"), ("PREFIXADO 16,762%", "PRE", "0.16762"), ("12,5% a.a.", "PRE", "0.125"),
    ("TR + 9%", "OUTRO", None), ("", "OUTRO", None),
]
```
Comparar `valor` com `Decimal(esperado)` por igualdade numérica.
`test_anbima_debentures.py` com `db261204.txt` e `data=date(2026,12,4)`: 10 títulos; `AALM12`: emissor `"AURA ALMAS MINERACAO S.A."`, `resgate_antecipado` True, `clausula_em_exercicio` False, vencimento `date(2030,10,2)`, `taxa == Taxa(indexador="DI_SPREAD", valor=Decimal("0.00889"))`, `pct_par == Decimal("1.013713")`, `duration_du == Decimal("489.68")`, `pct_reune == Decimal("0.45")`; `ACOV15.pct_reune is None`; `RADL14`: `DI_PCT` `1.03502`, as duas cláusulas True; `BHIAA0`: `taxa.valor`, `pu`, `pct_par` None (`--` e `N/D`); `CVRDA6`: `IGPM`, valor None; `AEGPA0`: `PRE` `0.170901`; `LIGHD3`: `IPCA` `0.166828`, `pct_par` `0.463604`. Texto sem a linha `Código@` → `ValueError("arquivo da ANBIMA sem cabeçalho")`.
`test_snd.py` com `snd.txt`: 11 códigos; `NTEN11`, `RUMOA4`, `AEGPA0` True; `AALM12` False; sem a linha `Codigo do Ativo` → `ValueError`.
- [ ] **Step 2:** `cd backend && uv run pytest tests/domain/test_radar_taxa.py tests/data/test_anbima_debentures.py tests/data/test_snd.py -q` → falham.
- [ ] **Step 3: implementar.** `parse_taxa`: maiúsculas, sem acentos, sem `A.A.`/`A.A`; número com vírgula = decimal com vírgula, senão ponto; ordem: `IGP` → IGPM; `IPCA` → IPCA; `CDI`/`DI` com `+` → DI_SPREAD com o número depois do `+`, mas se houver percentual do CDI diferente de 100 → OUTRO; `% (DO) CDI|DI` → DI_PCT; `PRE`/`PREFIXADO`/só número com `%` → PRE; resto → OUTRO com valor None. ANBIMA: `@`, cabeçalho na linha que começa com `Código@`, `--`/`N/D`/vazio → None; colunas em % divididas por 100 (Taxa Indicativa, compra, venda, desvio, intervalo, `% PU Par`, `% Reune`); PU e Duration sem divisão. SND: tab, cabeçalho na linha que começa com `Codigo do Ativo`, coluna `Deb. Incent. (Lei 12.431)` `S`/`N`, códigos com `strip()`.
- [ ] **Step 4:** mesmos testes → passam; `uv run pytest -q` inteiro passa.
- [ ] **Step 5:** commit `feat(radar): parsers da taxa, do arquivo diário da ANBIMA e do SND`.

### Task 2: Informes mensais e ofertas da CVM

**Files:**
- Create: `backend/app/data/cvm.py`
- Modify: `backend/app/domain/radar_models.py`
- Test: `backend/tests/data/test_cvm.py`

**Interfaces:**
- Consumes: `parse_taxa`, `Taxa` (Task 1).
- Produces (`radar_models.py`): `Publico = Literal["GERAL", "QUALIFICADO", "PROFISSIONAL"]`; `class SaudeCvm(BaseModel)`: `nao_pagos`, `a_vencer`, `pre_pagamentos: Decimal | None` (R$), `garantias_pct: Decimal | None` (fração, `Percentual_Garantias_Exceto_Coobrigacao`), `maior_devedor_pct: Decimal | None` (CRA `Maior_Devedor`; CRI None), `concentracao: str | None` (CRI `Concentracao`; CRA None), `duration: str | None` (texto); `class CertificadoCvm(BaseModel)`: `codigo` (`Codigo_CETIP`), `tipo: Literal["CRA", "CRI"]`, `isin`, `id_certificado`, `cnpj_emissora: str`, `data_referencia: date`, `versao: int`, `vencimento: date | None`, `situacao: Literal["ADIMPLENTE", "EM_ATRASO"] | None`, `taxa_texto: str`, `taxa: Taxa`, `publico: Publico | None`, `classe: Literal["SENIOR", "MEZANINO", "SUBORDINADA"] | None`, `rating: str | None`, `securitizadora`, `agencia_rating`, `lastro`, `segmento`, `nome_emissao: str | None`, `saude: SaudeCvm | None`; `class OfertaCvm(BaseModel)`: `processo: str`, `tipo: Literal["DEB", "CRA", "CRI"]`, `emissor: str`, `data_registro: date`, `status: str`, `publico: Publico | None`, `valor_total: Decimal | None`, `incentivada: bool | None`, `devedores: str` (até 300 caracteres).
- `cvm.parse_informe(raw_zip: bytes, tipo: Literal["CRA", "CRI"], meses: int | None = None) -> list[CertificadoCvm]` — `meses` = quantos meses mais recentes do arquivo manter (None = todos).
- `cvm.parse_ofertas(raw_zip: bytes, desde: date | None = None) -> list[OfertaCvm]`

- [ ] **Step 1: testes que falham** (`test_cvm.py`, fixtures da pasta `radar`):
  - CRA: 11 itens (o `CRA019003V2` aparece 2 vezes por mês com ISIN diferentes → fica 1 por mês: maior `Versao`, empate = primeira linha); `CRA022009Q2` setembro `ADIMPLENTE`, outubro `EM_ATRASO`; `CRA021003KP` outubro `rating == "AA-"`, `publico == "GERAL"`, `taxa.valor == Decimal("0.063104")`; `CRA0210054D` outubro `versao == 2`, `classe == "SUBORDINADA"`, `publico == "PROFISSIONAL"`; `saude.maior_devedor_pct` de algum CRA é Decimal entre 0 e 1; `securitizadora` vem do `geral`.
  - CRI: 11 itens; `21I0277499` setembro `versao == 3` adimplente, outubro em atraso; `10B0025005.taxa.indexador == "IGPM"`; `saude.concentracao in {"Concentrado", "Pulverizado"}` quando há linha em `creditos`.
  - `parse_informe(..., meses=1)` só devolve `data_referencia == date(2026,10,1)`.
  - Ofertas: 8 (FIDC fora); `SRE/0302/2026` `incentivada is True`, `SRE/0003/2023` False, as demais None; `publico` de `SRE/3894/2026` `"QUALIFICADO"`; `parse_ofertas(raw, desde=date(2026,12,1))` só as de dezembro.
- [ ] **Step 2:** `uv run pytest tests/data/test_cvm.py -q` → falham.
- [ ] **Step 3: implementar.** `csv.field_size_limit(sys.maxsize)` (há campos > 128 KB). Arquivos no zip por sufixo: `_classe_`, `_geral_`, `_direitos_creditorios_` (CRA) ou `_creditos_` (CRI). Junção geral/saúde por (`CNPJ_Emissora`, `Codigo_Identificacao_Certificado`, `Data_Referencia`) com maior `Versao`. Valores em R$ e frações com ponto; `Taxa_Juros` via `parse_taxa`. Mapas: `Público em geral`/`Público Geral`→GERAL, `Qualificados`/`Qualificado`→QUALIFICADO, `Profissionais`/`Profissional`→PROFISSIONAL; `Sênior`/`Mezanino`/`Subordinada`; `Adimplente`/`Em atraso`. Ofertas: só `Valor_Mobiliario` exatamente `Debêntures`, `Certificados de Recebíveis Imobiliários`, `Certificados de Recebíveis do Agronegócio`.
- [ ] **Step 4:** testes passam; suíte inteira passa.
- [ ] **Step 5:** commit `feat(radar): parsers dos informes mensais e das ofertas da CVM`.

### Task 3: Armazenamento das fotos e do histórico

**Files:**
- Create: `backend/app/data/radar_repo.py`
- Modify: `backend/app/data/db.py` (schema)
- Test: `backend/tests/data/test_radar_repo.py`

**Interfaces (Produces):**
- Tabelas: `radar_snapshots(fonte TEXT, data_ref TEXT, payload BLOB NOT NULL, criado_em TEXT NOT NULL, PRIMARY KEY(fonte, data_ref))` com payload = `zlib.compress(json)`; `radar_historico(fonte TEXT, codigo TEXT, data_ref TEXT, taxa TEXT, pct_par TEXT, PRIMARY KEY(fonte, codigo, data_ref))`; `radar_status(fonte TEXT PRIMARY KEY, sha256 TEXT, ok_em TEXT, erro TEXT, falhou_em TEXT)`.
- `class StatusFonte(BaseModel): fonte: str; ok_em: datetime | None; erro: str | None; falhou_em: datetime | None; sha256: str | None` (em `radar_models.py`); `class PontoHistorico(BaseModel): data: date; taxa: Decimal | None; pct_par: Decimal | None`.
- `class RadarRepository(conn)`: `save_snapshot(fonte: str, data_ref: date, payload: Any, criado_em: datetime) -> None` (upsert) · `load_snapshot(fonte: str, data_ref: date) -> Any | None` · `dates(fonte: str, limit: int, ate: date | None = None) -> list[date]` (decrescente, `data_ref <= ate`) · `has_snapshot(fonte: str, data_ref: date) -> bool` · `keep_latest(fonte: str, n: int) -> None` · `save_historico(fonte: str, data_ref: date, pontos: list[tuple[str, Decimal | None, Decimal | None]]) -> None` (upsert) · `historico(codigo: str, fonte: str) -> list[PontoHistorico]` (crescente) · `load_status(fonte) -> StatusFonte | None` · `list_status() -> list[StatusFonte]` · `save_ok(fonte: str, sha256: str | None, em: datetime) -> None` (limpa erro) · `save_error(fonte: str, erro: str, em: datetime) -> None` (mantém `ok_em` e `sha256`).

- [ ] **Step 1: testes que falham:** ida e volta de payload com Decimal serializado (`to_jsonable_python`) e upsert sem duplicar; `dates(..., limit=2, ate=...)` ordenado e filtrado; `keep_latest("snd", 1)` apaga as mais antigas só daquela fonte; histórico upsert e ordem crescente; `save_error` depois de `save_ok` preserva `ok_em`/`sha256`; `save_ok` limpa o erro; banco antigo (sem as tabelas) ganha as tabelas ao conectar.
- [ ] **Step 2:** `uv run pytest tests/data/test_radar_repo.py -q` → falham.
- [ ] **Step 3: implementar** seguindo o estilo de `MarketCacheRepository` em `app/data/repositories.py` (commit a cada escrita).
- [ ] **Step 4:** passam; suíte inteira passa.
- [ ] **Step 5:** commit `feat(radar): armazenamento das fotos, do histórico e do status das fontes`.

### Task 4: Serviço de atualização das fontes

**Files:**
- Create: `backend/app/data/radar.py`
- Modify: `backend/app/deps.py` (container), `backend/app/domain/radar_models.py`
- Test: `backend/tests/data/test_radar_service.py`

**Interfaces:**
- Consumes: parsers (Tasks 1–2), `RadarRepository` (Task 3), `BusinessCalendar.add_business_days/is_business_day` (`app/domain/calendar.py`), `describe_error` (`app/data/market.py`).
- Produces:
  - `class FonteNaoEncontrada(Exception)` (404).
  - `class RadarFetchers(Protocol): def download(self, url: str) -> bytes: ...`; `HttpRadarFetchers(client: httpx.Client)` (timeout 120 s, `follow_redirects=True`, User-Agent da seção Global Constraints, 404 → `FonteNaoEncontrada`); `FixtureRadarFetchers(dir: Path)` (serve o arquivo cujo nome é o último segmento do caminho da URL, sem query; `caracteristicas_e.asp` → `snd.txt`; inexistente → `FonteNaoEncontrada`).
  - `class EntradaRadar(BaseModel)` (em `radar_models.py`): `anbima`, `anbima_anterior`, `anbima_5du: ArquivoAnbima | None`; `incentivadas: dict[str, bool] | None`; `cvm: list[CertificadoCvm]` (3 meses mais recentes de cada tipo); `ofertas: list[OfertaCvm]`; `precos: Any = None`; `precos_anterior: Any = None` (a Task 10 troca para `ArquivoPrecos | None` e os preenche; até lá ficam None).
  - `class RadarService(repo, fetchers: RadarFetchers, cal: BusinessCalendar, now: Callable[[], datetime], lock: threading.RLock)`: `refresh(hoje: date, force: bool = False) -> list[StatusFonte]`; `carregar_entrada(hoje: date) -> EntradaRadar`; `historico(codigo: str) -> list[PontoHistorico]`.
  - `Container` ganha `radar: RadarService` e `radar_today_fn: Callable[[], date]` (env `LIQUIDO_RADAR_HOJE=AAAA-MM-DD` fixa a data, para o e2e); fixtures por env `LIQUIDO_RADAR_FIXTURES` (como `LIQUIDO_MARKET_FIXTURES`).
- Regras de `refresh`:
  - `anbima_deb`: para cada um dos 5 dias úteis até `hoje` (inclusive se útil) sem foto: baixar; `FonteNaoEncontrada` → pular sem erro; gravar foto (`ArquivoAnbima`) e histórico (`codigo`, `taxa.valor`, `pct_par`). Erro de rede/parse → `save_error`, sem apagar o que já existe.
  - `snd`, `cvm_cra`, `cvm_cri`, `cvm_ofertas`: pular se `ok_em` < 20 h e não `force`. Baixar; se `sha256` igual ao gravado → só `save_ok`. Senão: SND → foto `data_ref=hoje`, `keep_latest(1)`; CVM → `parse_informe(meses=3)` e uma foto por `data_referencia` (lista do mês); se o zip do ano de `hoje` der 404 **ou** tiver menos de 2 meses, baixar também o do ano anterior; ofertas → `parse_ofertas(desde=hoje - 365 dias)`, foto `data_ref=hoje`, `keep_latest(1)`.
  - Rede fora do `lock`; todo acesso ao repo dentro dele. Um `refresh` por vez (lock próprio, não bloqueante: segunda chamada concorrente espera a primeira e retorna o status).
- `carregar_entrada`: `anbima` = foto mais recente; `anbima_anterior` = a anterior a ela; `anbima_5du` = a mais recente com `data_ref <= add_business_days(anbima.data, -5)`; `cvm` = 3 meses mais recentes de `cvm_cra` e de `cvm_cri`; `incentivadas` e `ofertas` = última foto (ou None / []).

- [ ] **Step 1: testes que falham** (`FixtureRadarFetchers` sobre `tests/fixtures/radar`, banco temporário, `hoje=date(2026,12,4)`):
  - primeira chamada grava `anbima_deb` de 03/12 e 04/12; 01/12, 02/12 e 30/11 dão `FonteNaoEncontrada` e **não** viram erro; status `anbima_deb` sem erro.
  - segunda chamada com `force=True`: nenhum download de ANBIMA já gravado (fetcher espião conta URLs); CVM com mesmo sha256 não regrava foto (conferir `criado_em` inalterado).
  - `cvm_cra`: fotos de 2026-09-01 e 2026-10-01; virada de ano: com `hoje=date(2027,1,10)`, o fetcher espião recebe a URL do zip 2027 (404) e depois a do 2026.
  - erro de transporte num fetcher → `StatusFonte.erro == "Sem conexão com a fonte"` e foto anterior preservada.
  - `carregar_entrada(date(2026,12,4))`: `anbima.data == date(2026,12,4)`, `anbima_anterior.data == date(2026,12,3)`, `anbima_5du is None`, `incentivadas["NTEN11"] is True`, `len(ofertas) == 7` (a de 2023 fica fora do filtro de 365 dias).
- [ ] **Step 2:** `uv run pytest tests/data/test_radar_service.py -q` → falham.
- [ ] **Step 3: implementar** `app/data/radar.py` e a montagem no `build_container` (mesmo padrão de `MarketService`/`LockedMarketCache`).
- [ ] **Step 4:** passam; suíte inteira passa.
- [ ] **Step 5:** commit `feat(radar): serviço que baixa e guarda as fontes do radar`.

### Task 5: Linhas do radar — prêmio, IR, alertas e ordem

**Files:**
- Create: `backend/app/domain/radar.py`
- Modify: `backend/app/domain/settings.py`, `backend/app/domain/radar_models.py`
- Test: `backend/tests/domain/test_radar.py`

**Interfaces:**
- Consumes: modelos das Tasks 1–2 e 4; `TesouroQuote` (`app/data/tesouro.py`); `Settings.spread_cdi_selic`.
- Produces:
  - `Settings` ganha (com validação: frações entre 0 e 1, inteiros ≥ 1): `radar_limite_pct_par = D("0.90")`, `radar_limite_desvio = D("0.005")`, `radar_limite_mudanca_taxa = D("0.005")`, `radar_limite_queda_preco = D("0.05")`, `radar_dias_uteis_anbima_antigo = 3`, `radar_dias_precos_antigo = 7`, `radar_dias_cvm_antigo = 75`, `radar_dias_ofertas = 30`, `radar_prazo_maximo_anos = 10` (inteiro ≥ 1).
  - `class ReferenciaMercado(BaseModel): tesouro: list[TesouroQuote]; selic_meta: Decimal | None`.
  - `Alerta = Literal["EM_ATRASO", "SO_QUALIFICADOS", "SO_PROFISSIONAIS", "SUBORDINADA", "MEZANINO", "PRECO_ABAIXO_PAR", "CLAUSULA_EM_EXERCICIO", "POUCO_NEGOCIADO", "TAXA_INCERTA", "SEM_PRECO", "DADO_ANTIGO", "TAXA_NAO_INTERPRETADA"]`; `Rotulo = Literal["RESGATE_ANTECIPADO"]`.
  - `class TituloRadar(BaseModel)`: `codigo`, `tipo: Literal["DEB", "CRA", "CRI"]`, `emissor`, `vencimento: date | None`, `taxa_texto: str`, `indexador: Indexador`, `taxa: Decimal | None`, `taxa_origem: Literal["INDICATIVA", "EMISSAO"] | None`, `data_taxa: date | None`, `premio: Decimal | None`, `pct_par: Decimal | None`, `ir: Literal["ISENTO", "TRIBUTADO", "VERIFICAR"]`, `alertas: list[Alerta]`, `rotulos: list[Rotulo]`, `mudanca: Literal["NOVO", "SUBIU", "CAIU"] | None = None`, `publico: Publico | None`, `em_atraso: bool`, `com_preco: bool`.
  - `premio(taxa: Taxa, vencimento: date | None, ref: ReferenciaMercado, settings: Settings) -> Decimal | None`
  - `certificados_vigentes(cvm: list[CertificadoCvm], hoje: date, ate_mes: date) -> list[CertificadoCvm]` — por código, a linha mais recente com `data_referencia <= ate_mes`; entra se essa data `>= ate_mes` menos 1 mês e `vencimento` é None ou `>= hoje`.
  - `montar_titulos(entrada: EntradaRadar, ref: ReferenciaMercado, settings: Settings, hoje: date, cal: BusinessCalendar) -> list[TituloRadar]` (já ordenado).
- Regras (spec 5.2–5.5):
  - Prêmio: IPCA → menos `taxa_compra` do Tesouro de tipo `Tesouro IPCA+` ou `Tesouro IPCA+ com Juros Semestrais`; PRE → `Tesouro Prefixado` ou `Tesouro Prefixado com Juros Semestrais`; só cotações com `taxa_compra > 0`; vencimento mais próximo, empate = o mais cedo. DI_SPREAD → a própria taxa. DI_PCT → `(taxa − 1) × (selic_meta − spread_cdi_selic)`. IGPM/OUTRO/sem taxa/sem vencimento/sem referência → None.
  - Debêntures: taxa = indicativa (`INDICATIVA`, `data_taxa` = data do arquivo; se valor None, `taxa_origem` None); IR pelo `incentivadas` (None → VERIFICAR; código ausente → VERIFICAR); alertas `PRECO_ABAIXO_PAR` (`pct_par < radar_limite_pct_par`), `CLAUSULA_EM_EXERCICIO`, `POUCO_NEGOCIADO` (`pct_reune` None), `TAXA_INCERTA` (`desvio_padrao > radar_limite_desvio`), `DADO_ANTIGO` (dias úteis entre `data_taxa` e `hoje` > limite); rótulo `RESGATE_ANTECIPADO` quando `resgate_antecipado`.
  - CRA/CRI: `certificados_vigentes(entrada.cvm, hoje, mês mais recente)`; taxa = a de emissão (`EMISSAO`, `data_taxa` = `data_referencia`) enquanto não houver preço (Task 10); IR `ISENTO`; alertas `EM_ATRASO`, `SO_QUALIFICADOS`/`SO_PROFISSIONAIS`, `SUBORDINADA`/`MEZANINO`, `SEM_PRECO`, `DADO_ANTIGO` (dias corridos desde `data_referencia` > `radar_dias_cvm_antigo`).
  - Ambos: `TAXA_NAO_INTERPRETADA` quando indexador IGPM ou OUTRO. `com_preco` = `taxa_origem == "INDICATIVA"` e `taxa` não None.
  - Ordem: `com_preco` primeiro; dentro de cada grupo prêmio decrescente, None por último, desempate por `codigo`.

- [ ] **Step 1: testes que falham** (`test_radar.py`, entrada montada com os parsers sobre as fixtures; `ref` com `tesouro=[Tesouro IPCA+ 2029-05-15 0.0750, Tesouro IPCA+ com Juros Semestrais 2030-08-15 0.0740, Tesouro IPCA+ 2035-05-15 0.0700, Tesouro Prefixado 2029-01-01 0.1350, Tesouro IPCA+ 2045-05-15 taxa_compra 0]`, `selic_meta=D("0.1375")`; `hoje=date(2026,12,6)`):
  - `NTEN11.premio == D("0.119299") - D("0.0740")`, `ir == "ISENTO"`, `alertas == []`, sem rótulo;
  - `KLBNA2.premio == (D("1.031786") - 1) * D("0.1365")`; `AALM12.premio == D("0.00889")`, rótulo `RESGATE_ANTECIPADO`, `ir == "TRIBUTADO"`;
  - `AEGPA0.premio == D("0.170901") - D("0.1350")`; `LIGHD3` tem `PRECO_ABAIXO_PAR` e `CLAUSULA_EM_EXERCICIO`; `ACOV15` tem `POUCO_NEGOCIADO`; `CVRDA6` tem `TAXA_NAO_INTERPRETADA`, prêmio None, `com_preco` False;
  - CRA/CRI vigentes: exatamente `{CRA019003V2, CRA021003KP, CRA022009Q2, CRA020003PP, 21H1078699, 21I0277499, 24K1883726}` (fora: vencidos `CRA021002N3`, `CRA0210054D`, `10B0025005`, `11H0027010`, `20K0659367`); `CRA022009Q2` tem `EM_ATRASO` e `SO_PROFISSIONAIS`; `CRA021003KP` `taxa_origem == "EMISSAO"`, `SEM_PRECO`, `ir == "ISENTO"`, `com_preco` False;
  - ordem: todas as debêntures com preço antes de qualquer `com_preco` False; dentro do grupo, prêmio decrescente;
  - `ReferenciaMercado(tesouro=[], selic_meta=None)` → prêmios de IPCA/PRE/DI_PCT None, DI_SPREAD continua;
  - `incentivadas=None` → todas as debêntures `VERIFICAR`;
  - `DADO_ANTIGO` em debênture com `hoje=date(2026,12,10)` (4 dias úteis depois de 04/12), ausente com `hoje=date(2026,12,9)`;
  - `Settings(radar_limite_pct_par=D("1.5"))` → erro de validação.
- [ ] **Step 2:** `uv run pytest tests/domain/test_radar.py -q` → falham.
- [ ] **Step 3: implementar.**
- [ ] **Step 4:** passam; suíte inteira passa (o teste de configurações existente pode precisar dos campos novos no golden; ajustar só o esperado).
- [ ] **Step 5:** commit `feat(radar): linhas do radar com prêmio, IR, alertas e ordem`.

### Task 6: O que mudou

**Files:**
- Modify: `backend/app/domain/radar.py`, `backend/app/domain/radar_models.py`
- Test: `backend/tests/domain/test_radar_mudancas.py`

**Interfaces:**
- Consumes: Task 5.
- Produces:
  - `class MudancaTaxa(BaseModel): codigo: str; janela: Literal["ANTERIOR", "5DU"]; de: Decimal; para: Decimal`; `class MudancaPreco` (mesmos campos, sobre `pct_par`); `class ItemSaiu(BaseModel): codigo: str; tipo: Literal["DEB", "CRA", "CRI"]; emissor: str`; `class Mudancas(BaseModel): novos: list[str]; sairam: list[ItemSaiu]; taxa_mudou: list[MudancaTaxa]; preco_caiu: list[MudancaPreco]; entraram_em_atraso: list[str]; ofertas_recentes: list[OfertaCvm]`.
  - `calcular_mudancas(entrada: EntradaRadar, settings: Settings, hoje: date) -> Mudancas`
  - `class RadarView(BaseModel): data_anbima: date | None; data_cvm: date | None; data_precos: date | None; titulos: list[TituloRadar]; mudancas: Mudancas; fontes: list[StatusFonte] = []`
  - `montar_radar(entrada, ref, settings, hoje, cal) -> RadarView` — aplica `mudanca` em cada título: `NOVO` se em `novos`; senão `SUBIU`/`CAIU` pela `MudancaTaxa` de janela `ANTERIOR`.
  - `RadarView` ganha `vence_ate: date` (o limite aplicado).
  - `data_limite(hoje: date, anos: int) -> date` — mesmo dia e mês, `anos` depois; 29/02 vira 28/02.
- Prazo máximo (pedido do usuário, 2026-12-06): `montar_radar` tira de `titulos` todo título com `vencimento` None (perpétuo ou desconhecido) ou `> data_limite(hoje, settings.radar_prazo_maximo_anos)`; vencimento igual ao limite fica. As mudanças (`novos`, `sairam`, `taxa_mudou`, `preco_caiu`, `entraram_em_atraso`) só citam títulos dentro do limite; as ofertas não são filtradas (não têm vencimento). `montar_titulos` continua sem filtro (o detalhe usa ela).
- Regras: debêntures comparam `anbima` com `anbima_anterior` (janela ANTERIOR) e com `anbima_5du` (5DU); CRA/CRI comparam `certificados_vigentes` no mês mais recente com os vigentes no mês anterior (mesmo `hoje`): novos, saíram, `ADIMPLENTE → EM_ATRASO`. Taxa mudou se `|para − de| > radar_limite_mudanca_taxa` (ambas não None). Preço caiu se `(de − para) / de > radar_limite_queda_preco`. Sem foto anterior daquela fonte → nada daquela fonte. Ofertas: `data_registro >= hoje − radar_dias_ofertas` dias, mais recentes primeiro.

- [ ] **Step 1: testes que falham:**
  - fixtures 03/12 → 04/12: `novos` contém `RUMOA4`; `sairam` contém `ItemSaiu(codigo="IEAS11", tipo="DEB", ...)`; nenhuma `taxa_mudou` (variações reais < 0,5 p.p.); `RUMOA4.mudanca == "NOVO"`.
  - entrada sintética: `NTEN11` 0.1193 → 0.1260 dá `MudancaTaxa(janela="ANTERIOR")` e `mudanca == "SUBIU"`; 0.1193 → 0.1240 não dá (0,47 p.p.); `pct_par` 0.98 → 0.92 dá `preco_caiu`; 0.98 → 0.94 não.
  - CVM: `entraram_em_atraso == ["CRA022009Q2", "21I0277499"]` (em qualquer ordem); `CRA020003PP` (só setembro) **não** está em `sairam`; nenhum CRA/CRI em `novos` (todos já estavam em setembro).
  - primeira execução: `anbima_anterior=None` e CVM com um único mês → listas vazias e nenhum título com `mudanca`.
  - ofertas com `hoje=date(2026,12,6)` e 30 dias: 6 (as de 03/12, 02/12 e 19/11; fora a de março).
  - prazo, fixtures de 04/12 com `hoje=date(2026,12,4)`: `vence_ate == date(2036,12,4)`; fora de `titulos`: `BHIAA0` (2050), `LIGHD3` (13/11/2037), `CVRDA6` (2100); dentro: `NTEN11`, `21I0277499` (2033). Com `radar_prazo_maximo_anos=30`: `BHIAA0` dentro, `CVRDA6` fora. `data_limite(date(2028,2,29), 10) == date(2038,2,28)`. Título com vencimento exatamente no limite fica. Um título acima do limite que mudou de taxa não aparece em `taxa_mudou`.
- [ ] **Step 2:** `uv run pytest tests/domain/test_radar_mudancas.py -q` → falham.
- [ ] **Step 3: implementar.**
- [ ] **Step 4:** passam; suíte inteira passa.
- [ ] **Step 5:** commit `feat(radar): o que mudou entre as fotos`.

### Task 7: API e atualização agendada

**Files:**
- Create: `backend/app/api/radar.py`, `deploy/liquido-radar.service`, `deploy/liquido-radar.timer`
- Modify: `backend/app/main.py` (router + `GZipMiddleware(minimum_size=1000)`), `backend/app/data/market.py` (`MarketService.cached_snapshot() -> MarketSnapshot`: lê o cache sem buscar), `deploy/install.sh`, `deploy/update.sh` se ele reinstala unidades
- Test: `backend/tests/api/test_radar_api.py`, `backend/tests/data/test_market_service.py`

**Interfaces:**
- Consumes: Tasks 4–6.
- Produces:
  - `GET /api/radar` → `RadarView` com `fontes = repo.list_status()`; usa `cached_snapshot()` (abrir a página **não** baixa nada, nem Tesouro).
  - `GET /api/radar/titulos/{codigo}` → `TituloDetalhe(BaseModel): titulo: TituloRadar; anbima: DebentureAnbima | None; cvm: CertificadoCvm | None; historico: list[PontoHistorico]`; 404 `{"detail": "Título não encontrado"}`.
  - `POST /api/radar/atualizar` → roda `refresh(hoje, force=True)` e devolve `RadarView`.
  - Timer: `liquido-radar.service` `Type=oneshot`, `ExecStart=/usr/bin/curl -fsS --max-time 900 -o /dev/null -X POST http://{HOST}:{PORT}/api/radar/atualizar`; `liquido-radar.timer` `OnCalendar=*-*-* 08,23:00:00`, `Persistent=true`, `WantedBy=timers.target`. `install.sh` instala as duas com os mesmos `{HOST}`/`{PORT}` do `liquido.service` e habilita o timer.

- [ ] **Step 1: testes que falham:** com app de teste (`LIQUIDO_RADAR_FIXTURES`, `LIQUIDO_RADAR_HOJE=2026-12-04`): `GET /api/radar` antes de atualizar → 200, `titulos == []`, sem chamada a fetcher; `POST /api/radar/atualizar` → 200, contém `NTEN11` com `"taxa": "0.119299"` (string); `GET /api/radar/titulos/NTEN11` → `anbima` preenchido, `historico` com 2 pontos; `GET /api/radar/titulos/BHIAA0` → 200 mesmo fora do prazo máximo (o detalhe não filtra); `GET /api/radar/titulos/XXX` → 404 com a mensagem; resposta grande vem com `content-encoding: gzip` quando pedido; `cached_snapshot()` com cache vazio devolve snapshot vazio sem chamar fetchers.
- [ ] **Step 2:** `uv run pytest tests/api/test_radar_api.py tests/data/test_market_service.py -q` → falham.
- [ ] **Step 3: implementar** API (padrão de `app/api/market.py`), unidades e `install.sh`.
- [ ] **Step 4:** passam; suíte inteira passa; `bash -n deploy/install.sh`.
- [ ] **Step 5:** commit `feat(radar): API do radar e atualização às 8h e às 23h`.

### Task 8: Página Radar — lista, filtros e o que mudou

**Files:**
- Create: `frontend/src/pages/Radar.tsx`, `frontend/src/pages/Radar.test.tsx`, `frontend/src/lib/radar.ts`, `frontend/src/lib/radar.test.ts`
- Modify: `frontend/src/api/types.ts`, `frontend/src/api/client.ts`, `frontend/src/App.tsx` (rota `/radar`), `frontend/src/components/Layout.tsx` (item `Radar` no `NAV`, depois de `Mercado`), `frontend/src/components/Icons.tsx` (`IconRadar`)

**Interfaces:**
- Consumes: JSON das rotas da Task 7 (Decimal como string).
- Produces:
  - tipos TS espelhando `RadarView`, `TituloRadar`, `Mudancas`, `TituloDetalhe`; `api.radar()`, `api.radarTitulo(codigo)`, `api.atualizarRadar()`.
  - `lib/radar.ts`: `formatTaxa(t: TituloRadar): string` (`IPCA + 11,93%`, `DI + 0,89%`, `103,18% do DI`, `17,09% a.a.`; IGPM/OUTRO ou taxa nula → `taxa_texto`); `formatPremio(p: string | null): string` (`+4,51 p.p.`, `−0,20 p.p.`, `—`); `ALERTAS: Record<Alerta, { rotulo: string; explicacao: string }>` e `ROTULOS`; `filtrar(ts: TituloRadar[], f: FiltroRadar): TituloRadar[]` com `FiltroRadar = { tipos: ("DEB"|"CRA"|"CRI")[]; indexadores: Indexador[]; venceAte: string | null; soPossoComprar: boolean; esconderEmAtraso: boolean }` (`soPossoComprar` mantém `publico === "GERAL"` e debêntures).
- Comportamento: cabeçalho com as datas (`Debêntures de 04/12/2026 · CRA/CRI: CVM out/2026`), a linha `Vencendo até 04/12/2036 (10 anos) · mude em Configurações` (link para `/configuracoes`) e aviso de fonte com erro; botão `Atualizar agora`; painel `O que mudou` (recolhível) com novos, saíram, taxa ↑/↓, preço caiu, entraram em atraso e ofertas novas (emissor, tipo, público, valor em R$); dois grupos `Com preço de mercado` e `Sem preço de mercado (taxa de emissão)`; tabela no desktop, cartões no celular; 100 linhas por grupo com `Mostrar mais`; alertas como etiquetas com a explicação no `title`/toque; selo `novo`/`taxa ↑`/`taxa ↓`; linha leva a `/radar/:codigo` (Task 9). Lista vazia: `Ainda não há dados. Toque em Atualizar agora.`

- [ ] **Step 1: testes que falham:** `radar.test.ts` (formatos acima com os exemplos; `filtrar` por tipo, indexador, `venceAte`, `soPossoComprar`, `esconderEmAtraso`); `Radar.test.tsx` com `fetch` simulado: mostra os dois grupos na ordem recebida, a data do cabeçalho, o painel com `RUMOA4` em novos, as etiquetas `Em atraso` e `Só profissionais`, o estado vazio, e `Atualizar agora` chama `POST /api/radar/atualizar`.
- [ ] **Step 2:** `cd frontend && npm test` → falham os novos.
- [ ] **Step 3: implementar** reutilizando `lib/format.ts`/`percent.ts`, `SectionHeader`, `AlertBadge` e o visual do `Mercado.tsx`.
- [ ] **Step 4:** `npm test && npm run build` passam.
- [ ] **Step 5:** commit `feat(radar): página do radar com filtros e o que mudou`.

#### Checkpoint A — o usuário vê o Radar (antes da Task 9)

O orquestrador sobe o ambiente de desenvolvimento e pede ao usuário que abra a página; só segue para a Task 9 com o retorno dele.
- Com fixtures: `cd backend && LIQUIDO_RADAR_FIXTURES=tests/fixtures/radar LIQUIDO_RADAR_HOJE=2026-12-04 uv run uvicorn app.main:app --port 8000` e `cd frontend && npm run dev`; abrir `http://localhost:5173/radar` no Windows (o WSL repassa o `localhost`) e tocar `Atualizar agora`.
- Com dados reais: o mesmo, sem as duas variáveis e com um banco à parte (`LIQUIDO_DB` apontando para um arquivo no scratchpad, para não misturar com o banco do usuário); `Atualizar agora` baixa ANBIMA, SND e CVM (fontes gratuitas).
- O que conferir com o usuário: a lista abre, os textos fazem sentido para um iniciante, os alertas se explicam, nada passa de 10 anos.

### Task 9: Detalhe do título, configurações e e2e

**Files:**
- Create: `frontend/src/pages/RadarTitulo.tsx`, `frontend/src/pages/RadarTitulo.test.tsx`, `frontend/e2e/radar.spec.ts`
- Modify: `frontend/src/App.tsx` (rota `/radar/:codigo`), `frontend/src/pages/Configuracoes.tsx` e `frontend/src/lib/settingsForm.ts` (seção `Radar`), `frontend/playwright.config.ts` (env `LIQUIDO_RADAR_FIXTURES` = `backend/tests/fixtures/radar`, `LIQUIDO_RADAR_HOJE=2026-12-04`)

**Interfaces:**
- Consumes: `api.radarTitulo` (Task 8), `TituloDetalhe` (Task 7).
- Produces: página de detalhe com: cabeçalho (código, emissor, tipo, taxa, prêmio, IR), alertas com explicação, campos da ANBIMA (taxa compra/venda, intervalo, desvio, PU, % do par, duration em dias úteis, % Reune, NTN-B de referência), dados da CVM (securitizadora, série, classe, público, rating e agência, lastro, segmento, situação) e saúde (não pagos e a vencer em R$, pré-pagamentos, garantias %, maior devedor % ou concentração, duration), gráfico simples da taxa no tempo (SVG, sem dependência nova) com 2+ pontos, e a data de cada dado. Configurações: nove campos `radar_*` (percentuais via `percentToFraction`, dias inteiros), com os rótulos `Preço abaixo do par (%)`, `Desvio padrão alto (p.p.)`, `Mudança de taxa (p.p.)`, `Queda de preço (%)`, `Debênture antiga após (dias úteis)`, `Preços de CRI/CRA antigos após (dias)`, `Informe da CVM antigo após (dias)`, `Ofertas novas dos últimos (dias)`, `Prazo máximo (anos)` (inteiro).

- [ ] **Step 1: testes que falham:** `RadarTitulo.test.tsx` (debênture sem CVM não mostra bloco CVM; CRA sem ANBIMA não mostra bloco ANBIMA; 404 mostra `Título não encontrado`); `Configuracoes.test.tsx` (salvar `90` em `Preço abaixo do par (%)` envia `"0.9"`); `e2e/radar.spec.ts`: abre `/radar`, vazio; `Atualizar agora`; aparece `NTEN11` no grupo com preço e **não** aparecem `BHIAA0` nem `LIGHD3`; abre o detalhe e vê `Norte Energia`/`NORTE ENERGIA S/A` e o gráfico; volta; no iPhone (`mobile.spec.ts` ganha um caso) a barra inferior com 6 itens não transborda e a lista vira cartões.
- [ ] **Step 2:** `npm test` → falham os novos.
- [ ] **Step 3: implementar.**
- [ ] **Step 4:** `npm test && npm run build && npx playwright test --trace off` passam.
- [ ] **Step 5:** commit `feat(radar): detalhe do título, limites nas configurações e e2e`.

### Task 10: Preços de CRI/CRA pelo arquivo exportado do ANBIMA Data

Formato real na spec 3.5. Fixture: `backend/tests/fixtures/radar/precos_cri_cra.csv` (25 linhas recortadas do arquivo do usuário, 03/12 e 04/12, Windows-1252, CRLF).

**Files:**
- Create: `backend/app/data/anbima_data_precos.py`
- Modify: `backend/app/domain/radar_models.py`, `backend/app/data/radar.py`, `backend/app/domain/radar.py`, `backend/app/api/radar.py`, `frontend/src/lib/radar.ts`, `frontend/src/pages/Radar.tsx`
- Test: `backend/tests/data/test_anbima_data_precos.py`, `backend/tests/data/test_radar_service.py`, `backend/tests/domain/test_radar.py`, `backend/tests/api/test_radar_api.py`, `frontend/src/lib/radar.test.ts`, `frontend/e2e/radar.spec.ts`

**Interfaces:**
- Consumes: `parse_taxa` e `Taxa` (Task 1); `RadarRepository` (Task 3); `RadarService`, `EntradaRadar` (Task 4); `montar_titulos`, `calcular_mudancas` (Tasks 5–6).
- Produces:
  - Em `radar_models.py`: `class PrecoCertificado(BaseModel)`: `codigo: str`, `tipo: Literal["CRA", "CRI"]`, `devedor: str | None` (de `Risco de Crédito`, sem espaços nas pontas; vazio → None), `securitizadora: str`, `vencimento: date | None` (ano 9999 → None), `indexador_texto: str` (o texto original; vazio → `""`), `taxa: Taxa` (indexador do texto do índice, valor = Taxa Indicativa), `taxa_compra`, `taxa_venda`, `desvio_padrao`, `pu`, `pct_par`, `duration_du`, `pct_reune: Decimal | None`, `referencia_ntnb: date | None`. `class ArquivoPrecos(BaseModel): data: date; titulos: list[PrecoCertificado]`.
  - `anbima_data_precos.parse_precos(conteudo: bytes) -> list[ArquivoPrecos]` — um por `Data de Referência`, crescente.
  - `RadarService.importar_precos(conteudo: bytes, hoje: date) -> ImportacaoPrecos`; `class ImportacaoPrecos(BaseModel): datas: list[date]; novas: list[date]; titulos: int` (títulos do dia mais recente).
  - `POST /api/radar/precos` (multipart, campo `arquivo`) → `ImportacaoPrecos`; arquivo inválido → 422 `{"detail": "<mensagem pt-BR>"}`; mais de 5 MB → 413 `{"detail": "Arquivo maior que 5 MB"}`.
- Regras do parser:
  - Decodificar: UTF-8 (tirando BOM) e, se falhar, Windows-1252. Aceitar `\r\n` e `\n`; ignorar linhas em branco.
  - Cabeçalho: comparar nomes sem acento, em minúsculas, com espaços colapsados e aparados. Obrigatórias: `data de referencia`, `codigo`, `vencimento`, `indice / correcao`, `taxa indicativa`, `pu`, `% pu par / % vne`. Faltando → `ValueError("Coluna obrigatória ausente no arquivo: <nome original>")`. As demais, se ausentes, ficam None. Sem linha de dados → `ValueError("O arquivo não tem nenhuma linha de preços")`.
  - Índice vazio → `Taxa(indexador="PRE", valor=...)`; senão `parse_taxa(texto)` e troca o valor pela Taxa Indicativa. Conversão do número para fração: `% do DI` e todos os outros = número / 100 (`101,0402` → `1.010402`; `4,4101` → `0.044101`; `-0,069` → `-0.00069`). Taxa Indicativa vazia → `valor=None`.
  - `% PU Par` / 100 (`54,15` → `0.5415`); `% Reune` sem o `%`, / 100; `Duration` em dias úteis, como está.
  - Código repetido no mesmo dia → `ValueError` nomeando o código e a data (não acontece no exemplo; se acontecer, queremos saber).
- Regras do serviço (`importar_precos`): para cada `ArquivoPrecos`, comparar o `sha256` do JSON canônico com o da foto `anbima_cri_cra` daquela data (guardado no payload); igual → pula; diferente ou nova → `save_snapshot` + `save_historico` (`codigo`, `taxa.valor`, `pct_par`) e entra em `novas`. Datas após `hoje` → `ValueError("O arquivo tem datas no futuro: dd/mm/aaaa")`. `save_ok("anbima_cri_cra", sha256 do arquivo, agora)`. O upload não chama nenhum fetcher. `carregar_entrada`: `precos` = foto mais recente, `precos_anterior` = a anterior a ela.
- Regras do radar (`montar_titulos`), para cada CRA/CRI do arquivo mais recente:
  - Com linha da CVM vigente: mantém os dados da CVM (público, classe, atraso) e acrescenta o preço. Sem linha da CVM: entra com `publico=None`, `em_atraso=False`, tipo pelo prefixo do código.
  - `emissor` = `devedor` do arquivo; se None, o da CVM; se nenhum, a securitizadora.
  - Com `taxa.valor`: `taxa_origem="INDICATIVA"`, `data_taxa` = data do arquivo, `com_preco=True`, sem `SEM_PRECO`. Sem `taxa.valor`: taxa de emissão (CVM, ou o texto do índice do arquivo via `parse_taxa`), `SEM_PRECO`; `pct_par` do arquivo é usado mesmo assim.
  - Alertas do arquivo, com os mesmos limites das debêntures: `PRECO_ABAIXO_PAR` (`pct_par < radar_limite_pct_par`), `TAXA_INCERTA` (`desvio_padrao > radar_limite_desvio`), `POUCO_NEGOCIADO` (`pct_reune` None). `DADO_ANTIGO` se dias corridos desde a data do arquivo > `radar_dias_precos_antigo`.
  - Títulos da CVM ausentes do arquivo continuam como antes (taxa de emissão, `SEM_PRECO`).
  - `calcular_mudancas`: CRA/CRI comparam `precos` com `precos_anterior` (novos, saíram, taxa, queda de `% PU Par`), como a ANBIMA. Primeiro envio: nada é novo nem saiu.
  - `RadarView.data_precos` = data do arquivo mais recente. `TituloDetalhe` ganha `preco: PrecoCertificado | None`; o histórico de CRA/CRI vem da fonte `anbima_cri_cra`.

- [ ] **Step 1: testes que falham.**
  - `test_anbima_data_precos.py` sobre a fixture: 2 arquivos, datas `[date(2026,12,3), date(2026,12,4)]`; 12 títulos em 04/12 e 13 em 03/12; e:

```python
p = {t.codigo: t for t in arquivos[1].titulos}  # 04/12
assert p["CRA024004H7"].taxa == Taxa(indexador="DI_PCT", valor=D("1.010402"))
assert p["CRA024009Q2"].taxa == Taxa(indexador="DI_SPREAD", valor=D("0.044101"))
assert p["23K0018401"].taxa_venda == D("-0.00069")
assert p["21H1078699"].taxa == Taxa(indexador="IPCA", valor=D("0.113503"))
assert p["21H1078699"].pct_par == D("0.9032") and p["21H1078699"].pct_reune == D("0.05")
assert p["21H1078699"].referencia_ntnb == date(2028, 8, 15) and p["21H1078699"].tipo == "CRI"
assert p["23F2455004"].taxa == Taxa(indexador="PRE", valor=D("0.169041"))
assert p["CRA019003V2"].taxa.valor is None and p["CRA019003V2"].pct_par == D("0.5415")
assert p["26H2945764"].vencimento is None and p["26H2945764"].pu is None
assert p["CRA0230073N"].devedor == "J. MACÉDO S.A." and p["25H0243071"].devedor is None
assert p["CRA024009Q2"].securitizadora.startswith("ECO SECURITIZADORA")
```
  - Mesmo conteúdo recodificado em UTF-8 com BOM e com `\n` → mesmo resultado. Sem a coluna `Taxa Indicativa` → `ValueError` cuja mensagem contém `"Taxa Indicativa"`. Só cabeçalho → a mensagem de arquivo vazio. Código duplicado no mesmo dia → `ValueError` com o código.
  - `test_radar_service.py`: `importar_precos(fixture, hoje=date(2026,12,6))` → `novas == [03/12, 04/12]`; segunda vez → `novas == []`, sem regravar (`criado_em` igual); `historico("21H1078699")` tem 2 pontos; datas no futuro → erro; nenhum fetcher chamado.
  - `test_radar.py`: com `precos` da fixture: `21H1078699` tem `taxa_origem == "INDICATIVA"`, `taxa == D("0.113503")`, `com_preco`, sem `SEM_PRECO`, e mantém os dados da CVM; `CRA019003V2` tem `SEM_PRECO` e `PRECO_ABAIXO_PAR`; `CRA024009Q2` (só no arquivo) entra como `CRA`, `ir == "ISENTO"`, `publico is None`, `PRECO_ABAIXO_PAR`; `22K0934880` tem `TAXA_INCERTA`; `CRA0230073N.emissor == "J. MACÉDO S.A."`; `CRA021003KP` continua `EMISSAO` e `SEM_PRECO`; `DADO_ANTIGO` em CRA/CRI com preço quando `hoje = date(2026,12,14)`.
  - `calcular_mudancas` com 04/12 contra 03/12: `CRA02300MOP` saiu; nenhum novo (24D3313888 só ganhou preço); sem `precos_anterior` nada é novo.
  - `test_radar_api.py`: `POST /api/radar/precos` com a fixture → 200, `datas == ["2026-12-03", "2026-12-04"]`; depois `GET /api/radar` tem `data_precos == "2026-12-04"` e `21H1078699` com `"taxa": "0.113503"`; arquivo sem coluna → 422 com a mensagem; 6 MB → 413.
- [ ] **Step 2:** `uv run pytest tests/data/test_anbima_data_precos.py tests/data/test_radar_service.py tests/domain/test_radar.py tests/api/test_radar_api.py -q` → falham.
- [ ] **Step 3: implementar** o parser, `importar_precos`, as regras no radar e a rota. Limite de 5 MB lido do corpo antes de parsear.
- [ ] **Step 4:** passam; suíte inteira passa.
- [ ] **Step 5: UI.** No Radar, botão `Enviar preços de CRI/CRA` (input de arquivo `.csv`); ao enviar, mostra `Preços de dd/mm/aaaa a dd/mm/aaaa importados (N dias novos)` ou a mensagem de erro do servidor; recarrega a lista. Ao lado da data dos dados: `Preços de CRI/CRA: dd/mm/aaaa`, ou `Preços de CRI/CRA: nenhum arquivo enviado`. Vitest para o texto de confirmação; e2e envia a fixture e vê `21H1078699` no grupo com preço. `npm test && npm run build && npx playwright test --trace off` passam.
- [ ] **Step 6:** commit `feat(radar): preços de CRI/CRA pelo arquivo exportado do ANBIMA Data`.

### Task 11: Publicar no servidor e conferir no PC e no iPhone

Ação do usuário no servidor; o orquestrador prepara e acompanha. Nada é publicado sem o OK dele.

- [ ] **Step 1:** suíte completa verde: `cd backend && uv run pytest -q`; `cd frontend && npm test && npm run build && npx playwright test --trace off`.
- [ ] **Step 2:** o usuário decide como o código chega ao servidor (merge de `claude/epic-einstein-30gtug` em `main` e push, ou outro caminho). O orquestrador não faz push sem pedido.
- [ ] **Step 3:** no servidor: `./deploy/install.sh` (não `update.sh`: só o `install.sh` instala o `liquido-radar.timer`; pode rodar de novo sem problemas). Conferir: `systemctl list-timers liquido-radar.timer` mostra a próxima execução às 8h ou 23h.
- [ ] **Step 4:** abrir `https://<maquina>.<rede>.ts.net/radar` no PC e no iPhone; tocar `Atualizar agora` uma vez (a primeira carga baixa os zips da CVM e pode levar um ou dois minutos); conferir o item `Radar` na barra inferior do iPhone e a data dos dados no cabeçalho.
- [ ] **Step 5:** enviar `precos-cri-cra.csv` pelo botão `Enviar preços de CRI/CRA` e conferir que CRA/CRI ganham `% do par` e taxa indicativa.
