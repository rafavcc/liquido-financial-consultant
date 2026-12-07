import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { Mudancas, RadarView, TituloRadar } from "../api/types";
import { TONE } from "../components/AlertBadge";
import { IconRefresh } from "../components/Icons";
import { formatBRL, formatDate, formatPct } from "../lib/format";
import {
  ALERTAS,
  FILTRO_INICIAL,
  FONTES,
  INDEXADORES,
  IR,
  ROTULOS,
  TIPOS,
  filtrar,
  formatPremio,
  formatTaxa,
  mensagemImportacao,
  mesAno,
  type FiltroRadar,
} from "../lib/radar";

const POR_PAGINA = 100;
const TIPO_ROTULO = { DEB: "Debênture", CRA: "CRA", CRI: "CRI" } as const;
const PUBLICO = { GERAL: "público em geral", QUALIFICADO: "qualificados", PROFISSIONAL: "profissionais" } as const;

function Etiqueta({ texto, explicacao, tom }: { texto: string; explicacao: string; tom: keyof typeof TONE }) {
  const [aberta, setAberta] = useState(false);
  return (
    <span
      role="button"
      title={explicacao}
      tabIndex={0}
      aria-expanded={aberta}
      // no celular não há "title": o toque mostra a explicação (sem abrir o detalhe do título)
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        setAberta((a) => !a);
      }}
      className={`inline-flex flex-wrap items-center rounded-full px-2 py-0.5 text-[11px] font-medium leading-4 ${TONE[tom]}`}
    >
      {texto}
      {aberta && <span className="ml-1 font-normal">— {explicacao}</span>}
    </span>
  );
}

