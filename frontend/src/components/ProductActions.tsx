import * as Dialog from "@radix-ui/react-dialog";
import type { ProductView } from "../api/types";
import { formatBRL, formatDate, idadeLabel } from "../lib/format";
import { indexLabel, resgateLabel, tipoLabel } from "../lib/labels";

const Chip = ({ children, className = "bg-subtle text-muted" }: { children: React.ReactNode; className?: string }) => (
  <span className={`inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium leading-4 ${className}`}>{children}</span>
);

export function resumo(p: ProductView): string {
  const dn = resgateLabel(p);
  return [
    p.plataforma,
    tipoLabel(p.tipo) + (dn ? ` ${dn}` : ""),
    indexLabel(p.indexador, p.taxa),
    p.data_vencimento ? `vence ${formatDate(p.data_vencimento)}` : null,
    p.idade_dias != null ? idadeLabel(p.idade_dias) : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function ConfirmDelete({
  products,
  pending,
  onCancel,
  onConfirm,
}: {
  products: ProductView[] | null;
  pending: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const n = products?.length ?? 0;
  return (
    <Dialog.Root open={products !== null} onOpenChange={(o) => !o && !pending && onCancel()}>
      <Dialog.Portal>
        <Dialog.Overlay className="detail-overlay fixed inset-0 z-40 bg-black/50" />
        <Dialog.Content className="detail-content fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-sm -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-line bg-surface p-5 text-ink shadow-xl">
          <Dialog.Title className="text-base font-semibold">{n > 1 ? `Excluir ${n} produtos?` : "Excluir produto?"}</Dialog.Title>
          <Dialog.Description asChild>
            <div className="mt-1.5 text-sm text-muted">
              {n === 1 && products ? (
                <p>{`"${products[0].nome}" será removido da sua lista e das comparações. Esta ação não pode ser desfeita.`}</p>
              ) : (
                <>
                  <p>Serão removidos da sua lista e das comparações. Esta ação não pode ser desfeita.</p>
                  <ul className="mt-2 max-h-40 list-disc space-y-0.5 overflow-y-auto pl-5">
                    {(products ?? []).map((p) => (
                      <li key={p.id}>{p.nome}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          </Dialog.Description>
          <div className="mt-5 flex justify-end gap-2">
            <Dialog.Close className="rounded-xl border border-line px-4 py-2 text-sm font-medium text-muted hover:text-ink">Cancelar</Dialog.Close>
            <button type="button" disabled={pending} onClick={onConfirm} className="rounded-xl bg-neg px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60">
              {pending ? "Excluindo…" : "Excluir"}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

const barBtn =
  "rounded-full px-3.5 py-1.5 text-sm font-medium transition hover:bg-subtle disabled:opacity-60";

export function SelectionBar({
  selected,
  busy,
  onEdit,
  onDuplicate,
  onSetAtivo,
  onDelete,
}: {
  selected: ProductView[];
  busy: boolean;
  onEdit: () => void;
  onDuplicate: () => void;
  onSetAtivo: (ativo: boolean) => void;
  onDelete: () => void;
}) {
  const n = selected.length;
  const todosAtivos = n > 0 && selected.every((p) => p.ativo);
  const todosInativos = n > 0 && selected.every((p) => !p.ativo);
  return (
    <div
      role="toolbar"
      aria-label="Ações da seleção"
      className="pointer-events-none fixed inset-x-0 bottom-[calc(env(safe-area-inset-bottom)+4rem)] z-30 flex justify-center px-3 sm:bottom-4"
    >
      <div className="pointer-events-auto flex max-w-full flex-wrap items-center justify-center gap-x-1 gap-y-1 rounded-2xl border border-line bg-surface px-3 py-2 shadow-xl">
        <span className="px-2 text-sm font-semibold">{n === 1 ? "1 selecionado" : `${n} selecionados`}</span>
        {n === 1 && (
          <>
            <button type="button" className={barBtn} disabled={busy} onClick={onEdit}>Editar</button>
            <button type="button" className={barBtn} disabled={busy} onClick={onDuplicate}>Duplicar</button>
          </>
        )}
        {todosAtivos && <button type="button" className={barBtn} disabled={busy} onClick={() => onSetAtivo(false)}>Desativar</button>}
        {todosInativos && <button type="button" className={barBtn} disabled={busy} onClick={() => onSetAtivo(true)}>Ativar</button>}
        {n >= 1 && <button type="button" className={`${barBtn} text-neg`} disabled={busy} onClick={onDelete}>Excluir</button>}
      </div>
    </div>
  );
}

export function InactiveCard({
  p,
  selectionMode = false,
  selected = false,
  onClick,
}: {
  p: ProductView;
  selectionMode?: boolean;
  selected?: boolean;
  onClick: (p: ProductView) => void;
}) {
  const minimo = Number(p.valor_minimo) > 0 ? `mín. ${formatBRL(p.valor_minimo)}` : null;
  return (
    <li
      className={`relative rounded-2xl border bg-surface shadow-card transition ${selected ? "border-accent ring-2 ring-accent" : "border-line"} ${p.expirada ? "opacity-70 grayscale" : "opacity-80"}`}
    >
      <button
        type="button"
        aria-pressed={selectionMode ? selected : undefined}
        aria-label={selectionMode ? undefined : `Editar ${p.nome}`}
        onClick={() => onClick(p)}
        className="flex w-full items-start gap-3 rounded-2xl p-3 pl-4 text-left"
      >
        {selectionMode && (
          <span
            data-testid="card-checkbox"
            aria-hidden="true"
            className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border text-xs font-bold ${selected ? "border-accent bg-accent text-accent-fg" : "border-line bg-surface"}`}
          >
            {selected ? "✓" : ""}
          </span>
        )}
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[15px] font-semibold leading-tight">
            <span className="truncate">{p.nome}</span>
            {p.exemplo && <Chip className="bg-off-bg text-muted">Exemplo</Chip>}
            {!p.ativo && <Chip>Inativo</Chip>}
            {p.expirada && <Chip className="bg-off-bg text-off">expirada</Chip>}
          </span>
          <span className="mt-1 block text-xs leading-5 text-muted">
            {resumo(p)}
            {minimo && ` · ${minimo}`}
          </span>
        </span>
      </button>
    </li>
  );
}
