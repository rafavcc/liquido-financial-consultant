import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Horizonte, ProductType, ProductView, SimulationResult } from "../api/types";
import { EMPTY_FILTERS, Filters, type FilterState } from "../components/Filters";
import { IconChevron, IconPlus } from "../components/Icons";
import { InputsBar } from "../components/InputsBar";
import { SortSelect } from "../components/SortSelect";
import { MarketStrip } from "../components/MarketStrip";
import { ProductCard } from "../components/ProductCard";
import { ConfirmDelete, InactiveCard, SelectionBar } from "../components/ProductActions";
import { ProductDetail } from "../components/ProductDetail";
import { ProductForm } from "../components/ProductForm";
import { TiedDialog } from "../components/TiedDialog";
import { SectionHeader } from "../components/SectionHeader";
import { formatDate, maskBRL } from "../lib/format";
import { HORIZONTES, ISENTOS_PADRAO, isIsento, ORDENACOES, tipoGrupo } from "../lib/labels";
import { dominantes, ordenar, type Ordenacao } from "../lib/ordering";
import { parseBRL } from "../lib/parse";
import { readStore, writeStore } from "../lib/storage";
import { useDebounced } from "../lib/useDebounced";

const K_VALOR = "liquido.valor";
const K_DATA = "liquido.dataAlvo";
const K_HORIZONTE = "liquido.horizonte";
const K_ORDENACAO = "liquido.ordenacao";

function readHorizonte(): Horizonte {
  const v = readStore(K_HORIZONTE);
  return HORIZONTES.some((h) => h.id === v) ? (v as Horizonte) : "DATA";
}
function readOrdenacao(h: Horizonte): Ordenacao {
  const v = readStore(K_ORDENACAO);
  const o: Ordenacao = ORDENACOES.some((x) => x.id === v) ? (v as Ordenacao) : "VALOR_LIQUIDO";
  return h === "SEM_DATA" && o === "VALOR_LIQUIDO" ? "TAXA" : o;
}

