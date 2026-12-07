import { titulo } from "../test/radar";
import { ALERTAS, filtrar, formatPremio, formatTaxa, mensagemImportacao, type FiltroRadar } from "./radar";


test("formatTaxa por indexador", () => {
  expect(formatTaxa(titulo({ indexador: "IPCA", taxa: "0.119299" }))).toBe("IPCA + 11,93%");
  expect(formatTaxa(titulo({ indexador: "DI_SPREAD", taxa: "0.00889" }))).toBe("DI + 0,89%");
  expect(formatTaxa(titulo({ indexador: "DI_PCT", taxa: "1.031786" }))).toBe("103,18% do DI");
  expect(formatTaxa(titulo({ indexador: "PRE", taxa: "0.170901" }))).toBe("17,09% a.a.");
  expect(formatTaxa(titulo({ indexador: "IGPM", taxa: "0.11", taxa_texto: "IGP-M + 11,0%" }))).toBe("IGP-M + 11,0%");
  expect(formatTaxa(titulo({ indexador: "IPCA", taxa: null, taxa_texto: "IPCA + 3%" }))).toBe("IPCA + 3%");
});

test("formatPremio", () => {
  expect(formatPremio("0.0451")).toBe("+4,51 p.p.");
  expect(formatPremio("-0.0020")).toBe("−0,20 p.p.");
  expect(formatPremio(null)).toBe("—");
});

test("ALERTAS tem rótulo e explicação para todos", () => {
  expect(ALERTAS.EM_ATRASO.rotulo).toBe("Em atraso");
  expect(ALERTAS.SO_PROFISSIONAIS.rotulo).toBe("Só profissionais");
  for (const a of Object.values(ALERTAS)) expect(a.explicacao.length).toBeGreaterThan(10);
});

const todos: FiltroRadar = { tipos: [], indexadores: [], venceAte: null, soPossoComprar: false, esconderEmAtraso: false };

test("filtrar", () => {
  const ts = [
    titulo({ codigo: "D1", tipo: "DEB", indexador: "IPCA", vencimento: "2030-01-01" }),
    titulo({ codigo: "C1", tipo: "CRA", indexador: "DI_SPREAD", vencimento: "2028-01-01", publico: "GERAL" }),
    titulo({ codigo: "C2", tipo: "CRA", indexador: "IPCA", vencimento: "2028-01-01", publico: "PROFISSIONAL", em_atraso: true }),
    titulo({ codigo: "R1", tipo: "CRI", indexador: "PRE", vencimento: "2029-06-01", publico: "QUALIFICADO" }),
  ];
  const cods = (f: Partial<FiltroRadar>) => filtrar(ts, { ...todos, ...f }).map((t) => t.codigo);
  expect(cods({})).toEqual(["D1", "C1", "C2", "R1"]);
  expect(cods({ tipos: ["CRA"] })).toEqual(["C1", "C2"]);
  expect(cods({ indexadores: ["IPCA"] })).toEqual(["D1", "C2"]);
  expect(cods({ venceAte: "2029-01-01" })).toEqual(["C1", "C2"]);
  expect(cods({ soPossoComprar: true })).toEqual(["D1", "C1"]);
  expect(cods({ esconderEmAtraso: true })).toEqual(["D1", "C1", "R1"]);
});

test("mensagemImportacao", () => {
  expect(mensagemImportacao({ datas: ["2026-12-03", "2026-12-04"], novas: ["2026-12-03", "2026-12-04"], titulos: 12 })).toBe(
    "Preços de 03/12/2026 a 04/12/2026 importados (2 dias novos)",
  );
  expect(mensagemImportacao({ datas: ["2026-12-04"], novas: ["2026-12-04"], titulos: 12 })).toBe(
    "Preços de 04/12/2026 importados (1 dia novo)",
  );
  expect(mensagemImportacao({ datas: ["2026-12-04"], novas: [], titulos: 12 })).toBe(
    "Preços de 04/12/2026 importados (nenhum dia novo)",
  );
});
