import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { FgcGrupo, FgcView } from "../api/types";
import { Fgc } from "./Fgc";

vi.mock("../api/client", async (orig) => {
  const real = await orig<typeof import("../api/client")>();
  return {
    ...real,
    api: { fgc: vi.fn(), fgcVincular: vi.fn(), fgcDesvincular: vi.fn(), fgcJuntar: vi.fn(), fgcSeparar: vi.fn(), fgcInstituicoes: vi.fn(), fgcAtualizarBase: vi.fn() },
  };
});
const mocked = vi.mocked(api, true);

const grupo = (g: Partial<FgcGrupo>): FgcGrupo => ({
  chave: "C0080336", rotulo: "BANCO BTG PACTUAL S.A.", instituicoes: ["BANCO BTG PACTUAL S.A.", "BANCO PAN S.A."], vinculado: true, inativo: false,
  total: "80000.00", pct_limite: "0.3200", folga: "170000.00", status: "ok", emissores: ["Banco Pan S.A."], emissores_auto: ["Banco Pan S.A."],
  posicoes: [{ nome: "LCA Pan 94% CDI", instituicao: "btg", valor: "80000.00", data: "2026-11-30" }], ...g,
});

const VIEW: FgcView = {
  disponivel: true, motivo: null, limite: "250000", aviso_pct: "0.80",
  grupos: [
    grupo({ chave: "MERGE:1", rotulo: "J&F", total: "238400.00", pct_limite: "0.9536", folga: "11600.00", status: "aviso", emissores: ["Banco Original S.A.", "PicPay Bank"],
      posicoes: [{ nome: "CDB Original 107% CDI", instituicao: "xp", valor: "120100.00", data: "2026-11-30" }] }),
    grupo({}),
    grupo({ chave: "C0080460", rotulo: "OMNI S.A. - CREDITO FINANCIAMENTO E INVESTIMENTO", total: "60000.00", pct_limite: "0.2400", folga: "190000.00", posicoes: [] }),
    grupo({ chave: "NAME:banco gama", rotulo: "Banco Gama S.A.", vinculado: false, total: "50000.00", pct_limite: "0.2000", folga: "200000.00", posicoes: [] }),
  ],
  sem_vinculo: [
    { chave: "INST:11111111", nomes: ["Banco Gama S.A.", "BANCO GAMA"], total: "50000.00", provavel: "BANCO GAMA S.A.", ja_tem: "50000.00",
      ofertas: ["CDB Gama 2028"],
      sugestoes: [{ cod_inst: "11111111", nome: "BANCO GAMA S.A.", segmento: "Banco Múltiplo", ativa: true, data_base: "202606" }] },
    { chave: "C0080336", nomes: ["BTG PACTUAL"], total: "0", provavel: "BANCO BTG PACTUAL S.A.", ja_tem: "80000.00", ofertas: ["CDB BTG 2030"],
      sugestoes: [{ cod_inst: "30306294", nome: "BANCO BTG PACTUAL S.A.", segmento: "Banco Múltiplo", ativa: true, data_base: "202606" }] },
  ],
  totais: { coberto: "428400.00", protegido: "428400.00", teto_4_anos: "1000000", excede_teto: false },
  base: { data_base: "2026-06", verificado_em: "2026-12-07T12:00:00+00:00", erro: null, desatualizada: false },
  juncoes: [{ id: 1, rotulo: "J&F", membros: ["C0080903", "C0088022"] }],
};

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <Fgc />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocked.fgc.mockResolvedValue(VIEW);
});

