# FGC por conglomerado (lado Liquido) — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aba FGC com a exposição por conglomerado vinda do Bruto, gestão de vínculos/junções, e alertas no Comparador quando uma oferta estouraria o limite do grupo do emissor.

**Architecture:** Cliente HTTP do Bruto (`app/data/bruto.py`) no container; rotas `/api/fgc*` que repassam ao Bruto e aplicam os limites das `Settings`; função pura `apply_fgc_exposure` no domínio, chamada pela rota `/simulate`; página React `/fgc`.

**Tech Stack:** FastAPI, httpx (MockTransport nos testes), Decimal; React + TanStack Query + Tailwind; Vitest; Playwright.

**Spec:** `docs/superpowers/specs/2026-12-07-fgc-conglomerados-design.md` (seções 6, 9, 10). A API do Bruto já existe (branch `fgc-conglomerados` do `~/dev/bruto`, plano `docs/superpowers/plans/2026-12-07-fgc-conglomerates.md` de lá): `GET /api/fgc`, `POST /api/fgc/resolve {names}`, `PUT /api/fgc/links {name,cod_inst,origin}`, `DELETE /api/fgc/links?name=`, `GET|POST /api/fgc/merges`, `DELETE /api/fgc/merges/{id}`, `GET /api/fgc/institutions?q=`, `POST /api/fgc/update`. Formatos: ver `tests/fixtures/bruto/*.json` (Tarefa 1).

## Global Constraints
- Regras do CLAUDE.md: Decimal no backend, Decimal como string na API, limites em `Settings`, testes sem rede, TDD, UI em pt-BR (`R$ 1.234,56`, `dd/mm/aaaa`, `95,2%`).
- `BRUTO_BASE_URL` padrão `http://127.0.0.1:8611`; timeout 2 s; sem cache.
- `LIQUIDO_BRUTO=off` desliga a integração (container sem cliente: nenhuma consulta, nenhum alerta FGC novo). O `tests/conftest.py` define esse padrão; o e2e usa `LIQUIDO_BRUTO_FIXTURES`.
- LCD nunca entra no limite por conglomerado (sem `FGC_CONGLOMERADO`, `FGC_SEM_VINCULO`, `FGC_INDISPONIVEL`, nem em "Emissores sem vínculo").
- `Settings.fgc_aviso_pct = D("0.80")`; `fgc_limite` continua `D("250000")`.
- O alerta antigo `FGC_LIMITE` continua como está.
- O Liquido só escreve no Bruto vínculos (`origin: "liquido"`) e junções.

## Review Focus
1. Bruto fora do ar, lento (> 2 s) ou respondendo 500 → Comparador responde normalmente com `FGC_INDISPONIVEL` nos produtos FGC; aba mostra "Sem dados do Bruto". (Tarefas 1, 2, 3)
2. Mesmo emissor em várias ofertas, com grafias diferentes ("Banco Original" / "BANCO ORIGINAL S.A.") → uma consulta com nomes distintos; cada oferta recebe o resultado do seu nome. (Tarefa 3)
3. Produto indisponível (abaixo do mínimo, sem `valor_bruto`) → nenhum alerta FGC novo. (Tarefa 2)
4. Grupo já acima do limite antes da oferta → mensagem "já passou", não "cabem R$ -x". (Tarefa 2)
5. Bruto recusa um vínculo (400) → a aba mostra a mensagem do Bruto, sem quebrar. (Tarefas 3, 5)

---

### Tarefa 1: Cliente do Bruto

**Files:** Create `backend/app/data/bruto.py`, `backend/tests/data/test_bruto.py`, `backend/tests/fixtures/bruto/fgc.json`, `backend/tests/fixtures/bruto/resolve.json`, `backend/tests/fixtures/bruto/institutions.json`. Modify `backend/app/deps.py` (campo `bruto: BrutoApi | None` no `Container`; `build_container(..., bruto: BrutoApi | None = None)` e `create_app(..., bruto=None)` repassam), `backend/tests/conftest.py` (`os.environ.setdefault("LIQUIDO_BRUTO", "off")`).

