import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Comparador } from "./Comparador";
import { api } from "../api/client";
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

vi.mock("../api/client", async (orig) => {
  const real = await orig<typeof import("../api/client")>();
  return {
    ...real,
    api: {
      simulate: vi.fn(),
      market: vi.fn(),
      refreshMarket: vi.fn(),
      settings: { get: vi.fn() },
    },
  };
});

const mocked = vi.mocked(api, true);

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <Comparador />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  mocked.simulate.mockResolvedValue(fixtureResponse);
  mocked.market.mockResolvedValue(fixtureResponse.mercado);
  mocked.refreshMarket.mockRejectedValue(new Error("boom"));
  mocked.settings.get.mockRejectedValue(new Error("offline"));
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
