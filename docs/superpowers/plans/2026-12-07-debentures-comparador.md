# Debêntures no Comparador — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Debênture vira tipo de produto comparável (manual e por print), com isenção conferida pelo código no SND/ANBIMA e IR cupom a cupom para produtos tributados com juros periódicos.

**Architecture:** O domínio ganha `ProductType.DEBENTURE` e dois campos por produto (`isento_ir`, `publico`). `BankProduct.simulate` troca o IR único por IR por cupom quando o produto é tributado e tem `juros_periodicos`. A importação lê selos do print, escolhe a taxa sabendo da isenção, e confere código no SND e na ANBIMA por um módulo puro alimentado pelo `RadarService`.

**Tech Stack:** Python 3.12+/FastAPI/pydantic/pytest (uv), React+TS+Vitest.

**Spec:** `docs/superpowers/specs/2026-12-07-debentures-comparador-design.md`

## Global Constraints

- Dinheiro e taxas em `Decimal`; nunca `float`. IR arredondado em centavos, `ROUND_HALF_EVEN` (via `_q` de `taxes.py`).
- Taxas como fração (`Decimal("0.1505")`). IR e IOF por dias corridos; acúmulo por dias úteis base 252.
- Na API, Decimal trafega como string. UI 100% pt-BR.
- Alíquotas e isenções vêm de `Settings` ou do produto; nenhuma constante nova espalhada.
- Testes sem rede: fixtures em `backend/tests/fixtures/radar/` (`snd.txt`, `db261203.txt`, `db261204.txt`).
- TDD; commits pequenos `tipo(escopo): descrição`, terminando com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Termos do domínio em português (`isento_ir`, `publico`, `selos`); código em inglês onde já é assim.
- Nunca chamar o Unsloth/Strata (regra 9 do `CLAUDE.md`).

## Review Focus

1. Debênture sem `isento_ir` vinda de banco antigo ou de formulário: a validação recusa com mensagem clara, não `KeyError`/500 — teste na Task 1.
2. Produto tributado com `juros_periodicos` e vencimento em menos de um período (nenhum cupom antes do vencimento): resultado idêntico ao cálculo de hoje — teste na Task 2.
3. Saída na data alvo antes do vencimento com liquidez diária (CDB semestral resgatável): só os cupons com data ≤ saída entram; o resto paga a alíquota da saída — teste na Task 2.
4. SND ou ANBIMA indisponíveis (rede fora, snapshot vazio): a importação segue pelas regras do print com nota, sem travar o item — teste na Task 4.
5. Debênture com selo "Isento IR" e coluna "Taxa Eq. do CDB": escolhe a taxa líquida, não cai em "taxa ambígua" — teste na Task 3.

---

### Task 1: Tipo DEBENTURE, isenção e público por produto

**Files:**
- Modify: `backend/app/domain/products/base.py` (`ProductType`, `_DEFAULT_COVERAGE`, `ProductData`)
- Modify: `backend/app/domain/products/factory.py`, `backend/app/domain/products/bank.py` (classe `Debenture`)
- Modify: `backend/app/domain/products/validation.py`
- Modify: `backend/app/domain/taxes.py` (`apply_taxes`)
- Test: `backend/tests/domain/products/test_validation.py`, `test_factory.py`, `test_bank.py`, `backend/tests/domain/test_taxes.py`

**Interfaces:**
- Produces: `ProductType.DEBENTURE = "DEBENTURE"`; `ProductData.isento_ir: bool | None = None`; `ProductData.publico: Literal["QUALIFICADO", "PROFISSIONAL"] | None = None`; `apply_taxes(gain, days, tipo, s, curto_prazo=False, isento_ir: bool | None = None) -> TaxBreakdown` (IR zero se `tipo in s.ir_exempt_types or isento_ir is True`); `class Debenture(BankProduct)`; cobertura padrão `NENHUMA`.

