import * as Dialog from "@radix-ui/react-dialog";
import { useRef } from "react";
import type { SimulationResult } from "../api/types";
import { prazoSaidaLabel } from "../lib/labels";

interface Props {
  items: SimulationResult[] | null;
  hoje: string;
  /** Chamado depois que o popup fechou por escolha (no onCloseAutoFocus, para o Radix não devolver o foco ao selo). */
  onPick: (r: SimulationResult) => void;
  /** Pedido de fechar (Esc, fora, Cancelar ou escolha). */
  onCancel: () => void;
}

export function TiedDialog({ items, hoje, onPick, onCancel }: Props) {
  const picked = useRef<SimulationResult | null>(null);
  return (
    <Dialog.Root open={items !== null} onOpenChange={(o) => !o && onCancel()}>
      <Dialog.Portal>
        <Dialog.Overlay className="detail-overlay fixed inset-0 z-40 bg-black/50" />
        <Dialog.Content
          onOpenAutoFocus={() => {
            picked.current = null;
          }}
          onCloseAutoFocus={(e) => {
            const r = picked.current;
            picked.current = null;
            if (r) {
              e.preventDefault();
              onPick(r);
            }
          }}
          className="detail-content fixed left-1/2 top-1/2 z-50 flex max-h-[80vh] w-[calc(100%-2rem)] max-w-sm -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl border border-line bg-surface p-5 text-ink shadow-xl"
        >
          <Dialog.Title className="text-base font-semibold">Opções melhores</Dialog.Title>
          <Dialog.Description className="mt-1.5 text-sm text-muted">
            Estas opções pagam a mesma taxa líquida. Escolha uma para ir até ela.
          </Dialog.Description>
          <ul className="mt-3 min-h-0 flex-1 space-y-2 overflow-y-auto">
            {(items ?? []).map((r) => (
              <li key={r.product.id}>
                <button
                  type="button"
                  onClick={() => {
                    picked.current = r;
                    onCancel();
                  }}
                  className="w-full rounded-xl border border-line px-3 py-2 text-left hover:border-accent"
                >
                  <span className="block text-sm font-semibold">{r.product.nome}</span>
                  <span className="block text-xs text-muted">
                    {r.product.plataforma}
                    {prazoSaidaLabel(r, hoje) ? ` · ${prazoSaidaLabel(r, hoje)}` : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-4 flex justify-end">
            <Dialog.Close className="rounded-xl border border-line px-4 py-2 text-sm font-medium text-muted hover:text-ink">Cancelar</Dialog.Close>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
