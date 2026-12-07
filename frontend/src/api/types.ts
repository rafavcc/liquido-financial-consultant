// Espelho dos contratos JSON do backend. Decimal trafega como string; datas como YYYY-MM-DD.
export type Decimal = string;

export type ProductType =
  | "CDB" | "LCI" | "LCA" | "LCD" | "CRI" | "CRA" | "DEBENTURE"
  | "TESOURO_SELIC" | "TESOURO_PREFIXADO" | "TESOURO_PREFIXADO_JUROS"
  | "TESOURO_IPCA" | "TESOURO_IPCA_JUROS" | "TESOURO_RENDA_MAIS" | "TESOURO_EDUCA_MAIS"
  | "FUNDO_RF";
export type Indexer = "PRE" | "PCT_CDI" | "CDI_MAIS" | "IPCA_MAIS" | "SELIC";
export type Liquidity = "NO_VENCIMENTO" | "DIARIA" | "DIARIA_APOS_CARENCIA";
export type Coverage = "FGC" | "TESOURO" | "NENHUMA";
export type Horizonte = "SEM_DATA" | "UM_ANO" | "DOIS_ANOS" | "DATA";
export type Section = "VENCE_ATE_DATA" | "VENCE_DEPOIS" | "INDISPONIVEL";
export type AlertCode =
  | "PROJECAO" | "FGC_LIMITE" | "SEM_FGC" | "ESTIMATIVA_MERCADO" | "FUNDO_SEM_GARANTIA"
  | "PARADO" | "EXEMPLO" | "MODELO_SIMPLIFICADO" | "ABAIXO_MINIMO" | "NAO_RESGATAVEL"
  | "SEM_DADOS_MERCADO" | "RESGATE_DN" | "ERRO_CALCULO" | "VENCIDO" | "OFERTA_ANTIGA" | "IMPORTADO_IA"
  | "FGC_CONGLOMERADO" | "FGC_SEM_VINCULO" | "FGC_INDISPONIVEL";

export interface ProductData {
  id: string;
  tipo: ProductType;
  nome: string;
  emissor: string;
  plataforma: string;
  indexador: Indexer;
  taxa: Decimal;
  data_vencimento: string | null;
  valor_minimo: Decimal;
  liquidez: Liquidity;
  data_carencia: string | null;
  cobertura: Coverage;
  ativo: boolean;
  exemplo: boolean;
  observacoes: string;
  taxa_adm: Decimal | null;
  prazo_resgate_dias: number | null;
  classe_tributaria: "LONGO" | "CURTO" | null;
  data_registro: string | null;
  disponivel_ate: string | null;
  origem: "MANUAL" | "IA";
  print_id: string | null;
  juros_periodicos: "MENSAL" | "TRIMESTRAL" | "SEMESTRAL" | "ANUAL" | null;
  amortizacao: { periodicidade: string; inicio: string | null } | null;
  /** Só debênture: incentivada (Lei 12.431) é isenta; nos outros tipos vem de ir_exempt_types. */
  isento_ir: boolean | null;
  publico: "QUALIFICADO" | "PROFISSIONAL" | null;
}

export interface ProductView extends ProductData {
  idade_dias: number | null;
  expirada: boolean;
}

export interface Alert {
  code: AlertCode;
  message: string;
}

export interface SeriePoint {
  data: string;
  valor_bruto: Decimal;
}

export interface SimulationResult {
  product: ProductData;
  secao: Section;
  resgatavel: boolean;
  estimativa_mercado: boolean;
  data_saida: string | null;
  dias_parado: number;
  valor_investido: Decimal;
  sobra: Decimal;
  valor_bruto: Decimal | null;
  iof: Decimal;
  ir: Decimal;
  custodia: Decimal;
  come_cotas: Decimal;
  taxa_adm: Decimal;
  valor_liquido: Decimal | null;
  rentab_liquida: Decimal | null;
  taxa_liquida_aa: Decimal | null;
  prazo_saida_dias: number | null;
  data_solicitacao_resgate: string | null;
  alertas: Alert[];
  serie: SeriePoint[];
}