- [ ] **Step 1: Testes que falham**
  - `test_debenture_sem_isencao_recusada`: `validate_product(make(tipo=DEBENTURE, isento_ir=None, ...))` contém `"Informe se a debênture é isenta de IR"`.
  - `test_isencao_so_em_debenture`: `make(tipo=CDB, isento_ir=True)` → erro `"Isenção por produto só vale para debênture"`.
  - `test_factory`: `DEBENTURE` constrói `Debenture`; `make(tipo=DEBENTURE, isento_ir=False).cobertura == Coverage.NENHUMA`.
  - `test_apply_taxes_isento_por_produto`: `apply_taxes(D(1000), 800, DEBENTURE, Settings(), isento_ir=True).ir == 0`; com `isento_ir=False`, `ir == D("150.00")`.
  - `test_debenture_isenta_igual_cra` (bank): mesma taxa/vencimento sem juros periódicos, `Debenture` isenta e `CRA` dão o mesmo `valor_liquido`; tributada dá o mesmo `valor_liquido` que um `CDB` de mesma taxa e vencimento.
- [ ] **Step 2:** `cd backend && uv run pytest tests/domain -q` → FAIL nos testes novos.
- [ ] **Step 3:** Implementar. `BankProduct.simulate` passa `isento_ir=d.isento_ir` para `apply_taxes`. Debênture **não** entra em `ir_exempt_types` nem em `iof_exempt_types`.
- [ ] **Step 4:** `uv run pytest -q` → tudo PASS (inclui `golden_simulate.json` inalterado).
- [ ] **Step 5:** Commit `feat(debentures): tipo debênture com isenção de IR por produto`.

### Task 2: IR cupom a cupom

**Files:**
- Modify: `backend/app/domain/products/bank.py` (`simulate`, novo `_coupon_taxes`)
- Modify: `backend/app/domain/offers.py` (texto do `MODELO_SIMPLIFICADO`)
- Test: `backend/tests/domain/products/test_bank.py`, `backend/tests/domain/test_offers.py`

**Interfaces:**
- Consumes: `apply_taxes(..., isento_ir=)` (Task 1), `accrual_factor(indexador, taxa, start, end, ctx)` de `accrual.py`, `ir_rate(days, s)`.
- Produces: `BankProduct._coupon_dates(self, ctx) -> list[date]` (do vencimento para trás em passos de `{MENSAL:1, TRIMESTRAL:3, SEMESTRAL:6, ANUAL:12}` meses, cada data com `cal.adjust_next`, só as `> today`, ordem crescente, incluindo o vencimento).

Regra (spec §4.2): aplica-se se o produto não é isento (`tipo not in ir_exempt_types and isento_ir is not True`) e tem `juros_periodicos`. Para cada cupom `cᵢ ≤ saída`: ganho do período `valor × (F(cᵢ) − F(cᵢ₋₁))`, `F(d) = accrual_factor(indexador, taxa, today, d, ctx)`, `c₀ = today`; IR = `_q(ganho × ir_rate((cᵢ − today).days))`; IOF só se `(cᵢ − today).days < 30` (tabela de `iof_rate`). O ganho entre o último cupom pago e a saída usa `apply_taxes` com os dias da saída. `bruto` não muda. `ProjecaoIndisponivel` → mesmo caminho de hoje (`SEM_DADOS_MERCADO`).

- [ ] **Step 1: Testes que falham** (em `test_bank.py`, `TODAY = 2026-11-19`)
  - `test_ir_cupom_a_cupom_semestral`: `make(tipo=DEBENTURE, isento_ir=False, indexador=PRE, taxa=D("0.14"), juros_periodicos="SEMESTRAL", data_vencimento=date(2028,11,21))`, valor `D(10000)`, data alvo no vencimento. Esperado calculado no teste: datas = `[cal.adjust_next(d) for d in (2027-05-21, 2027-11-21, 2028-05-21, 2028-11-21)]`, alíquotas **escritas à mão** `[D("0.20"), D("0.175"), D("0.175"), D("0.15")]`, ganhos pelos fatores `accrual_factor`; `res.ir == soma dos _q(ganho×alíquota)`; `res.valor_bruto` igual ao de hoje; `res.ir > ir do atalho`.
  - `test_ir_cupom_isento_inalterado`: mesmo produto com `isento_ir=True` → `ir == 0`.
  - `test_ir_cupom_sem_cupom_antes_do_vencimento`: vencimento em 4 meses, semestral → `ir` igual ao cálculo de hoje.
  - `test_ir_cupom_saida_antes_do_vencimento`: CDB `liquidez=DIARIA`, semestral, vencimento 2029, alvo 2027-12-01 → só cupons ≤ alvo com alíquota própria; o resto à alíquota de `(alvo − today).days`.
  - `test_ir_cupom_cdi`: `indexador=PCT_CDI` funciona (usa o `ctx` com índice).
  - `test_offers`: com `juros_periodicos="SEMESTRAL"` e produto tributado, mensagem `"Paga juros semestrais; IR calculado cupom a cupom, com os cupons rendendo no próprio papel"`; com `amortizacao` também, acrescenta `"; a amortização não entra na conta"`; isento mantém a mensagem de hoje.
