import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError } from "../api/client";
import type { FgcGrupo, FgcSemVinculo, FgcSugestao, FgcView } from "../api/types";
import { formatBRL, formatDate, formatPct } from "../lib/format";

const CARD = "rounded-2xl border border-line bg-surface p-4 shadow-card";
const BTN = "rounded-lg border border-line px-3 py-1.5 text-sm font-medium transition hover:bg-subtle disabled:opacity-50";

const mesAno = (base: string | null | undefined) => (base ? `${base.slice(5, 7)}/${base.slice(0, 4)}` : "—");
const msg = (e: unknown) => (e instanceof ApiError ? e.messages.join(" ") : "Não foi possível falar com o servidor.");

function intervaloExtratos(grupos: FgcGrupo[]): string {
  const datas = grupos.flatMap((g) => g.posicoes.map((p) => p.data)).sort();
  if (!datas.length) return "";
  const [a, b] = [datas[0], datas[datas.length - 1]];
  return a === b ? ` (extratos de ${formatDate(a)})` : ` (extratos de ${formatDate(a)} a ${formatDate(b)})`;
}

function Barra({ g }: { g: FgcGrupo }) {
  const pct = Math.min(Number(g.pct_limite), 1) * 100;
  const cor = g.status === "acima" ? "bg-neg" : g.status === "aviso" ? "bg-warn" : "bg-accent";
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-subtle" role="img" aria-label={`${formatPct(g.pct_limite, 1)} do limite`}>
      <div className={`h-full ${cor}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

function GrupoRow({ g, marcado, onMarcar, desvincular }: { g: FgcGrupo; marcado: boolean; onMarcar: (v: boolean) => void; desvincular: (nome: string) => void }) {
  const podeJuntar = g.vinculado && !g.chave.startsWith("MERGE:");
  return (
    <li data-testid="fgc-grupo" className="border-t border-line py-3 first:border-t-0">
      <div className="flex items-start gap-3">
        {podeJuntar ? (
          <input type="checkbox" className="mt-1" aria-label={`Juntar ${g.rotulo}`} checked={marcado} onChange={(e) => onMarcar(e.target.checked)} />
        ) : (
          <span className="w-[13px]" />
        )}
        <details className="min-w-0 flex-1">
          <summary className="cursor-pointer list-none">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <span className="font-medium">
                {g.status !== "ok" && <span aria-hidden="true">⚠ </span>}
                {g.rotulo}
                {!g.vinculado && <span className="ml-2 rounded-full bg-subtle px-2 py-0.5 text-[11px] text-muted">sem vínculo</span>}
                {g.inativo && <span className="ml-2 rounded-full bg-warn-bg px-2 py-0.5 text-[11px] text-warn">inativa no BC</span>}
              </span>
              <span className="num text-sm">
                {formatBRL(g.total)} · <span className={g.status === "ok" ? "text-muted" : g.status === "aviso" ? "text-warn" : "text-neg"}>{formatPct(g.pct_limite, 1)}</span>
                {" · "}
                <span className="text-muted">folga {formatBRL(g.folga)}</span>
              </span>
            </div>
            <div className="mt-2"><Barra g={g} /></div>
          </summary>
          <div className="mt-3 space-y-1 text-sm">
            {g.posicoes.map((p, i) => (
              <div key={i} className="flex justify-between gap-3">
                <span className="text-muted">{p.nome} · {p.instituicao} · {formatDate(p.data)}</span>
                <span className="num">{formatBRL(p.valor)}</span>
              </div>
            ))}
            {g.instituicoes.length > 0 && <p className="text-xs text-muted">Instituições do grupo: {g.instituicoes.join(", ")}</p>}
            {g.vinculado && g.emissores.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="text-muted">Nomes vinculados a este grupo:</span>
                {g.emissores.map((e) => (
                  <span key={e} className="inline-flex items-center gap-1 rounded-full bg-subtle px-2 py-0.5">
                    {e}
                    <button type="button" className="text-accent underline" aria-label={`Desvincular ${e}`} onClick={() => desvincular(e)}>
                      desvincular
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>
        </details>
      </div>
    </li>
  );
}

function SemVinculo({ s, vincular, pendente }: { s: FgcSemVinculo; vincular: (cod: string) => void; pendente: boolean }) {
  const [q, setQ] = useState("");
  const busca = useQuery({ queryKey: ["fgc-inst", q], queryFn: () => api.fgcInstituicoes(q), enabled: q.trim().length >= 3 });
  const opcoes: FgcSugestao[] = q.trim().length >= 3 ? busca.data ?? [] : s.sugestoes;
  return (
    <li data-testid={`sem-vinculo-${s.nome}`} className="border-t border-line py-3 first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium">“{s.nome}”</span>
        <span className="text-sm text-muted">
          {s.origem === "bruto" ? `na carteira: ${formatBRL(s.total)}` : `oferta: ${s.produtos.join(", ")}`}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        {opcoes.map((o) => (
          <button key={o.cod_inst} type="button" className={BTN} disabled={pendente} aria-label={`Vincular a ${o.nome}`} onClick={() => vincular(o.cod_inst)}>
            {o.nome}{!o.ativa && " (inativa)"} <span className="text-muted">· vincular</span>
          </button>
        ))}
        {!opcoes.length && <span className="text-sm text-muted">Sem sugestões: busque pelo nome ou CNPJ.</span>}
      </div>
      <input
        className="mt-2 w-full rounded-lg border border-line bg-surface px-3 py-1.5 text-sm sm:max-w-sm"
        placeholder="Buscar instituição por nome ou CNPJ"
        aria-label={`Buscar instituição para ${s.nome}`}
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
    </li>
  );
}

function Conteudo({ v }: { v: FgcView }) {
  const qc = useQueryClient();
  const [erro, setErro] = useState<string | null>(null);
  const [marcados, setMarcados] = useState<string[]>([]);
  const [nome, setNome] = useState("");
  const done = { onSuccess: () => { setErro(null); return qc.invalidateQueries({ queryKey: ["fgc"] }); }, onError: (e: unknown) => setErro(msg(e)) };
  const vincular = useMutation({ mutationFn: (a: { nome: string; cod: string }) => api.fgcVincular(a.nome, a.cod), ...done });
  const juntar = useMutation({
    mutationFn: () => api.fgcJuntar(nome.trim(), marcados),
    ...done,
    onSuccess: () => { setMarcados([]); setNome(""); return done.onSuccess(); },
  });
  const separar = useMutation({ mutationFn: (id: number) => api.fgcSeparar(id), ...done });
  const desvincular = useMutation({ mutationFn: (nome: string) => api.fgcDesvincular(nome), ...done });
  const atualizar = useMutation({ mutationFn: api.fgcAtualizarBase, ...done });
  const t = v.totais!;
  const b = v.base!;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">FGC por conglomerado</h1>
          <p className="text-sm text-muted">
            Base IF.data {mesAno(b.data_base)} · saldos do Bruto{intervaloExtratos(v.grupos)} · limite {formatBRL(v.limite)} por conglomerado
          </p>
        </div>
        <button type="button" className={BTN} disabled={atualizar.isPending} onClick={() => atualizar.mutate()}>
          {atualizar.isPending ? "Atualizando…" : "Atualizar base"}
        </button>
      </header>
      {(b.desatualizada || b.erro) && (
        <div role="status" className="rounded-xl border border-warn/30 bg-warn-bg px-3 py-2 text-sm text-warn">
          {b.desatualizada && "Base do IF.data desatualizada. "}
          {b.erro}
        </div>
      )}
      {erro && <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">{erro}</div>}

      <section className={CARD}>
        <p className={`text-sm ${t.excede_teto ? "text-neg" : "text-muted"}`}>
          Protegido {formatBRL(t.protegido)} de {formatBRL(t.teto_4_anos)} (teto do FGC a cada 4 anos)
          {Number(t.coberto) > Number(t.protegido) && ` · ${formatBRL(String(Number(t.coberto) - Number(t.protegido)))} sem garantia`}
        </p>
        <ul className="mt-2">
          {v.grupos.map((g) => (
            <GrupoRow key={g.chave} g={g} marcado={marcados.includes(g.chave)} desvincular={(n) => desvincular.mutate(n)}
              onMarcar={(m) => setMarcados((xs) => (m ? [...xs, g.chave] : xs.filter((x) => x !== g.chave)))} />
          ))}
          {!v.grupos.length && <li className="py-3 text-sm text-muted">Nenhum produto coberto pelo FGC na carteira.</li>}
        </ul>
        <div className="mt-3 flex flex-wrap items-end gap-2 border-t border-line pt-3">
          <label className="text-sm">
            <span className="block text-xs text-muted">Nome do grupo</span>
            <input className="rounded-lg border border-line bg-surface px-3 py-1.5" value={nome} onChange={(e) => setNome(e.target.value)} />
          </label>
          <button type="button" className={BTN} disabled={marcados.length < 2 || !nome.trim() || juntar.isPending} onClick={() => juntar.mutate()}>
            Juntar grupos
          </button>
          <span className="text-xs text-muted">Marque dois ou mais grupos que o Banco Central separa, mas que você considera um só.</span>
        </div>
        {v.juncoes.length > 0 && (
          <ul className="mt-2 space-y-1 text-sm">
            {v.juncoes.map((j) => (
              <li key={j.id} className="flex items-center gap-2">
                <span>Junção “{j.rotulo}”: {j.membros.join(" + ")}</span>
                <button type="button" className="text-xs text-accent underline" onClick={() => separar.mutate(j.id)}>Desfazer</button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {v.sem_vinculo.length > 0 && (
        <section className={CARD}>
          <h2 className="font-semibold">Emissores sem vínculo</h2>
          <p className="text-sm text-muted">Escolha a instituição do Banco Central de cada emissor. O vínculo vale para a carteira e para as ofertas.</p>
          <ul className="mt-2">
            {v.sem_vinculo.map((s) => (
              <SemVinculo key={`${s.origem}-${s.nome}`} s={s} pendente={vincular.isPending} vincular={(cod) => vincular.mutate({ nome: s.nome, cod })} />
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
