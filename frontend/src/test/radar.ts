import type { RadarView, TituloRadar } from "../api/types";

export const titulo = (p: Partial<TituloRadar>): TituloRadar => ({
  codigo: "X",
  tipo: "DEB",
  emissor: "Emissor",
  vencimento: "2030-01-01",
  taxa_texto: "texto",
  indexador: "IPCA",
  taxa: "0.1",
  taxa_origem: "INDICATIVA",
  data_taxa: "2026-12-04",
  premio: null,
  pct_par: null,
  ir: "VERIFICAR",
  alertas: [],
  rotulos: [],
  mudanca: null,
  publico: null,
  em_atraso: false,
  com_preco: true,
  ...p,
});

export const radarVazio: RadarView = {
  data_anbima: null,
  data_cvm: null,
  data_precos: null,
  prazo_maximo_anos: 10,
  vence_ate: "2036-12-04",
  titulos: [],
  mudancas: { novos: [], sairam: [], taxa_mudou: [], preco_caiu: [], entraram_em_atraso: [], ofertas_recentes: [] },
  fontes: [],
};