**Interfaces (produz):**
- `class BrutoUnavailable(Exception)` com `motivo: str` (pt-BR: "Bruto fora do ar", "Bruto não respondeu em 2 s", "Bruto respondeu erro 500").
- `class BrutoError(Exception)` com `status: int`, `detail: str` (4xx; `detail` do corpo do Bruto).
- `class BrutoApi(Protocol)`: `exposure() -> dict`, `resolve(names: list[str]) -> dict`, `link(name: str, cod_inst: str) -> dict`, `unlink(name: str) -> None`, `merges() -> list[dict]`, `merge(label: str, members: list[str]) -> dict`, `unmerge(merge_id: int) -> None`, `institutions(q: str) -> list[dict]`, `update_base() -> dict`. Respostas cruas do Bruto (chaves em inglês).
- `class BrutoClient(BrutoApi)`: `__init__(self, http: httpx.Client, base_url: str, timeout: float = 2.0)`; `update_base` usa timeout 120 s.
- `class FixtureBrutoClient(BrutoApi)`: `__init__(self, dir: Path)`; lê `fgc.json`, `resolve.json` (mapa nome → resultado; nome ausente → `{"linked": false, "total": "0", "suggestions": []}`), `institutions.json`; escritas não fazem nada e devolvem `{}`.
- `def bruto_from_env(http: httpx.Client) -> BrutoApi | None` — `LIQUIDO_BRUTO=off` → None; `LIQUIDO_BRUTO_FIXTURES` → fixture; senão `BrutoClient(http, os.environ.get("BRUTO_BASE_URL", "http://127.0.0.1:8611"))`.
- Fixtures: `fgc.json` gravado do Bruto real com dados **fictícios** (2 grupos: um vinculado "J&F" com R$ 238.400,00 e um "BANCO BTG PACTUAL S.A." com R$ 80.000,00; um sem vínculo "Banco Gama S.A." R$ 50.000,00 com sugestões; base `2026-06`; uma junção). Nenhum valor real do usuário.

- [ ] **Passo 1: Testes que falham** (`test_bruto.py`, MockTransport):
  - `test_exposure_ok`: devolve o JSON do Bruto.
  - `test_connect_error_is_unavailable`: `httpx.ConnectError` → `BrutoUnavailable`, `motivo == "Bruto fora do ar"`.
  - `test_timeout_is_unavailable`: `httpx.ReadTimeout` → motivo `"Bruto não respondeu em 2 s"`.
  - `test_500_is_unavailable` e `test_400_is_bruto_error` (`detail == "Instituição 0 não está na base do IF.data"`).
  - `test_link_sends_origin_liquido`: corpo do PUT tem `"origin": "liquido"`.
  - `test_from_env`: `off` → None; fixtures → `FixtureBrutoClient`; nome ausente em `resolve` → não vinculado.
- [ ] **Passo 2:** `cd backend && uv run pytest tests/data/test_bruto.py -q` → FAIL.
- [ ] **Passo 3:** Implementar; ligar no container.
- [ ] **Passo 4:** `uv run pytest -q` → tudo passa.
- [ ] **Passo 5: Commit** `feat(fgc): cliente do Bruto`

### Tarefa 2: Alertas por conglomerado no domínio

**Files:** Create `backend/app/domain/fgc.py`, `backend/tests/domain/test_fgc.py`. Modify `backend/app/domain/products/base.py` (`AlertCode`: `FGC_CONGLOMERADO`, `FGC_SEM_VINCULO`, `FGC_INDISPONIVEL`), `backend/app/domain/settings.py` (`fgc_aviso_pct`).

**Interfaces (produz):**
- `@dataclass(frozen=True) class ExposicaoGrupo: rotulo: str; total: Decimal; data_extrato: date | None`
- `def emissores_fgc(results: list[SimulationResult]) -> list[str]` — emissores distintos (texto original, sem repetir) dos resultados com `product.cobertura == FGC`, `tipo != LCD`, `valor_bruto is not None`.
- `def apply_fgc_exposure(results: list[SimulationResult], resolucao: dict[str, ExposicaoGrupo | None] | None, settings: Settings) -> None` — muta `alertas` dos mesmos resultados de `emissores_fgc`:
  - `resolucao is None` → `FGC_INDISPONIVEL`: `"Exposição ao FGC indisponível (Bruto sem resposta)"`.
  - emissor ausente ou `None` → `FGC_SEM_VINCULO`: `"Emissor sem conglomerado vinculado: vincule na aba FGC"`.
  - `total > fgc_limite` → `FGC_CONGLOMERADO`: `"Você já passou do limite do FGC em {rotulo}{sufixo}"`.
  - `total + valor_bruto > fgc_limite` → `FGC_CONGLOMERADO`: `"Estouraria o limite do FGC em {rotulo}: você já tem {brl(total)}; cabem {brl(limite - total)}{sufixo}"`.
  - `sufixo` = `" (saldo do extrato de dd/mm/aaaa)"` quando `data_extrato`, senão `""`.

- [ ] **Passo 1: Testes que falham** (`test_fgc.py`, resultados montados à mão):
  - `test_estouraria`: total 238400, valor_bruto 15000 → mensagem exata com `R$ 238.400,00` e `cabem R$ 11.600,00` e `(saldo do extrato de 30/11/2026)`.
  - `test_cabe`: total 80000, bruto 15000 → sem alerta novo.
  - `test_ja_passou`: total 260000 → "Você já passou do limite do FGC em J&F (saldo do extrato de 30/11/2026)".
  - `test_sem_vinculo` e `test_bruto_indisponivel`.
  - `test_lcd_e_indisponivel_ignorados`: LCD e resultado com `valor_bruto None` não recebem nada.
  - `test_emissores_distintos`: dois CDBs do mesmo emissor + um CRA → `["Banco Original"]`.