function Selo({ mudanca }: { mudanca: TituloRadar["mudanca"] }) {
  if (!mudanca) return null;
  const [texto, cls] =
    mudanca === "NOVO" ? ["novo", "bg-accent text-accent-fg"] : mudanca === "SUBIU" ? ["taxa ↑", "bg-pos-bg text-pos"] : ["taxa ↓", "bg-neg-bg text-neg"];
  return <span className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase ${cls}`}>{texto}</span>;
}

function Linha({ t }: { t: TituloRadar }) {
  return (
    <li>
      <Link
        to={`/radar/${encodeURIComponent(t.codigo)}`}
        className="block rounded-xl px-3 py-2.5 transition hover:bg-subtle sm:grid sm:grid-cols-[8rem_1fr_9rem_7rem_6rem] sm:items-center sm:gap-3 sm:rounded-none sm:py-2"
      >
        <div className="flex items-center gap-1.5">
          <span data-testid="codigo" className="font-mono text-sm font-semibold">
            {t.codigo}
          </span>
          <Selo mudanca={t.mudanca} />
        </div>
        <div className="min-w-0">
          <div className="truncate text-sm">{t.emissor || "—"}</div>
          <div className="mt-1 flex flex-wrap gap-1">
            <span className="text-[11px] text-muted">
              {TIPO_ROTULO[t.tipo]} · {IR[t.ir]}
            </span>
            {t.alertas.map((a) => (
              <Etiqueta key={a} texto={ALERTAS[a].rotulo} explicacao={ALERTAS[a].explicacao} tom={ALERTAS[a].tom} />
            ))}
            {t.rotulos.map((r) => (
              <Etiqueta key={r} texto={ROTULOS[r].rotulo} explicacao={ROTULOS[r].explicacao} tom="info" />
            ))}
          </div>
        </div>
        <div className="mt-1 text-sm sm:mt-0">
          <span className="num">{formatTaxa(t)}</span>
          {t.taxa_origem === "EMISSAO" && <span className="block text-[11px] text-muted">taxa de emissão</span>}
        </div>
        <div className="num text-sm font-semibold sm:text-right">
          <span className="text-[11px] font-normal text-muted sm:hidden">Prêmio: </span>
          {formatPremio(t.premio)}
        </div>
        <div className="num text-xs text-muted sm:text-right">
          <span className="sm:hidden">Vence em </span>
          {formatDate(t.vencimento)}
        </div>
      </Link>
    </li>
  );
}

function Grupo({ titulo, dica, itens }: { titulo: string; dica: string; itens: TituloRadar[] }) {
  const [limite, setLimite] = useState(POR_PAGINA);
  if (itens.length === 0) return null;
  return (
    <section aria-label={titulo} className="rounded-2xl border border-line bg-surface p-3 shadow-card sm:p-4">
      <h2 className="flex items-center gap-2 text-base font-semibold">
        {titulo}
        <span className="rounded-full bg-subtle px-2 py-0.5 text-xs font-medium text-muted">{itens.length}</span>
      </h2>
      <p className="mt-0.5 text-xs text-muted">{dica}</p>
      <div className="mt-3 hidden border-b border-line px-3 pb-1 text-[11px] font-medium uppercase tracking-wide text-muted sm:grid sm:grid-cols-[8rem_1fr_9rem_7rem_6rem] sm:gap-3">
        <span>Código</span>
        <span>Emissor e alertas</span>
        <span>Taxa</span>
        <span className="text-right" title="Diferença para o Tesouro de mesmo indexador e vencimento mais próximo">
          Prêmio
        </span>
        <span className="text-right">Vencimento</span>
      </div>
      <ul className="mt-1 divide-y divide-line">
        {itens.slice(0, limite).map((t) => (
          <Linha key={t.codigo} t={t} />
        ))}
      </ul>
      {itens.length > limite && (
        <button
          type="button"
          onClick={() => setLimite((l) => l + POR_PAGINA)}
          className="mt-2 w-full rounded-lg py-2 text-sm font-medium text-accent hover:bg-subtle"
        >
          Mostrar mais ({itens.length - limite})
        </button>
      )}
    </section>
  );
}

function ListaMudanca({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{titulo}</h3>
      <ul className="mt-1 space-y-0.5 text-sm">{children}</ul>
    </div>
  );
}

function CodigoLink({ codigo }: { codigo: string }) {
  return (
    <Link to={`/radar/${encodeURIComponent(codigo)}`} className="font-mono text-accent hover:underline">
      {codigo}
    </Link>
  );
}

function PainelMudancas({ m }: { m: Mudancas }) {
  const vazio =
    !m.novos.length && !m.sairam.length && !m.taxa_mudou.length && !m.preco_caiu.length && !m.entraram_em_atraso.length && !m.ofertas_recentes.length;
  const janela = (j: string) => (j === "5DU" ? " (5 dias úteis)" : "");
  return (
    <section aria-label="O que mudou" className="rounded-2xl border border-line bg-surface shadow-card">
      <details open>
        <summary className="cursor-pointer select-none px-4 py-3 text-base font-semibold">O que mudou</summary>
        <div className="grid gap-4 px-4 pb-4 sm:grid-cols-2">
          {vazio && <p className="text-sm text-muted">Nada mudou desde a última foto (ou ainda é a primeira).</p>}
          {m.novos.length > 0 && (
            <ListaMudanca titulo={`Novos (${m.novos.length})`}>
              <li className="flex flex-wrap gap-x-2">
                {m.novos.map((c) => (
                  <CodigoLink key={c} codigo={c} />
                ))}
              </li>
            </ListaMudanca>
          )}
          {m.sairam.length > 0 && (
            <ListaMudanca titulo={`Saíram (${m.sairam.length})`}>
              {m.sairam.map((s) => (
                <li key={s.codigo}>
                  <span className="font-mono">{s.codigo}</span> <span className="text-muted">· {s.emissor}</span>
                </li>
              ))}
            </ListaMudanca>
          )}
          {m.taxa_mudou.length > 0 && (
            <ListaMudanca titulo="Taxa mudou">
              {m.taxa_mudou.map((x) => (
                <li key={`${x.codigo}-${x.janela}`}>
                  <CodigoLink codigo={x.codigo} /> {Number(x.para) > Number(x.de) ? "↑" : "↓"}{" "}
                  <span className="num">
                    {formatPct(x.de)} → {formatPct(x.para)}
                  </span>
                  <span className="text-muted">{janela(x.janela)}</span>
                </li>
              ))}
            </ListaMudanca>
          )}
          {m.preco_caiu.length > 0 && (
            <ListaMudanca titulo="Preço caiu">
              {m.preco_caiu.map((x) => (
                <li key={`${x.codigo}-${x.janela}`}>
                  <CodigoLink codigo={x.codigo} />{" "}
                  <span className="num">
                    {formatPct(x.de)} → {formatPct(x.para)} do par
                  </span>
                  <span className="text-muted">{janela(x.janela)}</span>
                </li>
              ))}
            </ListaMudanca>
          )}
          {m.entraram_em_atraso.length > 0 && (
            <ListaMudanca titulo="Entraram em atraso">
              <li className="flex flex-wrap gap-x-2">
                {m.entraram_em_atraso.map((c) => (
                  <CodigoLink key={c} codigo={c} />
                ))}
              </li>
            </ListaMudanca>
          )}
          {m.ofertas_recentes.length > 0 && (
            <div className="sm:col-span-2">
              <ListaMudanca titulo={`Ofertas novas na CVM (${m.ofertas_recentes.length})`}>
                {m.ofertas_recentes.map((o) => (
                  <li key={o.processo}>
                    <span className="font-medium">{o.emissor}</span>{" "}
                    <span className="text-muted">
                      · {TIPO_ROTULO[o.tipo]} · {o.publico ? PUBLICO[o.publico] : "público não informado"} · {formatBRL(o.valor_total)} ·{" "}
                      {formatDate(o.data_registro)}
                    </span>
                  </li>
                ))}
              </ListaMudanca>
            </div>
          )}
        </div>
      </details>
    </section>
  );
}

function Chip({ ativo, onClick, children }: { ativo: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={ativo}
      onClick={onClick}
      className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
        ativo ? "border-accent bg-accent text-accent-fg" : "border-line bg-surface text-muted hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

function alterna<T>(lista: T[], item: T): T[] {
  return lista.includes(item) ? lista.filter((x) => x !== item) : [...lista, item];
}

function Filtros({ f, set }: { f: FiltroRadar; set: (f: FiltroRadar) => void }) {
  return (
    <section aria-label="Filtros" className="flex flex-wrap items-center gap-2">
      {TIPOS.map((t) => (
        <Chip key={t.id} ativo={f.tipos.includes(t.id)} onClick={() => set({ ...f, tipos: alterna(f.tipos, t.id) })}>
          {t.rotulo}
        </Chip>
      ))}
      <span className="mx-1 h-4 w-px bg-line" aria-hidden="true" />
      {INDEXADORES.map((i) => (
        <Chip key={i.id} ativo={f.indexadores.includes(i.id)} onClick={() => set({ ...f, indexadores: alterna(f.indexadores, i.id) })}>
          {i.rotulo}
        </Chip>
      ))}
      <label className="flex items-center gap-1.5 text-xs text-muted">
        Vence até
        <input
          type="date"
          value={f.venceAte ?? ""}
          onChange={(e) => set({ ...f, venceAte: e.target.value || null })}
          className="rounded-lg border border-line bg-surface px-2 py-1 text-xs text-ink"
        />
      </label>
      <label className="flex items-center gap-1.5 text-xs text-muted">
        <input type="checkbox" checked={f.soPossoComprar} onChange={(e) => set({ ...f, soPossoComprar: e.target.checked })} />
        Só o que posso comprar
      </label>
      <label className="flex items-center gap-1.5 text-xs text-muted">
        <input type="checkbox" checked={f.esconderEmAtraso} onChange={(e) => set({ ...f, esconderEmAtraso: e.target.checked })} />
        Esconder em atraso
      </label>
    </section>
  );
}

function Cabecalho({ v }: { v: RadarView }) {
  const partes = [
    v.data_anbima ? `Debêntures de ${formatDate(v.data_anbima)}` : "Debêntures: sem dados",
    v.data_cvm ? `CRA/CRI: CVM ${mesAno(v.data_cvm)}` : "CRA/CRI: sem dados da CVM",
  ];
  partes.push(`Preços de CRI/CRA: ${v.data_precos ? formatDate(v.data_precos) : "nenhum arquivo enviado"}`);
  return (
    <div className="space-y-0.5 text-sm text-muted">
      <p>{partes.join(" · ")}</p>
      <p>
        Vencendo até {formatDate(v.vence_ate)} ({v.prazo_maximo_anos} anos) ·{" "}
        <Link to="/configuracoes" className="text-accent hover:underline">
          mude em Configurações
        </Link>
      </p>
    </div>
  );
}

export function Radar() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["radar"], queryFn: api.radar, retry: false });
  const atualizar = useMutation({
    mutationFn: api.atualizarRadar,
    onSuccess: (data) => qc.setQueryData(["radar"], data),
  });
  const enviar = useMutation({
    mutationFn: api.enviarPrecos,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["radar"] }),
  });
  const arquivoRef = useRef<HTMLInputElement>(null);
  const [filtro, setFiltro] = useState<FiltroRadar>(FILTRO_INICIAL);
  const v = q.data;
  const visiveis = useMemo(() => (v ? filtrar(v.titulos, filtro) : []), [v, filtro]);

  if (q.isPending) return <p className="py-16 text-center text-sm text-muted">Carregando o radar…</p>;
  if (!v) {
    return (
      <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">
        {q.error instanceof ApiError ? q.error.messages.join(" ") : "Não foi possível carregar o radar."}
      </div>
    );
  }

  const com = visiveis.filter((t) => t.com_preco);
  const sem = visiveis.filter((t) => !t.com_preco);
  const erros = v.fontes.filter((f) => f.erro);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold tracking-tight">Radar de crédito privado</h1>
          <Cabecalho v={v} />
        </div>
        <button
          type="button"
          onClick={() => atualizar.mutate()}
          disabled={atualizar.isPending}
          className="flex items-center gap-1.5 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-accent-fg disabled:opacity-60 [&_svg]:h-4 [&_svg]:w-4"
        >
          <IconRefresh spin={atualizar.isPending} />
          {atualizar.isPending ? "Atualizando… (pode levar alguns minutos)" : "Atualizar agora"}
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <label className="cursor-pointer rounded-lg border border-line bg-surface px-3 py-1.5 font-medium text-ink hover:text-accent">
          {enviar.isPending ? "Enviando…" : "Enviar preços de CRI/CRA"}
          <input
            ref={arquivoRef}
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            disabled={enviar.isPending}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) enviar.mutate(f);
              if (arquivoRef.current) arquivoRef.current.value = "";
            }}
          />
        </label>
        <span>Exporte a lista de CRI e CRA no site ANBIMA Data e envie o arquivo aqui (um por semana basta).</span>
      </div>
      {enviar.data && !enviar.isPending && (
        <div role="status" className="rounded-xl border border-pos/30 bg-pos-bg px-3 py-2 text-sm text-pos">
          {mensagemImportacao(enviar.data)}
        </div>
      )}
      {enviar.error && (
        <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">
          {enviar.error instanceof ApiError ? enviar.error.messages.join(" ") : "Não foi possível enviar o arquivo."}
        </div>
      )}

      {atualizar.error && (
        <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">
          {atualizar.error instanceof ApiError ? atualizar.error.messages.join(" ") : "Não foi possível atualizar."}
        </div>
      )}
      {erros.map((f) => (
        <div key={f.fonte} role="alert" className="rounded-xl border border-warn/30 bg-warn-bg px-3 py-2 text-xs text-warn">
          {FONTES[f.fonte] ?? f.fonte}: {f.erro}
          {f.ok_em ? ` · usando os dados de ${formatDate(f.ok_em)}` : ""}
        </div>
      ))}

      {v.titulos.length === 0 ? (
        <p className="py-12 text-center text-sm text-muted">Ainda não há dados. Toque em Atualizar agora.</p>
      ) : (
        <>
          <PainelMudancas m={v.mudancas} />
          <Filtros f={filtro} set={setFiltro} />
          {visiveis.length === 0 && <p className="py-8 text-center text-sm text-muted">Nenhum título com esses filtros.</p>}
          <Grupo
            titulo="Com preço de mercado"
            dica="Taxa indicativa da ANBIMA do dia, ordenada pelo prêmio sobre o Tesouro."
            itens={com}
          />
          <Grupo
            titulo="Sem preço de mercado (taxa de emissão)"
            dica="A taxa é a da emissão, informada à CVM: pode estar longe da de hoje. Use para descobrir, não para comparar."
            itens={sem}
          />
        </>
      )}
    </div>
  );
}
