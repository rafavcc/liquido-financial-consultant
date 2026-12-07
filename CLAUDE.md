# Liquido — Comparador de Renda Fixa

Ferramenta pessoal (um usuário) que compara produtos de renda fixa brasileiros (CDB, LCI, LCA, CRI,
CRA, Tesouro Direto, Fundos RF) pelo **valor líquido na data alvo** informada pelo usuário.

- Design (fonte da verdade do "o quê"): `docs/superpowers/specs/2026-11-19-comparador-renda-fixa-design.md`
- Plano (fonte da verdade do "como", tarefa a tarefa): `docs/superpowers/plans/2026-11-19-comparador-renda-fixa.md`
- FGC por conglomerado (aba FGC, alertas nas ofertas; dados do Bruto em `:8611`): `docs/superpowers/specs/2026-12-07-fgc-conglomerados-design.md`

Leia os dois antes de alterar qualquer coisa. Se o código e o design divergirem, pare e pergunte.

## Estrutura

```
backend/    FastAPI + domínio financeiro (Python 3.12+, uv)
frontend/   React + Vite + TypeScript + Tailwind (PWA)
deploy/     systemd + scripts de instalação/atualização (sem Docker)
docs/       design e planos
```

## Comandos

```bash
cd backend && uv sync && uv run pytest -q          # testes do backend
cd backend && uv run uvicorn app.main:app --reload # API em :8000
cd frontend && npm ci && npm run dev               # UI em :5173 (proxy /api -> :8000)
cd frontend && npm test && npm run build           # testes e build da UI
cd frontend && npx playwright test --trace off     # e2e (offline, com fixtures)
```

## Regras inegociáveis

1. **Dinheiro e taxas em `Decimal`** no backend. Nunca `float` em cálculo. Arredonde só na
   apresentação (frontend) e no valor de imposto (centavos, `ROUND_HALF_EVEN`).
2. **Taxas como fração**: 13,75% a.a. = `Decimal("0.1375")`. Nunca em "pontos percentuais" no domínio.
   A conversão de % acontece só nas bordas (parsing de fontes externas e formulários).
3. **Dias úteis ANBIMA, base 252** para acumular índices e taxas. **IR e IOF usam dias corridos.**
4. **Na API, valores Decimal trafegam como string** (`"71840.12"`). O frontend formata em pt-BR.
5. **Alíquotas, isenções e custos vêm de `Settings`**, nunca de constantes espalhadas.
6. **Testes não acessam a rede.** Clientes HTTP são testados com fixtures em `backend/tests/fixtures/`.
7. **TDD**: escreva o teste, veja falhar, implemente, veja passar, commit.
8. Valor que depende de projeção **sempre** carrega o alerta `PROJECAO`. Estimativa de saída antecipada
   do Tesouro **sempre** carrega `ESTIMATIVA_MERCADO`.
