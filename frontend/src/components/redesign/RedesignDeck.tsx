/* Closed-game redesign deck (#129). Structure approved 2026-12-24.
   Phone: the queue is the hub and a mon opens over it. Desk: queue beside the work.
   A pick is held here for five seconds before it is sent, so Undo cancels
   something that has not happened yet. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { STAT_LABEL, STAT_ORDER } from "../../lib/format";
import {
  GROUPS, SLOTS, UNDO_MS, groupOf, kitProblem, nextIn, redesignApi, rosterMap, sendBuild, toDraft, toKit, whatBroke,
  type Draft, type MoveFacts, type GroupKey, type Redesign, type Roster, type Send, type Today,
} from "../../lib/redesign";
import type { DexEntry } from "../../types";
import { DexSprite } from "../DexSprite";
import { PokeballSpinner } from "../PokeballSpinner";
import { TypeChip } from "../TypeChip";
import { KitView, StatBar } from "./KitView";
import { MoveMeta, typeTint } from "./MoveLine";
import "../editors/editors.css";
import "./redesign.css";

const BUSY_POLL_MS = 2000;
const IDLE_POLL_MS = 15000;
const MAX_WORDS = 2000;

const messageOf = (error: unknown) => (error instanceof Error ? error.message : "Something went wrong. Try again.");

interface Props {
  entries: DexEntry[];
  onExit: () => void;
}

export function RedesignDeck({ entries, onExit }: Props) {
  const isWide = useMediaQuery("(min-width: 900px)");
  const [items, setItems] = useState<Redesign[] | null>(null);
  const [roster, setRoster] = useState<Roster | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [held, setHeld] = useState<Send | null>(null);
  const [sending, setSending] = useState<readonly string[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [isWorking, setIsWorking] = useState(false);
  const [fetchingFor, setFetchingFor] = useState<string | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());

  // --- the queue ----------------------------------------------------------- //
  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const next = await redesignApi.queue(signal);
      setItems(next);
      return next;
    } catch (error) {
      if (!signal?.aborted) setProblem(messageOf(error));
      return null;
    }
  }, []);

  const isBusy = sending.length > 0 || (items ?? []).some((i) => i.state === "drafting" || i.state === "building");
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    const timer = window.setInterval(() => {
      if (!document.hidden) void load(controller.signal);
    }, isBusy ? BUSY_POLL_MS : IDLE_POLL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [load, isBusy]);

  useEffect(() => {
    const controller = new AbortController();
    redesignApi.roster(controller.signal).then(setRoster, (error: unknown) => {
      if (!controller.signal.aborted) setProblem(messageOf(error));
    });
    return () => controller.abort();
  }, []);
  const moves = useMemo(() => rosterMap(roster?.moves.map((move) => move.name) ?? []), [roster]);
  const abilities = useMemo(() => rosterMap(roster?.abilities.map((ability) => ability.name) ?? []), [roster]);

  const facts = useMemo(() => new Map(roster?.moves.map((move) => [move.name, move])), [roster]);
  const about = useMemo(() => new Map(roster?.abilities.map((a) => [a.name, a.description])), [roster]);

  // --- open and move on ---------------------------------------------------- //
  const waiting = new Set(held === null ? sending : [...sending, held.id]);
  const queue = items ?? [];
  const fallback = isWide ? queue.find((i) => ["ready", "pick"].includes(groupOf(i, waiting))) : undefined;
  const current = queue.find((i) => i.id === openId) ?? fallback ?? null;

  // The phone's own back gesture returns to the queue, not out of the app.
  useEffect(() => {
    const toQueue = () => setOpenId(null);
    window.addEventListener("popstate", toQueue);
    return () => window.removeEventListener("popstate", toQueue);
  }, []);
  function open(id: string) {
    if (!isWide && openId === null) window.history.pushState(null, "", window.location.href);
    setProblem(null);
    setOpenId(id);
  }
  function backToQueue() {
    if (!isWide && openId !== null) window.history.back();
    setOpenId(null);
  }
  function advance(from: Redesign, group: GroupKey, list: Redesign[] = queue) {
    const next = nextIn(list, group, from.id, waiting);
    if (next !== null) setOpenId(next);
    else backToQueue();
  }

  // --- pick, hold, undo ---------------------------------------------------- //
  const heldRef = useRef<Send | null>(null);
  const flush = useCallback(async () => {
    const send = heldRef.current;
    if (send === null) return;
    heldRef.current = null;
    setHeld((now) => (now === send ? null : now));
    setSending((ids) => [...ids, send.id]);
    try {
      await sendBuild(send);
      if (send.step === "/change") {
        setDrafts(({ [send.id]: _sent, ...rest }) => rest);
      }
    } catch (error) {
      setProblem(`${send.name}: ${messageOf(error)}`);
    }
    await load();
    setSending((ids) => ids.filter((id) => id !== send.id));
  }, [load]);

  useEffect(() => {
    if (held === null || heldRef.current !== held) return;
    const timer = window.setTimeout(() => void flush(), UNDO_MS);
    return () => window.clearTimeout(timer);
  }, [held, flush]);

  // Leaving during the hold is not an undo: send it.
  useEffect(() => {
    const send = () => void flush();
    window.addEventListener("pagehide", send);
    return () => {
      window.removeEventListener("pagehide", send);
      send();
    };
  }, [flush]);

  function hold(item: Redesign, step: Send["step"], body: Send["body"]) {
    void flush(); // an earlier pick stops being undoable once the next one is made
    const send = { id: item.id, name: item.name, step, body };
    heldRef.current = send;
    setHeld(send);
    setProblem(null);
    advance(item, step === "/pick" ? "pick" : "ready");
  }
  function undo() {
    if (held === null || heldRef.current !== held) return;
    heldRef.current = null;
    setHeld(null);
    open(held.id);
  }

  // --- everything that is saved at once ------------------------------------ //
  async function run(action: () => Promise<Redesign>): Promise<Redesign | null> {
    setProblem(null);
    setIsWorking(true);
    try {
      const saved = await action();
      setItems((list) => (list ?? []).map((i) => (i.id === saved.id ? saved : i)));
      return saved;
    } catch (error) {
      setProblem(messageOf(error));
      return null;
    } finally {
      setIsWorking(false);
    }
  }

  const draftOf = (item: Redesign): Draft | null =>
    drafts[item.id] ?? (item.kit === null ? null : toDraft(item.kit));

  function edit(item: Redesign, draft: Draft) {
    setDrafts((all) => ({ ...all, [item.id]: draft }));
    if (kitProblem(draft, moves, abilities) !== null) return;
    // In order, so a slow save never lands on top of a newer one.
    saves.current = saves.current
      .then(() => redesignApi.saveKit(item.id, toKit(draft)))
      .then(
        (saved) => setItems((list) => (list ?? []).map((i) => (i.id === saved.id ? saved : i))),
        (error: unknown) => setProblem(`Your edit is not saved: ${messageOf(error)}`),
      );
  }
  // Its own flag, not `run`: the wait is long, and editing and saving stay open.
  async function moreAbilities(item: Redesign) {
    setFetchingFor(item.id);
    setProblem(null);
    try {
      const { ability_options } = await redesignApi.moreAbilities(item.id);
      setItems((list) => (list ?? []).map((i) => (i.id === item.id ? { ...i, ability_options } : i)));
    } catch (error) {
      setProblem(`${item.name}: ${messageOf(error)}`);
    } finally {
      setFetchingFor(null);
    }
  }
  const dropDraft = (id: string) => setDrafts(({ [id]: _gone, ...rest }) => rest);

  async function confirm(item: Redesign) {
    const draft = draftOf(item);
    if (draft === null) return;
    await saves.current;
    if (await run(() => redesignApi.confirm(item.id, toKit(draft)))) {
      dropDraft(item.id);
      advance(item, "ready");
    }
  }
  async function reset(item: Redesign) {
    await saves.current;
    if (await run(() => redesignApi.reset(item.id))) dropDraft(item.id);
  }
  async function skip(item: Redesign) {
    if (await run(() => redesignApi.skip(item.id))) {
      const list = await load();
      advance(item, "pick", list ?? queue);
    }
  }

  // --- desk keys ----------------------------------------------------------- //
  const pickable = current !== null && groupOf(current, waiting) === "pick" ? current : null;
  const keys = useRef<(key: string) => void>(() => undefined);
  keys.current = (key) => {
    const index = ["1", "2", "3"].indexOf(key);
    if (pickable !== null && index >= 0 && index < pickable.directions.length) hold(pickable, "/pick", { direction: index });
  };
  useEffect(() => {
    if (!isWide) return;
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.metaKey || event.ctrlKey || event.altKey || event.repeat || target?.closest("input, textarea, select")) return;
      keys.current(event.key);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isWide]);

  // --- render -------------------------------------------------------------- //
  const showsWork = isWide || current !== null;
  const left = queue.filter((i) => i.state !== "done").length;

  return (
    <div className="rd" data-wide={isWide}>
      <header className="rd-top">
        {!isWide && current !== null ? (
          <button type="button" className="rd-back" onClick={backToQueue}>
            <span aria-hidden="true">‹</span> Queue
          </button>
        ) : (
          <button type="button" className="rd-back" onClick={onExit}>
            <span aria-hidden="true">‹</span> Dex
          </button>
        )}
        <h1>Redesigns</h1>
        <span className="rd-left mono">{items === null ? "" : `${left} left`}</span>
      </header>

      <div className="rd-cols">
        {(isWide || current === null) && (
          <nav className="rd-queue" aria-label="Queue">
            {items === null && problem === null && <PokeballSpinner label="Loading the queue…" />}
            {items !== null && items.length === 0 && (
              <p className="rd-empty">Nothing is queued. Ask Claude to queue a mon, and its directions show up here.</p>
            )}
            {GROUPS.map(({ key, label }) => {
              const group = queue.filter((i) => groupOf(i, waiting) === key);
              return group.length === 0 ? null : (
                <section key={key} data-group={key}>
                  <h2>{label} <span className="mono">{group.length}</span></h2>
                  {group.map((item) => (
                    <button
                      type="button" key={item.id} className="rd-item"
                      aria-current={item.id === current?.id ? "true" : undefined}
                      onClick={() => open(item.id)}
                    >
                      <Sprite item={item} entries={entries} size={40} />
                      <strong>{item.name}</strong>
                      <span className="rd-note">{queueNote(item)}</span>
                    </button>
                  ))}
                </section>
              );
            })}
          </nav>
        )}

        {showsWork && (
          <main className="rd-work" key={current?.id ?? "none"}>
            {current === null ? (
              <div className="rd-body">
                {items !== null && items.length > 0 && (
                  <p className="rd-empty">
                    {queue.some((i) => groupOf(i, waiting) === "building")
                      ? "Nothing to decide right now. Finished kits show up here as they are built."
                      : "All done. Open a mon in the queue to change it."}
                  </p>
                )}
              </div>
            ) : (
              <Work
                item={current} group={groupOf(current, waiting)} entries={entries} isWide={isWide}
                isWorking={isWorking} draft={draftOf(current)} moves={moves} abilities={abilities} facts={facts} about={about}
                isFetchingOptions={fetchingFor !== null} onMoreOptions={() => void moreAbilities(current)}
                onPick={(direction) => hold(current, "/pick", { direction })}
                onWords={(words) => {
                  const draft = draftOf(current);
                  if (current.state === "ready" && draft !== null) hold(current, "/change", { words, kit: toKit(draft) });
                  else hold(current, "/pick", { words });
                }}
                onDraft={() => void run(() => redesignApi.draft(current.id))}
                onSkip={() => void skip(current)}
                onLeave={() => void run(() => redesignApi.leave(current.id)).then((ok) => ok && advance(current, "pick"))}
                onReopen={() => void run(() => redesignApi.reopen(current.id))}
                onEdit={(draft) => edit(current, draft)}
                onReset={() => void reset(current)}
                onConfirm={() => void confirm(current)}
              />
            )}
          </main>
        )}
      </div>

      <div className="rd-notices" role="status">
        {problem !== null && (
          <div className="rd-notice" data-tone="error">
            <span>{problem}</span>
            <button type="button" className="btn" onClick={() => setProblem(null)}>Dismiss</button>
          </div>
        )}
        {held !== null && (
          <div className="rd-notice" id="undo-note">
            <span>Building {held.name}</span>
            <button type="button" className="btn" onClick={undo}>Undo</button>
          </div>
        )}
      </div>
      <datalist id="rd-moves">
        {roster?.moves.map(({ name, type, category, power }) => (
          <option key={name} value={name}>{`${name}: ${type} ${category}${power !== null && power > 1 ? ` ${power}` : ""}`}</option>
        ))}
      </datalist>
      {/* Safari lists an option's text and hides its value, so the text must carry the name. */}
      <datalist id="rd-abilities">
        {roster?.abilities.map(({ name, description }) => (
          <option key={name} value={name}>{description === "" ? name : `${name}: ${description}`}</option>
        ))}
      </datalist>
    </div>
  );
}

