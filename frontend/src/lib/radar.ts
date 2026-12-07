import type { AlertaRadar, ImportacaoPrecos, IndexadorRadar, RotuloRadar, TipoTitulo, TituloRadar } from "../api/types";
import { formatDate, formatPct, formatPctSigned } from "./format";

export type Tom = "warn" | "neg" | "info";

/** Taxa do título como o mercado escreve: "IPCA + 11,93%", "DI + 0,89%", "103,18% do DI", "17,09% a.a.". */
export function formatTaxa(t: TituloRadar): string {
  if (t.taxa === null) return t.taxa_texto;
  switch (t.indexador) {
    case "IPCA":
      return `IPCA + ${formatPct(t.taxa)}`;
    case "DI_SPREAD":
      return `DI + ${formatPct(t.taxa)}`;
    case "DI_PCT":
      return `${formatPct(t.taxa)} do DI`;
    case "PRE":
      return `${formatPct(t.taxa)} a.a.`;
    default:
      return t.taxa_texto;
  }
}

/** Prêmio sobre o Tesouro em pontos percentuais: "+4,51 p.p.", "−0,20 p.p.", "—". */
export function formatPremio(p: string | null): string {
  const text = formatPctSigned(p);
  return text === "—" ? text : text.replace(/%$/, " p.p.");
}

export const ALERTAS: Record<AlertaRadar, { rotulo: string; explicacao: string; tom: Tom }> = {
  EM_ATRASO: {
    rotulo: "Em atraso",
    explicacao: "A securitizadora informou à CVM que há pagamentos deste título atrasados.",
    tom: "neg",
  },
  SO_QUALIFICADOS: {
    rotulo: "Só qualificados",
    explicacao: "Só investidor qualificado pode comprar (R$ 1 milhão investido ou certificação).",
    tom: "warn",
  },
  SO_PROFISSIONAIS: {
    rotulo: "Só profissionais",
    explicacao: "Só investidor profissional pode comprar (R$ 10 milhões investidos ou certificação).",
    tom: "warn",
  },
  SUBORDINADA: {
    rotulo: "Subordinada",
    explicacao: "Recebe depois das outras classes: se faltar dinheiro, é a primeira a perder.",
    tom: "neg",
  },
  MEZANINO: {
    rotulo: "Mezanino",
    explicacao: "Fica no meio da fila de pagamento: recebe depois da sênior e antes da subordinada.",
    tom: "warn",
  },
  PRECO_ABAIXO_PAR: {
    rotulo: "Preço abaixo do par",
    explicacao: "O mercado paga bem menos que o valor de face: costuma ser sinal de desconfiança no emissor.",
    tom: "neg",
  },
  CLAUSULA_EM_EXERCICIO: {
    rotulo: "Resgate em andamento",
    explicacao: "O emissor já está usando a cláusula de resgate ou amortização antecipada.",
    tom: "warn",
  },
  POUCO_NEGOCIADO: {
    rotulo: "Pouco negociado",
    explicacao: "Sem negócios recentes registrados: a taxa é estimada e pode ser difícil vender antes do vencimento.",
    tom: "info",
  },
  TAXA_INCERTA: {
    rotulo: "Taxa incerta",
    explicacao: "As instituições consultadas pela ANBIMA discordam bastante sobre a taxa justa.",
    tom: "warn",
  },
  SEM_PRECO: {
    rotulo: "Sem preço de mercado",
    explicacao: "Não há preço de mercado recente: a taxa mostrada é a de emissão, que pode estar longe da de hoje.",
    tom: "info",
  },
  DADO_ANTIGO: {
    rotulo: "Dado antigo",
    explicacao: "A informação é mais velha que o limite configurado; confira antes de tirar conclusões.",
    tom: "info",
  },
  TAXA_NAO_INTERPRETADA: {
    rotulo: "Taxa não interpretada",
    explicacao: "Não deu para comparar esta taxa com o Tesouro (IGP-M ou texto fora do padrão).",
    tom: "info",
  },
};

export const ROTULOS: Record<RotuloRadar, { rotulo: string; explicacao: string }> = {
  RESGATE_ANTECIPADO: {
    rotulo: "Pode ser resgatada antes",
    explicacao: "Tem cláusula que permite ao emissor devolver o dinheiro antes do vencimento.",
  },
};

export const TIPOS: { id: TipoTitulo; rotulo: string }[] = [
  { id: "DEB", rotulo: "Debêntures" },
  { id: "CRA", rotulo: "CRA" },
  { id: "CRI", rotulo: "CRI" },
];

export const INDEXADORES: { id: IndexadorRadar; rotulo: string }[] = [
  { id: "IPCA", rotulo: "IPCA +" },
  { id: "DI_SPREAD", rotulo: "DI +" },
  { id: "DI_PCT", rotulo: "% do DI" },
  { id: "PRE", rotulo: "Prefixado" },
];

export const IR: Record<TituloRadar["ir"], string> = {
  ISENTO: "Isento de IR",
  TRIBUTADO: "Tem IR",
  VERIFICAR: "IR: verificar",
};

export const FONTES: Record<string, string> = {
  anbima_deb: "ANBIMA (debêntures)",
  snd: "SND (isenção de IR)",
  cvm_cra: "CVM (CRA)",
  cvm_cri: "CVM (CRI)",
  cvm_ofertas: "CVM (ofertas)",
  anbima_cri_cra: "Preços de CRI/CRA",
};

export interface FiltroRadar {
  tipos: TipoTitulo[];
  indexadores: IndexadorRadar[];
  venceAte: string | null;
  soPossoComprar: boolean;
  esconderEmAtraso: boolean;
}

export const FILTRO_INICIAL: FiltroRadar = {
  tipos: [],
  indexadores: [],
  venceAte: null,
  soPossoComprar: false,
  esconderEmAtraso: false,
};

/** Listas vazias significam "todos". `soPossoComprar` mantém debêntures e o que é para o público em geral. */
export function filtrar(ts: TituloRadar[], f: FiltroRadar): TituloRadar[] {
  return ts.filter(
    (t) =>
      (f.tipos.length === 0 || f.tipos.includes(t.tipo)) &&
      (f.indexadores.length === 0 || f.indexadores.includes(t.indexador)) &&
      (!f.venceAte || (t.vencimento !== null && t.vencimento <= f.venceAte)) &&
      (!f.soPossoComprar || t.tipo === "DEB" || t.publico === "GERAL") &&
      (!f.esconderEmAtraso || !t.em_atraso),
  );
}

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** "2026-10-01" → "out/2026". */
export function mesAno(iso: string | null): string {
  if (!iso) return "—";
  const [y, m] = iso.split("-");
  return `${MESES[Number(m) - 1]}/${y}`;
}

/** "Preços de 03/12/2026 a 04/12/2026 importados (2 dias novos)". */
export function mensagemImportacao(r: ImportacaoPrecos): string {
  const ini = formatDate(r.datas[0]);
  const fim = formatDate(r.datas[r.datas.length - 1]);
  const periodo = ini === fim ? ini : `${ini} a ${fim}`;
  const n = r.novas.length;
  const novos = n === 0 ? "nenhum dia novo" : n === 1 ? "1 dia novo" : `${n} dias novos`;
  return `Preços de ${periodo} importados (${novos})`;
}
