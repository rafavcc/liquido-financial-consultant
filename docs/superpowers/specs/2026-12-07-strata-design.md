# Strata como servidor LLM opcional (Gemma 4 no Unsloth é o padrão) — Design

Data: 2026-12-07. Complementa `2026-11-23-importacao-prints-design.md` §3 e §6.

> **Status (2026-12-07, decisão do usuário): código do Strata removido.** Este documento fica como
> registro do teste. **Antes (no mesmo dia): Strata desligado.** A importação usa o Gemma 4 26B-A4B no
> Unsloth. Na comparação (§7) o Gemma acertou 85/85 campos e o Strata 84/85, e o Strata levou ~435 s por print contra
> ~20 s do Gemma. Depois o usuário pediu para apagar todo o código do Strata (cliente, reserva,
> `eval --servidor/--comparar`); voltar a usá-lo exige reimplementar a partir deste documento e do git.

## 1. Pedido

O usuário instalou o Strata (github.com/Niko1221/Strata) no PC Windows e quer que ele seja o caminho
preferido para ler prints. Se o Strata não estiver acessível, a importação usa o Unsloth Studio como hoje
(Gemma 4 26B-A4B).

## 2. Fatos verificados (2026-12-07, chamadas reais)

- Endereço `http://192.168.0.33:8081/v1`, OpenAI-compatível, chave Bearer obrigatória.
- `GET /v1/models` lista o modelo com `status.value` (`loaded`/`unloaded`) e
  `architecture.input_modalities` (`["text", "image"]`). Hoje: `inkling-2-mini-sq-15`, 128k de contexto.
  O Strata serve um modelo por execução; não troca de modelo pelo campo `model` do pedido.
- Thinking: o template do Inkling usa `reasoning_effort`; `"none"` desliga (0 tokens de raciocínio).
  `chat_template_kwargs.enable_thinking` não tem efeito.
- **Correção (log do servidor, 2026-12-07 tarde):** o `response_format` não era a causa. O Strata aceita
  json_schema (só confere que é um objeto JSON: falta o pacote `jsonschema` nele). O que demora é o
  **leitor de imagem na CPU**: uma imagem nova (~0,8 MP depois de reduzida) passou de 7 min em
  "reading the prompt" sem progresso, enquanto prompts de texto de 30 mil tokens levam segundos. Cancelar
  o pedido não interrompe o leitor: ele segura o motor (um slot) e os pedidos seguintes esperam.
  A mesma imagem lida de novo sai rápido (prompt em 10 s), e uma imagem quase igual a outra já lida também
  (`xp-web-tabela-cdb-b` depois da `-a`: 139 s); imagem nova sempre custa 7–10 min, qualquer que seja o
  tamanho. Pouca RAM no Windows (WSL + Strata ocupando ~28 de 32 GB) piora, mas não é a causa: com 5 GB
  livres a imagem nova continuou levando o mesmo tempo, com um núcleo de CPU ocupado.
- Print `btg-web-cri-cra-ipca.png` (9 CRI/CRA), já em cache: 71/72 campos certos (erro: "FS FORESTAL"),
  86 s de resposta a 26,7 tokens/s. A 9060 XT roda o modelo (`cu_count 16`); a imagem vai para a CPU
  (log: "picture reader: CPU", placa < 24 GB; `--vision gpu` força a placa).
- Logs: `%LOCALAPPDATA%\Strata\launch\<preset>.engine.log` (só inicialização) e
  `%LOCALAPPDATA%\Strata\runtime\launch-<preset>.server.log` (cada pedido, fase e tempo).
- Mantido sem `response_format` no Strata: não ajuda (validação fraca) e o pedido fica igual ao testado.

## 3. Regra de segurança da VRAM

Strata e Unsloth dividem a RX 9060 XT de 16 GB; dois modelos ao mesmo tempo derrubam o Windows. Por isso o
Liquido **só chama o Unsloth quando o Strata comprovadamente não ocupa a placa**:

| Resposta do Strata ao `GET /v1/models` (3 s) | Decisão |
|---|---|
| Conexão recusada / host não responde (`ConnectError`, `ConnectTimeout`) | Unsloth |
| Responde, nenhum modelo `loaded` | Unsloth |
| Responde, modelo `loaded` | **Strata**, com esse id |
| Demora a responder (read timeout), 5xx, 401/403 | **Erro**, sem Unsloth: o Strata está de pé e pode ter o modelo na VRAM |

Erros durante a leitura no Strata (timeout, HTTP, JSON ruim) seguem o fluxo de hoje (tentativas do worker,
`ERRO`), e cada tentativa nova refaz a escolha pela tabela acima.

## 4. Configuração (variáveis de ambiente, como hoje)

- `STRATA_BASE_URL` (ex.: `http://192.168.0.33:8081/v1`) e `STRATA_API_KEY`. Sem `STRATA_BASE_URL`, o
  Liquido funciona como antes (só Unsloth).
- `LLM_BASE_URL`, `CASA_LLM_MODEL`, `LLM_API_KEY` continuam sendo o Unsloth, com a lista de modelos
  permitidos. Com só o Strata configurado, a importação funciona; Strata fora → item vai para tentativas/erro.
- O modelo do Strata é o que ele tiver carregado (não há lista de permitidos): o Strata não troca de
  modelo por pedido, então não há risco de carregar outro.
- `LLM_TIMEOUT_S` vale para os dois.

## 5. Pedido ao Strata

Igual ao do Unsloth (prompt de sistema + imagem, `temperature: 0`, uma nova tentativa se o JSON vier
inválido), exceto: `model` = id carregado, `reasoning_effort: "none"`, **sem** `response_format` e sem
`chat_template_kwargs`. Não consulta `/api/settings/multi-model` (é do Studio).

## 6. Status e calibração

- `GET /api/imports/status` → `modelo` mostra o servidor escolhido na última verificação:
  `strata:inkling-2-mini-sq-15` ou `unsloth/gemma-4-26B-A4B-it-GGUF`. `aviso` de multi-model só quando o
  Unsloth é o escolhido.
- Uma chamada de cada vez **para os dois servidores juntos** (um único lock).
- `python -m app.imports.eval` usa a mesma escolha.

## 7. Comparação e decisão (2026-12-07)

`python -m app.imports.eval --servidor strata|unsloth` e `--comparar`, nos mesmos 13 prints de
calibração (7 com gabarito), um servidor de cada vez, `LLM_TIMEOUT_S=900`. Unsloth medido sozinho
(segunda rodada com `--refazer`, tempos iguais à primeira).

| | Strata `inkling-2-mini-sq-15` | Unsloth `gemma-4-26B-A4B-it-GGUF` (`UD-IQ3_XXS`) |
|---|---|---|
| Campos certos | 84/85 (99%): "FS FORESTAL" | **85/85 (100%)** |
| Mediana por print | 435 s | **20 s** |
| Total, 13 prints | 4.549 s (~76 min) | **436 s (~7 min)** |
| Tabela densa (15 ofertas) | 605 s | 80 s |
| Ofertas lidas | iguais em 12 dos 13 prints (o Strata leu uma oferta a mais, descartada, num print do BTG) | |

Os prints rápidos do Strata (47–139 s) eram imagens já vistas ou quase iguais; em importação real toda
imagem é nova, então um lote de 30 prints levaria ~4 h no Strata contra ~10 min no Gemma.

**Decisão do usuário:** importação no Gemma 4 26B-A4B (Unsloth). Primeiro `STRATA_BASE_URL` foi comentado no
`liquido.env`; depois o código do Strata (§3–§6) foi removido (ver a atualização abaixo). Pontos a
rever antes de religar: atualizar o Strata (motor 0.1.73 atrás do terminal 0.1.75.2, que ignora
`--vision-reader`) ou testar `--vision gpu`, sem passar dos 16 GB de VRAM.

**Atualização (2026-12-07, mais tarde):** a pedido do usuário, todo o código do Strata foi removido
(`FallbackLlmClient`, `LlmConfig.strata_from_env`, `probe`, `eval --servidor/--comparar/--refazer` e os testes).
A avaliação voltou a ser só contra o Unsloth, mantendo o tempo por print e o erro contando como erro no gabarito.