function queueNote(item: Redesign): string {
  if (item.error !== null) return "didn't work";
  if (item.state === "drafting") return "finding directions";
  if (item.state === "done") return item.left_as_is ? "left as is" : (item.choice?.headline ?? "saved");
  return item.state === "ready" ? (item.choice?.headline ?? "") : "";
}

function Sprite({ item, entries, size }: { item: Redesign; entries: DexEntry[]; size: number }) {
  const dex = entries.find((e) => e.chrooked_id === item.id)?.dex ?? null;
  return <DexSprite chrookedId={item.id} dex={dex} name="" size={size} />;
}

// --------------------------------------------------------------------------- //
// One mon
// --------------------------------------------------------------------------- //

interface WorkProps {
  item: Redesign;
  group: GroupKey;
  entries: DexEntry[];
  isWide: boolean;
  isWorking: boolean;
  draft: Draft | null;
  moves: ReadonlyMap<string, string>;
  abilities: ReadonlyMap<string, string>;
  onPick: (direction: number) => void;
  onWords: (words: string) => void;
  onDraft: () => void;
  onSkip: () => void;
  onLeave: () => void;
  onReopen: () => void;
  facts: ReadonlyMap<string, MoveFacts>;
  about: ReadonlyMap<string, string>;
  isFetchingOptions: boolean;
  onMoreOptions: () => void;
  onEdit: (draft: Draft) => void;
  onReset: () => void;
  onConfirm: () => void;
}

