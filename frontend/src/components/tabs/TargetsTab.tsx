/* The Targets panel (M3): register game forks, then Preview or Apply the Ruleset
   to one. Container — owns the targets fetch, the selected target, and removal;
   delegates the add form, the list, and the preview/apply workspace.

   "View this target's backdrop" bubbles up to App via `onViewBackdrop`, which
   flips the dex onto that fork's values ⊕ Ruleset and jumps to the Dex tab. */

import { useMemo, useState } from "react";
import { api, ApiError } from "../../api";
import { PokeballSpinner } from "../PokeballSpinner";
import { useResource } from "../../hooks/useResource";
import type { ProgressionMapSummary, Target } from "../../types";
import { useUrlState } from "../../hooks/useUrlState";
import { ProgressionMapsList } from "../progression/ProgressionMapsList";
import { ProgressionView } from "../progression/ProgressionView";
import { ErrorView, EmptyView } from "../StatusView";
import { TargetAddForm } from "../targets/TargetAddForm";
import { TargetList } from "../targets/TargetList";
import { TargetDetail } from "../targets/TargetDetail";
import { mapForTarget } from "../../lib/targets";
import "../targets/targets.css";
import "../editors/editors.css";

type Props = {
  /** Show the dex with this target's backdrop (target ⊕ Ruleset). */
  onViewBackdrop: (targetId: string) => void;
};

export function TargetsTab({ onViewBackdrop }: Props) {
  const { data, error, status, isLoading, reload } =
    useResource<Target[]>(api.targets);
  const maps = useResource<ProgressionMapSummary[]>(api.progressionMaps);
  const [view, update] = useUrlState();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);

  const targets = useMemo(() => data ?? [], [data]);
  const selected = targets.find((t) => t.id === selectedId) ?? null;

  async function handleRemove(id: string) {
    setRemovingId(id);
    setRemoveError(null);
    try {
      await api.deleteTarget(id);
      if (selectedId === id) setSelectedId(null);
      reload();
    } catch (caught: unknown) {
      setRemoveError(
        caught instanceof ApiError
          ? caught.message
          : "Could not remove the target.",
      );
    } finally {
      setRemovingId(null);
    }
  }

  const openMap = (slug: string) =>
    update({ map: slug, mapLoc: null, mapType: null, mapOrder: "level" }, { push: true });

  // An open progression map takes the whole tab, like the standalone page did.
  if (view.map) {
    return (
      <div className="tab tab--targets" id="tab-targets">
        <ProgressionView
          key={view.map}
          slug={view.map}
          summary={maps.data?.find((m) => m.slug === view.map) ?? null}
          view={view}
          update={update}
        />
      </div>
    );
  }

  if (error !== null) return <ErrorView message={error} status={status} />;
  if (isLoading)
    return (
      <div className="tab-loading">
        <PokeballSpinner label="Loading targets…" />
      </div>
    );

  return (
    <div className="tab tab--targets" id="tab-targets">
      <div className="tab-toolbar">
        <span className="tab-toolbar__title">
          {targets.length} registered {targets.length === 1 ? "target" : "targets"}
        </span>
      </div>

      <ProgressionMapsList maps={maps.data} onOpen={openMap} />

      <TargetAddForm onAdded={reload} />

      {removeError !== null && (
        <p className="target-add__error" id="target-remove-error" role="alert">
          {removeError}
        </p>
      )}

      {targets.length === 0 ? (
        <EmptyView message="No targets registered yet. Add one above to preview and apply the Ruleset." />
      ) : (
        <div className="targets-grid">
          <TargetList
            targets={targets}
            selectedId={selectedId}
            removingId={removingId}
            onSelect={setSelectedId}
            onRemove={(id) => void handleRemove(id)}
          />

          {selected !== null ? (
            <TargetDetail
              key={selected.id}
              target={selected}
              onViewBackdrop={onViewBackdrop}
              map={mapForTarget(selected, maps.data ?? [])}
              onOpenMap={openMap}
            />
          ) : (
            <div className="apply-panel apply-panel--empty" id="apply-panel-empty">
              <p className="apply-panel__hint">
                Select a target to see its detail, or use the header switcher to
                Preview or Apply the active target.
              </p>
            </div>
          )}
        </div>
      )}

    </div>
  );
}
