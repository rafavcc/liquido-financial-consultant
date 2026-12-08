import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Comparador } from "./Comparador";
import { api } from "../api/client";
import type { ProductView } from "../api/types";
import { fixtureResponse, fixtureResult } from "../test/fixtures";

const mk = (id: string, nome: string, taxa: string, tipo: "CDB" | "LCI" = "CDB") => ({
  ...fixtureResult,
  product: { ...fixtureResult.product, id, nome, tipo },
  taxa_liquida_aa: taxa,
  valor_liquido: String(50000 * (1 + Number(taxa))),
});
const baixa = mk("baixa", "CDB Baixa", "0.10");
const alta = mk("alta", "CDB Alta", "0.14");
const cdb = mk("cdb-dom", "CDB Dominante", "0.13");
const lci = mk("lci-dom", "LCI Dominada", "0.11", "LCI");

// produto manual: mesmo id do card da fixture de simulação
const meu: ProductView = { ...fixtureResult.product, idade_dias: 3, expirada: false };
const outro: ProductView = { ...meu, id: "outro", nome: "CDB Outro", idade_dias: 0 };
const tesouroResult = {
  ...fixtureResult,
  product: { ...fixtureResult.product, id: "t1", nome: "Tesouro Selic 2029", tipo: "TESOURO_SELIC" as const, plataforma: "Tesouro Direto" },
};
const outroResult = { ...fixtureResult, product: { ...fixtureResult.product, id: "outro", nome: "CDB Outro" } };

vi.mock("../api/client", async (orig) => {
  const real = await orig<typeof import("../api/client")>();
  return {
    ...real,
    api: {
      simulate: vi.fn(),
      market: vi.fn(),
      refreshMarket: vi.fn(),
      settings: { get: vi.fn() },
      products: { list: vi.fn(), create: vi.fn(), update: vi.fn(), remove: vi.fn(), duplicate: vi.fn() },
    },
  };
});

const mocked = vi.mocked(api, true);

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidate = vi.spyOn(qc, "invalidateQueries");
  render(
    <QueryClientProvider client={qc}>
      <Comparador />
    </QueryClientProvider>,
  );
  return { invalidate };
}

beforeEach(() => {
  localStorage.clear();
  mocked.simulate.mockResolvedValue(fixtureResponse);
  mocked.market.mockResolvedValue(fixtureResponse.mercado);
  mocked.refreshMarket.mockRejectedValue(new Error("boom"));
  mocked.settings.get.mockRejectedValue(new Error("offline"));
  mocked.products.list.mockResolvedValue([meu]);
  mocked.products.update.mockResolvedValue(meu);
  mocked.products.remove.mockResolvedValue(undefined);
  mocked.products.duplicate.mockResolvedValue(meu);
});

test("falha ao atualizar o mercado mostra mensagem", async () => {
  setup();
  await screen.findByText("CDB Banco Alfa");
  await userEvent.click(screen.getByLabelText("Atualizar dados de mercado"));
  expect(await screen.findByText("Não foi possível atualizar os dados de mercado.")).toBeInTheDocument();
});

test("apagar o valor esconde os cards e mostra a validação", async () => {
  setup();
  await screen.findByText("CDB Banco Alfa");
  await userEvent.clear(screen.getByLabelText("Quanto você quer investir?"));
  await waitFor(() => expect(screen.queryByText("CDB Banco Alfa")).toBeNull(), { timeout: 2000 });
  expect(screen.getByText("Informe um valor maior que zero.")).toBeInTheDocument();
});

test("clicar no card abre o detalhe e Escape fecha", async () => {
  setup();
  await userEvent.click(await screen.findByRole("button", { name: "CDB Banco Alfa" }));
  expect(await screen.findByRole("dialog", { name: "CDB Banco Alfa" })).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("sem data: esconde a data, chama a API com SEM_DATA e ordena por taxa", async () => {
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, horizonte: "SEM_DATA", data_alvo: null, vence_ate_data: [baixa, alta] });
  setup();
  await userEvent.click(await screen.findByRole("radio", { name: "Sem data" }));
  expect(screen.queryByLabelText("Preciso do dinheiro em")).toBeNull();
  await waitFor(() => expect(mocked.simulate).toHaveBeenLastCalledWith(expect.any(String), "SEM_DATA", null, expect.anything()));
  expect((screen.getByLabelText("Ordenar por") as HTMLSelectElement).value).toBe("TAXA");
  const titulos = (await screen.findAllByRole("article")).map((a) => a.querySelector("h3")?.textContent);
  expect(titulos).toEqual([alta.product.nome, baixa.product.nome]);
});

