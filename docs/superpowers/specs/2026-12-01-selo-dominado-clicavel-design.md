# Selo de dominado clicável e remoção da tag de IA — design

Aprovado pelo usuário em 01/12/2026. Complementa `2026-11-24-horizonte-e-ordenacao-design.md` (a regra de
dominância não muda) e revoga o selo "importado por IA" de `2026-11-23-importacao-prints-design.md`, seção 9.

**Por quê:** saber que há opção melhor só ajuda se der para chegar nela.

## Comportamento

1. Entre os produtos que dominam o card (mesma seção, lista visível), valem os de **maior taxa líquida exata**.
   Nem prazo nem ordem alfabética desempatam.
   - **Um só:** selo `Há opção melhor: <nome> →`; o clique rola até o card dele e o destaca por 2 s.
   - **Empate:** selo `Há N opções melhores →`; o clique abre um popup com os nomes empatados, na ordem da
     lista na tela. Escolher um fecha o popup, rola até ele e o destaca. Fechar sem escolher não rola.
   - Clicar no selo não abre os detalhes; o resto do card continua abrindo.
2. A tag "Importado por IA" some do card e da lista de alertas dos detalhes. "Ver print" e a origem no backend ficam.

**Fora do escopo:** excluir produtos no Comparador (já existe em Produtos, decisão do usuário; em 2026-12-07 a gestão de produtos passou para o Comparador, modo Selecionar); backend.

## Abordagens

- **Rolar até o card** (escolhida pelo usuário) ou abrir os detalhes do dominante.
- **Frontend estende `ordering.ts`** (escolhida): respeita filtros. API informando o dominante: descartada, poderia
  apontar para card escondido.

## Decisões do implementador (orquestrador)

- Sob cada nome no popup, uma linha discreta com plataforma e prazo, para distinguir nomes iguais.
- Rolagem sem animação com `prefers-reduced-motion`. O foco de teclado acompanha a rolagem.
