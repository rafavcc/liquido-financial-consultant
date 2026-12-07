# Strata como servidor LLM preferido (Unsloth como reserva) — Design

Data: 2026-12-07. Complementa `2026-11-23-importacao-prints-design.md` §3 e §6.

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
  A mesma imagem lida de novo sai rápido (prompt em 10 s), aparentemente por cache.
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