test("1 ano mostra a data resolvida pelo backend", async () => {
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, horizonte: "UM_ANO", data_alvo: "2027-11-19" });
  setup();
  await userEvent.click(await screen.findByRole("radio", { name: "1 ano" }));
  expect(await screen.findByText(/Resgate em 19\/11\/2027/)).toBeInTheDocument();
});

test("selo de dominado respeita o filtro", async () => {
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [cdb, lci] });
  setup();
  expect(await screen.findByText("Há opção melhor: CDB Dominante →")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Só isentos" }));
  expect(screen.queryByText(/Há opção melhor/)).toBeNull();
});

describe("selo clicável", () => {
  let scroll: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll as unknown as typeof Element.prototype.scrollIntoView;
  });
  afterEach(() => {
    vi.useRealTimers();
  });
  const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  const fake = () => vi.useFakeTimers({ shouldAdvanceTime: true });
  const user = () => userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const card = () => document.getElementById("card-cdb-dom")!;

  test("um dominante: rola, destaca por 2 s e não abre dialog", async () => {
    mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [cdb, lci] });
    fake();
    setup();
    await user().click(await screen.findByRole("button", { name: "Há opção melhor: CDB Dominante →" }));
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(scroll.mock.contexts[0]).toBe(card());
    expect(card()).toHaveAttribute("data-destacado", "true");
    expect(screen.queryByRole("dialog")).toBeNull();
    await tick(2100);
    expect(card()).not.toHaveAttribute("data-destacado");
  });

  test("um dominante: o foco vai para o botão do nome dele", async () => {
    mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [cdb, lci] });
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "Há opção melhor: CDB Dominante →" }));
    expect(screen.getByRole("button", { name: "CDB Dominante" })).toHaveFocus();
  });

  describe("rolagem e movimento reduzido", () => {
    const original = window.matchMedia;
    afterEach(() => {
      window.matchMedia = original;
    });
    const stub = (matches: boolean) => {
      window.matchMedia = vi.fn().mockReturnValue({ matches }) as unknown as typeof window.matchMedia;
    };
    const clicar = async () => {
      mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [cdb, lci] });
      setup();
      await userEvent.click(await screen.findByRole("button", { name: "Há opção melhor: CDB Dominante →" }));
    };

    test("com prefers-reduced-motion a rolagem é instantânea (auto)", async () => {
      stub(true);
      await clicar();
      expect(scroll).toHaveBeenCalledWith({ block: "center", behavior: "auto" });
    });

    test("sem prefers-reduced-motion a rolagem é suave (smooth)", async () => {
      stub(false);
      await clicar();
      expect(scroll).toHaveBeenCalledWith({ block: "center", behavior: "smooth" });
    });
  });

  test("segundo clique antes dos 2 s: o timer antigo não apaga o destaque novo", async () => {
    mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [cdb, lci] });
    fake();
    setup();
    const u = user();
    const selo = await screen.findByRole("button", { name: "Há opção melhor: CDB Dominante →" });
    await u.click(selo);
    await tick(1500);
    await u.click(selo);
    await tick(1000); // 2,5 s do início
    expect(card()).toHaveAttribute("data-destacado", "true");
    await tick(1000); // 3,5 s do início
    expect(card()).not.toHaveAttribute("data-destacado");
  });

  const empate = () => {
    const a = mk("a-emp", "CDB Empate A", "0.13"), b = mk("b-emp", "CDB Empate B", "0.13");
    mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [a, b, lci] });
  };

  test("empate: dialog lista os nomes; escolher rola e deixa o foco no card escolhido", async () => {
    empate();
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "Há 2 opções melhores →" }));
    const dlg = await screen.findByRole("dialog", { name: "Opções melhores" });
    expect(within(dlg).getByText("CDB Empate A")).toBeInTheDocument();
    await userEvent.click(within(dlg).getByRole("button", { name: /CDB Empate B/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll.mock.contexts[0]).toBe(document.getElementById("card-b-emp"));
    expect(document.getElementById("card-b-emp")).toHaveAttribute("data-destacado", "true");
    expect(screen.getByRole("button", { name: "CDB Empate B" })).toHaveFocus();
  });

  test("empate: o popup lista os nomes na ordem da lista na tela, não na alfabética", async () => {
    // B paga mais em valor líquido (mesma taxa), então fica antes de A na tela.
    const a = { ...mk("a-emp", "CDB Empate A", "0.13"), valor_liquido: "56500" };
    const b = { ...mk("b-emp", "CDB Empate B", "0.13"), valor_liquido: "56600" };
    mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [a, b, lci] });
    setup();
    const naTela = (await screen.findAllByRole("article")).map((x) => x.querySelector("h3")?.textContent);
    expect(naTela.indexOf("CDB Empate B")).toBeLessThan(naTela.indexOf("CDB Empate A"));
    await userEvent.click(await screen.findByRole("button", { name: "Há 2 opções melhores →" }));
    const dlg = await screen.findByRole("dialog", { name: "Opções melhores" });
    const nomes = within(dlg).getAllByRole("button").map((x) => x.querySelector("span")?.textContent).filter(Boolean);
    expect(nomes).toEqual(["CDB Empate B", "CDB Empate A"]);
  });

  test("empate: Esc fecha sem rolar", async () => {
    empate();
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "Há 2 opções melhores →" }));
    await screen.findByRole("dialog", { name: "Opções melhores" });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(scroll).not.toHaveBeenCalled();
  });
});

