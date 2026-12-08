import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ProductCard } from "./ProductCard";
import { indexLabel } from "../lib/labels";
import { fixtureResult } from "../test/fixtures";


test("ProductCard mostra alerta de projeção e posição", () => {
  render(<ProductCard result={{ ...fixtureResult, valor_liquido: "71840.10" }} rank={1} />);
  expect(screen.getByText("#1")).toBeInTheDocument();
  expect(screen.getByText(/Depende de projeção/)).toBeInTheDocument();
  expect(screen.getByText("R$ 71.840,10")).toBeInTheDocument();
  expect(screen.getByText("112% do CDI")).toBeInTheDocument();
  expect(screen.getByText("+43,68%")).toBeInTheDocument();
  expect(screen.getByText(/11,80% a\.a\. líquido/)).toBeInTheDocument();
});

test("ProductCard dispara onSelect ao clicar", async () => {
  const onSelect = vi.fn();
  render(<ProductCard result={fixtureResult} rank={2} onSelect={onSelect} />);
  await userEvent.click(screen.getByRole("button"));
  expect(onSelect).toHaveBeenCalledWith(fixtureResult);
});

test("ProductCard de LCI mostra isenção de IR e sem posição na seção vermelha", () => {
  const lci = { ...fixtureResult, product: { ...fixtureResult.product, tipo: "LCI" as const }, secao: "VENCE_DEPOIS" as const };
  render(<ProductCard result={lci} />);
  expect(screen.getByText("Isento de IR")).toBeInTheDocument();
  expect(screen.queryByText(/^#/)).toBeNull();
});

test.each([
  ["PCT_CDI", "1.12", "112% do CDI"],
  ["CDI_MAIS", "0.012", "CDI + 1,20%"],
  ["IPCA_MAIS", "0.07", "IPCA + 7,00%"],
  ["PRE", "0.142", "Pré 14,20%"],
  ["SELIC", "0.0005", "Selic + 0,05%"],
] as const)("indexLabel %s", (indexador, taxa, esperado) => {
  expect(indexLabel(indexador, taxa)).toBe(esperado);
});

test("rentabilidade negativa mostra sinal de menos e tom de perda, sem '+'", () => {
  render(<ProductCard result={{ ...fixtureResult, rentab_liquida: "-0.0193", taxa_liquida_aa: "-0.289" }} rank={1} />);
  const chip = screen.getByText("−1,93%");
  expect(chip).toHaveClass("text-neg");
  expect(screen.queryByText(/\+/)).toBeNull();
  expect(screen.getByText(/−28,90% a\.a\. líquido/)).toBeInTheDocument();
});

test("produto vencido mostra a mensagem com a data na seção de indisponíveis", () => {
  const vencido = {
    ...fixtureResult, secao: "INDISPONIVEL" as const, resgatavel: false, valor_liquido: null, valor_bruto: null,
    rentab_liquida: null, taxa_liquida_aa: null,
    alertas: [{ code: "VENCIDO" as const, message: "Produto vencido em 10/11/2026 — atualize ou exclua" }],
  };
  render(<ProductCard result={vencido} />);
  expect(screen.getByText(/Produto vencido em 10\/11\/2026 — atualize ou exclua/)).toBeInTheDocument();
});

test("destaque taxa mostra taxa grande, valor e data de saída", () => {
  render(<ProductCard result={{ ...fixtureResult, valor_liquido: "71840.10" }} destaque="taxa" />);
  expect(screen.getByText("11,80% a.a.")).toBeInTheDocument();
  expect(screen.getByText("R$ 71.840,10 em 16/11/2028")).toBeInTheDocument();
});

test("selo de dominado com um dominante chama onDominantes e não onSelect", async () => {
  const dom = { ...fixtureResult, product: { ...fixtureResult.product, id: "x", nome: "CDB Melhor" } };
  const onSelect = vi.fn(), onDominantes = vi.fn();
  render(<ProductCard result={fixtureResult} dominantes={[dom]} onDominantes={onDominantes} onSelect={onSelect} hoje="2026-11-24" />);
  await userEvent.click(screen.getByRole("button", { name: "Há opção melhor: CDB Melhor →" }));
  expect(onDominantes).toHaveBeenCalledWith([dom]);
  expect(onSelect).not.toHaveBeenCalled();
  expect(screen.getByText("Preso até 15/11/2028")).toBeInTheDocument();
});

test("selo com empate mostra a contagem", () => {
  const d = (id: string) => ({ ...fixtureResult, product: { ...fixtureResult.product, id, nome: id } });
  render(<ProductCard result={fixtureResult} dominantes={[d("a"), d("b")]} />);
  expect(screen.getByRole("button", { name: "Há 2 opções melhores →" })).toBeInTheDocument();
});

test("sem dominantes (ausente ou vazio) não há selo", () => {
  const { rerender } = render(<ProductCard result={fixtureResult} />);
  expect(screen.queryByText(/opç/)).toBeNull();
  rerender(<ProductCard result={fixtureResult} dominantes={[]} />);
  expect(screen.queryByText(/opç/)).toBeNull();
});

test("destacado marca o card e id é card-<id>", () => {
  const { container } = render(<ProductCard result={fixtureResult} destacado />);
  const art = container.querySelector("article")!;
  expect(art).toHaveAttribute("id", "card-exemplo-01");
  expect(art).toHaveAttribute("data-destacado", "true");
});

test("não repete o vencimento quando o prazo de saída já mostra a mesma data", () => {
  render(<ProductCard result={fixtureResult} hoje="2026-11-24" />);
  expect(screen.getByText("Preso até 15/11/2028")).toBeInTheDocument();
  expect(screen.queryByText("Vence 15/11/2028")).toBeNull();
});

test("com liquidez diária mostra o prazo e o vencimento", () => {
  const diaria = { ...fixtureResult, prazo_saida_dias: 0, product: { ...fixtureResult.product, liquidez: "DIARIA" as const } };
  render(<ProductCard result={diaria} hoje="2026-11-24" />);
  expect(screen.getByText("Liquidez diária")).toBeInTheDocument();
  expect(screen.getByText("Vence 15/11/2028")).toBeInTheDocument();
});

test("FGC em verde quando coberto e em vermelho quando sem cobertura; Tesouro com selo próprio", () => {
  const { unmount } = render(<ProductCard result={fixtureResult} />);
  expect(screen.getByText("FGC")).toHaveClass("text-pos");
  unmount();
  const cri = { ...fixtureResult, product: { ...fixtureResult.product, tipo: "CRI" as const, cobertura: "NENHUMA" as const } };
  const { unmount: u2 } = render(<ProductCard result={cri} />);
  expect(screen.getByText("Sem FGC")).toHaveClass("text-neg");
  expect(screen.queryByText("FGC")).toBeNull();
  expect(screen.getByTitle("Sem cobertura do FGC")).toBeInTheDocument();
  u2();
  const tesouro = { ...fixtureResult, product: { ...fixtureResult.product, tipo: "TESOURO_SELIC" as const, cobertura: "TESOURO" as const } };
  render(<ProductCard result={tesouro} />);
  expect(screen.queryByText("FGC")).toBeNull();
  expect(screen.getByTitle("Garantido pelo Tesouro Nacional")).toHaveTextContent("Tesouro");
  expect(screen.getByTitle("Garantido pelo Tesouro Nacional")).toHaveClass("text-pos");
});

test("alerta IMPORTADO_IA não aparece no card; os outros continuam", () => {
  const r = { ...fixtureResult, alertas: [{ code: "IMPORTADO_IA" as const, message: "Importado por IA" }, { code: "PROJECAO" as const, message: "Depende de projeção" }] };
  render(<ProductCard result={r} rank={1} />);
  expect(screen.queryByText("Importado por IA")).toBeNull();
  expect(screen.getByText(/Depende de projeção/)).toBeInTheDocument();
});

test("só com IMPORTADO_IA o card não renderiza bloco de alertas vazio", () => {
  const r = { ...fixtureResult, alertas: [{ code: "IMPORTADO_IA" as const, message: "Importado por IA" }] };
  const { container } = render(<ProductCard result={r} rank={1} />);
  expect(screen.queryByText("Importado por IA")).toBeNull();
  expect(container.querySelector("div.mt-3.flex.flex-wrap.gap-1\\.5")).toBeNull();
});

test("fundo indisponível (sem prazo de saída calculado) ainda mostra o D+N", () => {
  const fundo = {
    ...fixtureResult, secao: "INDISPONIVEL" as const, prazo_saida_dias: null,
    product: { ...fixtureResult.product, tipo: "FUNDO_RF" as const, prazo_resgate_dias: 30 },
  };
  render(<ProductCard result={fundo} />);
  expect(screen.getByText("D+30")).toBeInTheDocument();
});

test("debênture tributada mostra Tributada e Sem FGC; isenta mostra Isento de IR", () => {
  const deb = (isento_ir: boolean, publico: "QUALIFICADO" | null = null) => ({
    ...fixtureResult,
    product: { ...fixtureResult.product, tipo: "DEBENTURE" as const, cobertura: "NENHUMA" as const, isento_ir, publico },
  });
  const { unmount } = render(<ProductCard result={deb(false)} />);
  expect(screen.getByText("Tributada")).toBeInTheDocument();
  expect(screen.getByText("Sem FGC")).toBeInTheDocument();
  expect(screen.queryByText("Isento de IR")).toBeNull();
  unmount();
  render(<ProductCard result={deb(true, "QUALIFICADO")} />);
  expect(screen.getByText("Isento de IR")).toBeInTheDocument();
  expect(screen.queryByText("Tributada")).toBeNull();
  expect(screen.getByText("Qualificado")).toHaveAttribute(
    "title", "Só para investidor qualificado: a plataforma pode pedir o termo de declaração",
  );
});

test("ProductCard sem props de seleção: sem checkbox nem aria-pressed", () => {
  render(<ProductCard result={fixtureResult} />);
  expect(screen.queryByTestId("card-checkbox")).toBeNull();
  expect(screen.getByRole("button")).not.toHaveAttribute("aria-pressed");
});

test("ProductCard em modo seleção: checkbox, aria-pressed e alterna em vez de abrir o detalhe", async () => {
  const onSelect = vi.fn();
  const onToggleSelect = vi.fn();
  render(<ProductCard result={fixtureResult} onSelect={onSelect} selectionMode selectable selected onToggleSelect={onToggleSelect} />);
  expect(screen.getByTestId("card-checkbox")).toBeInTheDocument();
  const btn = screen.getByRole("button");
  expect(btn).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(btn);
  expect(onToggleSelect).toHaveBeenCalledWith(fixtureResult.product.id);
  expect(onSelect).not.toHaveBeenCalled();
});

test("ProductCard não editável em modo seleção fica esmaecido e sem checkbox", () => {
  render(<ProductCard result={fixtureResult} selectionMode />);
  expect(screen.queryByTestId("card-checkbox")).toBeNull();
  expect(screen.getByRole("button")).toBeDisabled();
  expect(screen.getByRole("article").className).toMatch(/opacity-50/);
});

test("selo de dominância fica inerte em modo seleção", () => {
  const dom = { ...fixtureResult, product: { ...fixtureResult.product, id: "x", nome: "Outro" } };
  render(<ProductCard result={fixtureResult} dominantes={[dom]} onDominantes={vi.fn()} selectionMode selectable />);
  expect(screen.getByRole("button", { name: /Há opção melhor/ })).toBeDisabled();
});
