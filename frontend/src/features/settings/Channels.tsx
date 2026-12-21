import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { SeverityBadge } from "@/design/badges";
import { Button, Toggle } from "@/design/controls";
import { Confirm } from "@/design/overlays";
import { EmptyState, ErrorState, Panel, SkeletonRows } from "@/design/states";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { ruleLabel } from "@/lib/format";
import { useAction } from "@/lib/queries";
import type { Channel, NotifyRoute } from "@/lib/types";

import { ChannelDialog } from "./ChannelDialog";
import { RouteDialog } from "./RouteDialog";
import { FORMATS } from "./formats";

export function Channels({ mail }: { mail: boolean }) {
  const [adding, setAdding] = useState(false);
  const channels = useQuery({
    queryKey: ["channels"],
    queryFn: () => api.get<Channel[]>("/notifications/channels"),
  });
  const routes = useQuery({ queryKey: ["routes"], queryFn: () => api.get<NotifyRoute[]>("/notifications/rules") });
  return (
    <Panel
      flush
      title="Notification channels"
      aside={
        <button
          type="button"
          className="link"
          onClick={() => {
            setAdding(true);
          }}
        >
          Add a channel
        </button>
      }
    >
      {channels.error && !channels.data ? (
        <ErrorState error={channels.error} retry={() => void channels.refetch()} />
      ) : !channels.data ? (
        <SkeletonRows rows={3} height="h-14" />
      ) : channels.data.length === 0 ? (
        <EmptyState title="Alerts are only shown in this application.">
          Add an e-mail address or a webhook to be told elsewhere too.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-line">
          {channels.data.map((c) => (
            <ChannelRow
              key={c.id}
              channel={c}
              mail={mail}
              routes={(routes.data ?? []).filter((r) => r.channel_id === c.id)}
            />
          ))}
        </ul>
      )}
      {adding && (
        <ChannelDialog
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
    </Panel>
  );
}

function ChannelRow({ channel, routes, mail }: { channel: Channel; routes: NotifyRoute[]; mail: boolean }) {
  const toast = useToast();
  const [dialog, setDialog] = useState<"edit" | "delete" | "route" | null>(null);
  const update = useAction((patch: object) => api.patch(`/notifications/channels/${channel.id}`, patch), ["channels"]);
  const test = useAction(() => api.post(`/notifications/channels/${channel.id}/test`), ["deliveries"]);
  const remove = useAction(() => api.delete(`/notifications/channels/${channel.id}`), ["channels", "routes"]);
  const removeRoute = useAction((id: string) => api.delete(`/notifications/rules/${id}`), ["routes"]);
  const close = () => {
    setDialog(null);
  };
  const failed = (e: unknown) => {
    toast({ text: messageOf(e) });
  };
  return (
    <li className="grid grid-cols-[minmax(0,1.1fr)_minmax(0,1.3fr)_auto] items-start gap-x-6 gap-y-2 px-4 py-3 text-table max-lg:grid-cols-1">
      <div className="min-w-0">
        <p className="font-medium">
          {channel.name}{" "}
          <span className="font-normal text-ink-2">
            · {channel.kind === "email" ? "E-mail" : `Webhook, ${FORMATS[channel.format]}`}
          </span>
        </p>
        <p className="num truncate text-label text-ink-2" title={channel.target}>
          {channel.target}
        </p>
        {channel.kind === "email" && !mail && (
          <p className="text-label text-high">No mail server is configured, so nothing is sent.</p>
        )}
      </div>
      <div>
        <ul>
          {routes.map((r) => (
            <li key={r.id} className="flex items-center gap-2">
              <SeverityBadge severity={r.min_severity} />
              <span className="min-w-0 truncate text-ink-2">
                {r.min_severity === "critical" ? "only" : "and above"},{" "}
                {r.rule_keys ? r.rule_keys.map((k) => ruleLabel[k] ?? k).join(", ") : "all rules"}
              </span>
              <button
                type="button"
                className="link text-label"
                onClick={() => {
                  removeRoute.mutate(r.id, { onError: failed });
                }}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
        {routes.length === 0 && <p className="text-ink-2">Receives nothing until you add a route.</p>}
        <button
          type="button"
          className="link text-label"
          onClick={() => {
            setDialog("route");
          }}
        >
          Add a route
        </button>
      </div>
      <div className="flex items-center gap-2">
        <Toggle
          on={channel.enabled}
          label={`${channel.name} enabled`}
          disabled={update.isPending}
          onChange={(enabled) => {
            update.mutate({ enabled }, { onError: failed });
          }}
        />
        <Button
          size="sm"
          busy={test.isPending}
          onClick={() => {
            test.mutate(undefined, {
              onSuccess: () => {
                toast({ text: `Test sent to ${channel.name}.` });
              },
              onError: failed,
            });
          }}
        >
          Send test
        </Button>
        <Button
          size="sm"
          onClick={() => {
            setDialog("edit");
          }}
        >
          Edit
        </Button>
        <Button
          size="sm"
          variant="danger"
          onClick={() => {
            setDialog("delete");
          }}
        >
          Delete
        </Button>
      </div>
      {dialog === "edit" && <ChannelDialog channel={channel} onClose={close} />}
      {dialog === "route" && <RouteDialog channel={channel} onClose={close} />}
      {dialog === "delete" && (
        <Confirm
          title={`Delete the channel ${channel.name}?`}
          action="Delete channel"
          onConfirm={() => remove.mutateAsync(undefined)}
          onClose={close}
        >
          Its routes are deleted too. Alerts are no longer sent there.
        </Confirm>
      )}
    </li>
  );
}
