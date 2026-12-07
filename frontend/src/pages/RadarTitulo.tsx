import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { PontoHistorico, TituloDetalhe } from "../api/types";
import { TONE } from "../components/AlertBadge";
import { formatBRL, formatDate, formatPct } from "../lib/format";
import { ALERTAS, IR, ROTULOS, formatPremio, formatTaxa, mesAno } from "../lib/radar";

type Dados = Record<string, unknown>;

const TIPO = { DEB: "Debênture", CRA: "CRA", CRI: "CRI" } as const;
const CLASSE: Record<string, string> = { SENIOR: "Sênior", MEZANINO: "Mezanino", SUBORDINADA: "Subordinada" };
const PUBLICO: Record<string, string> = { GERAL: "Público em geral", QUALIFICADO: "Só qualificados", PROFISSIONAL: "Só profissionais" };
const SITUACAO: Record<string, string> = { ADIMPLENTE: "Em dia", EM_ATRASO: "Em atraso" };

const txt = (v: unknown): string | null => (v === null || v === undefined || v === "" ? null : String(v));
const num = (v: unknown, digits = 2) => {
  const t = txt(v);
  if (t === null) return "—";
  const n = Number(t);
  return Number.isFinite(n) ? new Intl.NumberFormat("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n) : t;
};

function Campo({ rotulo, children, dica }: { rotulo: string; children: ReactNode; dica?: string }) {
  return (
    <div title={dica}>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-muted">{rotulo}</dt>
      <dd className="num mt-0.5 text-sm">{children}</dd>
    </div>
  );
}

function Bloco({ titulo, nota, children }: { titulo: string; nota?: string; children: ReactNode }) {
  return (
    <section aria-label={titulo} className="rounded-2xl border border-line bg-surface p-4 shadow-card sm:p-5">
      <h2 className="text-base font-semibold">{titulo}</h2>
      {nota && <p className="mt-0.5 text-xs text-muted">{nota}</p>}
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">{children}</dl>
    </section>
  );
}

/** Gráfico de linha simples em SVG (sem dependência): taxa indicativa por dia. */
function GraficoTaxa({ pontos }: { pontos: PontoHistorico[] }) {
  const ok = pontos.filter((p) => p.taxa !== null);
  if (ok.length < 2) return null;
  const W = 600, H = 180, P = 28;
  const ys = ok.map((p) => Number(p.taxa));
  const min = Math.min(...ys), max = Math.max(...ys);
  const span = max - min || Math.abs(max) * 0.01 || 0.001;
  const x = (i: number) => P + (i * (W - 2 * P)) / (ok.length - 1);
  const y = (v: number) => H - P - ((v - min) * (H - 2 * P)) / span;
  const d = ok.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(Number(p.taxa)).toFixed(1)}`).join(" ");
  return (
    <section aria-label="Histórico" className="rounded-2xl border border-line bg-surface p-4 shadow-card sm:p-5">
      <h2 className="text-base font-semibold">Taxa no tempo</h2>
      <svg
        role="img"
        aria-label={`Taxa indicativa no tempo, de ${formatDate(ok[0].data)} a ${formatDate(ok[ok.length - 1].data)}`}
        viewBox={`0 0 ${W} ${H}`}
        className="mt-2 h-44 w-full"
      >
        <line x1={P} x2={W - P} y1={H - P} y2={H - P} stroke="rgb(var(--line))" />
        <path d={d} fill="none" stroke="rgb(var(--accent))" strokeWidth={2.5} />
        {ok.map((p, i) => (
          <circle key={p.data} cx={x(i)} cy={y(Number(p.taxa))} r={3} fill="rgb(var(--accent))">
            <title>{`${formatDate(p.data)}: ${formatPct(p.taxa)}`}</title>
          </circle>
        ))}
        <text x={P} y={14} fontSize={11} fill="rgb(var(--muted))">{formatPct(String(max))}</text>
        <text x={P} y={H - 8} fontSize={11} fill="rgb(var(--muted))">{formatDate(ok[0].data)}</text>
        <text x={W - P} y={H - 8} fontSize={11} textAnchor="end" fill="rgb(var(--muted))">{formatDate(ok[ok.length - 1].data)}</text>
      </svg>
    </section>
  );
}

function BlocoAnbima({ a, data }: { a: Dados; data: string | null }) {
  return (
    <Bloco titulo="Preço na ANBIMA" nota={data ? `Taxas indicativas de ${formatDate(data)}.` : undefined}>
      <Campo rotulo="Taxa de compra">{formatPct(txt(a.taxa_compra))}</Campo>
      <Campo rotulo="Taxa de venda">{formatPct(txt(a.taxa_venda))}</Campo>
      <Campo rotulo="Intervalo indicativo">
        {formatPct(txt(a.intervalo_min))} a {formatPct(txt(a.intervalo_max))}
      </Campo>
      <Campo rotulo="Desvio padrão" dica="Quanto as instituições consultadas discordam da taxa">{formatPct(txt(a.desvio_padrao))}</Campo>
      <Campo rotulo="PU">{num(a.pu, 6)}</Campo>
      <Campo rotulo="% do par" dica="Preço em relação ao valor de face">{formatPct(txt(a.pct_par))}</Campo>
      <Campo rotulo="Duration" dica="Prazo médio dos pagamentos">{txt(a.duration_du) ? `${num(a.duration_du, 0)} dias úteis` : "—"}</Campo>
      <Campo rotulo="% Reune" dica="Parte dos negócios do dia usados no cálculo; vazio = pouco negociado">{formatPct(txt(a.pct_reune))}</Campo>
      <Campo rotulo="NTN-B de referência">{txt(a.referencia_ntnb) ?? "—"}</Campo>
    </Bloco>
  );
}

function BlocoCvm({ c }: { c: Dados }) {
  const saude = (c.saude ?? null) as Dados | null;
  const rating = [txt(c.rating), txt(c.agencia_rating)].filter(Boolean).join(" · ");
  return (
    <>
      <Bloco titulo="Dados da CVM" nota={`Informe mensal de ${mesAno(txt(c.data_referencia))}.`}>
        <Campo rotulo="Securitizadora">{txt(c.securitizadora) ?? "—"}</Campo>
        <Campo rotulo="Série / emissão">{txt(c.nome_emissao) ?? "—"}</Campo>
        <Campo rotulo="Classe">{CLASSE[String(c.classe)] ?? "—"}</Campo>
        <Campo rotulo="Público">{PUBLICO[String(c.publico)] ?? "—"}</Campo>
        <Campo rotulo="Rating">{rating || "—"}</Campo>
        <Campo rotulo="Lastro">{txt(c.lastro) ?? "—"}</Campo>
        <Campo rotulo="Segmento">{txt(c.segmento) ?? "—"}</Campo>
        <Campo rotulo="Situação">{SITUACAO[String(c.situacao)] ?? "—"}</Campo>
      </Bloco>
      {saude && (
        <Bloco titulo="Saúde da carteira" nota="Direitos creditórios que pagam o título, como informados à CVM.">
          <Campo rotulo="Não pagos">{formatBRL(txt(saude.nao_pagos))}</Campo>
          <Campo rotulo="A vencer">{formatBRL(txt(saude.a_vencer))}</Campo>
          <Campo rotulo="Pré-pagamentos">{formatBRL(txt(saude.pre_pagamentos))}</Campo>
          <Campo rotulo="Garantias">{formatPct(txt(saude.garantias_pct))}</Campo>
          {txt(saude.maior_devedor_pct) !== null ? (
            <Campo rotulo="Maior devedor" dica="Parte da carteira concentrada no maior devedor">{formatPct(txt(saude.maior_devedor_pct))}</Campo>
          ) : (
            <Campo rotulo="Concentração">{txt(saude.concentracao) ?? "—"}</Campo>
          )}
          <Campo rotulo="Duration">{txt(saude.duration) ?? "—"}</Campo>
        </Bloco>
      )}
    </>
  );
}

function Conteudo({ d }: { d: TituloDetalhe }) {
  const t = d.titulo;
  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-line bg-surface p-4 shadow-card sm:p-5">
        <h1 className="flex flex-wrap items-baseline gap-2 text-xl font-semibold tracking-tight">
          <span className="font-mono">{t.codigo}</span>
          <span className="text-sm font-normal text-muted">{TIPO[t.tipo]}</span>
        </h1>
        <p className="mt-0.5 text-sm">{t.emissor || "—"}</p>
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
          <Campo rotulo={t.taxa_origem === "EMISSAO" ? "Taxa de emissão" : "Taxa indicativa"}>{formatTaxa(t)}</Campo>
          <Campo rotulo="Prêmio sobre o Tesouro" dica="Diferença para o Tesouro de mesmo indexador e vencimento mais próximo">
            {formatPremio(t.premio)}
          </Campo>
          <Campo rotulo="Imposto de renda">{IR[t.ir]}</Campo>
          <Campo rotulo="Vencimento">{formatDate(t.vencimento)}</Campo>
        </dl>
        {t.data_taxa && <p className="mt-2 text-xs text-muted">Taxa de {formatDate(t.data_taxa)}.</p>}
        {(t.alertas.length > 0 || t.rotulos.length > 0) && (
          <ul className="mt-3 space-y-1.5">
            {t.alertas.map((a) => (
              <li key={a} className="flex flex-wrap items-start gap-2 text-sm">
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE[ALERTAS[a].tom]}`}>{ALERTAS[a].rotulo}</span>
                <span className="text-muted">{ALERTAS[a].explicacao}</span>
              </li>
            ))}
            {t.rotulos.map((r) => (
              <li key={r} className="flex flex-wrap items-start gap-2 text-sm">
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE.info}`}>{ROTULOS[r].rotulo}</span>
                <span className="text-muted">{ROTULOS[r].explicacao}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {(d.anbima ?? d.preco) && (
        <BlocoAnbima a={(d.anbima ?? d.preco)!} data={t.taxa_origem === "INDICATIVA" ? t.data_taxa : null} />
      )}
      {d.cvm && <BlocoCvm c={d.cvm} />}
      <GraficoTaxa pontos={d.historico} />
    </div>
  );
}

export function RadarTitulo() {
  const { codigo = "" } = useParams();
  const q = useQuery({ queryKey: ["radar", "titulo", codigo], queryFn: () => api.radarTitulo(codigo), retry: false });
  return (
    <div className="space-y-4">
      <Link to="/radar" className="text-sm text-accent hover:underline">
        ← Voltar ao Radar
      </Link>
      {q.isPending ? (
        <p className="py-16 text-center text-sm text-muted">Carregando…</p>
      ) : q.data ? (
        <Conteudo d={q.data} />
      ) : (
        <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">
          {q.error instanceof ApiError ? q.error.messages.join(" ") : "Não foi possível carregar o título."}
        </div>
      )}
    </div>
  );
}
