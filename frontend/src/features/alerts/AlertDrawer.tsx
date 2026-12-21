import { type FormEvent, type ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import { useMe } from "@/app/auth";
import { RiskBar, SeverityBadge, SeverityMark, StatusBadge } from "@/design/badges";
import { Button, FormError, Select, Textarea } from "@/design/controls";
import { Ip, KeyValue, None, Time } from "@/design/data";
import { Drawer } from "@/design/overlays";
import { ErrorState, SkeletonRows } from "@/design/states";
import { useToast } from "@/design/toast";
import { messageOf } from "@/lib/api";
import { number, stageLabel, typeLabel } from "@/lib/format";
import { useAddNote, useAlert, useAssign, usePeople, useSetStatus } from "@/lib/queries";
import type { AlertDetail } from "@/lib/types";

import { WatchDialog } from "../ips/WatchDialog";
import { CloseAlert } from "./CloseAlert";
import { Timeline } from "./Timeline";

export function AlertDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const { data: alert, error, refetch } = useAlert(id);
  return (
    <Drawer
      open
      onClose={onClose}
      title={alert?.title ?? (error ? "Alert" : "Loading")}
      header={
        alert && (
          <div className="mb-1 flex items-center gap-3">
            <SeverityBadge severity={alert.severity} tint />
            <StatusBadge status={alert.status} />
          </div>
        )
      }
      footer={alert && <Actions alert={alert} />}
    >
      {alert ? (
        <Detail alert={alert} />
      ) : error ? (
        <ErrorState error={error} retry={() => void refetch()} />
      ) : (
        <SkeletonRows rows={8} />
      )}
    </Drawer>
  );
}

export function DrawerSection({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="mb-2 flex items-baseline justify-between border-b pb-1.5 text-table font-medium">
        {title}
        {aside && <span className="text-label font-normal text-ink-2">{aside}</span>}
      </h3>
      {children}
    </section>
  );
}

function Detail({ alert }: { alert: AlertDetail }) {
  const [watching, setWatching] = useState(false);
  return (
    <>
      <p className="break-words">{alert.description}</p>
      {alert.resolution_reason && (
        <p className="mt-3 border-l-2 border-line-strong pl-3 text-table text-ink-2">
          Closed with the reason: <span className="text-ink">{alert.resolution_reason}</span>
        </p>
      )}
      <KeyValue
        className="mt-4"
        rows={[
          ["Rule", alert.rule_title],
          [
            "MITRE ATT&CK",
            alert.mitre_technique ? (
              <a
                className="num link"
                href={`https://attack.mitre.org/techniques/${alert.mitre_technique.replace(".", "/")}/`}
                target="_blank"
                rel="noreferrer noopener"
              >
                {alert.mitre_technique}
              </a>
            ) : (
              <None>No matching technique</None>
            ),
          ],
          ["Stage", alert.stage ? stageLabel[alert.stage] : null],
          [
            "Source IP",
            alert.source_ip && (
              <span className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <Ip ip={alert.source_ip} />
                {alert.ip_risk !== null && <RiskBar score={alert.ip_risk} />}
                {alert.ip_country && <span className="text-ink-2">{alert.ip_country}</span>}
              </span>
            ),
          ],
          ["User", alert.username],
          [
            "Seen",
            <span key="seen">
              <Time at={alert.first_seen} exact /> <span className="text-ink-2">to</span> <Time at={alert.last_seen} exact />
            </span>,
          ],
          [
            "Incident",
            alert.incident_id && (
              <Link className="link" to={`/incidents/${alert.incident_id}`}>
                {alert.incident_title ?? "Open incident"}
              </Link>
            ),
          ],
          ["Assignee", <Assignee key="assignee" alert={alert} />],
        ]}
      />
      {alert.source_ip && (
        <p className="mt-3 text-table">
          {alert.ip_watchlisted ? (
            <span className="text-ink-2">This address is on the watchlist.</span>
          ) : (
            <button
              type="button"
              className="link"
              onClick={() => {
                setWatching(true);
              }}
            >
              Add IP to watchlist
            </button>
          )}
        </p>
      )}
      <DrawerSection
        title="Evidence"
        aside={
          alert.evidence_total > alert.evidence.length
            ? `Latest ${number(alert.evidence.length)} of ${number(alert.evidence_total)}`
            : `${number(alert.evidence_total)} events`
        }
      >
        <ul className="max-h-64 divide-y divide-line overflow-y-auto">
          {alert.evidence.map((e) => (
            <li key={e.id} className="flex h-8 items-center gap-3 text-table">
              <SeverityMark severity={e.severity} />
              <Time at={e.occurred_at} exact className="shrink-0 text-label text-ink-2" />
              <Link
                to={`/events/${String(e.id)}`}
                className="min-w-0 flex-1 truncate hover:underline"
                title={e.description}
              >
                {typeLabel[e.event_type]} · {e.description}
              </Link>
            </li>
          ))}
        </ul>
        {alert.evidence.length === 0 && (
          <p className="text-table text-ink-2">
            {alert.rule_key === "volume_anomaly"
              ? "This rule compares hourly totals, so no single event stands behind it."
              : "The events behind this alert are no longer kept."}
          </p>
        )}
      </DrawerSection>
      <DrawerSection title="Timeline">
        <Timeline entries={alert.timeline} />
        <NoteForm id={alert.id} />
      </DrawerSection>
      {watching && alert.source_ip && (
        <WatchDialog
          ip={alert.source_ip}
          onClose={() => {
            setWatching(false);
          }}
        />
      )}
    </>
  );
}