test("grupos em ordem de % do limite, com total, percentual e folga", async () => {
  setup();
  const linhas = await screen.findAllByTestId("fgc-grupo");
  expect(linhas[0]).toHaveTextContent("J&F");
  expect(linhas[0]).toHaveTextContent("R$ 238.400,00");
  expect(linhas[0]).toHaveTextContent("95,4%");
  expect(linhas[0]).toHaveTextContent("folga R$ 11.600,00");
  expect(linhas[1]).toHaveTextContent("BANCO BTG PACTUAL S.A.");
  expect(linhas[3]).toHaveTextContent("Banco Gama S.A.sem vínculo"); // todos os grupos têm barra, vinculados ou não
  expect(within(linhas[0]).getByRole("tooltip", { hidden: true })).toHaveTextContent("CDB Original 107% CDI · xp · 30/11/2026");
  expect(screen.getByText(/base do BC 06\/2026/)).toBeInTheDocument();
  expect(screen.getByText(/protegido R\$ 428\.400,00 de R\$ 1\.000\.000,00/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Atualizar base" })).toBeNull(); // só aparece com a base velha ou com erro
});

test("uma linha por grupo provável: todas as grafias vão juntas num clique", async () => {
  mocked.fgcVincular.mockResolvedValue({});
  setup();
  const bloco = await screen.findByTestId("sem-vinculo-INST:11111111");
  expect(bloco).toHaveTextContent("Banco Gama S.A. · BANCO GAMA");
  expect(bloco).toHaveTextContent("R$ 50.000,00 na carteira");
  await userEvent.click(within(bloco).getByRole("button", { name: "Vincular a BANCO GAMA S.A." }));
  await waitFor(() => expect(mocked.fgcVincular).toHaveBeenCalledWith(["Banco Gama S.A.", "BANCO GAMA"], "11111111"));
  await waitFor(() => expect(mocked.fgc).toHaveBeenCalledTimes(2));
  expect(screen.getByTestId("sem-vinculo-C0080336")).toHaveTextContent("oferta de BANCO BTG PACTUAL S.A., onde você já tem R$ 80.000,00");
});

test("juntar dois grupos com um nome", async () => {
  mocked.fgcJuntar.mockResolvedValue({});
  setup();
  expect(await screen.findByText("J&F")).toBeInTheDocument();
  expect(screen.queryByRole("checkbox")).toBeNull(); // só no modo de juntar
  await userEvent.click(screen.getByRole("button", { name: "Juntar grupos…" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "Juntar BANCO BTG PACTUAL S.A." }));
  await userEvent.click(screen.getByRole("checkbox", { name: "Juntar OMNI S.A. - CREDITO FINANCIAMENTO E INVESTIMENTO" }));
  expect(screen.queryByRole("checkbox", { name: "Juntar J&F" })).toBeNull();
  await userEvent.type(screen.getByLabelText("Nome do grupo"), "Grupo X");
  await userEvent.click(screen.getByRole("button", { name: "Juntar grupos" }));
  await waitFor(() => expect(mocked.fgcJuntar).toHaveBeenCalledWith("Grupo X", ["C0080336", "C0080460"]));
});

test("sem dados do Bruto", async () => {
  mocked.fgc.mockResolvedValue({ ...VIEW, disponivel: false, motivo: "Bruto fora do ar", grupos: [], sem_vinculo: [], totais: null, base: null, juncoes: [] });
  setup();
  expect(await screen.findByText("Sem dados do Bruto (Bruto fora do ar)")).toBeInTheDocument();
});

test("erro do Bruto ao vincular aparece na tela", async () => {
  mocked.fgcVincular.mockRejectedValue(new ApiError(400, ["Instituição 11111111 não está na base do IF.data"]));
  setup();
  const bloco = await screen.findByTestId("sem-vinculo-INST:11111111");
  await userEvent.click(within(bloco).getByRole("button", { name: "Vincular a BANCO GAMA S.A." }));
  expect(await screen.findByText("Instituição 11111111 não está na base do IF.data")).toBeInTheDocument();
});

test("desfazer um vínculo errado", async () => {
  mocked.fgcDesvincular.mockResolvedValue(undefined);
  setup();
  const linhas = await screen.findAllByTestId("fgc-grupo");
  await userEvent.click(within(linhas[0]).getByText("J&F"));
  await userEvent.click(within(linhas[0]).getByRole("button", { name: "Desvincular Banco Original S.A." }));
  await waitFor(() => expect(mocked.fgcDesvincular).toHaveBeenCalledWith("Banco Original S.A."));
  await waitFor(() => expect(mocked.fgc).toHaveBeenCalledTimes(2));
});

test("desfazer uma junção fica dentro do grupo juntado", async () => {
  mocked.fgcSeparar.mockResolvedValue(undefined);
  setup();
  const linhas = await screen.findAllByTestId("fgc-grupo");
  await userEvent.click(within(linhas[0]).getByText("J&F"));
  await userEvent.click(within(linhas[0]).getByRole("button", { name: "Separar J&F" }));
  await waitFor(() => expect(mocked.fgcSeparar).toHaveBeenCalledWith(1));
});

test("vínculo automático aparece marcado e pode ser desfeito", async () => {
  mocked.fgcDesvincular.mockResolvedValue(undefined);
  setup();
  const linhas = await screen.findAllByTestId("fgc-grupo");
  const dica = within(linhas[1]).getByRole("tooltip", { hidden: true });
  expect(dica).toHaveTextContent("Banco Pan S.A. (automático)");
  await userEvent.click(within(dica).getByRole("button", { name: "Desvincular Banco Pan S.A.", hidden: true }));
  await waitFor(() => expect(mocked.fgcDesvincular).toHaveBeenCalledWith("Banco Pan S.A."));
});
