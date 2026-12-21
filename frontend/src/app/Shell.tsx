import { Bell, List } from "@phosphor-icons/react";
import * as Menu from "@radix-ui/react-dropdown-menu";
import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { Wordmark } from "@/design/Logo";
import { IconButton } from "@/design/controls";
import { cx } from "@/design/cx";
import { SkeletonRows } from "@/design/states";
import { number } from "@/lib/format";
import { toggleTheme, useTheme } from "@/lib/theme";

import { CommandPalette } from "./CommandPalette";
import { PageBoundary } from "./PageBoundary";
import { useAuth, useMe } from "./auth";
import { useLiveStatus } from "./live";
import { usePageTitle } from "./title";

export const MONITOR = [
  { to: "/", label: "Overview" },
  { to: "/live", label: "Live" },
  { to: "/alerts", label: "Alerts" },
  { to: "/incidents", label: "Incidents" },
  { to: "/events", label: "Events" },
];
export const ADMIN = [
  { to: "/rules", label: "Detection rules" },
  { to: "/sensors", label: "Sensors" },
  { to: "/audit", label: "Audit log" },
  { to: "/users", label: "Users" },
  { to: "/settings", label: "Settings" },
];

export function Shell() {
  const [palette, setPalette] = useState(false);
  const [nav, setNav] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => {
    setNav(false);
  }, [pathname]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);
  return (
    <div className="flex h-dvh">
      <a
        href="#main"
        className="absolute z-50 -translate-y-20 rounded bg-surface px-3 py-2 focus:translate-y-2 focus:translate-x-2"
      >
        Skip to content
      </a>
      <Sidebar open={nav} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          onSearch={() => {
            setPalette(true);
          }}
          onNav={() => {
            setNav((open) => !open);
          }}
        />
        <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto px-6 pt-5 pb-10 outline-none max-lg:px-4">
          <PageBoundary key={pathname.split("/")[1]}>
            <Suspense fallback={<SkeletonRows rows={6} />}>
              <Outlet />
            </Suspense>
          </PageBoundary>
        </main>
      </div>
      {palette && (
        <CommandPalette
          onClose={() => {
            setPalette(false);
          }}
        />
      )}
    </div>
  );
}

function Sidebar({ open }: { open: boolean }) {
  const me = useMe();
  const { stats } = useLiveStatus();
  return (
    <aside
      className={cx(
        "flex w-52 shrink-0 flex-col border-r bg-surface",
        "max-lg:absolute max-lg:inset-y-0 max-lg:left-0 max-lg:z-30 max-lg:mt-12",
        !open && "max-lg:hidden",
      )}
    >
      <Link to="/" className="flex h-12 shrink-0 items-center border-b px-4 max-lg:hidden" aria-label="SecureWatch, overview">
        <Wordmark />
      </Link>
      <nav aria-label="Main" className="flex-1 overflow-y-auto py-4">
        <NavGroup title="Monitor" items={MONITOR} counts={{ "/alerts": stats?.open_alerts }} />
        {me.role === "admin" && <NavGroup title="Admin" items={ADMIN} />}
      </nav>
    </aside>
  );
}

function NavGroup({
  title,
  items,
  counts,
}: {
  title: string;
  items: { to: string; label: string }[];
  counts?: Record<string, number | undefined>;
}) {
  return (
    <div className="mb-5">
      <h2 className="th mb-1 px-4">{title}</h2>
      <ul>
        {items.map((item) => {
          const count = counts?.[item.to];
          return (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  cx(
                    "flex h-8 items-center justify-between border-l-2 pr-4 pl-3.5 outline-offset-[-2px]",
                    isActive
                      ? "border-accent font-medium text-ink"
                      : "border-transparent text-ink-2 hover:bg-hover hover:text-ink",
                  )
                }
              >
                {item.label}
                {count !== undefined && count > 0 && (
                  <span className="num text-label text-ink-2" title={`${number(count)} open`}>
                    {number(count)}
                  </span>
                )}
              </NavLink>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function LiveIndicator() {
  const { status, stats } = useLiveStatus();
  const text = {
    connecting: "Connecting",
    live: stats ? `Live · ${number(stats.events_per_minute)} events/min` : "Live",
    reconnecting: "Reconnecting",
    offline: "Disconnected",
  }[status];
  return (
    <span role="status" data-testid="live-status" data-status={status} className="flex items-center gap-2 text-label text-ink-2">
      <span
        aria-hidden="true"
        className={cx(
          "size-2 rounded-full",
          status === "live" && "animate-live bg-live",
          status === "offline" && "bg-down",
          (status === "connecting" || status === "reconnecting") && "bg-warn",
        )}
      />
      <span className="tabular-nums">{text}</span>
    </span>
  );
}

const isMac = /Mac|iPhone|iPad/.test(navigator.userAgent);

function TopBar({ onSearch, onNav }: { onSearch: () => void; onNav: () => void }) {
  const title = usePageTitle();
  const theme = useTheme();
  const { stats } = useLiveStatus();
  const open = stats?.open_alerts ?? 0;
  return (
    <header className="flex h-12 shrink-0 items-center gap-5 border-b bg-surface px-6 max-lg:gap-3 max-lg:px-4">
      <IconButton label="Menu" onClick={onNav} className="-ml-1.5 lg:hidden">
        <List size={18} />
      </IconButton>
      <h1 className="min-w-0 flex-1 truncate text-lead font-medium">{title}</h1>
      <LiveIndicator />
      <button
        type="button"
        onClick={onSearch}
        className="flex h-7 items-center gap-6 rounded border border-line-strong px-2 text-label text-ink-2 hover:border-ink-3 hover:text-ink max-md:hidden"
      >
        Search or jump to
        <kbd className="num text-th">{isMac ? "⌘ K" : "Ctrl K"}</kbd>
      </button>
      <Link
        to="/alerts"
        aria-label={`${number(open)} open alerts`}
        title={`${number(open)} open alerts`}
        className="relative inline-flex size-7 items-center justify-center rounded text-ink-2 hover:bg-hover hover:text-ink"
      >
        <Bell size={16} />
        {open > 0 && <span aria-hidden="true" className="absolute top-1 right-1 size-1.5 rounded-full bg-fill-critical" />}
      </Link>
      <button type="button" onClick={toggleTheme} className="rounded text-label text-ink-2 hover:text-ink">
        {theme === "dark" ? "Light" : "Dark"}
        <span className="sr-only"> theme</span>
      </button>
      <UserMenu />
    </header>
  );
}

function UserMenu() {
  const me = useMe();
  const { signOut } = useAuth();
  const item =
    "flex h-8 cursor-pointer items-center rounded px-2 text-table outline-none data-[highlighted]:bg-hover";
  return (
    <Menu.Root>
      <Menu.Trigger
        data-testid="user-menu"
        className="h-7 rounded border border-transparent px-1.5 text-table text-ink hover:border-line-strong data-[state=open]:border-line-strong"
      >
        {me.username}
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="end" sideOffset={6} className="z-40 w-56 rounded border border-line-strong bg-surface p-1">
          <div className="mb-1 border-b px-2 pt-1 pb-2">
            <p className="truncate text-table">{me.full_name}</p>
            <p className="text-label text-ink-2">{me.role === "admin" ? "Administrator" : "Analyst"}</p>
          </div>
          <Menu.Item asChild className={item}>
            <Link to="/profile">Profile and security</Link>
          </Menu.Item>
          <Menu.Item className={item} onSelect={() => void signOut()}>
            Sign out
          </Menu.Item>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