test("localStorage inválido cai no padrão", async () => {
  localStorage.setItem("liquido.horizonte", "XYZ");
  localStorage.setItem("liquido.ordenacao", "ABC");
  setup();
  expect(await screen.findByRole("radio", { name: "Escolher data" })).toHaveAttribute("aria-checked", "true");
  expect((screen.getByLabelText("Ordenar por") as HTMLSelectElement).value).toBe("VALOR_LIQUIDO");
});

test("sem data: não resgatável em vence_depois continua visível", async () => {
  const preso = { ...mk("preso", "CDB Preso", "0.12"), secao: "VENCE_DEPOIS" as const, resgatavel: false };
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, horizonte: "SEM_DATA", data_alvo: null, vence_ate_data: [alta], vence_depois: [preso] });
  setup();
  await userEvent.click(await screen.findByRole("radio", { name: "Sem data" }));
  expect(await screen.findByText("CDB Preso")).toBeInTheDocument();
});

test("ao trocar o horizonte, a data resolvida antiga não aparece", async () => {
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, horizonte: "UM_ANO", data_alvo: "2027-11-19" });
  setup();
  await userEvent.click(await screen.findByRole("radio", { name: "1 ano" }));
  expect(await screen.findByText(/Resgate em 19\/11\/2027/)).toBeInTheDocument();
  mocked.simulate.mockReturnValue(new Promise(() => {}));
  await userEvent.click(screen.getByRole("radio", { name: "2 anos" }));
  await waitFor(() => expect(screen.queryByText(/Resgate em/)).toBeNull());
});

// ---------- gestão de produtos (modo Selecionar) ----------

async function selecionar(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole("button", { name: "CDB Banco Alfa" });
  await user.click(screen.getByRole("button", { name: "Selecionar" }));
}

test("Selecionar liga o modo; tocar no card marca e não abre o detalhe; Cancelar sai", async () => {
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  expect(screen.getByRole("button", { name: "Cancelar" })).toBeInTheDocument();
  const card = screen.getByRole("button", { name: "CDB Banco Alfa" });
  expect(card).toHaveAttribute("aria-pressed", "false");
  await user.click(card);
  expect(card).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByText("1 selecionado")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Cancelar" }));
  expect(screen.getByRole("button", { name: "Selecionar" })).toBeInTheDocument();
  expect(screen.queryByText("1 selecionado")).toBeNull();
  expect(screen.queryByTestId("card-checkbox")).toBeNull();
});

test("Esc sai do modo Selecionar e limpa a seleção", async () => {
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.keyboard("{Escape}");
  expect(screen.getByRole("button", { name: "Selecionar" })).toBeInTheDocument();
  expect(screen.queryByText("1 selecionado")).toBeNull();
});

test("card do Tesouro não é selecionável no modo Selecionar", async () => {
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [fixtureResult, tesouroResult] });
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  const t = screen.getByRole("button", { name: "Tesouro Selic 2029" });
  expect(t).toBeDisabled();
  expect(t).not.toHaveAttribute("aria-pressed");
  expect(screen.getAllByTestId("card-checkbox")).toHaveLength(1);
});

test("Editar só aparece com 1 selecionado e abre o formulário preenchido", async () => {
  mocked.products.list.mockResolvedValue([meu, outro]);
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [fixtureResult, outroResult] });
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "CDB Outro" }));
  expect(screen.getByText("2 selecionados")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Editar" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Duplicar" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "CDB Outro" }));
  await user.click(screen.getByRole("button", { name: "Editar" }));
  const dialog = screen.getByRole("dialog", { name: "Editar produto" });
  expect(within(dialog).getByLabelText("Nome")).toHaveValue("CDB Banco Alfa");
  expect(within(dialog).getByLabelText("Taxa")).toHaveValue("112");
});

