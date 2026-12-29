/* The progression map's sticky header (#144): one compact row (back, title,
   subtitle, a view-options summary) with the Order + Monotype controls behind
   a disclosure, so the sticky bar stays short. The summary names the current
   state, and an active monotype gets a one-click clear without opening the
   panel. The panel stays open until toggled again or Escape. */

import { useEffect, useRef, useState } from "react";
import { TYPES } from "../../lib/format";
import { orderLabel, viewSummary, type MapOrder } from "../../lib/progression";

const CHEVRON_LEFT = "M10.6 2.4 12 3.8 7.8 8l4.2 4.2-1.4 1.4L5 8Z";

/** Back to the Targets list. `compact` is the inline header form. */
export function BackButton({ onBack, compact = false }: { onBack: () => void; compact?: boolean }) {
  return (
    <button
      type="button"
      className={compact ? "pm-back pm-back--compact" : "btn pm-back"}
      id="progression-back"
      aria-label={compact ? "Back to Targets" : undefined}
      onClick={onBack}
    >
      <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
        <path d={CHEVRON_LEFT} />
      </svg>
      {compact ? "Targets" : "Back to Targets"}
    </button>
  );
}

type Props = {
  title: string;
  subtitle: string;
  order: MapOrder;
  hasDocsOrder: boolean;
  /** The active monotype (display form), or null. */
  type: string | null;
  onBack: () => void;
  onOrder: (order: MapOrder) => void;
  /** Toggle a monotype: picking the active one clears it. */
  onPickType: (type: string) => void;
};

export function ProgressionHeader({
  title,
  subtitle,
  order,
  hasDocsOrder,
  type,
  onBack,
  onOrder,
  onPickType,
}: Props) {
  const [isOpen, setIsOpen] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);

  // Escape closes the panel from anywhere on the page and hands focus back.
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setIsOpen(false);
      toggleRef.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [isOpen]);

  const typeVar = type ? `var(--type-${type.toLowerCase()})` : undefined;

  return (
    <header className="pm-header" id="progression-header">
      <div className="pm-bar">
        <BackButton onBack={onBack} compact />
        <h1 id="progression-title" title={`${title} — progression map`}>
          {title}
          <span className="pm-title__suffix"> — progression map</span>
        </h1>
        <span className="pm-sub pm-sub--bar" id="progression-sub" title={subtitle}>
          {subtitle}
        </span>
        <div className="pm-view" id="progression-view-options">
          <button
            ref={toggleRef}
            type="button"
            className="pm-view__toggle"
            id="progression-view-toggle"
            aria-expanded={isOpen}
            aria-controls="progression-view-panel"
            aria-label={`View options: ${viewSummary(order, hasDocsOrder, type)}`}
            onClick={() => setIsOpen((v) => !v)}
          >
            <span className="pm-view__order">{orderLabel(order, hasDocsOrder)}</span>
            <span className="pm-view__dot" aria-hidden="true">
              ·
            </span>
            <span
              className={`pm-view__type${type ? " pm-view__type--on" : ""}`}
              style={typeVar ? ({ "--chip": typeVar } as React.CSSProperties) : undefined}
            >
              {type ?? "All types"}
            </span>
            <svg className="pm-view__chev" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
              <path d="M2.4 5.4 3.8 4 8 8.2 12.2 4l1.4 1.4L8 11Z" />
            </svg>
          </button>
          {type && (
            <button
              type="button"
              className="pm-view__clear"
              id="progression-type-clear"
              aria-label={`Clear the ${type} monotype filter`}
              title={`Clear ${type}`}
              onClick={() => onPickType(type)}
            >
              <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
                <path d="M4.2 3 8 6.8 11.8 3 13 4.2 9.2 8l3.8 3.8-1.2 1.2L8 9.2 4.2 13 3 11.8 6.8 8 3 4.2Z" />
              </svg>
            </button>
          )}
        </div>
      </div>

      {isOpen && (
        <div className="pm-controls" id="progression-view-panel">
          <div>
            <span className="pm-label">Order</span>
            <span className="pm-seg" role="group" aria-label="Location order">
              <button
                type="button"
                className={order === "level" ? "pm-on" : ""}
                aria-pressed={order === "level"}
                title="Sort locations by the typical level you meet there"
                onClick={() => onOrder("level")}
              >
                {orderLabel("level", hasDocsOrder)}
              </button>
              <button
                type="button"
                className={order === "docs" ? "pm-on" : ""}
                aria-pressed={order === "docs"}
                title={
                  hasDocsOrder ? "The order the community docs list locations" : "The game's own map order"
                }
                onClick={() => onOrder("docs")}
              >
                {orderLabel("docs", hasDocsOrder)}
              </button>
            </span>
          </div>
          <div className="pm-controls__types">
            <span className="pm-label">Monotype</span>
            <div className="pm-typechips" role="group" aria-label="Monotype filter">
              {TYPES.map((t) => (
                <button
                  key={t}
                  type="button"
                  className={`pm-tchip${type === t ? " pm-on" : ""}`}
                  data-type={t.toLowerCase()}
                  aria-pressed={type === t}
                  style={{ "--chip": `var(--type-${t.toLowerCase()})` } as React.CSSProperties}
                  onClick={() => onPickType(t)}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