function Assignee({ alert }: { alert: AlertDetail }) {
  const people = usePeople();
  const assign = useAssign();
  const toast = useToast();
  return (
    <Select
      aria-label="Assignee"
      className="h-7"
      value={alert.assigned_to ?? ""}
      disabled={assign.isPending}
      onChange={(e) => {
        assign.mutate(
          { id: alert.id, userId: e.target.value || null },
          {
            onError: (cause) => {
              toast({ text: messageOf(cause) });
            },
          },
        );
      }}
    >
      <option value="">Nobody</option>
      {alert.assignee && !people.data?.some((p) => p.id === alert.assigned_to) && (
        <option value={alert.assignee.id}>{alert.assignee.username}</option>
      )}
      {people.data?.map((p) => (
        <option key={p.id} value={p.id}>
          {p.full_name || p.username}
        </option>
      ))}
    </Select>
  );
}

function NoteForm({ id }: { id: string }) {
  const [body, setBody] = useState("");
  const add = useAddNote();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate(
      { id, body: body.trim() },
      {
        onSuccess: () => {
          setBody("");
        },
      },
    );
  };
  return (
    <form onSubmit={submit} className="mt-4 space-y-2">
      <Textarea
        aria-label="Note"
        placeholder="Write a note for the next person"
        rows={2}
        maxLength={4000}
        value={body}
        onChange={(e) => {
          setBody(e.target.value);
        }}
      />
      {add.error && <FormError>{messageOf(add.error)}</FormError>}
      <Button type="submit" size="sm" disabled={!body.trim()} busy={add.isPending}>
        Add note
      </Button>
    </form>
  );
}

function Actions({ alert }: { alert: AlertDetail }) {
  const me = useMe();
  const setStatus = useSetStatus();
  const assign = useAssign();
  const toast = useToast();
  const [closing, setClosing] = useState<"resolved" | "false_positive" | null>(null);
  const active = alert.status === "open" || alert.status === "investigating";
  const onError = (e: unknown) => {
    toast({ text: messageOf(e) });
  };
  const move = (status: "open" | "investigating") => () => {
    setStatus.mutate({ id: alert.id, status }, { onError });
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      {active ? (
        <>
          <Button
            variant="primary"
            onClick={() => {
              setClosing("resolved");
            }}
          >
            Resolve
          </Button>
          <Button
            onClick={() => {
              setClosing("false_positive");
            }}
          >
            False positive
          </Button>
          {alert.status === "open" ? (
            <Button busy={setStatus.isPending} onClick={move("investigating")}>
              Start investigating
            </Button>
          ) : (
            <Button busy={setStatus.isPending} onClick={move("open")}>
              Back to open
            </Button>
          )}
        </>
      ) : (
        <Button busy={setStatus.isPending} onClick={move("open")}>
          Reopen
        </Button>
      )}
      {active && alert.assigned_to !== me.id && (
        <Button
          variant="quiet"
          className="ml-auto"
          busy={assign.isPending}
          onClick={() => {
            assign.mutate({ id: alert.id, userId: me.id }, { onError });
          }}
        >
          Assign to me
        </Button>
      )}
      {closing && (
        <CloseAlert
          alert={alert}
          status={closing}
          onClose={() => {
            setClosing(null);
          }}
        />
      )}
    </div>
  );
}