- [ ] **Step 2:** `uv run pytest tests/domain -q` → FAIL.
- [ ] **Step 3:** Implementar. `offer_alerts` precisa saber se o produto é isento: assinatura `offer_alerts(data, settings, today)` já recebe `settings`; use `data.tipo in settings.ir_exempt_types or data.isento_ir is True`.
- [ ] **Step 4:** `uv run pytest -q` → PASS.
- [ ] **Step 5:** Commit `feat(simulacao): IR cupom a cupom para tributados com juros periódicos`.

### Task 3: Importação lê debênture e selos

**Files:**
- Modify: `backend/app/imports/schema.py` (`RawOffer.selos: list[str] = []`)
- Modify: `backend/app/imports/prompt_sistema.md`
- Modify: `backend/app/imports/selection.py` (`choose_rate`)
- Modify: `backend/app/imports/interpret.py`
- Test: `backend/tests/imports/test_interpret.py`, `test_selection.py`

**Interfaces:**
- Consumes: Task 1 fields.
- Produces: `choose_rate(taxas, tipo, vencimento, settings, today, isento: bool | None = None)` (isento efetivo = `isento if isento is not None else tipo in settings.ir_exempt_types`); `selo_isento(selos: list[str]) -> bool | None` e `selo_publico(selos) -> Literal["QUALIFICADO","PROFISSIONAL"] | None` em `interpret.py`; `interpret_offer(raw, plataforma, settings, today, dados: "DadosDebentures | None" = None)` — o parâmetro é só declarado aqui e usado na Task 4.

- [ ] **Step 1: Testes que falham**
  - `test_debenture_isenta_pelo_selo`: `RawOffer(tipo="DEBENTURE", emissor="ARTERIS S.A.", taxas=[{"rotulo":"Taxa","texto":"14,98% a.a."}], vencimento="15/10/2032", aplicacao_minima="R$ 973,88", codigo="ARTRB8", juros="Semestral", selos=["Sofisticado","Isento IR"])` → `Created`, `tipo=DEBENTURE`, `indexador=PRE`, `taxa=D("0.1498")`, `isento_ir is True`, `juros_periodicos="SEMESTRAL"`.
  - `test_debenture_sem_selo_tributada`: sem "Isento IR" → `isento_ir is False` e nota `"Importado: isenção desconhecida, assumi tributada"`.
  - `test_debenture_qualificado`: selos `["Investidor Qualificado"]` → `publico == "QUALIFICADO"` e nota `"Público: investidor qualificado"`; `"Investidor Profissional"` → `"PROFISSIONAL"`.
  - `test_choose_rate_debenture_isenta_descarta_eq_cdb` (Review Focus 5): taxas `14,98% a.a.` (Taxa) e `17,62% a.a.` (Taxa Eq. do CDB), `tipo=DEBENTURE`, `isento=True` → `taxa=D("0.1498")`.
  - `test_outro_continua_ignorado`: `tipo="OUTRO"` → `Ignored`.
- [ ] **Step 2:** `uv run pytest tests/imports -q` → FAIL.
- [ ] **Step 3:** Implementar. `DEBENTURE` entra em `_SUPPORTED`; a isenção pelo selo é lida antes de `choose_rate` e passada a ele. Selo isento: algum selo com `plain()` contendo `"isento"` ou `"isenta"`. Prompt: tipo `DEBENTURE` sai da lista de `OUTRO`; reconhecer pela aba "Debêntures", pela palavra "debênture" ou por código de 4 letras + 2 ou 3 caracteres (`ORIG22`, `ARTRB8`, `CEEBF3`); `emissor` = o nome da linha; campo `selos` = os selos de texto da linha como aparecem.
- [ ] **Step 4:** `uv run pytest -q` → PASS.
- [ ] **Step 5:** Commit `feat(imports): debêntures e selos lidos do print`.

