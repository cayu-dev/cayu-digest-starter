import type { AgentIdentity, AppArea, ShellParts } from "../app/area";
import { digestArea } from "./digest";
import { taskRunsArea } from "./task-runs";

/**
 * THE AGENT'S OWN. What the generated shell shows for this Agent: its name and its areas in
 * navigation order. An area of its own is an `AppArea` in this folder; listing it here adds it.
 * The shell adds the links to Cayu's Inbox and Developer dashboard.
 */
export const identity: AgentIdentity = {
  // The page's title, from index.html.
  name: document.title,
  group: "Agent",
  description: "Who needs to act, what is stuck and what shipped",
};

export const areas: AppArea[] = [digestArea, taskRunsArea];

export const shell: ShellParts = {};