test("editar produto envia disponivel_ate e mostra Registrado em", async () => {
  mocked.products.list.mockResolvedValue([{ ...meu, data_registro: "2026-11-20", disponivel_ate: "2026-12-10" }]);
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "Editar" }));
  const dialog = screen.getByRole("dialog", { name: "Editar produto" });
  expect(within(dialog).getByLabelText("Disponível até")).toHaveValue("2026-12-10");
  expect(within(dialog).getByText("Registrado em 20/11/2026")).toBeInTheDocument();
});

test("Duplicar chama a API", async () => {
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "Duplicar" }));
  await waitFor(() => expect(mocked.products.duplicate).toHaveBeenCalledWith("exemplo-01"));
});

test("Desativar faz PUT com o produto inteiro e invalida produtos e simulação", async () => {
  const user = userEvent.setup();
  const { invalidate } = setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  expect(screen.queryByRole("button", { name: "Ativar" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Desativar" }));
  await waitFor(() =>
    expect(mocked.products.update).toHaveBeenCalledWith("exemplo-01", expect.objectContaining({ id: "exemplo-01", ativo: false, taxa: "1.12" })),
  );
  const [, dados] = mocked.products.update.mock.calls[0];
  expect(dados).not.toHaveProperty("idade_dias");
  expect(dados).not.toHaveProperty("expirada");
  await waitFor(() => {
    const keys = invalidate.mock.calls.map((c) => (c[0] as { queryKey: unknown[] }).queryKey[0]);
    expect(keys).toEqual(expect.arrayContaining(["products", "simulate"]));
  });
});

test("Ativar aparece só para seleção inativa; seleção mista esconde Ativar e Desativar", async () => {
  const inativo: ProductView = { ...outro, ativo: false };
  mocked.products.list.mockResolvedValue([meu, inativo]);
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "Mostrar inativos e expirados" }));
  await user.click(screen.getByRole("button", { name: /CDB Outro/ }));
  expect(screen.getByRole("button", { name: "Ativar" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Desativar" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  expect(screen.queryByRole("button", { name: "Ativar" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Desativar" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "Ativar" }));
  await waitFor(() => expect(mocked.products.update).toHaveBeenCalledWith("outro", expect.objectContaining({ ativo: true })));
});

test("Excluir 2 produtos pede confirmação, remove em sequência e invalida a simulação", async () => {
  mocked.products.list.mockResolvedValue([meu, outro]);
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [fixtureResult, outroResult] });
  const user = userEvent.setup();
  const { invalidate } = setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "CDB Outro" }));
  await user.click(screen.getByRole("button", { name: "Excluir" }));
  const dialog = screen.getByRole("dialog", { name: "Excluir 2 produtos?" });
  expect(mocked.products.remove).not.toHaveBeenCalled();
  await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));
  expect(mocked.products.remove).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Excluir" }));
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Excluir" }));
  await waitFor(() => expect(mocked.products.remove).toHaveBeenCalledTimes(2));
  expect(mocked.products.remove).toHaveBeenNthCalledWith(1, "exemplo-01");
  expect(mocked.products.remove).toHaveBeenNthCalledWith(2, "outro");
  await waitFor(() => {
    const keys = invalidate.mock.calls.map((c) => (c[0] as { queryKey: unknown[] }).queryKey[0]);
    expect(keys).toEqual(expect.arrayContaining(["products", "simulate"]));
  });
  await waitFor(() => expect(screen.getByRole("button", { name: "Selecionar" })).toBeInTheDocument());
});

test("erro da API ao excluir aparece no alerta", async () => {
  const { ApiError } = await import("../api/client");
  mocked.products.remove.mockRejectedValue(new ApiError(409, ["Produto em uso."]));
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "Excluir" }));
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Excluir" }));
  expect(await screen.findByText("Produto em uso.")).toBeInTheDocument();
});

const velha: ProductView = { ...meu, id: "velha", nome: "CDB Velho", idade_dias: 40, expirada: true };
const exemplo: ProductView = { ...meu, id: "ex", nome: "LCI Exemplo", tipo: "LCI", exemplo: true, ativo: false, idade_dias: null };