- [ ] **Passo 2:** `uv run pytest tests/domain/test_fgc.py -q` → FAIL. **Passo 3:** Implementar. **Passo 4:** `uv run pytest -q` → passa.
- [ ] **Passo 5: Commit** `feat(fgc): alertas de limite por conglomerado`

### Tarefa 3: Rotas `/api/fgc*` e consulta no `/simulate`

**Files:** Create `backend/app/api/fgc.py`, `backend/tests/api/test_fgc.py`. Modify `backend/app/main.py` (router), `backend/app/api/simulate.py`.

**Interfaces (produz; nomes em português, Decimal como string):**
- `GET /api/fgc` → `{"disponivel": bool, "motivo": str | null, "limite", "aviso_pct", "grupos": [{"chave","rotulo","instituicoes","vinculado","inativo","total","pct_limite" (fração, string),"folga","status": "ok"|"aviso"|"acima","posicoes": [{"nome","instituicao","valor","data"}]}], "sem_vinculo": [{"nome","origem": "bruto"|"liquido","total","produtos": [str],"sugestoes": [{"cod_inst","nome","segmento","ativa","data_base"}]}], "totais": {"coberto","protegido","teto_4_anos","excede_teto"}, "base": {"data_base","verificado_em","erro","desatualizada"}, "juncoes": [{"id","rotulo","membros"}]}`. Limite, aviso e status calculados com `Settings` (`protegido` = Σ min(total, limite)); grupos ordenados por `pct_limite` desc. `sem_vinculo` = os do Bruto (`origem "bruto"`) + emissores das ofertas **ativas** FGC não-LCD do Liquido que o `resolve` diz não vinculados (`origem "liquido"`, `produtos` = nomes das ofertas). Bruto indisponível → `disponivel false`, `motivo`, listas vazias (status 200).
- `POST /api/fgc/vinculos {nome, cod_inst}`, `DELETE /api/fgc/vinculos?nome=`, `POST /api/fgc/juncoes {rotulo, membros}`, `DELETE /api/fgc/juncoes/{id}`, `GET /api/fgc/instituicoes?q=`, `POST /api/fgc/atualizar-base`. `BrutoError` → mesmo status com `detail` do Bruto; `BrutoUnavailable` → 503 com o `motivo`.
- `/simulate`: depois de calcular, se `c.bruto` não é None: `nomes = emissores_fgc(ate + depois)`; se houver, `resolve(nomes)` → monta `dict[str, ExposicaoGrupo | None]` (`linked false` → None; `as_of` → `data_extrato`); `BrutoUnavailable` → `None`; chama `apply_fgc_exposure(ate + depois, ...)`. Com `c.bruto is None`, nada muda.

- [ ] **Passo 1: Testes que falham** (`test_fgc.py`, `create_app(..., bruto=FixtureBrutoClient(fixtures/bruto))` e um fake que levanta `BrutoUnavailable`):
  - `test_get_fgc_aplica_limites_do_liquido`: grupo J&F `pct_limite == "0.9536"`, `status == "aviso"`, `folga == "11600.00"`; com `fgc_limite` 200000 nas settings, `status == "acima"`.
  - `test_get_fgc_inclui_emissor_de_oferta_sem_vinculo`: produto CDB ativo "Banco Zeta" → em `sem_vinculo` com `origem "liquido"` e o nome da oferta em `produtos`; uma LCD não aparece.
  - `test_get_fgc_bruto_fora`: `disponivel false`, `motivo "Bruto fora do ar"`.
  - `test_vinculo_erro_do_bruto_repassa_400` e `test_escrita_com_bruto_fora_503`.
  - `test_simulate_alerta_conglomerado`: CDB de "Banco Original" (resolve.json → J&F, total 238400.00, as_of 2026-11-30), valor 15000 → `FGC_CONGLOMERADO` no resultado; com bruto fora → `FGC_INDISPONIVEL`; com `bruto=None` → nenhum dos dois.
- [ ] **Passo 2:** FAIL. **Passo 3:** Implementar. **Passo 4:** `uv run pytest -q` → passa (golden do simulate intacto, pois `LIQUIDO_BRUTO=off`).
- [ ] **Passo 5: Commit** `feat(fgc): rotas da aba FGC e alerta no comparador`

### Tarefa 4: Configurações