function Work({
  item, group, entries, isWide, isWorking, draft, moves, abilities,
  facts, about, isFetchingOptions, onMoreOptions,
  onPick, onWords, onDraft, onSkip, onLeave, onReopen, onEdit, onReset, onConfirm,
}: WorkProps) {
  const [words, setWords] = useState("");
  const [isEditing, setIsEditing] = useState(false);
  const hasDirections = item.directions.length > 0;
  const isReady = group === "ready";
  const hasKit = draft !== null && item.built !== null && (isReady || (group === "done" && !item.left_as_is));
  // An empty roster means it is still loading: nothing can be judged, so nothing is blocked yet.
  const isRosterReady = moves.size > 0;
  const problem = isReady && draft !== null && isRosterReady ? kitProblem(draft, moves, abilities) : null;

  const line =
    group === "building"
      ? `${item.state === "drafting" ? "Finding directions" : "Building the kit, about a minute"}. You can move on.`
      : isReady
        ? "Finished. Check it before it is saved."
        : group === "done"
          ? item.left_as_is ? "Left as is. Closed games keep their own version." : "Saved for closed games."
          : whatBroke(item);

  return (
    <>
      <div className="rd-body">
        <div className="rd-mon">
          <Sprite item={item} entries={entries} size={isWide ? 72 : 56} />
          <div>
            <h2>{item.name}</h2>
            {item.today !== null && (
              <span className="rd-types">{item.today.types.map((type) => <TypeChip key={type} type={type} />)}</span>
            )}
            <p>{line}</p>
          </div>
        </div>

        {item.error !== null && group !== "building" && (
          <p className="rd-error" role="alert">
            {isReady ? "The change was not made. " : hasDirections ? "The kit was not built. Pick again to retry. " : "No directions yet. "}
            {item.error}
          </p>
        )}

        {group === "pick" && (
          <div className="rd-table">
            {isWide && item.today !== null && <TodayColumn today={item.today} />}
            {item.directions.map((direction, index) => (
              <button type="button" className="rd-direction" key={index} onClick={() => onPick(index)}>
                <strong className="rd-direction__name">{direction.headline}</strong>
                <span className="rd-direction__abilities">
                  {SLOTS.map((slot) => {
                    const name = direction.abilities[slot];
                    const before = item.today?.abilities.find((ability) => ability.slot === slot)?.name;
                    return name === null ? null : (
                      <span key={slot}>
                        {name}
                        {before !== undefined && <span className="rd-note">{before === name ? "unchanged" : `for ${before}`}</span>}
                      </span>
                    );
                  })}
                </span>
                {isWide ? (
                  <span className="rd-stats">
                    {STAT_ORDER.map((key) => (
                      <StatLine key={key} label={STAT_LABEL[key]} value={direction.stats[key]} was={item.today?.stats[key]} />
                    ))}
                  </span>
                ) : (
                  <span className="rd-direction__stats mono">{statSwap(direction.stats, item.today)}</span>
                )}
                <span className="rd-direction__line"><b>Keeps</b> {direction.keeps}</span>
                <span className="rd-direction__line"><b>Gives up</b> {direction.gives_up}</span>
                {isWide && <span className="rd-direction__go">Build this one <kbd className="mono">{index + 1}</kbd></span>}
              </button>
            ))}
            {!hasDirections && (
              <button type="button" className="btn btn--primary" onClick={onDraft} disabled={isWorking}>
                {item.error === null ? "Find directions" : "Try again"}
              </button>
            )}
          </div>
        )}

        {group === "building" && <PokeballSpinner label={item.state === "drafting" ? "Finding directions…" : "Building…"} />}

        {hasKit && item.built !== null && (
          <div className="rd-table" data-kit="true">
            <KitView
              title={item.choice?.headline ?? "Finished kit"} draft={draft} built={item.built} hand={item.hand}
              today={item.today} facts={facts} about={about} options={item.ability_options} isWide={isWide}
              isFetchingOptions={isFetchingOptions} onMoreOptions={isReady && isRosterReady ? onMoreOptions : undefined}
              moves={isRosterReady ? moves : rosterMap(draft.learnset.map((r) => r.move))}
              abilities={isRosterReady ? abilities : rosterMap(SLOTS.flatMap((slot) => draft.abilities[slot] ?? []))}
              isEditing={isReady && isRosterReady && (isWide || isEditing)}
              onEdit={isReady && !isWide ? () => setIsEditing(true) : undefined}
              onDone={isWide ? undefined : () => setIsEditing(false)}
              onChange={onEdit} onReset={onReset}
            />
          </div>
        )}
        {!isWide && !hasKit && item.today !== null && group !== "building" && (
          <details className="rd-details">
            <summary>Your design today</summary>
            <TodayColumn today={item.today} hasMoves />
          </details>
        )}
      </div>

      {group !== "building" && (
        <div className="rd-actions">
          {(isReady || (group === "pick" && hasDirections)) && (
            <form
              className="rd-words"
              onSubmit={(event) => {
                event.preventDefault();
                if (words.trim() === "" || problem !== null) return;
                onWords(words.trim());
                setWords("");
              }}
            >
              <input
                className="rd-field" value={words} maxLength={MAX_WORDS} onChange={(event) => setWords(event.target.value)}
                aria-label={isReady ? "Say what to change" : "Say what you want instead"}
                placeholder={isReady ? "Say what to change" : "Or say what you want"} autoComplete="off" enterKeyHint="send"
              />
              <button type="submit" className="btn" disabled={words.trim() === "" || problem !== null}>Send</button>
            </form>
          )}
          {group === "pick" && (
            <div className="rd-actions__row">
              <button type="button" className="btn" onClick={onSkip} disabled={isWorking}>Skip</button>
              <button type="button" className="btn" onClick={onLeave} disabled={isWorking}>Leave as is</button>
            </div>
          )}
          {isReady && (
            <button type="button" className="btn btn--primary rd-confirm" onClick={onConfirm} disabled={isWorking || problem !== null}>
              {problem ?? (isWorking ? "Saving…" : "Looks right")}
            </button>
          )}
          {group === "done" && (
            <button type="button" className="btn" onClick={onReopen} disabled={isWorking}>Reopen to change it</button>
          )}
        </div>
      )}
    </>
  );
}