export interface ProjecaoAno {
  ano: number;
  selic: Decimal;
  ipca: Decimal;
}

export interface MarketSummary {
  selic_meta: Decimal | null;
  selic_meta_data: string | null;
  cdi_aa: Decimal | null;
  ipca_12m: Decimal | null;
  ipca_12m_ref: string | null;
  fonte_projecao: string | null;
  projecao: ProjecaoAno[];
  fetched_at: Record<string, string>;
  errors: Record<string, string>;
  tesouro_data_base: string | null;
}

export interface SimulationResponse {
  horizonte: Horizonte;
  data_alvo: string | null;
  vence_ate_data: SimulationResult[];
  vence_depois: SimulationResult[];
  indisponiveis: SimulationResult[];
  mercado: MarketSummary;
}

export interface IrBracket {
  max_days: number | null;
  rate: Decimal;
}

export interface Settings {
  ir_brackets: IrBracket[];
  iof_table: Decimal[];
  ir_exempt_types: ProductType[];
  iof_exempt_types: ProductType[];
  come_cotas_longo: Decimal;
  come_cotas_curto: Decimal;
  ir_fundo_curto_ate_180: Decimal;
  ir_fundo_curto_acima_180: Decimal;
  custodia_b3_aa: Decimal;
  tesouro_selic_isencao_custodia: Decimal;
  spread_cdi_selic: Decimal;
  projection_mode: string;
  manual_selic_by_year: Record<string, Decimal>;
  manual_ipca_by_year: Record<string, Decimal>;
  market_cache_ttl_hours: number;
  fgc_limite: Decimal;
  fgc_aviso_pct: Decimal;
  prazo_min_meses_lci: number;
  prazo_min_meses_lci_ipca: number;
  prazo_min_meses_lca: number;
  prazo_min_meses_lca_ipca: number;
  prazo_min_meses_lcd: number;
  oferta_alerta_dias: number;
  oferta_expira_dias: number;
  radar_limite_pct_par: string;
  radar_limite_desvio: string;
  radar_limite_mudanca_taxa: string;
  radar_limite_queda_preco: string;
  radar_dias_uteis_anbima_antigo: number;
  radar_dias_precos_antigo: number;
  radar_dias_cvm_antigo: number;
  radar_dias_ofertas: number;
  radar_prazo_maximo_anos: number;
}

export interface ImportStatus {
  configurado: boolean;
  alcancavel: boolean | null;
  modelo: string | null;
  aviso?: string | null;
}

export type ImportItemStatus = "NA_FILA" | "LENDO" | "CONCLUIDO" | "ERRO";

export interface ImportItemView {
  id: string;
  nome_arquivo: string;
  print_id: string;
  status: ImportItemStatus;
  erro: string | null;
  criados: number;
  renovados: number;
  ignorados: number;
  falhas: number;
}

export interface ImportBatchView {
  id: string;
  criado_em: string;
  pendentes: number;
  itens: ImportItemView[];
}

export interface ImportCreated {
  lote: ImportBatchView;
  recusados: string[];
}

export interface ImportFailureView {
  id: string;
  item_id: string;
  print_id: string | null;
  nome_arquivo: string | null;
  erros: string[];
  parcial: { raw?: Record<string, unknown>; interpretado?: Partial<ProductData> };
  status: string;
}

// ---------- Radar de crédito privado ----------
export type TipoTitulo = "DEB" | "CRA" | "CRI";
export type IndexadorRadar = "IPCA" | "DI_SPREAD" | "DI_PCT" | "PRE" | "IGPM" | "OUTRO";
export type PublicoRadar = "GERAL" | "QUALIFICADO" | "PROFISSIONAL";
export type AlertaRadar =
  | "EM_ATRASO" | "SO_QUALIFICADOS" | "SO_PROFISSIONAIS" | "SUBORDINADA" | "MEZANINO" | "PRECO_ABAIXO_PAR"
  | "CLAUSULA_EM_EXERCICIO" | "POUCO_NEGOCIADO" | "TAXA_INCERTA" | "SEM_PRECO" | "DADO_ANTIGO" | "TAXA_NAO_INTERPRETADA";
