/* Pure helpers for the Targets panel: the engine option set + a label map, and
   a client-side guard that the add form is well-formed before we POST. The
   server is the real authority (it 422s a missing / non-git path), but failing
   fast here keeps the submit honest and the Error State legible. No React. */

import type { EngineKey, ProgressionMapSummary, Target } from "../types";

/** The engines a Target can register as, in display order. Both apply
    end-to-end; the detected version shows in the ENGINE · VERSION readout. */
export const ENGINES: readonly EngineKey[] = ["pokeemerald", "essentials", "rejuv"];

const ENGINE_LABELS: Record<EngineKey, string> = {
  pokeemerald: "pokeemerald",
  essentials: "Essentials",
  rejuv: "Rejuvenation",
};

export function engineLabel(engine: EngineKey): string {
  return ENGINE_LABELS[engine] ?? engine;
}

export interface AddTargetDraft {
  label: string;
  path: string;
  engine: EngineKey;
}

/** True when both label and path are non-blank. The server validates that the
    path is a real git repo; this only stops an obviously empty submit. */
export function isAddDraftReady(draft: AddTargetDraft): boolean {
  return draft.label.trim().length > 0 && draft.path.trim().length > 0;
}

/** Normalize a draft for the wire: trim the text fields, keep the engine. */
export function normalizeDraft(draft: AddTargetDraft): AddTargetDraft {
  return {
    label: draft.label.trim(),
    path: draft.path.trim(),
    engine: draft.engine,
  };
}

/** True when an error is the dirty-working-tree refusal (HTTP 409). Drives the
    Force-toggle Error State on Apply. */
export function isDirtyTreeStatus(status: number | null): boolean {
  return status === 409;
}

/** The progression map committed under a Target's namespace, or null. Matched
    on the namespace (a map's slug), not the map's `target_id`: the server names
    only the first Target per namespace, and a second one deserves the button too. */
export function mapForTarget(
  target: Target,
  maps: readonly ProgressionMapSummary[],
): ProgressionMapSummary | null {
  if (target.namespace === null) return null;
  return maps.find((m) => m.slug === target.namespace) ?? null;
}
