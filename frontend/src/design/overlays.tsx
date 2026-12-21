import { X } from "@phosphor-icons/react";
import * as RadixDialog from "@radix-ui/react-dialog";
import { type FormEvent, type ReactNode, useState } from "react";

import { messageOf } from "@/lib/api";

import { Button, Field, FormError, IconButton, Textarea } from "./controls";
import { cx } from "./cx";

/**
 * A side panel that leaves the list behind it usable, so an analyst can walk through rows
 * without closing it.
 */
export function Drawer({
  open,
  onClose,
  title,
  header,
  children,
  footer,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  header?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  return (
    <RadixDialog.Root
      open={open}
      modal={false}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
    >
      <RadixDialog.Portal>
        <RadixDialog.Content
          aria-describedby={undefined}
          onInteractOutside={(e) => {
            e.preventDefault();
          }}
          className={cx(
            "fixed inset-y-0 right-0 z-30 flex w-full flex-col border-l border-line-strong bg-surface outline-none",
            wide ? "max-w-[680px]" : "max-w-[560px]",
          )}
        >
          <header className="flex items-start gap-3 border-b px-5 py-3.5">
            <div className="min-w-0 flex-1">
              {header}
              <RadixDialog.Title className="text-lead leading-6 font-medium break-words">{title}</RadixDialog.Title>
            </div>
            <RadixDialog.Close asChild>
              <IconButton label="Close">
                <X size={16} />
              </IconButton>
            </RadixDialog.Close>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
          {footer && <footer className="border-t px-5 py-3">{footer}</footer>}
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}

export function Dialog({
  open,
  onClose,
  title,
  children,
  width = "max-w-md",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  width?: string;
}) {
  return (
    <RadixDialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
    >
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-40 bg-ink/25" />
        <RadixDialog.Content
          aria-describedby={undefined}
          className={cx(
            "fixed top-[14vh] left-1/2 z-50 max-h-[78vh] w-[calc(100vw-32px)] -translate-x-1/2 overflow-y-auto",
            "rounded border border-line-strong bg-surface p-5 outline-none",
            width,
          )}
        >
          <RadixDialog.Title className="mb-3 text-lead font-medium">{title}</RadixDialog.Title>
          {children}
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}

export function DialogActions({ children }: { children: ReactNode }) {
  return <div className="mt-5 flex justify-end gap-2">{children}</div>;
}

/** Asks before something that cannot be taken back. With `reason`, the answer needs a sentence. */
export function Confirm({
  title,
  children,
  action,
  onConfirm,
  onClose,
  reason,
  danger = true,
}: {
  title: string;
  children?: ReactNode;
  action: string;
  onConfirm: (reason: string) => Promise<unknown>;
  onClose: () => void;
  reason?: { label: string; placeholder: string };
  danger?: boolean;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (reason && text.trim().length < 3) {
      setError("Write at least a few words, so the next person understands.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await onConfirm(text.trim());
      onClose();
    } catch (cause) {
      setError(messageOf(cause));
      setBusy(false);
    }
  };
  return (
    <Dialog open onClose={onClose} title={title}>
      <form onSubmit={(e) => void submit(e)} className="space-y-3">
        {children && <div className="text-table text-ink-2">{children}</div>}
        {reason && (
          <Field label={reason.label}>
            {(p) => (
              <Textarea
                {...p}
                autoFocus
                maxLength={500}
                placeholder={reason.placeholder}
                value={text}
                onChange={(e) => {
                  setText(e.target.value);
                }}
              />
            )}
          </Field>
        )}
        <FormError>{error}</FormError>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant={danger ? "danger" : "primary"} busy={busy}>
            {action}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