function statSwap(stats: Redesign["directions"][number]["stats"], today: Today | null): string {
  const changed = STAT_ORDER.filter((key) => today !== null && today.stats[key] !== stats[key]);
  return changed.length === 0
    ? "Same stats"
    : changed.map((key) => `${STAT_LABEL[key]} ${today?.stats[key]} → ${stats[key]}`).join("  ");
}

function StatLine({ label, value, was }: { label: string; value: number; was?: number }) {
  const isChanged = was !== undefined && was !== value;
  return (
    <span className="rd-stat" data-changed={isChanged}>
      <span className="mono rd-stat__key">{label}</span>
      <StatBar value={value} />
      <span className="mono rd-stat__value">{isChanged ? `${was} → ${value}` : value}</span>
    </span>
  );
}

function TodayColumn({ today, hasMoves = false }: { today: Today; hasMoves?: boolean }) {
  return (
    <section className="rd-today" aria-label="Your design today">
      <h3>Your design today</h3>
      <ul className="rd-today__abilities">
        {today.abilities.map((ability) => (
          <li key={ability.slot} data-lost={ability.custom}>
            <strong>{ability.name}</strong>{ability.custom && <span className="rd-note"> lost</span>}
            <p>{ability.description}</p>
          </li>
        ))}
      </ul>
      <div className="rd-stats">
        {STAT_ORDER.map((key) => <StatLine key={key} label={STAT_LABEL[key]} value={today.stats[key]} />)}
      </div>
      {hasMoves && (
        <ol className="rd-moves">
          {today.learnset.map((row) => (
            <li key={`${row.level}-${row.move}`}>
              <span className="mono rd-moves__level">{row.level}</span>
              <span className="rd-moves__name" {...typeTint(row)}>{row.move}</span>
              <MoveMeta facts={row} note={row.custom ? "custom, lost" : row.broken ? "weaker" : ""} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