export type RotuloRadar = "RESGATE_ANTECIPADO";

export interface TituloRadar {
  codigo: string;
  tipo: TipoTitulo;
  emissor: string;
  vencimento: string | null;
  taxa_texto: string;
  indexador: IndexadorRadar;
  taxa: string | null;
  taxa_origem: "INDICATIVA" | "EMISSAO" | null;
  data_taxa: string | null;
  premio: string | null;
  pct_par: string | null;
  ir: "ISENTO" | "TRIBUTADO" | "VERIFICAR";
  alertas: AlertaRadar[];
  rotulos: RotuloRadar[];
  mudanca: "NOVO" | "SUBIU" | "CAIU" | null;
  publico: PublicoRadar | null;
  em_atraso: boolean;
  com_preco: boolean;
}

export interface MudancaRadar {
  codigo: string;
  janela: "ANTERIOR" | "5DU";
  de: string;
  para: string;
}

export interface OfertaCvm {
  processo: string;
  tipo: TipoTitulo;
  emissor: string;
  data_registro: string;
  status: string;
  publico: PublicoRadar | null;
  valor_total: string | null;
  incentivada: boolean | null;
  devedores: string;
}

export interface Mudancas {
  novos: string[];
  sairam: { codigo: string; tipo: TipoTitulo; emissor: string }[];
  taxa_mudou: MudancaRadar[];
  preco_caiu: MudancaRadar[];
  entraram_em_atraso: string[];
  ofertas_recentes: OfertaCvm[];
}

export interface StatusFonte {
  fonte: string;
  ok_em: string | null;
  erro: string | null;
  falhou_em: string | null;
  sha256: string | null;
}

export interface RadarView {
  data_anbima: string | null;
  data_cvm: string | null;
  data_precos: string | null;
  prazo_maximo_anos: number;
  vence_ate: string;
  titulos: TituloRadar[];
  mudancas: Mudancas;
  fontes: StatusFonte[];
}

export interface PontoHistorico {
  data: string;
  taxa: string | null;
  pct_par: string | null;
}

export interface TituloDetalhe {
  titulo: TituloRadar;
  anbima: Record<string, unknown> | null;
  cvm: Record<string, unknown> | null;
  preco?: Record<string, unknown> | null;
  historico: PontoHistorico[];
}

export interface ImportacaoPrecos {
  datas: string[];
  novas: string[];
  titulos: number;
}

// ---------- FGC por conglomerado (dados do Bruto) ----------
export interface FgcSugestao { cod_inst: string; nome: string; segmento: string | null; ativa: boolean; data_base: string | null }
export interface FgcPosicao { nome: string; instituicao: string; valor: Decimal; data: string }
export interface FgcGrupo {
  chave: string; rotulo: string; instituicoes: string[]; vinculado: boolean; inativo: boolean;
  total: Decimal; pct_limite: Decimal; folga: Decimal; status: "ok" | "aviso" | "acima"; posicoes: FgcPosicao[];
  emissores: string[]; emissores_auto: string[];
}
export interface FgcSemVinculo {
  chave: string; nomes: string[]; total: Decimal; provavel: string | null; ja_tem: Decimal; ofertas: string[]; sugestoes: FgcSugestao[];
}
export interface FgcBase { data_base: string | null; verificado_em: string | null; erro: string | null; desatualizada: boolean }
export interface FgcView {
  disponivel: boolean; motivo: string | null; limite: Decimal; aviso_pct: Decimal;
  grupos: FgcGrupo[]; sem_vinculo: FgcSemVinculo[];
  totais: { coberto: Decimal; protegido: Decimal; teto_4_anos: Decimal; excede_teto: boolean } | null;
  base: FgcBase | null; juncoes: { id: number; rotulo: string; membros: string[] }[];
}
