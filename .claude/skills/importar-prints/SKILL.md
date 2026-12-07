---
name: importar-prints
description: Importa no Liquido ofertas de renda fixa a partir de prints (XP, BTG, Nubank) quando a importação por LLM está desligada ou fora do ar. Use quando o usuário colar prints de ofertas e pedir para importar, cadastrar ou adicionar os produtos.
---

# Importar prints sem o LLM

Você faz o papel do modelo de visão: **transcreve** cada print numa `RawExtraction` e o script passa
essa extração pelo mesmo caminho do worker (`ImportService._apply`): interpretação, validação,
renovação por `offer_key`, falhas abertas e histórico do lote com o print anexado. Só a chamada ao
Studio é trocada. Nada de cadastrar pela API de produtos nem de escrever SQL: perde-se a renovação,
o `print_id` e as notas `Importado: ...`.

O Unsloth Studio fica de fora (regra 9 do `CLAUDE.md`): nenhuma chamada a ele.

## Passos

1. **Banco certo e fila livre.** O Liquido roda como serviço systemd **de usuário**
   (`systemctl --user status liquido`), em `127.0.0.1:8456`, com o banco
   `backend/data/liquido.db` deste repositório (veja `LIQUIDO_DB` no unit; a porta 8000 desta máquina é
   de outro app). Confira `curl -s 127.0.0.1:8456/api/imports/status`:
   - `configurado: true` e `alcancavel: true`: o LLM está de volta. Prefira o upload normal pela tela.
   - `configurado: true` com o servidor fora do ar: o worker roda e pegaria os itens que o script
     enfileira. Pare o serviço (`systemctl --user stop liquido`) durante o passo 5 e suba de novo depois.
   - `configurado: false`: não há worker; o app rodando não disputa a fila.
   Pronto quando: você sabe qual `.db` recebe o lote e que nenhum worker vai tocar nele.

2. **Prints com nome.** Copie cada imagem para uma pasta do scratchpad com nome que diga a tela
   (`btg-cdb.png`, `btg-cra-cri.png`). Esse nome aparece no histórico de importações.

3. **Transcreva.** Leia `backend/app/imports/prompt_sistema.md`: ele é a especificação de cada campo
   e vale para você como vale para o modelo. Escreva `lote.json`:

   ```json
   [{"arquivo": "/abs/btg-cdb.png",
     "extracao": {"indicios": ["..."], "plataforma": "BTG", "ofertas": [{
       "tipo": "CDB", "emissor": "Banco Original", "nome_exibido": "CDB - Banco Original",
       "taxas": [{"rotulo": "Taxa", "texto": "117,00% do CDI"},
                 {"rotulo": "Taxa Eq. do CDB", "texto": "117,00% do CDI"}],
       "vencimento": "21/06/2027", "aplicacao_minima": "R$ 1.442,02", "liquidez": "DESCONHECIDA",
       "codigo": null, "juros": "No vencimento", "amortizacao": null}]}}]
   ```

   Monte o JSON com um script Python pequeno: aspas e acentos à mão erram fácil. Pronto quando: toda
   linha visível de cada print é um item de `ofertas`, inclusive as que serão ignoradas (Tesouro,
   debênture). O histórico mostra a contagem de ignorados.

4. **Dry run.** De `backend/`:

   ```bash
   .venv/bin/python ../.claude/skills/importar-prints/scripts/importar_extracao.py lote.json --dry-run
   ```

   Confira cada linha `CRIA` contra o print (tipo, indexador, taxa como fração, vencimento, mínimo,
   juros, amortização). Linhas `FALHA` e `IGNORA` têm de ter um motivo que você espera. Pronto
   quando: nenhuma linha surpreende e o usuário respondeu sobre cada oferta de tipo indefinido.

5. **Grave.** O mesmo comando sem `--dry-run`. O script copia o banco para
   `liquido.db.bak-AAAAMMDD-HHMMSS` antes e imprime as contagens por print e o id do lote.

6. **Relate** ao usuário: quantos foram criados e renovados por print, o que ficou de fora e por quê,
   e cada palpite que você fez (veja abaixo). Os `.bak-*` antigos podem ser apagados pelo usuário.

## Transcrever, não calcular

O `interpret.py` decide indexador, taxa, IR e liquidez. Você copia o texto da tela.

- **Taxa sem indexador é prefixado.** No BTG, a aba CRA/CRI mostra só `18,87% a.a.`. Os
  IPCA+ aparecem escritos (`IPCA + 8,15% a.a.`). Copie como está.
- **Coluna "Taxa Eq. do CDB"** entra em `taxas` com esse rótulo: o `selection.py` a descarta em
  produto isento e a funde com a taxa num CDB.
- **Liquidez**: as tabelas do BTG não mostram, então `DESCONHECIDA`. O selo "Mercado secundário" não
  é liquidez.
- **Tipo pelo código**, quando o nome não traz: `CRA0...` é CRA, `CRI0...` é CRI.
- **Tipo indefinido** (regra do usuário, 2026-12-07): oferta cujo nome não traz o tipo e cujo código
  também não diz (ex.: "VAMOS", código `24I01531614`, na aba CRA/CRI/CDCA; pode ser CRA, CRI ou CDCA)
  é descartada, mas **só depois de o usuário confirmar**. Antes do passo 5, liste cada uma (nome,
  código, taxa, vencimento) e pergunte; o usuário dá a palavra final. Confirmado o descarte, ela entra
  no lote como `OUTRO`; se ele disser o tipo, use o tipo dito.
- **Fora do escopo da importação** (viram `IGNORA` por desenho): Tesouro (vem do Tesouro Direto), LF,
  CDCA, CPR e fundos.
- **Debênture** (aba "Debêntures"; código como `ORIG22`, `ARTRB8`): `tipo` = `DEBENTURE`, `emissor` = o
  nome da linha, e **`selos`** com os selos de texto como aparecem (`["Sofisticado", "Isento IR",
  "Investidor Qualificado"]`). O script baixa o SND e a ANBIMA do dia (fontes gratuitas, com cache no
  banco do radar) e confere pelo código: o dry run mostra `isento_ir`, `publico` e as notas da
  conferência (`Taxa indicativa ANBIMA ...`, `isenção pelo selo da plataforma, não conferida no SND`).
  Uma linha `FALHA` com "Isenção divergente" ou "Indexador divergente" é para o usuário decidir:
  mostre os dois valores e pergunte. Sem selo "Isento IR" e fora do SND, entra como tributada.
- **Mesmo papel com outra taxa** (ex.: CRA BRF de 17,01% para 15,73%) gera produto novo: a renovação
  só casa com tipo, plataforma, indexador, taxa, vencimento e emissor iguais. Regra do usuário
  (2026-12-07): **fica o mais novo**. Depois de gravar, confirme que é o mesmo papel (mesmo `Código:`
  nas observações, mesmo vencimento e juros) e que a mudança é coerente (taxa caiu ↔ preço subiu,
  sem pagamento de cupom no meio); então apague o antigo com `ProductRepository.delete` (com o app
  parado, ou `DELETE /api/products/{id}`) e diga ao usuário. Se algo não bater, pergunte antes.

## Mudanças no pipeline

Se `ImportService._apply`, `interpret_offer` ou `RawExtraction` mudarem de assinatura, o script
quebra no dry run. Ajuste o script, não o domínio.
