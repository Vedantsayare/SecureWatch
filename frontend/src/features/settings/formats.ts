import type { Channel } from "@/lib/types";

export const FORMATS: Record<Channel["format"], string> = {
  securewatch: "Signed JSON",
  slack: "Slack",
  teams: "Microsoft Teams",
  discord: "Discord",
};