### Task 4: Conferência pelo código (SND e ANBIMA)

**Files:**
- Create: `backend/app/imports/conferencia.py`
- Modify: `backend/app/data/radar.py` (`RadarService.dados_debentures`)
- Modify: `backend/app/imports/interpret.py`, `backend/app/imports/service.py`, `backend/app/deps.py`
- Modify: `.claude/skills/importar-prints/scripts/importar_extracao.py` (passa a conferência)
- Test: `backend/tests/imports/test_conferencia.py` (novo), `test_service.py`, `backend/tests/data/test_radar_service.py`

**Interfaces:**
- Consumes: `parse_incentivadas`, `ArquivoAnbima`, `RadarService._refresh_fonte("snd", ...)`, `RadarService._refresh_anbima(hoje)`.
- Produces:
  - `@dataclass DadosDebentures: incentivadas: dict[str, bool] | None; anbima: ArquivoAnbima | None`.
  - `RadarService.dados_debentures(self, hoje: date) -> DadosDebentures` (atualiza só SND e ANBIMA, respeitando o cache que já existe; segura o lock só ao ler; exceção de rede vira campos `None`).
  - `conferir(codigo: str | None, indexador_print: Indexer, isento_print: bool | None, dados: DadosDebentures | None) -> Conferencia` com `@dataclass Conferencia: isento_ir: bool | None; erros: list[str]; notas: list[str]`. `isento_ir=None` só junto de erro de isenção (campo vazio no formulário).
  - `ImportService(..., radar: RadarService | None = None)`; `_apply(item, extraction, dados: DadosDebentures | None = None)`.

Tabela (spec §5.3), cada linha um teste em `test_conferencia.py`, usando `parse_incentivadas` sobre `tests/fixtures/radar/snd.txt` e `parse_debentures` sobre `db261204.txt` (escolha nas fixtures um código `S`, um `N` e um com taxa indicativa):
  - SND tem, igual ao print → `isento_ir` do SND, sem nota de dúvida.
  - SND `N`, print isento → erro `"Isenção divergente: print diz isenta, SND diz tributada"`, `isento_ir=None`.
  - SND `S`, print sem selo → `isento_ir=True`, nota `"Importado: isenção conferida no SND (Lei 12.431)"`.
  - Fora do SND, print isento → `True`, nota `"Importado: isenção pelo selo da plataforma, não conferida no SND"`.
  - Fora do SND, sem selo → `False`, nota `"Importado: isenção desconhecida, assumi tributada"`.
  - ANBIMA com indexador diferente (`IPCA`→`IPCA_MAIS`, `DI_SPREAD`→`CDI_MAIS`, `DI_PCT`→`PCT_CDI`, `PRE`→`PRE`; `IGPM`/`OUTRO` não comparam) → erro `"Indexador divergente: print {x}, ANBIMA {y}"`.
  - ANBIMA com taxa indicativa → nota `"Taxa indicativa ANBIMA em dd/mm/aaaa: 17,20%"` (pt-BR, 2 casas).
  - Sem código → nota `"Importado: sem código, não conferido"`.
  - `dados=None` ou campos `None` (Review Focus 4) → regras do print e nota `"Importado: SND/ANBIMA indisponíveis, não conferido"`.

- [ ] **Step 1:** Testes de `conferir` (tabela acima) → FAIL.
- [ ] **Step 2:** Implementar `conferencia.py` → PASS.
- [ ] **Step 3: Testes de integração que falham** em `test_service.py`:
  - `test_debenture_divergente_vira_falha`: extração com debênture isenta cujo código é `N` no SND → item com `falhas=1`, `parcial["interpretado"]` sem `isento_ir`.
  - `test_service_sem_radar_segue`: `radar=None` → debênture criada com nota de indisponível.
  - `test_renovacao_atualiza_isencao`: produto existente `isento_ir=False`; nova leitura conferida `True` → `upsert_offer` atualiza e acrescenta nota `"Isenção atualizada pelo SND em dd/mm/aaaa"`.
  - Em `test_radar_service.py`: `test_dados_debentures_usa_fixtures` com `FixtureRadarFetchers` devolve `incentivadas` e `anbima` não vazios.