test("Inativos e expirados: recolhida por padrão, com chips e idade; toque abre Editar", async () => {
  mocked.products.list.mockResolvedValue([meu, velha, exemplo]);
  const user = userEvent.setup();
  setup();
  const sec = await screen.findByRole("region", { name: "Inativos e expirados" });
  expect(within(sec).queryByText("CDB Velho")).toBeNull();
  await user.click(within(sec).getByRole("button", { name: "Mostrar inativos e expirados" }));
  const itens = within(sec).getAllByRole("listitem");
  expect(itens).toHaveLength(2);
  expect(within(sec).getByText("expirada")).toBeInTheDocument();
  expect(within(sec).getByText("Inativo")).toBeInTheDocument();
  expect(within(sec).getByText("Exemplo")).toBeInTheDocument();
  expect(within(sec).getByText(/há 40 dias/)).toBeInTheDocument();
  expect(itens[0].className).toMatch(/opacity|grayscale/);
  expect(within(sec).queryByRole("switch")).toBeNull();
  await user.click(within(sec).getByRole("button", { name: "Editar CDB Velho" }));
  const dialog = screen.getByRole("dialog", { name: "Editar produto" });
  expect(within(dialog).getByLabelText("Nome")).toHaveValue("CDB Velho");
});

test("Inativos e expirados mostra a idade: hoje, há 1 dia, há N dias", async () => {
  const base = { ...meu, ativo: false };
  mocked.products.list.mockResolvedValue([
    { ...base, id: "a", nome: "A", idade_dias: 0 },
    { ...base, id: "b", nome: "B", idade_dias: 1 },
    { ...base, id: "c", nome: "C", idade_dias: 3 },
  ]);
  const user = userEvent.setup();
  setup();
  await user.click(await screen.findByRole("button", { name: "Mostrar inativos e expirados" }));
  expect(screen.getByText(/· hoje/)).toBeInTheDocument();
  expect(screen.getByText(/· há 1 dia/)).toBeInTheDocument();
  expect(screen.getByText(/· há 3 dias/)).toBeInTheDocument();
});

test("seção Inativos e expirados some quando não há nenhum", async () => {
  setup();
  await screen.findByRole("button", { name: "CDB Banco Alfa" });
  expect(screen.queryByRole("region", { name: "Inativos e expirados" })).toBeNull();
});

test("no modo Selecionar, tocar num inativo marca em vez de abrir Editar", async () => {
  mocked.products.list.mockResolvedValue([meu, velha]);
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "Mostrar inativos e expirados" }));
  const item = screen.getByRole("button", { name: /CDB Velho/ });
  await user.click(item);
  expect(item).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("estado vazio oferece cadastrar o primeiro produto", async () => {
  mocked.products.list.mockResolvedValue([]);
  const user = userEvent.setup();
  setup();
  expect(await screen.findByText("Nenhum produto cadastrado")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Cadastrar primeiro produto" }));
  expect(screen.getByRole("dialog", { name: "Novo produto" })).toBeInTheDocument();
});

test("Novo produto abre o formulário vazio", async () => {
  const user = userEvent.setup();
  setup();
  await user.click(await screen.findByRole("button", { name: "Novo produto" }));
  const dialog = screen.getByRole("dialog", { name: "Novo produto" });
  expect(within(dialog).getByLabelText("Nome")).toHaveValue("");
});

test("seleção descarta cards que sumiram por filtro ou seção recolhida", async () => {
  const lci = { ...fixtureResult, product: { ...fixtureResult.product, id: "lci-x", nome: "LCI X", tipo: "LCI" as const } };
  mocked.products.list.mockResolvedValue([meu, { ...meu, id: "lci-x", nome: "LCI X", tipo: "LCI" }]);
  mocked.simulate.mockResolvedValue({ ...fixtureResponse, vence_ate_data: [fixtureResult, lci] });
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "CDB Banco Alfa" }));
  await user.click(screen.getByRole("button", { name: "LCI X" }));
  expect(screen.getByText("2 selecionados")).toBeInTheDocument();
  await user.click(within(screen.getByRole("region", { name: "Filtros" })).getByRole("button", { name: "CDB" }));
  expect(screen.queryByRole("button", { name: "LCI X" })).toBeNull();
  expect(await screen.findByText("1 selecionado")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Editar" })).toBeInTheDocument();
});

test("recolher Inativos e expirados descarta os selecionados de lá", async () => {
  const velha: ProductView = { ...meu, id: "velha", nome: "CDB Velho", expirada: true };
  mocked.products.list.mockResolvedValue([meu, velha]);
  const user = userEvent.setup();
  setup();
  await selecionar(user);
  await user.click(screen.getByRole("button", { name: "Mostrar inativos e expirados" }));
  await user.click(screen.getByRole("button", { name: /CDB Velho/ }));
  expect(screen.getByText("1 selecionado")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Recolher inativos e expirados" }));
  expect(screen.queryByText("1 selecionado")).toBeNull();
});
