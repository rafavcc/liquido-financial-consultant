import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError } from "../api/client";
import type { FgcGrupo, FgcSemVinculo, FgcSugestao, FgcView } from "../api/types";
import { formatBRL, formatDate, formatPct } from "../lib/format";

const CARD = "rounded-2xl border border-line bg-surface p-4 shadow-card";
const BTN = "rounded-lg border border-line px-3 py-1.5 text-sm font-medium transition hover:bg-subtle disabled:opacity-50";

const mesAno = (base: string | null | undefined) => (base ? `${base.slice(5, 7)}/${base.slice(0, 4)}` : "—");
const msg = (e: unknown) => (e instanceof ApiError ? e.messages.join(" ") : "Não foi possível falar com o servidor.");

function Barra({ g }: { g: FgcGrupo }) {
  const pct = Math.min(Number(g.pct_limite), 1) * 100;
  const cor = g.status === "acima" ? "bg-neg" : g.status === "aviso" ? "bg-warn" : "bg-accent";
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-subtle" role="img" aria-label={`${formatPct(g.pct_limite, 1)} do limite`}>
      <div className={`h-full ${cor}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

function GrupoRow({ g, juntando, marcado, onMarcar, desvincular, separar }: {
  g: FgcGrupo; juntando: boolean; marcado: boolean; onMarcar: (v: boolean) => void; desvincular: (nome: string) => void; separar: (() => void) | null;
}) {
  const cor = g.status === "ok" ? "text-muted" : g.status === "aviso" ? "text-warn" : "text-neg";
  return (
    <li data-testid="fgc-grupo" className="group relative border-t border-line py-3 first:border-t-0 focus:outline-none" tabIndex={0}>
      <div className="flex items-start gap-3">
        {juntando && g.vinculado && !separar && (
          <input type="checkbox" className="mt-1" aria-label={`Juntar ${g.rotulo}`} checked={marcado} onChange={(e) => onMarcar(e.target.checked)} />
        )}
        <div className="min-w-0 flex-1 cursor-default">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <span className="font-medium">
              {g.status !== "ok" && <span aria-hidden="true">⚠ </span>}
              {g.rotulo}
              {!g.vinculado && <span className="ml-2 rounded-full bg-subtle px-2 py-0.5 text-[11px] text-muted">sem vínculo</span>}
              {g.inativo && <span className="ml-2 rounded-full bg-warn-bg px-2 py-0.5 text-[11px] text-warn">inativa no BC</span>}
            </span>
            <span className="num text-sm">
              {formatBRL(g.total)} · <span className={cor}>{formatPct(g.pct_limite, 1)}</span>
              {" · "}<span className="text-muted">folga {formatBRL(g.folga)}</span>
            </span>
          </div>
          <div className="mt-2"><Barra g={g} /></div>
        </div>
      </div>
      {/* composição: aparece com o mouse em cima (ou ao tocar, no celular) */}
      <div role="tooltip" className="absolute inset-x-0 top-full z-20 hidden pt-1 group-hover:block group-focus-within:block">
        <div className="space-y-1 rounded-xl border border-line bg-surface p-3 text-sm shadow-card">
          {g.posicoes.map((p, i) => (
            <div key={i} className="flex justify-between gap-3">
              <span className="text-muted">{p.nome} · {p.instituicao} · {formatDate(p.data)}</span>
              <span className="num">{formatBRL(p.valor)}</span>
            </div>
          ))}
          {!g.posicoes.length && <p className="text-muted">Sem posições na carteira.</p>}
          {(g.vinculado && g.emissores.length > 0) || separar ? (
            <div className="flex flex-wrap items-center gap-2 border-t border-line pt-2 text-xs text-muted">
              {g.vinculado && g.emissores.map((e) => (
                <span key={e} className="inline-flex items-center gap-1 rounded-full bg-subtle px-2 py-0.5">
                  {e}{g.emissores_auto.includes(e) && <span className="text-muted"> (automático)</span>}
                  <button type="button" className="text-accent" aria-label={`Desvincular ${e}`} title="Desvincular" onClick={() => desvincular(e)}>×</button>
                </span>
              ))}
              {separar && (
                <button type="button" className="text-accent underline" aria-label={`Separar ${g.rotulo}`} onClick={separar}>separar junção</button>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </li>
  );
}

function SemVinculo({ s, vincular, pendente }: { s: FgcSemVinculo; vincular: (cod: string) => void; pendente: boolean }) {
  const [buscando, setBuscando] = useState(false);
  const [q, setQ] = useState("");
  const busca = useQuery({ queryKey: ["fgc-inst", q], queryFn: () => api.fgcInstituicoes(q), enabled: q.trim().length >= 3 });
  const opcoes: FgcSugestao[] = q.trim().length >= 3 ? busca.data ?? [] : s.sugestoes.slice(0, 3);
  const onde = Number(s.total) > 0 ? `${formatBRL(s.total)} na carteira` : `oferta de ${s.provavel}, onde você já tem ${formatBRL(s.ja_tem)}`;
  return (
    <li data-testid={`sem-vinculo-${s.chave}`} className="border-t border-line py-3 first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium">{s.nomes.join(" · ")}</span>
        <span className="text-sm text-muted" title={s.ofertas.join("\n")}>
          {onde}
          {Number(s.total) > 0 && s.ofertas.length > 0 && ` · ${s.ofertas.length} oferta${s.ofertas.length > 1 ? "s" : ""}`}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {opcoes.map((o) => (
          <button key={o.cod_inst} type="button" className={BTN} disabled={pendente} aria-label={`Vincular a ${o.nome}`} onClick={() => vincular(o.cod_inst)}>
            {o.nome}{!o.ativa && " (inativa)"}
          </button>
        ))}
        {!buscando && (
          <button type="button" className="text-sm text-accent underline" onClick={() => setBuscando(true)}>
            {opcoes.length ? "outra…" : "buscar instituição"}
          </button>
        )}
      </div>
      {buscando && (
        <input
          autoFocus
          className="mt-2 w-full rounded-lg border border-line bg-surface px-3 py-1.5 text-sm sm:max-w-sm"
          placeholder="Nome ou CNPJ"
          aria-label={`Buscar instituição para ${s.nomes[0]}`}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      )}
    </li>
  );
}

function Conteudo({ v }: { v: FgcView }) {
  const qc = useQueryClient();
  const [erro, setErro] = useState<string | null>(null);
  const [juntando, setJuntando] = useState(false);
  const [marcados, setMarcados] = useState<string[]>([]);
  const [nome, setNome] = useState("");
  const done = { onSuccess: () => { setErro(null); return qc.invalidateQueries({ queryKey: ["fgc"] }); }, onError: (e: unknown) => setErro(msg(e)) };
  const vincular = useMutation({ mutationFn: (a: { nomes: string[]; cod: string }) => api.fgcVincular(a.nomes, a.cod), ...done });
  const juntar = useMutation({
    mutationFn: () => api.fgcJuntar(nome.trim(), marcados),
    ...done,
    onSuccess: () => { setMarcados([]); setNome(""); setJuntando(false); return done.onSuccess(); },
  });
  const separar = useMutation({ mutationFn: (id: number) => api.fgcSeparar(id), ...done });
  const desvincular = useMutation({ mutationFn: (nome: string) => api.fgcDesvincular(nome), ...done });
  const atualizar = useMutation({ mutationFn: api.fgcAtualizarBase, ...done });
  const t = v.totais!;
  const b = v.base!;
  const juncao = (chave: string) => v.juncoes.find((j) => `MERGE:${j.id}` === chave);

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">FGC por conglomerado</h1>
        <p className={`text-sm ${t.excede_teto ? "text-neg" : "text-muted"}`}>
          Limite {formatBRL(v.limite)} por conglomerado · protegido {formatBRL(t.protegido)} de {formatBRL(t.teto_4_anos)} em 4 anos · base do BC {mesAno(b.data_base)}
        </p>
      </header>
      {(b.desatualizada || b.erro) && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-warn/30 bg-warn-bg px-3 py-2 text-sm text-warn">
          <span>{b.desatualizada && "Base do Banco Central desatualizada. "}{b.erro}</span>
          <button type="button" className={BTN} disabled={atualizar.isPending} onClick={() => atualizar.mutate()}>
            {atualizar.isPending ? "Atualizando…" : "Atualizar base"}
          </button>
        </div>
      )}
      {erro && <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">{erro}</div>}

      <section className={CARD}>
        <ul>
          {v.grupos.map((g) => {
            const j = juncao(g.chave);
            return (
              <GrupoRow key={g.chave} g={g} juntando={juntando} marcado={marcados.includes(g.chave)} desvincular={(n) => desvincular.mutate(n)}
                separar={j ? () => separar.mutate(j.id) : null}
                onMarcar={(m) => setMarcados((xs) => (m ? [...xs, g.chave] : xs.filter((x) => x !== g.chave)))} />
            );
          })}
          {!v.grupos.length && <li className="py-3 text-sm text-muted">Nenhum grupo vinculado ainda.</li>}
        </ul>
        {v.grupos.length > 1 && (
          <div className="mt-3 flex flex-wrap items-end gap-2 border-t border-line pt-3">
            {!juntando ? (
              <button type="button" className="text-sm text-accent underline" onClick={() => setJuntando(true)}>Juntar grupos…</button>
            ) : (
              <>
                <label className="text-sm">
                  <span className="block text-xs text-muted">Nome do grupo</span>
                  <input className="rounded-lg border border-line bg-surface px-3 py-1.5" value={nome} onChange={(e) => setNome(e.target.value)} />
                </label>
                <button type="button" className={BTN} disabled={marcados.length < 2 || !nome.trim() || juntar.isPending} onClick={() => juntar.mutate()}>
                  Juntar grupos
                </button>
                <button type="button" className="text-sm text-muted underline" onClick={() => { setJuntando(false); setMarcados([]); }}>cancelar</button>
              </>
            )}
          </div>
        )}
      </section>

      {v.sem_vinculo.length > 0 && (
        <section className={CARD}>
          <h2 className="font-semibold">Falta vincular</h2>
          <p className="text-sm text-muted">Clique na instituição certa: todos os nomes da linha vão para ela.</p>
          <ul className="mt-2">
            {v.sem_vinculo.map((s) => (
              <SemVinculo key={s.chave} s={s} pendente={vincular.isPending} vincular={(cod) => vincular.mutate({ nomes: s.nomes, cod })} />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export function Fgc() {
  const q = useQuery({ queryKey: ["fgc"], queryFn: api.fgc, retry: false });
  if (q.isPending) return <p className="py-16 text-center text-sm text-muted">Carregando exposição ao FGC…</p>;
  if (!q.data) return <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">{msg(q.error)}</div>;
  if (!q.data.disponivel) {
    return <div role="status" className="rounded-xl border border-line bg-subtle px-3 py-2 text-sm text-muted">Sem dados do Bruto ({q.data.motivo})</div>;
  }
  return <Conteudo v={q.data} />;
}
