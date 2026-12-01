# Selo de dominado clicável Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O selo de dominado leva ao investimento dominante; a tag "Importado por IA" some da UI.

**Architecture:** `ordering.ts` passa a devolver os dominantes de maior taxa; `Comparador` cuida de rolagem, destaque e popup; `ProductCard` só emite o clique.

**Tech Stack:** React, TypeScript, Tailwind, Radix Dialog, Vitest, Playwright. Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-01-selo-dominado-clicavel-design.md`

## Global Constraints

- Só frontend. UI em pt-BR. TDD. Sem rede nos testes. Não tocar no Unsloth. Não fazer push.
- Textos exatos: `Há opção melhor: <nome> →`, `Há N opções melhores →`.
- Prazo e nome não desempatam; empate = taxa líquida exata igual.

## Review Focus

1. Popup fechado por escolha: o Radix devolve o foco ao selo e desfaz a rolagem → foco e rolagem ficam no card escolhido. (Task 1)
2. Clique no selo também abrir os detalhes → não abre. (Task 1)
3. Segundo clique antes dos 2 s → o timer antigo não apaga o destaque novo. (Task 1)
4. Filtro esconde o dominante → selo some ou aponta para outro visível. (Task 1)
5. Produto só com alerta de IA → nenhum bloco de alertas vazio. (Task 2)

---

### Task 1: Selo clicável

**Files:** Modify em `frontend/src`: `lib/ordering.ts`, `components/ProductCard.tsx`, `pages/Comparador.tsx` e os `.test` de cada um; `test/setup.ts`. Create: `components/TiedDialog.tsx`. Modify: `frontend/e2e/comparador.spec.ts` se depender do texto antigo.

**Interfaces (Produces):**
- `dominantes(list: SimulationResult[]): Map<string, SimulationResult[]>`: só produtos dominados são chaves; o valor são os dominantes de maior taxa, na ordem de `list`. `dominados` passa a derivar dela, sem mudar de assinatura.
- `ProductCard`: sai `dominado`; entram `dominantes?: SimulationResult[]`, `onDominantes?: (d: SimulationResult[]) => void`, `destacado?: boolean`. O `<article>` recebe `id={"card-" + p.id}` e, se destacado, `data-destacado="true"` e `ring-2 ring-accent`.
- `TiedDialog({ items, hoje, onPick, onCancel }: { items: SimulationResult[] | null; hoje: string; onPick: (r: SimulationResult) => void; onCancel: () => void })`, título `Opções melhores`, visual do `ConfirmDelete` de `Produtos.tsx`, altura limitada com rolagem interna.

- [ ] **Step 1: testes que falham.** `ordering.test.ts`:

```ts
test("dominantes: só os de maior taxa, na ordem da lista; prazo não desempata", () => {
  const z = r("Z", { taxa: "0.13", prazo: 400 }), a = r("A", { taxa: "0.13", prazo: 300 });
  const m = r("M", { taxa: "0.12", prazo: 100 }), b = r("B", { taxa: "0.11", prazo: 500 });
  expect(dominantes([z, m, b, a]).get("B")!.map((x) => x.product.id)).toEqual(["Z", "A"]);
  expect(dominantes([b]).size).toBe(0);
});
```

`ProductCard.test.tsx`: com um dominante, botão `Há opção melhor: X →` chama `onDominantes` e não `onSelect`; com dois, `Há 2 opções melhores →`; lista vazia/ausente, sem selo. Adaptar o teste atual de `dominado`.

`Comparador.test.tsx` (stub de `scrollIntoView` em `setup.ts`):
- um dominante: clicar rola (`scrollIntoView` chamado no `#card-cdb-dom`, `data-destacado` presente, nenhum dialog); destaque some após 2 s;
- segundo clique aos 1,5 s: ainda destacado aos 2,5 s, sem destaque aos 3,5 s (do início);
- empate: abre dialog `Opções melhores` com os dois nomes; escolher um fecha, rola até ele e o foco fica no botão com o nome dele; Esc fecha sem rolar;
- filtro "Só isentos": adaptar o teste existente ao novo texto.

- [ ] **Step 2:** `cd frontend && npm test` → falham os novos.
- [ ] **Step 3: implementar.** Comparador chama `dominantes` sobre a lista **já ordenada** e filtrada de cada seção (indisponíveis continuam sem selo). Selo é `<button type="button">` irmão do botão do nome, com `relative z-10` para ficar acima do `after:absolute`, cores `bg-warn-bg text-warn`, nome longo truncado (`max-w-full truncate`). Ir até o card: `scrollIntoView({ block: "center", behavior })`, `behavior` `"auto"` com reduced motion (usar `window.matchMedia?.`), e foco no botão do nome com `{ preventScroll: true }`. No popup, fechar por escolha e executar a ida **em `onCloseAutoFocus` com `preventDefault()`**; cancelar mantém o comportamento padrão do Radix. Limpar o timer ao reiniciar e ao desmontar. `items` podem ficar velhos: se o card não existir, não fazer nada.
- [ ] **Step 4:** `npm test && npm run build` → tudo passa.
- [ ] **Step 5:** commit `feat(ui): selo de dominado leva ao investimento que o domina`.

### Task 2: Remover a tag de IA

**Files:** Modify: `frontend/src/components/ProductCard.tsx`, `ProductDetail.tsx` e testes; `frontend/src/lib/labels.ts`; `frontend/e2e/importar.spec.ts`.

**Interfaces (Produces):** `alertasVisiveis(alertas: Alert[]): Alert[]` em `labels.ts`, que remove `IMPORTADO_IA`. Manter o código no tipo e em `ALERT_META` (a API continua enviando).

- [ ] **Step 1: testes que falham.** Card e detalhe com `IMPORTADO_IA` + outro alerta: só o outro aparece. Só com `IMPORTADO_IA`: no detalhe não há região `Alertas`; no card não há texto `Importado por IA`. `Ver print` continua.
- [ ] **Step 2:** `npm test` → falham.
- [ ] **Step 3:** usar `alertasVisiveis` nos dois componentes, inclusive na condição de exibir o bloco. No e2e, trocar por `toHaveCount(0)`.
- [ ] **Step 4:** `npm test && npm run build && npx playwright test --trace off` → tudo passa.
- [ ] **Step 5:** commit `feat(ui): remove a tag 'Importado por IA'`.