9. **Um único modelo na GPU, sempre — somando Strata e Unsloth.** Os servidores de modelos rodam na
   máquina do usuário e dividem a RX 9060 XT; dois modelos ao mesmo tempo já derrubaram o Windows.
   - **A importação usa o Gemma 4 26B-A4B no Unsloth** (decisão do usuário, 2026-12-07, depois da
     comparação no §7 de `2026-12-07-strata-design.md`: Gemma 85/85 campos contra 84/85, ~20 s por
     print contra ~435 s no Strata). `STRATA_BASE_URL` fica **vazio/comentado**; não religue o Strata sem
     pedido do usuário e sem refazer a comparação (`eval --servidor strata|unsloth`, `--comparar`).
   - Strata (opcional, desligado): com `STRATA_BASE_URL` + `STRATA_API_KEY` definidos, o código o prefere
     e só cai para o Unsloth quando o Strata recusa a conexão ou não tem modelo carregado (lento, erro ou
     chave recusada → erro, **nunca** Unsloth). Pedido sem `response_format`, com
     `reasoning_effort: "none"`. O leitor de imagem dele roda na CPU (imagem nova 7–10 min) e não para
     quando o pedido é cancelado; log por pedido em `%LOCALAPPDATA%\Strata\runtime\launch-<preset>.server.log`.
     Ninguém chama `/load`/`/unload` do Strata; para fechá-lo, pedido explícito do usuário.
   - Ninguém (código, script ou agente) chama `/load`, `/unload` ou qualquer rota que mude configuração
     do Studio (`multi-model`, `openai-auto-switch`, `model-memory`, `vram-budget`...). Só leitura.
   - A troca automática do Studio (auto-switch, com multi-model desligado) é aceita: ela descarrega o
     modelo atual antes de carregar o pedido.
   - Se o multi-model estiver ligado, o Liquido **não importa** e avisa o usuário.
   - Modelo: **Gemma 4** (decisão do usuário, 2026-12-03), o mesmo do bruto (`~/dev/bruto`), para o
     Studio não ficar trocando de modelo entre os dois apps. Permitidos no código (`ALLOWED_MODELS` em
     `app/imports/llm.py`): `unsloth/gemma-4-26B-A4B-it-GGUF`, `unsloth/gemma-4-12b-it-GGUF` e, como
     reserva, o `unsloth/Qwen3.5-9B-GGUF`. **Nunca** o Qwen3.8-27B nem o Gemma 4 31B (não cabem na VRAM;
     o 27B esgotou a memória).
   - Quantização: a GPU é uma RX 9060 XT de 16 GB. Arquivo do modelo + mmproj (visão) até **~14 GB**,
     para sobrar espaço para o contexto. No 26B-A4B isso é o `UD-Q3_K_M` (12,7 GB + mmproj 1,2 GB) ou
     menor (`UD-IQ3_S`, `UD-IQ3_XXS`); `UD-IQ4_XS` e acima não cabem. No 12B qualquer quant até `Q8_0`.
   - Em uso desde 2026-12-04 (configurado pelo usuário no Studio): 26B-A4B **`UD-IQ3_XXS`**, contexto
     32.000, KV cache `q8_0`, sem decodificação especulativa, só a GPU 9060 XT. O Studio aplica essa
     configuração também quando troca de modelo pela API. Avaliação nos prints de calibração:
     Gemma 26B (`UD-Q3_K_M`) 119/120 campos, igual ao Qwen3.5-9B (mesmo erro), ~4x mais lento por print;
     lê melhor CRI/CRA (IPCA e emissor), mas copia nomes cortados ("SIC...") como aparecem.
   - Gemma 4 com o thinking desligado ainda devolve um bloco `<|channel>thought <channel|>` vazio: o
     `_clean` remove.
   - Uma chamada de cada vez: nada de paralelizar leituras nem rodar a avaliação junto com o worker.

## Convenções

- Código (módulos, classes, funções) em inglês; **campos e termos do domínio em português**, como no
  design (`valor_liquido`, `data_vencimento`, `come_cotas`, `LCI`). Não traduza termos do mercado.
- UI 100% em pt-BR. Moeda `R$ 1.234,56`, datas `dd/mm/aaaa`, percentuais `13,65%`.
- Commits pequenos, mensagem no padrão `tipo(escopo): descrição` (feat, fix, test, docs, chore, refactor).
- Branch de trabalho: `claude/epic-einstein-30gtug`.

## Fluxo com agentes

- Diretivas e arquivos `.md`: escritos pelo orquestrador (Opus).
- Implementação de cada tarefa do plano: subagente **Sonnet**, que recebe a tarefa inteira do plano,
  as seções "Global Constraints" e "Review Focus", e este arquivo.
- Revisão de cada tarefa: subagente **Haiku**, comparando o diff com a tarefa do plano e com o design.
  Reprovação volta para o implementador com os pontos concretos.
