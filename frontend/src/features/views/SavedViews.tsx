import { CaretDown, X } from "@phosphor-icons/react";
import * as Popover from "@radix-ui/react-popover";
import { type FormEvent, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { Button, FormError, IconButton, Input } from "@/design/controls";
import { api, messageOf } from "@/lib/api";
import { useAction, useViews } from "@/lib/queries";

const MAX_LENGTH = 300;

/** The address already holds every filter, so a view is a name for its query string. */
export function SavedViews({ page }: { page: "events" | "alerts" }) {
  const [params, setParams] = useSearchParams();
  const views = useViews();
  const [name, setName] = useState("");
  const [open, setOpen] = useState(false);
  const save = useAction(
    (input: { name: string; search: string }) =>
      api.post("/views", { page, name: input.name, query: { search: input.search } }),
    ["views"],
  );
  const remove = useAction((id: string) => api.delete(`/views/${id}`), ["views"]);
  const mine = (views.data ?? []).filter((v) => v.page === page);
  const current = new URLSearchParams(params);
  current.delete("page");
  const search = current.toString();
  const tooLong = search.length > MAX_LENGTH;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(
      { name: name.trim(), search },
      {
        onSuccess: () => {
          setName("");
        },
      },
    );
  };
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger className="inline-flex h-8 items-center gap-1.5 rounded px-2 text-table text-ink-2 hover:text-ink">
        Saved views <CaretDown size={11} />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={4}
          className="z-40 w-72 rounded border border-line-strong bg-surface p-2 outline-none"
        >
          {mine.length === 0 && (
            <p className="px-1.5 py-1 text-table text-ink-2">Set some filters, then save them here under a name.</p>
          )}
          <ul>
            {mine.map((v) => (
              <li key={v.id} className="flex items-center rounded hover:bg-hover">
                <button
                  type="button"
                  className="min-w-0 flex-1 truncate px-1.5 py-1 text-left text-table"
                  onClick={() => {
                    setParams(new URLSearchParams(v.query.search ?? ""));
                    setOpen(false);
                  }}
                >
                  {v.name}
                </button>
                <IconButton
                  label={`Delete the view ${v.name}`}
                  onClick={() => {
                    remove.mutate(v.id);
                  }}
                >
                  <X size={12} />
                </IconButton>
              </li>
            ))}
          </ul>
          {search && (
            <form onSubmit={submit} className="mt-2 space-y-2 border-t pt-2">
              <div className="flex gap-2">
                <Input
                  aria-label="Name of the view"
                  placeholder="Name for the current filters"
                  maxLength={80}
                  value={name}
                  onChange={(e) => {
                    setName(e.target.value);
                  }}
                />
                <Button type="submit" disabled={!name.trim() || tooLong} busy={save.isPending}>
                  Save
                </Button>
              </div>
              {tooLong && <FormError>These filters are too long to save.</FormError>}
              {save.error && <FormError>{messageOf(save.error)}</FormError>}
            </form>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
