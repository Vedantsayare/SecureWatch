import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useCallback, useState } from "react";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { Button } from "@/design/controls";
import { None, Time } from "@/design/data";
import { FilterBar, SearchInput } from "@/design/filters";
import { EmptyState } from "@/design/states";
import { api } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import type { User } from "@/lib/types";

import { NewUser } from "./NewUser";
import { UserDrawer } from "./UserDrawer";
import { isLocked } from "./account";

const FILTERS = { q: "", user: "" };

const COLUMNS: ColumnDef<User>[] = [
  {
    id: "username",
    header: "Username",
    cell: ({ row }) => <span className="font-medium">{row.original.username}</span>,
    meta: { width: "160px" },
  },
  { id: "name", header: "Name", cell: ({ row }) => row.original.full_name },
  {
    id: "email",
    header: "E-mail",
    cell: ({ row }) => <span title={row.original.email}>{row.original.email}</span>,
    meta: { from: "lg" },
  },
  {
    id: "role",
    header: "Role",
    cell: ({ row }) => (row.original.role === "admin" ? "Administrator" : "Analyst"),
    meta: { width: "116px" },
  },
  {
    id: "mfa",
    header: "Two-factor",
    cell: ({ row }) => (row.original.mfa_enabled ? "On" : <None>Off</None>),
    meta: { width: "96px" },
  },
  {
    id: "state",
    header: "Account",
    cell: ({ row }) =>
      !row.original.is_active ? (
        <None>Deactivated</None>
      ) : isLocked(row.original) ? (
        <span className="font-medium text-high">Locked</span>
      ) : (
        "Active"
      ),
    meta: { width: "104px" },
  },
  {
    id: "last",
    header: "Last sign-in",
    cell: ({ row }) => (row.original.last_login_at ? <Time at={row.original.last_login_at} /> : <None>Never</None>),
    meta: { width: "112px" },
  },
];

export default function UsersPage() {
  useTitle("Users");
  const { values, set } = useFilters(FILTERS);
  const [adding, setAdding] = useState(false);
  const { data, error, refetch } = useQuery({
    queryKey: ["users", values.q],
    queryFn: () => api.get<User[]>("/users", { q: values.q }),
  });
  const selected = data?.find((u) => u.id === values.user);
  const onSearch = useCallback(
    (q: string) => {
      set({ q });
    },
    [set],
  );
  return (
    <div className="space-y-4">
      <FilterBar
        aside={
          <Button
            variant="primary"
            onClick={() => {
              setAdding(true);
            }}
          >
            Add a user
          </Button>
        }
      >
        <SearchInput
          hotkey
          label="Search users"
          placeholder="Name, username or e-mail"
          className="w-64"
          value={values.q}
          onChange={onSearch}
        />
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable
          label="Users"
          columns={COLUMNS}
          rows={data}
          rowId={(u) => u.id}
          selected={selected?.id}
          onOpen={(u) => {
            set({ user: u.id });
          }}
          error={error}
          retry={() => void refetch()}
          skeleton={4}
          empty={<EmptyState title="Nobody matches this search." />}
        />
      </div>
      {adding && (
        <NewUser
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
      {selected && (
        <UserDrawer
          key={selected.id}
          user={selected}
          onClose={() => {
            set({ user: "" });
          }}
        />
      )}
    </div>
  );
}
