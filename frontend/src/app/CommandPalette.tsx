import * as RadixDialog from "@radix-ui/react-dialog";
import { useQuery } from "@tanstack/react-query";
import { type KeyboardEvent, type ReactNode, useEffect, useMemo, useState } from "react";
import { useMatch, useNavigate } from "react-router-dom";

import { SeverityMark } from "@/design/badges";
import { cx } from "@/design/cx";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { statusLabel } from "@/lib/format";
import { useAssign } from "@/lib/queries";
import { toggleTheme } from "@/lib/theme";
import type { AlertPage, IpRow, User } from "@/lib/types";

import { ADMIN, MONITOR } from "./Shell";
import { useAuth, useMe } from "./auth";

interface Item {
  id: string;
  group: string;
  label: string;
  detail?: string;
  mark?: ReactNode;
  run: () => void;
}

function useDebounced(value: string, delay: number): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettled(value);
    }, delay);
    return () => {
      clearTimeout(timer);
    };
  }, [value, delay]);
  return settled;
}

/** Everything the analyst can reach without the mouse: pages, actions, and records by name. */
export function CommandPalette({ onClose }: { onClose: () => void }) {
  const me = useMe();
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const assign = useAssign();
  const openAlert = useMatch("/alerts/:id")?.params.id;
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const q = useDebounced(text.trim(), 180);
  const admin = me.role === "admin";

  const found = useQuery({
    queryKey: ["palette", q, admin],
    enabled: q.length >= 2,
    queryFn: async () => {
      const [alerts, ips, users] = await Promise.all([
        api.get<AlertPage>("/alerts", { q, page_size: 5 }),
        api.get<IpRow[]>("/ips", { q, limit: 5 }),
        admin ? api.get<User[]>("/users", { q }) : null,
      ]);
      return { alerts: alerts.items, ips, users: users?.slice(0, 5) ?? [] };
    },
  });

  const items = useMemo(() => {
    const go = (to: string) => () => {
      navigate(to);
    };
    const commands: Item[] = [
      ...(openAlert
        ? [
            {
              id: "assign",
              group: "Actions",
              label: "Assign this alert to me",
              run: () => {
                assign.mutate(
                  { id: openAlert, userId: me.id },
                  {
                    onSuccess: () => {
                      toast({ text: "The alert is now yours." });
                    },
                    onError: (e) => {
                      toast({ text: messageOf(e) });
                    },
                  },
                );
              },
            },
          ]
        : []),
      ...[...MONITOR, ...(admin ? ADMIN : [])].map((p) => ({
        id: p.to,
        group: "Go to",
        label: p.label,
        run: go(p.to),
      })),
      { id: "ips", group: "Go to", label: "Addresses and watchlist", run: go("/ips") },
      { id: "mine", group: "Go to", label: "Alerts assigned to me", run: go("/alerts?assigned=me") },
      { id: "profile", group: "Go to", label: "Profile and security", run: go("/profile") },
      { id: "theme", group: "Actions", label: "Toggle theme", run: toggleTheme },
      { id: "out", group: "Actions", label: "Sign out", run: () => void signOut() },
    ].filter((c) => c.label.toLowerCase().includes(text.trim().toLowerCase()));
    const records: Item[] = q.length < 2 ? [] : [
      ...(found.data?.alerts ?? []).map((a) => ({
        id: a.id,
        group: "Alerts",
        label: a.title,
        detail: statusLabel[a.status],
        mark: <SeverityMark severity={a.severity} />,
        run: go(`/alerts/${a.id}`),
      })),
      ...(found.data?.ips ?? []).map((ip) => ({
        id: ip.ip,
        group: "Addresses",
        label: ip.ip,
        detail: `Risk ${String(Math.round(ip.risk_score))}`,
        run: go(`/ips/${encodeURIComponent(ip.ip)}`),
      })),
      ...(found.data?.users ?? []).map((u) => ({
        id: u.id,
        group: "Users",
        label: u.username,
        detail: u.full_name,
        run: go(`/users?q=${encodeURIComponent(u.username)}`),
      })),
      {
        id: "events",
        group: "Events",
        label: `Search events for "${q}"`,
        run: go(`/events?q=${encodeURIComponent(q)}`),
      },
    ];
    // Stable grouping: items of one group stay together, in order of first appearance.
    const all = [...records, ...commands];
    const groups = [...new Set(all.map((i) => i.group))];
    return groups.flatMap((g) => all.filter((i) => i.group === g));
  }, [admin, assign, found.data, me.id, navigate, openAlert, q, signOut, text, toast]);

  const index = Math.min(active, items.length - 1);
  const choose = (item: Item | undefined) => {
    if (!item) return;
    onClose();
    item.run();
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown") setActive((index + 1) % items.length);
    else if (e.key === "ArrowUp") setActive((index - 1 + items.length) % items.length);
    else if (e.key === "Enter") choose(items[index]);
    else return;
    e.preventDefault();
  };

  return (
    <RadixDialog.Root
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-40 bg-ink/25" />
        <RadixDialog.Content
          aria-describedby={undefined}
          className="fixed top-[12vh] left-1/2 z-50 w-[560px] max-w-[calc(100vw-32px)] -translate-x-1/2 rounded border border-line-strong bg-surface outline-none"
        >
          <RadixDialog.Title className="sr-only">Search or jump to</RadixDialog.Title>
          <input
            role="combobox"
            aria-expanded="true"
            aria-controls="palette-list"
            aria-activedescendant={items[index] ? `palette-${String(index)}` : undefined}
            aria-label="Search pages, alerts, addresses"
            placeholder="Page, alert, IP address or user"
            maxLength={100}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
            className="h-12 w-full border-b bg-transparent px-4 text-lead outline-none"
          />
          <ul id="palette-list" role="listbox" aria-label="Results" className="max-h-[52vh] overflow-y-auto py-2">
            {items.map((item, i) => (
              <li key={`${item.group}-${item.id}`} role="presentation">
                {items[i - 1]?.group !== item.group && <p className="th px-4 pt-2 pb-1">{item.group}</p>}
                <div
                  id={`palette-${String(i)}`}
                  role="option"
                  aria-selected={i === index}
                  ref={i === index ? (el) => el?.scrollIntoView({ block: "nearest" }) : undefined}
                  onMouseMove={() => {
                    setActive(i);
                  }}
                  onClick={() => {
                    choose(item);
                  }}
                  className={cx(
                    "flex h-8 cursor-pointer items-center gap-2 px-4 text-table",
                    i === index && "bg-accent-tint",
                  )}
                >
                  {item.mark}
                  <span className={cx("min-w-0 flex-1 truncate", item.group === "Addresses" && "num")}>{item.label}</span>
                  {item.detail && <span className="text-label text-ink-2">{item.detail}</span>}
                </div>
              </li>
            ))}
            {items.length === 0 && <li className="px-4 py-3 text-table text-ink-2">Nothing matches.</li>}
          </ul>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}
