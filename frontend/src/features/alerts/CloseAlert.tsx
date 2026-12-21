import { Confirm } from "@/design/overlays";
import { useSetStatus } from "@/lib/queries";
import type { Alert } from "@/lib/types";

export function CloseAlert({
  alert,
  status,
  onClose,
}: {
  alert: Pick<Alert, "id" | "title">;
  status: "resolved" | "false_positive";
  onClose: () => void;
}) {
  const setStatus = useSetStatus();
  const resolved = status === "resolved";
  return (
    <Confirm
      danger={false}
      title={resolved ? "Resolve this alert" : "Mark as false positive"}
      action={resolved ? "Resolve" : "Mark as false positive"}
      reason={{
        label: "Reason",
        placeholder: resolved
          ? "What was done, for example: address blocked at the firewall"
          : "Why this was harmless, for example: scheduled scan by our own team",
      }}
      onConfirm={(reason) => setStatus.mutateAsync({ id: alert.id, status, reason })}
      onClose={onClose}
    >
      {alert.title}
    </Confirm>
  );
}