- [ ] **Step 4:** Implementar: `_process` chama `self._radar.dados_debentures(today)` **fora do lock** e só se alguma oferta tem `tipo` `DEBENTURE`; `_apply` repassa a `interpret_offer`, que aplica `conferir` às debêntures (erros → `Failed`). `deps.py` injeta o `RadarService` já construído. O script da skill constrói o `RadarService` como `deps.py` e passa `dados` a `_apply`.
- [ ] **Step 5:** `uv run pytest -q` → PASS.
- [ ] **Step 6:** Commit `feat(imports): confere isenção e indexador de debêntures no SND e na ANBIMA`.

### Task 5: Interface

**Files:**
- Modify: `frontend/src/api/types.ts` (`ProductType` + `"DEBENTURE"`; `ProductData.isento_ir: boolean | null`, `publico: "QUALIFICADO" | "PROFISSIONAL" | null`)
- Modify: `frontend/src/lib/labels.ts` (`TIPO_LABEL.DEBENTURE = "Debênture"`; `tipoGrupo("DEBENTURE") = "CRI_CRA"`, rótulo do grupo `"CRI/CRA/Debêntures"`; `isIsento(p: ProductData, isentos)` = `p.isento_ir ?? isentos.includes(p.tipo)`)
- Modify: `frontend/src/components/ProductForm.tsx`, `ProductCard.tsx`, `ProductDetail.tsx`, `frontend/src/pages/Comparador.tsx`
- Test: `labels.test.ts`, `ProductForm.test.tsx`, `ProductCard.test.tsx`

**Interfaces:**
- Consumes: API fields from Task 1.

- [ ] **Step 1: Testes que falham**
  - `labels.test.ts`: `isIsento({tipo:"DEBENTURE", isento_ir:true})` → true; `false` → false; `CRA` com `null` → true.
  - `ProductForm.test.tsx`: tipo "Debênture" mostra o campo **"Isenta de IR (Lei 12.431)"** (Sim/Não) e não salva sem escolha (mensagem `"Informe se a debênture é isenta de IR"`); outros tipos não mostram o campo.
  - `ProductCard.test.tsx`: debênture tributada mostra chip `"Tributada"` e `"Sem FGC"`; isenta mostra `"Isento de IR"`; `publico="QUALIFICADO"` mostra chip `"Qualificado"` com title `"Só para investidor qualificado: a plataforma pode pedir o termo de declaração"`.
- [ ] **Step 2:** `cd frontend && npm test` → FAIL.
- [ ] **Step 3:** Implementar; todos os chamadores de `isIsento` passam o produto. O formulário de resolver falha (`Importar.tsx`) usa o mesmo `ProductForm`, então herda o campo.
- [ ] **Step 4:** `npm test && npm run build` → PASS; `npx playwright test --trace off` → PASS.
- [ ] **Step 5:** Commit `feat(ui): debêntures no formulário, no card e nos filtros`.

### Task 6: Fechamento

- [ ] **Step 1:** `cd backend && uv run pytest -q` e `cd frontend && npm test && npm run build` → tudo PASS.
- [ ] **Step 2:** Atualizar `.claude/skills/importar-prints/SKILL.md`: debênture deixa de ser "fora do escopo"; transcrever `selos`; a conferência aparece no dry run.
- [ ] **Step 3:** Reimportar as 6 debêntures do print do BTG (`/tmp/claude-1000/s/073936862760/scratchpad/btg-2026-12-07/btg-debentures.png`) pela skill, com `tipo="DEBENTURE"` e `selos`, conferindo o dry run com o usuário.
- [ ] **Step 4:** `systemctl --user restart liquido` e conferir no navegador uma debênture no Comparador.
- [ ] **Step 5:** Commit `docs(imports): skill importa debêntures`.