function isoDate(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
function addDays(d: Date, n: number): Date {
  const c = new Date(d);
  c.setDate(c.getDate() + n);
  return c;
}

function applyFilters(list: SimulationResult[], f: FilterState, isentos: ProductType[]): SimulationResult[] {
  return list.filter((r) => {
    const p = r.product;
    if (f.tipos.length > 0 && !f.tipos.includes(tipoGrupo(p.tipo))) return false;
    if (f.plataforma && p.plataforma !== f.plataforma) return false;
    if (f.soFgc && p.cobertura !== "FGC") return false;
    if (f.soIsentos && !isIsento(p, isentos)) return false;
    return true;
  });
}

const Empty = ({ children }: { children: React.ReactNode }) => (
  <p className="rounded-2xl border border-dashed border-line px-4 py-6 text-center text-sm text-muted">{children}</p>
);

export function Comparador() {
  const qc = useQueryClient();
  const [valor, setValor] = useState(() => readStore(K_VALOR) ?? "50.000");
  const [dataAlvo, setDataAlvo] = useState(() => readStore(K_DATA) ?? isoDate(addDays(new Date(), 365 * 3)));
  const [horizonte, setHorizonteState] = useState<Horizonte>(readHorizonte);
  const [ordenacao, setOrdenacaoState] = useState<Ordenacao>(() => readOrdenacao(readHorizonte()));
  const [filters, setFilters] = useState<FilterState>(EMPTY_FILTERS);
  const [showOff, setShowOff] = useState(false);
  const [selected, setSelected] = useState<SimulationResult | null>(null);

  // Gestão de produtos manuais (modo Selecionar)
  const [selecting, setSelecting] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [form, setForm] = useState<{ product?: ProductView } | null>(null);
  const [toDelete, setToDelete] = useState<ProductView[] | null>(null);
  const [showInativos, setShowInativos] = useState(false);
  const [actionErrors, setActionErrors] = useState<string[]>([]);

  const [destacadoId, setDestacadoId] = useState<string | null>(null);
  const [empatados, setEmpatados] = useState<SimulationResult[] | null>(null);
  const destaqueTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (destaqueTimer.current) clearTimeout(destaqueTimer.current);
  }, []);

  const irAte = useCallback((r: SimulationResult) => {
    const el = document.getElementById("card-" + r.product.id);
    if (!el) return; // lista mudou desde que o selo/popup foi montado
    const reduzido = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    el.scrollIntoView({ block: "center", behavior: reduzido ? "auto" : "smooth" });
    el.querySelector<HTMLElement>("h3 button")?.focus({ preventScroll: true });
    setDestacadoId(r.product.id);
    if (destaqueTimer.current) clearTimeout(destaqueTimer.current);
    destaqueTimer.current = setTimeout(() => {
      setDestacadoId(null);
      destaqueTimer.current = null;
    }, 2000);
  }, []);
  const irParaDominante = useCallback(
    (d: SimulationResult[]) => (d.length === 1 ? irAte(d[0]) : setEmpatados(d)),
    [irAte],
  );

  const hoje = isoDate(new Date());
  const amanha = isoDate(addDays(new Date(), 1));
  const dValor = useDebounced(valor, 400);
  const dData = useDebounced(dataAlvo, 400);

  const valorNum = parseBRL(dValor);
  const semData = horizonte === "SEM_DATA";
  const valido = valorNum !== null && Number(valorNum) > 0 && (horizonte !== "DATA" || dData > hoje);

  const setHorizonte = (h: Horizonte) => {
    setHorizonteState(h);
    writeStore(K_HORIZONTE, h);
    if (h === "SEM_DATA" && ordenacao === "VALOR_LIQUIDO") {
      setOrdenacaoState("TAXA");
      writeStore(K_ORDENACAO, "TAXA");
    }
  };
  const setOrdenacao = (o: Ordenacao) => {
    setOrdenacaoState(o);
    writeStore(K_ORDENACAO, o);
  };

  const sim = useQuery({
    queryKey: ["simulate", valorNum, horizonte, horizonte === "DATA" ? dData : null],
    queryFn: ({ signal }) => api.simulate(valorNum as string, horizonte, horizonte === "DATA" ? dData : null, signal),
    enabled: valido,
    placeholderData: keepPreviousData,
    retry: false,
  });
  // /simulate já traz `mercado`; a consulta própria só serve de fallback com entradas inválidas.
  const marketQ = useQuery({ queryKey: ["market"], queryFn: api.market, retry: false, enabled: !valido });
  const settingsQ = useQuery({ queryKey: ["settings"], queryFn: api.settings.get, retry: false });
  const list = useQuery({ queryKey: ["products"], queryFn: api.products.list, retry: false });
  const manuais = list.data;
  const editaveis = useMemo(() => new Map((manuais ?? []).map((p) => [p.id, p])), [manuais]);
  const inativos = useMemo(() => (manuais ?? []).filter((p) => !p.ativo || p.expirada), [manuais]);
  const plataformasManuais = useMemo(
    () => [...new Set((manuais ?? []).map((p) => p.plataforma))].sort((a, b) => a.localeCompare(b, "pt-BR")),
    [manuais],
  );
  const isentos: ProductType[] = settingsQ.data?.ir_exempt_types ?? ISENTOS_PADRAO;
  const refresh = useMutation({
    mutationFn: api.refreshMarket,
    onSuccess: (m) => {
      qc.setQueryData(["market"], m);
      void qc.invalidateQueries({ queryKey: ["simulate"] });
    },
  });

  // Ids que deixaram de ser editáveis (excluídos, por exemplo) saem da seleção.
  useEffect(() => {
    if (!manuais) return;
    setSelectedIds((prev) => {
      const next = new Set([...prev].filter((id) => editaveis.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [manuais, editaveis]);

  const exitSelection = useCallback(() => {
    setSelecting(false);
    setSelectedIds(new Set());
  }, []);
  useEffect(() => {
    if (!selecting || form || toDelete) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") exitSelection();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [selecting, form, toDelete, exitSelection]);

  const refetchAll = () => {
    void qc.invalidateQueries({ queryKey: ["products"] });
    void qc.invalidateQueries({ queryKey: ["simulate"] });
  };
  const onActionError = (e: unknown) =>
    setActionErrors(e instanceof ApiError ? e.messages : ["Não foi possível concluir a operação."]);
  const clearSelection = () => setSelectedIds(new Set());

  const duplicate = useMutation({
    mutationFn: (p: ProductView) => api.products.duplicate(p.id),
    onSuccess: () => { setActionErrors([]); clearSelection(); refetchAll(); },
    onError: onActionError,
  });
  const setAtivo = useMutation({
    mutationFn: async ({ ps, ativo }: { ps: ProductView[]; ativo: boolean }) => {
      for (const p of ps) {
        const { idade_dias: _i, expirada: _e, ...dados } = p;
        await api.products.update(p.id, { ...dados, ativo });
      }
    },
    onSuccess: () => { setActionErrors([]); clearSelection(); },
    onError: onActionError,
    onSettled: refetchAll,
  });
  const remove = useMutation({
    mutationFn: async (ps: ProductView[]) => {
      for (const p of ps) await api.products.remove(p.id);
    },
    onSuccess: () => { setActionErrors([]); setToDelete(null); exitSelection(); },
    onError: (e) => { setToDelete(null); onActionError(e); },
    onSettled: refetchAll,
  });
  const busy = duplicate.isPending || setAtivo.isPending || remove.isPending;

  const toggleSelect = (id: string) =>
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else if (editaveis.has(id)) next.add(id);
      return next;
    });
  const selectedProducts = [...selectedIds].map((id) => editaveis.get(id)).filter((p): p is ProductView => !!p);
  const selProps = (id: string) => ({
    selectionMode: selecting,
    selectable: selecting && editaveis.has(id),
    selected: selectedIds.has(id),
    onToggleSelect: toggleSelect,
  });
  const openEdit = (p: ProductView) => {
    exitSelection();
    setForm({ product: p });
  };
  const loadError = list.error instanceof ApiError ? list.error.messages : list.error ? ["Não foi possível carregar os produtos."] : [];
  const gestaoErros = [...actionErrors, ...loadError];

  // Com entradas inválidas (ou erro) não mostramos resultados antigos mantidos por keepPreviousData.
  const data = valido && !sim.isError ? sim.data : undefined;
  const mercado = valido ? sim.data?.mercado ?? marketQ.data : marketQ.data;
  const marketErr = refresh.error ?? (!valido ? marketQ.error : null);
  const marketMsgs = !marketErr
    ? []
    : marketErr instanceof ApiError
      ? marketErr.messages
      : ["Não foi possível atualizar os dados de mercado."];

  const plataformas = useMemo(() => {
    const all = [...(data?.vence_ate_data ?? []), ...(data?.vence_depois ?? []), ...(data?.indisponiveis ?? [])];
    return [...new Set(all.map((r) => r.product.plataforma))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [data]);

  // Plataforma que sumiu dos resultados não pode continuar filtrando.
  useEffect(() => {
    if (data && filters.plataforma && !plataformas.includes(filters.plataforma)) {
      setFilters((f) => ({ ...f, plataforma: "" }));
    }
  }, [data, plataformas, filters.plataforma]);

  const { verdes, vermelhos, cinzas } = useMemo(() => {
    const secao = (list: SimulationResult[] | undefined) => {
      const filtrada = applyFilters(list ?? [], filters, isentos);
      const lista = ordenar(filtrada, ordenacao);
      return { dom: dominantes(lista), lista };
    };
    return { verdes: secao(data?.vence_ate_data), vermelhos: secao(data?.vence_depois), cinzas: secao(data?.indisponiveis) };
  }, [data, filters, isentos, ordenacao]);

  // Só cartões visíveis podem continuar selecionados (filtro, data, horizonte ou seção recolhida).
  const visiveisIds = useMemo(() => {
    const ids = new Set<string>();
    const add = (l: SimulationResult[]) => l.forEach((r) => editaveis.has(r.product.id) && ids.add(r.product.id));
    add(verdes.lista);
    add(vermelhos.lista);
    if (showOff) add(cinzas.lista);
    if (showInativos) inativos.forEach((p) => ids.add(p.id));
    return ids;
  }, [verdes, vermelhos, cinzas, showOff, showInativos, inativos, editaveis]);
  useEffect(() => {
    setSelectedIds((prev) => {
      const next = new Set([...prev].filter((id) => visiveisIds.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [visiveisIds]);

  const erroValidacao =
    valorNum === null || Number(valorNum) <= 0
      ? "Informe um valor maior que zero."
      : horizonte === "DATA" && dData <= hoje
        ? "A data deve ser posterior a hoje."
        : null;
  const erroApi = sim.error instanceof ApiError ? sim.error.messages : sim.error ? ["Erro inesperado ao simular."] : [];
  // keepPreviousData: a resposta anterior só vale como "atual" quando é do horizonte selecionado.
  const atual = data !== undefined && data.horizonte === horizonte;
  const dataResolvida = atual ? data.data_alvo : null;
  const alvo = dataResolvida ?? (horizonte === "DATA" ? dData : null);
  const fmtAlvo = alvo ? formatDate(alvo) : "";

  return (
    <div className={`space-y-5 ${selecting ? "pb-28 sm:pb-20" : ""}`}>
      <MarketStrip mercado={mercado} refreshing={refresh.isPending} onRefresh={() => refresh.mutate()} />

      <InputsBar
        valor={valor}
        dataAlvo={dataAlvo}
        minDate={amanha}
        onValor={(v) => {
          const m = maskBRL(v);
          setValor(m);
          writeStore(K_VALOR, m);
        }}
        horizonte={horizonte}
        onHorizonte={setHorizonte}
        dataResolvida={dataResolvida}
        onData={(d) => {
          setDataAlvo(d);
          if (d) writeStore(K_DATA, d);
        }}
      />

      {marketMsgs.length > 0 && (
        <div role="alert" className="rounded-xl border border-warn/30 bg-warn-bg px-3 py-2 text-sm text-warn">
          {marketMsgs.map((m) => (
            <p key={m}>{m}</p>
          ))}
        </div>
      )}

      {(erroValidacao || erroApi.length > 0) && (
        <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">
          {(erroValidacao ? [erroValidacao] : erroApi).map((m) => (
            <p key={m}>{m}</p>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Filters value={filters} plataformas={plataformas} onChange={setFilters} />
        <SortSelect value={ordenacao} onChange={setOrdenacao} semData={semData} />
        <div className="ml-auto flex items-center gap-2">
          <button
            type="button"
            onClick={() => (selecting ? exitSelection() : setSelecting(true))}
            className="rounded-full border border-line px-4 py-2 text-sm font-medium text-muted transition hover:text-ink"
          >
            {selecting ? "Cancelar" : "Selecionar"}
          </button>
          <button
            type="button"
            onClick={() => setForm({})}
            className="inline-flex items-center gap-1.5 rounded-full bg-accent px-4 py-2 text-sm font-semibold text-accent-fg transition hover:opacity-90 [&_svg]:h-4 [&_svg]:w-4"
          >
            <IconPlus /> Novo produto
          </button>
        </div>
      </div>

      {gestaoErros.length > 0 && (
        <div role="alert" className="rounded-xl border border-neg/30 bg-neg-bg px-3 py-2 text-sm text-neg">
          {gestaoErros.map((m) => (
            <p key={m}>{m}</p>
          ))}
        </div>
      )}

      {list.isSuccess && list.data.length === 0 && (
        <div className="rounded-2xl border border-dashed border-line px-4 py-10 text-center">
          <p className="font-medium">Nenhum produto cadastrado</p>
          <p className="mx-auto mt-1 max-w-sm text-sm text-muted">
            Cadastre as ofertas que você viu na XP, no BTG ou em outra plataforma para compará-las com o Tesouro Direto.
          </p>
          <button type="button" onClick={() => setForm({})} className="mt-4 rounded-full bg-accent px-5 py-2 text-sm font-semibold text-accent-fg hover:opacity-90">
            Cadastrar primeiro produto
          </button>
        </div>
      )}

      {sim.isPending && valido && <p className="py-10 text-center text-sm text-muted">Calculando…</p>}

      {data && (
        <div className={`space-y-8 transition-opacity ${sim.isFetching ? "opacity-60" : ""}`}>
          {data.horizonte === "SEM_DATA" ? (
            <section aria-label="Todos os produtos">
              <SectionHeader
                tone="pos"
                title="Todos os produtos — até o vencimento ou 1 ano"
                count={verdes.lista.length}
                hint="Taxa líquida a.a. de cada produto no seu prazo de saída"
              />
              {verdes.lista.length === 0 ? (
                <Empty>Nada nesta seção com esses filtros.</Empty>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {verdes.lista.map((r, i) => (
                    <ProductCard key={r.product.id} result={r} rank={i + 1} destaque="taxa" dominantes={verdes.dom.get(r.product.id)} onDominantes={irParaDominante} destacado={destacadoId === r.product.id} hoje={hoje} onSelect={setSelected} isentoTypes={isentos} {...selProps(r.product.id)} />
                  ))}
                </div>
              )}
            </section>
          ) : (
          <section aria-label="Vencem até a sua data">
            <SectionHeader
              tone="pos"
              title="✅ Vencem até a sua data"
              count={verdes.lista.length}
              hint={`Líquido em ${fmtAlvo}, ${ordenacao === "VALOR_LIQUIDO" ? "do melhor para o pior" : "na ordem escolhida"}`}
            />
            {verdes.lista.length === 0 ? (
              <Empty>Nenhum produto vence até {fmtAlvo} com esses filtros.</Empty>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {verdes.lista.map((r, i) => (
                  <ProductCard key={r.product.id} result={r} rank={i + 1} dominantes={verdes.dom.get(r.product.id)} onDominantes={irParaDominante} destacado={destacadoId === r.product.id} hoje={hoje} onSelect={setSelected} isentoTypes={isentos} {...selProps(r.product.id)} />
                ))}
              </div>
            )}
          </section>
          )}

          {(data.horizonte !== "SEM_DATA" || vermelhos.lista.length > 0) && (
          <section aria-label="Vencem depois da sua data">
            <SectionHeader
              tone="neg"
              title="🔴 Vencem depois da sua data"
              count={vermelhos.lista.length}
              hint="Exigem venda antecipada ou não podem ser resgatados na data"
            />
            {vermelhos.lista.length === 0 ? (
              <Empty>Nada nesta seção com esses filtros.</Empty>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {vermelhos.lista.map((r) => (
                  <ProductCard key={r.product.id} result={r} dominantes={vermelhos.dom.get(r.product.id)} onDominantes={irParaDominante} destacado={destacadoId === r.product.id} hoje={hoje} onSelect={setSelected} isentoTypes={isentos} {...selProps(r.product.id)} />
                ))}
              </div>
            )}
          </section>
          )}

          {cinzas.lista.length > 0 && (
            <section aria-label="Indisponíveis para este valor">
              <SectionHeader
                tone="off"
                title="Indisponíveis para este valor"
                count={cinzas.lista.length}
                action={
                  <button
                    type="button"
                    aria-expanded={showOff}
                    aria-label={showOff ? "Recolher indisponíveis" : "Mostrar indisponíveis"}
                    onClick={() => setShowOff((s) => !s)}
                    className="rounded-full p-1.5 text-muted hover:text-ink"
                  >
                    <IconChevron open={showOff} />
                  </button>
                }
              />
              {showOff && (
                <div className="grid gap-3 md:grid-cols-2">
                  {cinzas.lista.map((r) => (
                    <ProductCard key={r.product.id} result={r} destacado={destacadoId === r.product.id} hoje={hoje} onSelect={setSelected} isentoTypes={isentos} {...selProps(r.product.id)} />
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      )}

      {inativos.length > 0 && (
        <section aria-label="Inativos e expirados">
          <SectionHeader
            tone="off"
            title="Inativos e expirados"
            count={inativos.length}
            hint="Não entram na comparação; reative ou edite para voltar"
            action={
              <button
                type="button"
                aria-expanded={showInativos}
                aria-label={showInativos ? "Recolher inativos e expirados" : "Mostrar inativos e expirados"}
                onClick={() => setShowInativos((s) => !s)}
                className="rounded-full p-1.5 text-muted hover:text-ink"
              >
                <IconChevron open={showInativos} />
              </button>
            }
          />
          {showInativos && (
            <ul className="grid gap-3 md:grid-cols-2">
              {inativos.map((p) => (
                <InactiveCard
                  key={p.id}
                  p={p}
                  selectionMode={selecting}
                  selected={selectedIds.has(p.id)}
                  onClick={(prod) => (selecting ? toggleSelect(prod.id) : setForm({ product: prod }))}
                />
              ))}
            </ul>
          )}
        </section>
      )}

      {selecting && selectedProducts.length > 0 && (
        <SelectionBar
          selected={selectedProducts}
          busy={busy}
          onEdit={() => openEdit(selectedProducts[0])}
          onDuplicate={() => duplicate.mutate(selectedProducts[0])}
          onSetAtivo={(ativo) => setAtivo.mutate({ ps: selectedProducts, ativo })}
          onDelete={() => setToDelete(selectedProducts)}
        />
      )}

      {form && (
        <ProductForm
          key={form.product?.id ?? "novo"}
          open
          product={form.product}
          plataformas={plataformasManuais}
          onOpenChange={(o) => !o && setForm(null)}
        />
      )}
      <ConfirmDelete products={toDelete} pending={remove.isPending} onCancel={() => setToDelete(null)} onConfirm={() => toDelete && remove.mutate(toDelete)} />

      <TiedDialog items={empatados} hoje={hoje} onPick={irAte} onCancel={() => setEmpatados(null)} />

      {selected && mercado && (
        <ProductDetail
          result={selected}
          mercado={mercado}
          isentoTypes={isentos}
          open
          onOpenChange={(o) => {
            if (!o) setSelected(null);
          }}
        />
      )}
    </div>
  );
}
