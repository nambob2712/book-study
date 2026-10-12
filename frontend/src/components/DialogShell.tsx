import { t } from "../locale";
import { useRef } from "react";
import type { ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";

interface DialogShellProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  wide?: boolean;
  returnFocusTo?: () => HTMLElement | null;
}

export default function DialogShell({
  open,
  onOpenChange,
  title,
  description,
  children,
  wide = false,
  returnFocusTo,
}: DialogShellProps) {
  const openerRef = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className={"dialog-content " + (wide ? "dialog-wide" : "")}
          onOpenAutoFocus={() => {
            const active = document.activeElement;
            openerRef.current = returnFocusTo?.() ?? (active instanceof HTMLElement ? active : null);
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            const opener = openerRef.current;
            if (opener?.isConnected && opener !== document.body && !opener.matches('input[type="file"]')
              && opener.getClientRects().length) opener.focus();
            else document.querySelector<HTMLElement>("main h1")?.focus();
          }}>
          <div className="dialog-heading">
            <div>
              <Dialog.Title className="text-xl font-semibold text-ink">{title}</Dialog.Title>
              {description ? <Dialog.Description className="mt-1 text-sm text-muted">{description}</Dialog.Description> : null}
            </div>
            <Dialog.Close className="button-subtle" aria-label={t("Đóng hộp thoại")}>{t('Đóng')}</Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
