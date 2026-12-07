import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api/client";
import type { RadarView } from "../api/types";
import { radarVazio, titulo } from "../test/radar";
import { Radar } from "./Radar";

vi.mock("../api/client", async (orig) => {
  const real = await orig<typeof import("../api/client")>();
  return { ...real, api: { radar: vi.fn(), atualizarRadar: vi.fn(), enviarPrecos: vi.fn() } };
});
const mocked = vi.mocked(api, true);

const VIEW: RadarView = {
  ...radarVazio,
  data_anbima: "2026-12-04",
  data_cvm: "2026-10-01",
  titulos: [
    titulo({ codigo: "NTEN11", emissor: "NORTE ENERGIA S/A", premio: "0.0453", ir: "ISENTO" }),
    titulo({ codigo: "RUMOA4", emissor: "RUMO S/A", premio: "0.01", mudanca: "NOVO" }),
    titulo({
      codigo: "CRA022009Q2", tipo: "CRA", emissor: "OPEA", com_preco: false, taxa_origem: "EMISSAO",
      alertas: ["EM_ATRASO", "SO_PROFISSIONAIS", "SEM_PRECO"], publico: "PROFISSIONAL", em_atraso: true,
    }),
  ],
  mudancas: { ...radarVazio.mudancas, novos: ["RUMOA4"] },
  fontes: [{ fonte: "snd", ok_em: null, erro: "Sem conexão com a fonte", falhou_em: "2026-12-04T23:00:00Z", sha256: null }],
};

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <Radar />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.clearAllMocks());

test("mostra cabeçalho, grupos na ordem, mudanças e alertas", async () => {
  mocked.radar.mockResolvedValue(VIEW);
  setup();
  expect(await screen.findByText(/Debêntures de 04\/12\/2026/)).toBeInTheDocument();
  expect(screen.getByText(/CVM out\/2026/)).toBeInTheDocument();
  expect(screen.getByText(/Preços de CRI\/CRA: nenhum arquivo enviado/)).toBeInTheDocument();
  expect(screen.getByText(/Vencendo até 04\/12\/2036 \(10 anos\)/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /mude em Configurações/ })).toHaveAttribute("href", "/configuracoes");
  expect(screen.getByText(/Sem conexão com a fonte/)).toBeInTheDocument();

  const com = screen.getByRole("region", { name: /Com preço de mercado/ });
  const sem = screen.getByRole("region", { name: /Sem preço de mercado/ });
  const codigos = within(com).getAllByTestId("codigo").map((e) => e.textContent);
  expect(codigos).toEqual(["NTEN11", "RUMOA4"]);
  expect(within(sem).getAllByTestId("codigo").map((e) => e.textContent)).toEqual(["CRA022009Q2"]);
  expect(within(sem).getAllByText("Em atraso")[0]).toBeInTheDocument();
  expect(within(sem).getAllByText("Só profissionais")[0]).toBeInTheDocument();
  expect(within(com).getAllByText("novo")[0]).toBeInTheDocument();

  const painel = screen.getByRole("region", { name: /O que mudou/ });
  expect(within(painel).getByText(/RUMOA4/)).toBeInTheDocument();
});

test("estado vazio", async () => {
  mocked.radar.mockResolvedValue(radarVazio);
  setup();
  expect(await screen.findByText("Ainda não há dados. Toque em Atualizar agora.")).toBeInTheDocument();
});

test("Atualizar agora chama a API", async () => {
  mocked.radar.mockResolvedValue(radarVazio);
  mocked.atualizarRadar.mockResolvedValue(VIEW);
  setup();
  fireEvent.click(await screen.findByRole("button", { name: /Atualizar agora/ }));
  expect(await screen.findByText(/Debêntures de 04\/12\/2026/)).toBeInTheDocument();
  expect(mocked.atualizarRadar).toHaveBeenCalledTimes(1);
});

test("filtro de tipo esconde os outros", async () => {
  mocked.radar.mockResolvedValue(VIEW);
  setup();
  await screen.findByText(/Debêntures de 04\/12\/2026/);
  fireEvent.click(screen.getByRole("button", { name: "CRA" }));
  expect(screen.queryByRole("region", { name: /Com preço de mercado/ })).not.toBeInTheDocument();
  expect(screen.getAllByTestId("codigo").map((e) => e.textContent)).toEqual(["CRA022009Q2"]);
});

test("enviar preços mostra a confirmação e recarrega", async () => {
  mocked.radar.mockResolvedValue(VIEW);
  mocked.enviarPrecos.mockResolvedValue({ datas: ["2026-12-03", "2026-12-04"], novas: ["2026-12-04"], titulos: 12 });
  setup();
  await screen.findByText(/Debêntures de 04\/12\/2026/);
  const input = screen.getByLabelText(/Enviar preços de CRI\/CRA/);
  const file = new File(["x"], "precos.csv", { type: "text/csv" });
  fireEvent.change(input, { target: { files: [file] } });
  expect(await screen.findByText("Preços de 03/12/2026 a 04/12/2026 importados (1 dia novo)")).toBeInTheDocument();
  expect(mocked.enviarPrecos).toHaveBeenCalledWith(file);
  expect(mocked.radar).toHaveBeenCalledTimes(2);
});
