import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { TituloDetalhe } from "../api/types";
import { titulo } from "../test/radar";
import { RadarTitulo } from "./RadarTitulo";

vi.mock("../api/client", async (orig) => {
  const real = await orig<typeof import("../api/client")>();
  return { ...real, api: { radarTitulo: vi.fn() } };
});
const mocked = vi.mocked(api, true);

function setup(codigo: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[`/radar/${codigo}`]}>
        <Routes>
          <Route path="/radar/:codigo" element={<RadarTitulo />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const DEB: TituloDetalhe = {
  titulo: titulo({ codigo: "NTEN11", emissor: "NORTE ENERGIA S/A", premio: "0.045299", ir: "ISENTO", taxa: "0.119299" }),
  anbima: {
    codigo: "NTEN11", taxa_compra: "0.121586", taxa_venda: "0.115907", intervalo_min: "0.115814", intervalo_max: "0.122786",
    desvio_padrao: "0.003486", pu: "863.742522", pct_par: "0.924113", duration_du: "460.39", pct_reune: "0.5",
    referencia_ntnb: "15/08/2028",
  },
  cvm: null,
  historico: [
    { data: "2026-12-03", taxa: "0.118959", pct_par: "0.92447" },
    { data: "2026-12-04", taxa: "0.119299", pct_par: "0.924113" },
  ],
};

const CRA: TituloDetalhe = {
  titulo: titulo({ codigo: "CRA022009Q2", tipo: "CRA", emissor: "OPEA", com_preco: false, taxa_origem: "EMISSAO", alertas: ["EM_ATRASO"] }),
  anbima: null,
  cvm: {
    codigo: "CRA022009Q2", data_referencia: "2026-10-01", securitizadora: "OPEA SECURITIZADORA S.A.", classe: "SENIOR",
    publico: "PROFISSIONAL", rating: null, agencia_rating: null, lastro: "Título de Dívida", segmento: "Outros",
    situacao: "EM_ATRASO", nome_emissao: "6ª Emissão",
    saude: { nao_pagos: "0.00", a_vencer: "1400108246.83", pre_pagamentos: "0.00", garantias_pct: "0.00", maior_devedor_pct: "1.00", concentracao: null, duration: "1,8849" },
  },
  historico: [],
};

beforeEach(() => vi.clearAllMocks());

test("debênture mostra ANBIMA e gráfico, sem bloco da CVM", async () => {
  mocked.radarTitulo.mockResolvedValue(DEB);
  setup("NTEN11");
  expect(await screen.findByRole("heading", { name: /NTEN11/ })).toBeInTheDocument();
  expect(screen.getByText("NORTE ENERGIA S/A")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: /Preço na ANBIMA/ })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: /Dados da CVM/ })).not.toBeInTheDocument();
  expect(screen.getByRole("img", { name: /Taxa indicativa no tempo/ })).toBeInTheDocument();
  expect(screen.getByText("IPCA + 11,93%")).toBeInTheDocument();
  expect(screen.getByText("+4,53 p.p.")).toBeInTheDocument();
  expect(mocked.radarTitulo).toHaveBeenCalledWith("NTEN11");
});

test("CRA mostra CVM e saúde, sem bloco da ANBIMA", async () => {
  mocked.radarTitulo.mockResolvedValue(CRA);
  setup("CRA022009Q2");
  expect(await screen.findByRole("region", { name: /Dados da CVM/ })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: /Preço na ANBIMA/ })).not.toBeInTheDocument();
  expect(screen.getByText("OPEA SECURITIZADORA S.A.")).toBeInTheDocument();
  expect(screen.getByText("R$ 1.400.108.246,83")).toBeInTheDocument();
  expect(screen.getAllByText("Em atraso").length).toBeGreaterThan(0);
  expect(screen.queryByRole("img", { name: /Taxa indicativa no tempo/ })).not.toBeInTheDocument();
});

test("404 mostra Título não encontrado", async () => {
  mocked.radarTitulo.mockRejectedValue(new ApiError(404, ["Título não encontrado"]));
  setup("XXX");
  expect(await screen.findByText("Título não encontrado")).toBeInTheDocument();
});