**Files:** Modify `frontend/src/api/types.ts` (`fgc_aviso_pct`), `frontend/src/lib/settingsForm.ts`, `frontend/src/pages/Configuracoes.tsx`, `frontend/src/pages/Configuracoes.test.tsx`.

- [ ] **Passo 1: Teste que falha:** o campo "Aviso de proximidade do limite do FGC (%)" mostra `80` e salva `fgc_aviso_pct: "0.85"` ao digitar `85`; o rótulo do limite passa a "Limite do FGC por conglomerado (R$)".
- [ ] **Passo 2:** `cd frontend && npx vitest run src/pages/Configuracoes.test.tsx` → FAIL. **Passo 3:** Implementar (percentual com o mesmo helper dos outros campos de %). **Passo 4:** `npm test` → passa.
- [ ] **Passo 5: Commit** `feat(fgc): aviso de proximidade do limite nas configurações`

### Tarefa 5: Página FGC

**Files:** Create `frontend/src/pages/Fgc.tsx`, `frontend/src/pages/Fgc.test.tsx`. Modify `frontend/src/api/types.ts` (`FgcView` e afins, espelhando a Tarefa 3), `frontend/src/api/client.ts` (`fgc()`, `fgcVincular(nome, cod_inst)`, `fgcDesvincular(nome)`, `fgcJuntar(rotulo, membros)`, `fgcSeparar(id)`, `fgcInstituicoes(q)`, `fgcAtualizarBase()`), `frontend/src/App.tsx` (rota `/fgc`), `frontend/src/components/Layout.tsx` (item "FGC" depois de "Radar"), `frontend/src/components/AlertBadge.tsx` (`FGC_CONGLOMERADO` tom de alerta, `FGC_SEM_VINCULO` e `FGC_INDISPONIVEL` informativos; os três em `SHOW_MESSAGE`), `frontend/src/test/fixtures.ts`.

**Layout (spec 6.2):** cabeçalho com data-base `mm/aaaa`, "saldos do Bruto" com o intervalo das datas das posições e botão "Atualizar base"; "Protegido R$ X de R$ 1.000.000"; uma linha por grupo (rótulo, total, barra até o limite, %, folga, selo ⚠ em `aviso`/`acima`), expansível com as posições (nome, instituição, data, valor) e as instituições do grupo; bloco "Emissores sem vínculo" com sugestões (botão "Vincular" em cada uma) e busca por nome/CNPJ; bloco de junções com "Desfazer" e "Juntar grupos" (marca dois ou mais grupos vinculados, dá um nome). Base `desatualizada` ou `erro` → aviso. `disponivel false` → "Sem dados do Bruto ({motivo})". Erro de escrita → mensagem do `ApiError` na tela.

- [ ] **Passo 1: Testes que falham** (`Fgc.test.tsx`, api mockada como em `Mercado.test.tsx`):
  - grupos em ordem de % com `R$ 238.400,00`, `95,4%`, `folga R$ 11.600,00`;
  - "Vincular" na 1ª sugestão de "Banco Gama S.A." chama `fgcVincular("Banco Gama S.A.", "<cod>")` e recarrega;
  - Juntar: marca dois grupos, digita "Grupo X", confirma → `fgcJuntar("Grupo X", [chave1, chave2])`;
  - `disponivel false` → "Sem dados do Bruto (Bruto fora do ar)";
  - `fgcVincular` rejeitado com `ApiError(400, ["Instituição ..."])` → a mensagem aparece.
- [ ] **Passo 2:** `npx vitest run src/pages/Fgc.test.tsx` → FAIL. **Passo 3:** Implementar. **Passo 4:** `npm test && npm run build` → passa.
- [ ] **Passo 5: Commit** `feat(fgc): aba FGC`

### Tarefa 6: e2e, docs e implantação

**Files:** Create `frontend/e2e/fgc.spec.ts`. Modify `frontend/playwright.config.ts` (`LIQUIDO_BRUTO_FIXTURES` → `backend/tests/fixtures/bruto`), `README.md` (aba FGC, `BRUTO_BASE_URL`), `CLAUDE.md` (spec e plano do FGC na lista de documentos).

- [ ] **Passo 1:** `fgc.spec.ts`: abre `/fgc` pelo menu, vê o grupo J&F com `95,4%` e o emissor sem vínculo; no Comparador, um CDB cujo emissor está em `resolve.json` mostra "Estouraria o limite do FGC".
- [ ] **Passo 2:** `npx playwright test --trace off` → todos passam (ajustar specs antigos só se o novo alerta mudar o que eles conferem; registrar como Ruling).
- [ ] **Passo 3: Commit** `test(fgc): e2e da aba FGC` e `docs(fgc): aba FGC`.
- [ ] **Passo 4:** Implantação só depois do Bruto implantado: `deploy/update.sh` (pede confirmação do usuário antes).
