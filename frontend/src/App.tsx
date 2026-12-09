import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type BookInfo, type Batch, type CommitResult, type DayView, type EntryInput, type EntryPlan, type Issue, type Lost, type Master, type Owned, type Status } from "./api";
import { Batches } from "./components/Batches";
import { DayBar } from "./components/DayBar";
import { DayList } from "./components/DayList";
import { EntryForm } from "./components/EntryForm";
import { ActivityAdder } from "./components/ActivityAdder";
import type { CommandContext, CommandResult } from "./commands";
import { MasterTools } from "./components/MasterTools";
import { DescriptionsEditor } from "./components/DescriptionsEditor";
import { Analysis } from "./components/Analysis";
import { SqlWorkspace } from "./components/SqlWorkspace";
import { PlacesEditor } from "./components/PlacesEditor";
import { TimeCards } from "./components/TimeCards";
import { ManpowerSheet } from "./components/ManpowerSheet";
import { SupervisorDialog, type LostPick } from "./components/SupervisorDialog";
import { TradeLettersEditor } from "./components/TradeLettersEditor";
import { Supervisors } from "./components/Supervisors";
import { MedicalDialog } from "./components/MedicalDialog";
import { NamePrompt } from "./components/NamePrompt";
import { CommitResultView, Queue, type QueueItem } from "./components/Queue";
import { StatusBar } from "./components/StatusBar";
import { ProfileDialog } from "./components/ProfileDialog";
import { RecoveryDialog } from "./components/RecoveryDialog";
import { StoryNote, StoryReader } from "./components/StoryCorner";
import { award as storyAward, dayState, refreshStories, setStoryEnabled, storyEnabled, todaysStory, type Award } from "./story";
import { clearInput, emptyForm, fromEntry, fromInput, type FormState } from "./form";
import { carryOver, crewMismatch, topActivities, usualPartners, type Month, type TodayEntry } from "./history";
import { loadQueue, pruneOldDays, saveQueue, store } from "./store";

const HEADER_RULES = ["H01", "H02"];
const FIX_FIELD: Record<string, string> = { H01: "date", H02: "day_type", H03: "sheet_no" };

function defaultSheet(master: Master): string {
  const saved = store.get("labour.sheet");
  if (saved && master.sheets.includes(saved)) return saved;
  const now = new Date();
  const ym = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  const today = String(now.getDate());
  return ym === master.month && master.sheets.includes(today) ? today : master.sheets[0];
}

interface AppProps {
  books: BookInfo[];
  onSwitch: (name: string) => void;
  onAddWorkbook: () => void;
  onCloseBook: (name: string) => void;
  onChangeWorkbook: () => void;
  onChangeMonth: () => void;
}

type CodesTab = "sql" | "places" | "checks";
const CODES_TABS: [CodesTab, string, string][] = [
  ["sql", "SQL & data", "Query console and the tables of this month"],
  ["places", "Trades, places & activity codes", "Trade letters, place names of the code endings, new activity codes"],
  ["checks", "Validation & fixes", "Employee codes, registration conflicts and checks"],
];
const codesTabOf = (hash: string): CodesTab => {
  const t = hash.split("/")[1];
  if (t === "sql" || t === "places" || t === "checks") {
    store.set("labour.codes.tab", t);
    return t;
  }
  const last = store.get("labour.codes.tab");
  return last === "places" || last === "checks" ? last : "sql";
};

export function App({ books, onSwitch, onAddWorkbook, onCloseBook, onChangeWorkbook, onChangeMonth }: AppProps) {
  const [user, setUser] = useState(() => store.get("labour.user") ?? "");
  const [askName, setAskName] = useState(() => !store.get("labour.user"));
  const [status, setStatus] = useState<Status | null>(null);
  const [master, setMaster] = useState<Master | null>(null);
  const [sheet, setSheetState] = useState("1");
  const [month, setMonth] = useState<Month>({});
  // The previous month's last days (sheets 0, -1, …): only for the suggestions on the first days.
  const [prevMonth, setPrevMonth] = useState<Month>({});
  const suggestMonth = useMemo(() => carryOver(month, prevMonth), [month, prevMonth]);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [focusToken, setFocusToken] = useState(0);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [headerAck, setHeaderAck] = useState<Record<string, boolean>>({});
  const [result, setResult] = useState<CommitResult | null>(null);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [medicalOpen, setMedicalOpen] = useState(false);
  const pageOf = (hash: string) =>
    hash.startsWith("#codes") ? "codes" : hash === "#cards" ? "cards" : hash === "#analysis" ? "analysis" : hash === "#supervisors" ? "supervisors" : "entry";
  const [page, setPage] = useState<"entry" | "codes" | "cards" | "analysis" | "supervisors">(() => pageOf(window.location.hash));
  // Codes & registration has three sub-tabs; #codes/sql, #codes/places, #codes/checks (plain #codes: the last one used)
  const [codesTab, setCodesTab] = useState<CodesTab>(() => codesTabOf(window.location.hash));
  const [story, setStory] = useState<Award | null>(null); // the corner note after a push
  const [supervisorOpen, setSupervisorOpen] = useState(false); // "whose manpower sheet?" at push
  const [supEditing, setSupEditing] = useState(false); // a sheet was put on the manpower sheet from Supervisors
  useEffect(() => {
    if (page !== "supervisors") setSupEditing(false);
  }, [page]);
  const [lostItems, setLostItems] = useState<Lost[]>([]); // lost-time reasons and day disruptions
  // whose manpower sheet each pushed entry came from: the SQL supervisor column, and kept at push
  const [owned, setOwned] = useState<Owned[]>([]);
  const refreshOwned = useCallback(() => api.supervisorSheets().then(setOwned).catch(() => undefined), []);
  // entries moved to another day on the Supervisors page: they keep their supervisor at push
  const [movedOwners, setMovedOwners] = useState<Map<string, string>>(new Map());
  const ownerOf = useMemo(
    () => new Map([...owned.map((o) => [`${o.sheet}|${o.calling_name}`, o.supervisor] as const), ...movedOwners]),
    [owned, movedOwners],
  );
  const [causeLabels, setCauseLabels] = useState<Record<string, string>>({});
  const disruptedDays = useMemo(
    () => Object.fromEntries(lostItems.filter((i) => !i.supervisor && i.causes.length).map((i) => [i.sheet, i.causes.map((c) => causeLabels[c] ?? c).join(", ")])),
    [lostItems, causeLabels],
  );
  const [storyOpen, setStoryOpen] = useState<number | null>(null); // reader, at this chapter
  const [storyOn, setStoryOn] = useState(storyEnabled);
  const nextId = useRef(1);
  useEffect(() => {
    if (storyOn) refreshStories(); // new stories from GitHub, at most once a day
  }, [storyOn]);
  const loading = useRef(new Set<string>());

  const fail = (e: unknown) => setMessage(e instanceof Error ? e.message : String(e));
  // A day read again but unchanged comes back as the same object (api.ts): keep the month as it
  // is then, so Analysis, the suggestions and the day list don't all work it out again.
  const putDay = useCallback((s: string, d: DayView) => setMonth((m) => (m[s] === d ? m : { ...m, [s]: d })), []);
  // One status check at a time: while Excel hangs, checks every 10 s would only pile up behind it.
  const statusAsked = useRef(false);
  const refreshStatus = useCallback(() => {
    if (statusAsked.current) return Promise.resolve();
    statusAsked.current = true;
    return api
      .status()
      .then(setStatus)
      .catch(fail)
      .finally(() => (statusAsked.current = false));
  }, []);
  // Enough history for the day list's "most recent first" (the list itself scrolls).
  const refreshBatches = useCallback(() => api.batches(200).then(setBatches).catch(() => undefined), []);
  const reloadDay = useCallback(
    (s: string) =>
      api.day(s).then((d) => putDay(s, d)).catch(fail),
    [],
  );

  // Back from Excel (the window gets focus again): read Labour Detail and the open day again, so
  // activity codes, workers and entries changed in Excel show up without "Reload from Excel".
  const lastSync = useRef(0);
  const syncing = useRef(false);
  // Automatic save and reload (switches beside "Save Excel file" and "Reload from Excel"; on unless
  // turned off on this PC).
  const autoSave = status?.autosave ?? true;
  const [autoReload, setAutoReload] = useState(() => store.get("labour.auto.reload") !== "0");
  // Ask "Whose manpower sheet is this?" at push (tick beside "Reload from Excel"; on unless turned
  // off on this PC). Off: Push writes at once with no supervisor; a correction of an entry pushed
  // earlier with a supervisor still keeps that supervisor.
  const [askSupervisor, setAskSupervisor] = useState(() => store.get("labour.askSupervisor") !== "0");
  const [recoverOpen, setRecoverOpen] = useState(false); // Recover pushed entries (change log)
  const [profileOpen, setProfileOpen] = useState(false); // the profile: work on another PC
  const [lastRead, setLastRead] = useState<Date | null>(null);
  useEffect(() => {
    const sync = () => {
      // Not while the last re-read is still on its way (on a slow PC reading through Excel can
      // take longer than switching windows): they would only queue up behind each other. And at
      // most every 10 s: flicking between Excel and the tool all day would keep Excel reading.
      // Unchanged sheets come back as the same objects (api.ts): nothing is drawn again.
      if (document.visibilityState !== "visible" || !master || syncing.current || Date.now() - lastSync.current < 10000) return;
      lastSync.current = Date.now();
      syncing.current = true;
      const was = month[sheet];
      Promise.allSettled([
        api.master(true).then((m) => {
          setMaster(m);
          return m !== master; // a new object: Labour Detail changed in Excel
        }),
        api.day(sheet, true).then((d) => {
          putDay(sheet, d);
          return d !== was;
        }),
      ])
        .then((r) => {
          setLastRead(new Date());
          // changed in Excel: the waiting entries are checked again against what is there now
          if (r.some((x) => x.status === "fulfilled" && x.value)) setRecheck((x) => x + 1);
        })
        .finally(() => (syncing.current = false));
    };
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", sync);
    // Automatic reload: also every 2 minutes while the tool is on screen (changes made in Excel by
    // someone else, or on another PC, show up without pressing anything).
    const timer = autoReload ? setInterval(sync, 120_000) : undefined;
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [master, sheet, autoReload]); // eslint-disable-line react-hooks/exhaustive-deps

  // Automatic reload of the other days: about every 10 minutes, while the tool is on screen and
  // nobody has typed for a minute, the rest of the month is read again quietly, one day at a time
  // (Analysis and the suggestions see changes made in Excel). Stops as soon as someone types or
  // a push starts, so it never holds up the work.
  const lastKey = useRef(0);
  useEffect(() => {
    const key = () => (lastKey.current = Date.now());
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, []);
  const busyRef = useRef(false);
  busyRef.current = busy;
  useEffect(() => {
    if (!master || !autoReload) return;
    let stop = false;
    const quiet = () => !stop && document.visibilityState === "visible" && !busyRef.current && Date.now() - lastKey.current > 60_000;
    const round = async () => {
      if (!quiet() || syncing.current) return;
      for (const s of master.sheets.filter((x) => x !== sheet)) {
        if (!quiet()) return;
        try {
          putDay(s, await api.day(s, true));
        } catch {
          /* a day that can't be read now keeps what was there */
        }
        await new Promise((r) => setTimeout(r, 400)); // gentle on a busy PC
      }
      if (!stop) setLastRead(new Date());
    };
    const timer = setInterval(round, 600_000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [master, sheet, autoReload, putDay]);

  // Start: status, master, the chosen sheet, then the rest of the month in the background.
  useEffect(() => {
    // Every 10 s while the tool is on screen; not while it is minimised or behind Excel (each check
    // is a call into Excel, which would only wait on the person typing there). Back: at once.
    refreshStatus();
    const timer = setInterval(() => document.visibilityState === "visible" && refreshStatus(), 10000);
    const back = () => document.visibilityState === "visible" && refreshStatus();
    document.addEventListener("visibilitychange", back);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", back);
    };
  }, [refreshStatus]);

  useEffect(() => {
    if (!status?.connected || master) return;
    api
      .master()
      .then((m) => {
        setMaster(m);
        setSheetState(defaultSheet(m));
        refreshBatches();
      })
      .catch(fail);
  }, [status?.connected, master, refreshBatches]);

  useEffect(() => {
    setPrevMonth({});
    if (!master) return;
    api.previousMonth().then((p) => setPrevMonth(p.days), () => undefined); // none: fine
    api.lostTime().then((v) => {
      setLostItems(v.items);
      setCauseLabels(Object.fromEntries(v.causes.map((c) => [c.id, c.label])));
    }, () => setLostItems([]));
  }, [master?.workbook]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!master) return;
    let cancelled = false;
    (async () => {
      for (const s of [sheet, ...master.sheets.filter((x) => x !== sheet)]) {
        if (cancelled) return;
        if (loading.current.has(s)) continue;
        loading.current.add(s);
        try {
          const d = await api.day(s);
          putDay(s, d); // keep it even if the loop was restarted
        } catch {
          loading.current.delete(s);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [master, sheet]);

  const setSheet = (s: string) => {
    setSheetState(s);
    store.set("labour.sheet", s);
    if (!month[s]) reloadDay(s);
    setForm((f) => ({ ...f, overwrite: false }));
  };

  useEffect(() => {
    const onHash = () => {
      setPage(pageOf(window.location.hash));
      if (window.location.hash.startsWith("#codes")) setCodesTab(codesTabOf(window.location.hash));
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Day navigation with Alt+Left / Alt+Right.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!master || !e.altKey || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
      const i = master.sheets.indexOf(sheet) + (e.key === "ArrowLeft" ? -1 : 1);
      if (i >= 0 && i < master.sheets.length) setSheet(master.sheets[i]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const day = month[sheet];
  const withHeaderAck = useCallback(
    (i: EntryInput): EntryInput =>
      headerAck[i.sheet] ? { ...i, acknowledged: [...new Set([...i.acknowledged, ...HEADER_RULES])] } : i,
    [headerAck],
  );
  const headerAcks = headerAck[sheet] ? HEADER_RULES : [];

  // "Reload from Excel": Labour Detail and this day read again, the waiting entries checked again
  // against them, then the other days read in the background; a message says what changed.
  const [reloading, setReloading] = useState<string | null>(null);
  const [recheck, setRecheck] = useState(0);
  const reloadFromExcel = async () => {
    if (!master || reloading) return;
    const before = month[sheet];
    const beforeMaster = master;
    const at = sheet;
    setReloading("Reading Excel…");
    try {
      const [m, d] = await Promise.all([api.master(true), api.day(at, true)]);
      setMaster(m);
      putDay(at, d);
      setRecheck((x) => x + 1);
      const sig = (v: DayView | undefined) =>
        new Map((v?.entries ?? []).filter((e) => e.entry.calling_name).map((e) => [e.entry.calling_name!,
          JSON.stringify([e.entry.time_in, e.entry.time_out, e.entry.additional, e.entry.remark, e.entry.activities.map((a) => [a.code, a.hours])])])); // prettier-ignore
      const a = sig(before), b = sig(d);
      const added = [...b.keys()].filter((k) => !a.has(k)).length;
      const gone = [...a.keys()].filter((k) => !b.has(k)).length;
      const changed = [...b].filter(([k, v]) => a.has(k) && a.get(k) !== v).length;
      const dCodes = m.activities.length - beforeMaster.activities.length;
      const dWorkers = m.workers.length - beforeMaster.workers.length;
      const time = new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
      const sheetPart = added || gone || changed
        ? `sheet ${at}: ${[added && `${added} new`, changed && `${changed} changed`, gone && `${gone} gone`].filter(Boolean).join(", ")}`
        : `sheet ${at}: no changes (${b.size} workers)`;
      const masterPart = dCodes || dWorkers
        ? `Labour Detail: ${[dWorkers && `${dWorkers > 0 ? "+" : ""}${dWorkers} workers`, dCodes && `${dCodes > 0 ? "+" : ""}${dCodes} activity codes`].filter(Boolean).join(", ")}`
        : "Labour Detail: no changes";
      setMessage(`Reloaded from Excel at ${time}. ${sheetPart}; ${masterPart}.`);
      setLastRead(new Date());
      // the other days (suggestions, the day list, Analysis), one by one
      const others = Object.keys(month).filter((s) => s !== at && Number(s) >= 1);
      for (let i = 0; i < others.length; i++) {
        setReloading(`Reading the other days ${i + 1}/${others.length}…`);
        try {
          const od = await api.day(others[i], true);
          putDay(others[i], od);
        } catch {
          /* a day that can't be read now keeps what was there */
        }
      }
    } catch (e) {
      fail(e);
    } finally {
      setReloading(null);
    }
  };

  // Re-check the whole queue on the server whenever it changes (batch entries see each other).
  const queueKey = JSON.stringify(queue.map((q) => withHeaderAck(q.input))) + `#${recheck}`;
  useEffect(() => {
    if (!queue.length) return;
    let stale = false;
    const timer = setTimeout(() => {
      api
        .preview(queue.map((q) => withHeaderAck(q.input)))
        .then((plans) => {
          if (stale) return;
          setQueue((items) => (items.length === plans.length ? items.map((it, n) => ({ ...it, plan: plans[n] })) : items));
        })
        .catch(fail);
    }, 120);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queueKey]);

  const addToQueue = (inputs: EntryInput[], plans: (EntryPlan | null)[] = []) => {
    setQueue((items) => {
      let next = [...items];
      inputs.forEach((input, n) => {
        const item = { id: nextId.current++, input, plan: plans[n] ?? null };
        const at = next.findIndex((q) => q.input.sheet === input.sheet && q.input.calling_name === input.calling_name);
        if (at >= 0) next[at] = item;
        else next = [...next, item];
      });
      return next;
    });
    setResult(null);
  };

  const workerByName = useMemo(() => new Map(master?.workers.map((w) => [w.calling_name, w])), [master]);

  const onQueue = (inputs: EntryInput[]) => {
    addToQueue(inputs);
    // A clean form for the next worker: their own suggested times and code show in the empty boxes
    // (from their usual partners, who may be the workers just added).
    setForm(emptyForm());
    setFocusToken((t) => t + 1);
  };

  const commit = async (dryRun: boolean, supervisor?: string, lost?: LostPick, keep = false) => {
    if (!queue.length) return;
    setBusy(true);
    setMessage(null);
    try {
      const sent = queue; // entries added while this runs stay in the queue
      // corrections keep the supervisor whose sheet they were pushed from (unless all were moved)
      const keys = sent.map((q) => `${q.input.sheet}|${q.input.calling_name}`);
      const owners = keep ? Object.fromEntries(keys.filter((k) => ownerOf.has(k)).map((k) => [k, ownerOf.get(k)!])) : undefined;
      const res = await api.commit(sent.map((q) => withHeaderAck(q.input)), user, dryRun, supervisor, owners);
      setResult(res);
      const planOf = new Map(sent.map((q, n) => [q.id, res.plans[n]]));
      if (res.status === "written" && storyOn) {
        const clean = res.plans.filter((p) => !p.issues.length).length;
        const won = storyAward(res.readback.length, clean);
        if (won.chapters.length || won.item) setStory(won);
      }
      if (res.status === "written" || res.status === "unchanged") {
        setQueue((items) => items.filter((it) => !planOf.has(it.id)));
        setMovedOwners((m) => (m.size ? new Map([...m].filter(([k]) => !keys.includes(k))) : m));
        setForm((f) => (f.worker ? f : emptyForm())); // pushed: clear leftovers, keep a worker being typed
        if (lost && (lost.causes.length || lost.dayTags.length || lost.note)) {
          // the reason for this sheet's unallocated hours and the day's disruption (roadmap #5)
          for (const s of new Set(sent.map((q) => q.input.sheet))) {
            // the reason goes to each supervisor whose entries were pushed on that sheet
            const sups = new Set(sent.filter((q) => q.input.sheet === s).map((q) => owners?.[`${s}|${q.input.calling_name}`] ?? supervisor).filter((x): x is string => Boolean(x)));
            if (lost.causes.length || lost.note) for (const sup of sups) await api.setLostTime({ user, sheet: s, supervisor: sup, causes: lost.causes, note: lost.note || null }).catch(fail);
            if (lost.dayTags.length) await api.setLostTime({ user, sheet: s, causes: lost.dayTags, note: lost.note || null }).then((v) => setLostItems(v.items)).catch(fail);
          }
        }
        await Promise.all([...new Set(sent.map((q) => q.input.sheet))].map(reloadDay));
        refreshBatches();
        refreshStatus();
        refreshOwned();
      } else {
        setQueue((items) => items.map((it) => ({ ...it, plan: planOf.get(it.id) ?? it.plan })));
      }
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const undo = async (b: Batch) => {
    const entries = !b.note ? " Its entries come back onto the manpower sheet: edit them and push again, or discard the sheet." : "";
    if (!window.confirm(`Undo batch #${b.id} (${b.cells} cells on sheet ${b.sheets.join(", ")})?${entries}`)) return;
    setBusy(true);
    setResult(null);
    try {
      const res = await api.undo(b.id, user);
      if (res.status === "undone") {
        // The undone entries go back on the manpower sheet (not lost): correct and push again, or
        // "Discard sheet". An entry of the same worker already waiting there is kept, not replaced.
        const waiting = new Set(queue.map((q) => `${q.input.sheet}|${q.input.calling_name}`));
        const back = (res.entries ?? []).filter((e) => !waiting.has(`${e.sheet}|${e.calling_name}`));
        if (back.length) {
          addToQueue(back);
          if (page !== "entry") window.location.hash = "";
          if (back[0].sheet !== sheet && master?.sheets.includes(back[0].sheet)) setSheet(back[0].sheet);
        }
        const kept = (res.entries ?? []).length - back.length;
        const where = [...new Set(back.map((e) => e.sheet))].join(", ");
        setMessage(
          `Batch #${b.id} undone.` +
            (back.length ? ` ${back.length} ${back.length === 1 ? "entry is" : "entries are"} back on the manpower sheet (sheet ${where}): edit and push again, or discard the sheet.` : "") +
            (kept ? ` ${kept} left out: ${kept === 1 ? "that worker is" : "those workers are"} already waiting there.` : "") +
            (res.note ? ` ${res.note}` : ""),
        );
      } else setMessage(`Undo ${res.status}: ${res.error ?? res.conflicts.join("; ")}`);
      const daySheets = b.sheets.filter((s) => master?.sheets.includes(s));
      if (daySheets.length < b.sheets.length) api.master(true).then(setMaster).catch(fail); // Labour Detail
      await Promise.all(daySheets.map(reloadDay));
      refreshBatches();
      refreshOwned();
      refreshStatus();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const fixHeader = async (issues: Issue[]) => {
    if (!day) return;
    const fields = issues.map((i) => FIX_FIELD[i.rule]).filter(Boolean);
    const lines = [
      fields.includes("date") && `F3 date: ${day.header.date ?? "blank"} → ${day.expected_date}`,
      fields.includes("day_type") && `H3 day type: ${String(day.header.day_type)} → ${day.expected_day_type}`,
      fields.includes("sheet_no") && `F4 sheet no.: ${String(day.header.sheet_no)} → ${sheet}`,
    ].filter(Boolean);
    if (!window.confirm(`Write these header cells on sheet ${sheet}?\n\n${lines.join("\n")}\n\nA backup is made first and you can undo it.`)) return;
    setBusy(true);
    try {
      const res = await api.headerFix(sheet, fields, user);
      setMessage(res.status === "written" ? `Header of sheet ${sheet} fixed.` : `Header fix ${res.status}: ${res.error ?? ""}`);
      await reloadDay(sheet);
      refreshBatches();
      refreshStatus();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!window.confirm("Save the workbook in Excel now?")) return;
    try {
      await api.save();
      setMessage("Workbook saved.");
      refreshStatus();
    } catch (e) {
      fail(e);
    }
  };

  // Automatic save is done by the tool itself (backend/app/autosave.py): a few seconds after any
  // write, and whenever Excel holds unsaved changes, even with this page closed or behind Excel.
  // The page only shows it (status) and sets the switch.

  // Commands: the month as loaded plus the queue are the current state; results only go to the queue.
  const commandCtx = useMemo((): CommandContext | null => {
    if (!master) return null;
    const byName = new Map(master.workers.map((w) => [w.calling_name, w]));
    return {
      workers: master.workers,
      month,
      sheets: master.sheets,
      monthIso: master.month,
      queued: queue.map((q) => q.input),
      withActivities: master.check_activities,
      activities: master.activities,
      places: master.places,
      descriptions: master.descriptions,
      owners: ownerOf,
      partners: (name) => {
        const w = byName.get(name);
        return w ? [...usualPartners(suggestMonth, Number(sheet), w).partners] : [];
      },
    };
  }, [master, month, suggestMonth, queue, sheet, ownerOf]);
  useEffect(() => {
    if (master?.workbook) refreshOwned();
  }, [master?.workbook, refreshOwned]);
  // queued entries that are corrections to a supervisor's sheet pushed before, by supervisor
  const keptOwners = useMemo(() => {
    const n = new Map<string, number>();
    for (const q of queue) {
      const o = ownerOf.get(`${q.input.sheet}|${q.input.calling_name}`);
      if (o) n.set(o, (n.get(o) ?? 0) + 1);
    }
    return [...n].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);
  }, [queue, ownerOf]);
  // Ctrl+K from any tab: the command box (on Codes & registration).
  const [commandFocus, setCommandFocus] = useState(0);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (window.location.hash !== "#codes/sql") window.location.hash = "#codes/sql";
        setCommandFocus((n) => n + 1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const applyCommand = (res: CommandResult) => {
    const drop = new Set(res.removeQueued.map((r) => `${r.sheet}|${r.name}`));
    if (drop.size) setQueue((items) => items.filter((it) => !drop.has(`${it.input.sheet}|${it.input.calling_name}`)));
    if (res.inputs.length) addToQueue(res.inputs);
  };

  // A waiting entry back into the form (it leaves the queue until added again), or dropped.
  const editQueued = (id: number) => {
    const it = queue.find((q) => q.id === id);
    const w = it && workerByName.get(it.input.calling_name);
    if (!it || !w) return;
    setSheet(it.input.sheet);
    setForm(fromInput(it.input, w));
    setQueue((items) => items.filter((q) => q.id !== id));
    if (page !== "entry") window.location.hash = ""; // the form is on the entry page
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const removeQueued = (id: number) => setQueue((items) => items.filter((q) => q.id !== id));

  // Entered on the wrong day: every waiting entry of `from` goes to `to` (a worker already waiting on
  // `to` is replaced), checked again from scratch there (confirmations and overwrite are per day),
  // and the entry screen follows to that day.
  const moveSheet = (from: string, to: string) => {
    setQueue((items) => {
      const names = new Set(items.filter((it) => it.input.sheet === from).map((it) => it.input.calling_name));
      return items
        .filter((it) => !(it.input.sheet === to && names.has(it.input.calling_name)))
        .map((it) =>
          it.input.sheet === from ? { ...it, input: { ...it.input, sheet: to, overwrite: false, acknowledged: [] }, plan: null } : it,
        );
    });
    setResult(null);
    setSheet(to);
  };

  // Entries waiting in the queue belong to this workbook: leaving drops them, so ask first.
  // Waiting entries are saved per workbook (below), so switching to another workbook keeps them
  // for when you come back. Only closing a workbook drops them, after asking.
  const leave = (go: () => void) => go();
  const closeBook = (name: string) => {
    const waiting = master && name === master.workbook ? queue.length : loadQueue(name)?.inputs.length ?? 0;
    if (waiting && !window.confirm(`${waiting} ${waiting === 1 ? "entry is" : "entries are"} still waiting to go to Excel for ${name}. Closing drops ${waiting === 1 ? "it" : "them"}. Close anyway?`)) return;
    saveQueue(name, []);
    if (master && name === master.workbook) {
      restored.current = false; // nothing is saved again for the closed workbook
      setQueue([]);
    }
    onCloseBook(name);
  };

  // The queue survives a reload, a browser crash or a switch to another workbook: saved on every
  // change, put back when the workbook's entry screen opens.
  const restored = useRef(false);
  useEffect(() => {
    if (!master || restored.current) return;
    restored.current = true;
    pruneOldDays();
    const saved = loadQueue<EntryInput>(master.workbook);
    if (saved) {
      addToQueue(saved.inputs);
      const at = new Date(saved.saved).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
      setMessage(`Restored ${saved.inputs.length} ${saved.inputs.length === 1 ? "entry" : "entries"} that ${saved.inputs.length === 1 ? "was" : "were"} waiting to go to Excel (saved ${at}). Check them on the manpower sheet, then push.`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [master]);
  useEffect(() => {
    if (master && restored.current) saveQueue(master.workbook, queue.map((q) => q.input));
  }, [queue, master]);

  const activityOrder = useMemo(() => {
    if (!master) return [];
    const counts = topActivities(month);
    return [...master.activities].sort((a, b) => (counts.get(b) ?? 0) - (counts.get(a) ?? 0));
  }, [master, month]);

  // When each worker on this sheet was last pushed with the tool (from the change log), so the day
  // list can show the newest first. Rows entered in Excel directly have no time and stay below.
  const recentOnSheet = useMemo(() => {
    const out = new Map<string, { rank: number; at: string }>();
    for (const b of batches) {
      if (b.kind !== "write" || b.undone_by || b.status !== "done" || !b.sheets.includes(sheet)) continue;
      if (master && b.workbook !== master.workbook) continue;
      b.calling_names.forEach((name, i) => {
        // batches come newest first; within one, the last added was typed last
        if (!out.has(name)) out.set(name, { rank: b.id * 10000 + i, at: b.created_at });
      });
    }
    return out;
  }, [batches, sheet, master]);

  // Waiting entries whose code differs from every one of the worker's usual partners in that day
  // (3 or more of them): a soft mark on the manpower sheet, often a misread line of the paper.
  const mismatches = useMemo(() => {
    const out = new Map<number, string>();
    if (!master?.check_activities) return out;
    const byName = new Map(master.workers.map((w) => [w.calling_name, w]));
    const first = (acts: { code: unknown }[]) => acts.map((a) => (typeof a.code === "string" ? a.code.trim() : "")).find(Boolean) ?? null;
    for (const q of queue) {
      const w = byName.get(q.input.calling_name);
      if (!w) continue;
      const s = q.input.sheet;
      const queuedHere = queue.filter((x) => x.input.sheet === s && x.id !== q.id);
      const names = new Set(queuedHere.map((x) => x.input.calling_name));
      const today: TodayEntry[] = [
        ...(month[s]?.entries ?? [])
          .filter((v) => v.entry.calling_name && !names.has(v.entry.calling_name))
          .map((v) => ({ calling_name: v.entry.calling_name!, code: first(v.entry.activities),
                         time_in: typeof v.entry.time_in === "number" ? v.entry.time_in : null,
                         time_out: typeof v.entry.time_out === "number" ? v.entry.time_out : null })),
        ...queuedHere.map((x) => ({ calling_name: x.input.calling_name, code: first(x.input.activities), time_in: x.input.time_in, time_out: x.input.time_out })),
      ]; // prettier-ignore
      const hit = crewMismatch(suggestMonth, Number(s), w, today, { code: first(q.input.activities), time_in: q.input.time_in, time_out: q.input.time_out });
      if (hit) out.set(q.id, `Check the code: ${w.calling_name}'s usual crew has ${hit.slice(0, 4).map((h) => `${h.calling_name} ${h.code ?? "no code"}`).join(", ")}${hit.length > 4 ? " …" : ""} today.`);
    }
    return out;
  }, [queue, month, suggestMonth, master]);

  // Entries waiting for this sheet: what workers are doing today counts for the code suggestions.
  const queuedToday = useMemo(
    () =>
      queue
        .filter((q) => q.input.sheet === sheet)
        .map((q) => ({
          calling_name: q.input.calling_name,
          code: q.input.activities.find((a) => a.code?.trim())?.code?.trim() ?? null,
          time_in: q.input.time_in,
          time_out: q.input.time_out,
          activities: q.input.activities.filter((a) => a.code?.trim()).map((a) => ({ code: a.code!.trim(), hours: a.hours })),
        })),
    [queue, sheet],
  );


  // The manpower sheet of waiting entries, their checks and Push: on the entry page, and under the
  // SQL panel (an UPDATE or INSERT lands here, checked and pushed without leaving the panel).
  const pushArea = master ? (
    <>
            <ManpowerSheet
              codeList={activityOrder}
              items={queue}
              mismatch={mismatches}
              activities={master.check_activities}
              places={master.places}
              descriptions={master.descriptions}
              month={month}
              busy={busy}
              ready={queue.length > 0 && queue.every((q) => q.plan && !q.plan.blocking.length && !q.plan.unconfirmed.length)}
              onWrite={() => (askSupervisor ? setSupervisorOpen(true) : commit(false, undefined, undefined, true))}
              onEdit={editQueued}
              onRemove={removeQueued}
              allSheets={master.sheets}
              onMoveSheet={moveSheet}
              onDiscardSheet={(s) => {
                setQueue((items) => items.filter((it) => it.input.sheet !== s));
                setResult(null);
              }}
              onChange={(id, input) => {
                setQueue((items) => items.map((it) => (it.id === id ? { ...it, input, plan: null } : it)));
                setResult(null);
              }}
            />
            {result && <CommitResultView result={result} onClose={() => setResult(null)} />}
            {supervisorOpen && (
              <SupervisorDialog
                count={queue.length}
                days={pushDays(queue.map((q) => q.input.sheet), month)}
                busy={busy}
                idleHours={queue.reduce((s, q) => s + Math.max(Number(q.plan?.preview?.zidle) || 0, 0), 0)}
                onCancel={() => setSupervisorOpen(false)}
                kept={keptOwners}
                onPush={(name, lost, keep) => {
                  setSupervisorOpen(false);
                  commit(false, name, lost, keep);
                }}
              />
            )}
            <Queue
              items={queue}
              busy={busy}
              onAck={(id, rule) =>
                setQueue((items) =>
                  items.map((it) => {
                    if (it.id !== id) return it;
                    const acks = it.input.acknowledged.includes(rule)
                      ? it.input.acknowledged.filter((r) => r !== rule)
                      : [...it.input.acknowledged, rule];
                    return { ...it, input: { ...it.input, acknowledged: acks } };
                  }),
                )
              }
              onAckAll={(rule) =>
                setQueue((items) =>
                  items.map((it) =>
                    it.plan?.unconfirmed.some((i) => i.rule === rule) && !it.input.acknowledged.includes(rule)
                      ? { ...it, input: { ...it.input, acknowledged: [...it.input.acknowledged, rule] } }
                      : it,
                  ),
                )
              }
              onOverwrite={(id) =>
                setQueue((items) => items.map((it) => (it.id === id ? { ...it, input: { ...it.input, overwrite: true } } : it)))
              }
              onEdit={editQueued}
              onRemove={removeQueued}
              onCommit={commit}
              onClear={() => setQueue([])}
            />
    </>
  ) : null;

  return (
    <>
      <StatusBar
        page={page}
        status={status}
        user={user}
        historyLoaded={Object.keys(month).length}
        historyTotal={master?.sheets.length ?? 0}
        onSave={save}
        onRecover={() => setRecoverOpen(true)}
        onProfile={() => setProfileOpen(true)}
        autoSave={autoSave}
        onAutoSave={(on) => {
          setStatus((st) => (st ? { ...st, autosave: on } : st));
          api.setAutosave(on).then(refreshStatus).catch(fail);
        }}
        savedAt={status?.saved_at ? new Date(status.saved_at) : null}
        saveNote={autoSave ? (status?.save_note ?? null) : null}
        onChangeUser={() => setAskName(true)}
        onChangeWorkbook={() => leave(onChangeWorkbook)}
        books={books}
        onSwitch={(name) => leave(() => onSwitch(name))}
        onAddWorkbook={() => leave(onAddWorkbook)}
        onChangeMonth={() => leave(onChangeMonth)}
        // Closing the workbook in use drops its waiting entries (ask); another one: nothing to lose.
        onCloseBook={closeBook}
        story={{
          on: storyOn,
          unlocked: dayState().chapters,
          total: todaysStory().chapters.length,
          onOpen: () => {
            if (!storyOn) {
              setStoryEnabled(true);
              setStoryOn(true);
            }
            setStoryOpen(-1);
          },
        }}
      />
      {profileOpen && <ProfileDialog onClose={() => setProfileOpen(false)} />}
      {recoverOpen && (
        <RecoveryDialog
          waiting={new Set(queue.map((q) => `${q.input.sheet}|${q.input.calling_name}`))}
          onClose={() => setRecoverOpen(false)}
          onRestore={(inputs) => {
            addToQueue(inputs);
            if (page !== "entry") window.location.hash = "";
            setMessage(`${inputs.length} ${inputs.length === 1 ? "entry is" : "entries are"} back on the manpower sheet from the change log: check them, then push.`);
          }}
        />
      )}
      {status?.connected && status.missing_pushes && (
        <div className="missing-banner" role="alert">
          <b>
            ⚠ This file does not have {status.missing_pushes.count} push{status.missing_pushes.count === 1 ? "" : "es"} made between{" "}
            {new Date(status.missing_pushes.first).toLocaleDateString(undefined, { day: "numeric", month: "short" })} and{" "}
            {new Date(status.missing_pushes.last).toLocaleDateString(undefined, { day: "numeric", month: "short" })}
          </b>{" "}
          (saved into another copy, or lost in a crash before a save; the tool last saved this file{" "}
          {new Date(status.missing_pushes.saved_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
          ).{" "}
          <button className="small primary" onClick={() => setRecoverOpen(true)}>
            Check and recover
          </button>
        </div>
      )}
      {status?.connected && status.mode === "live" && (status.recovered_copy || !status.file_path) && (
        <div className="recovered-banner" role="alert">
          <b>⚠ {status.recovered_copy ? "This is Excel's recovered copy, not your workbook file" : "This workbook has never been saved to a file"}:</b>{" "}
          {status.workbook}.{" "}
          {status.file_path ? (
            <>
              Pushes and saves go into <code>{status.file_path}</code>, and your own workbook file is <b>not</b> updated.
            </>
          ) : (
            <>Nothing can be saved until it has a file.</>
          )}{" "}
          In Excel: <b>File › Save As</b>, save it over your workbook file (replace it), then choose that workbook again on the start page
          (Check workbook).
        </div>
      )}
      {story && (
        <StoryNote
          award={story}
          onRead={() => {
            setStoryOpen(story.chapters[story.chapters.length - 1] ?? -1);
            setStory(null);
          }}
          onClose={() => setStory(null)}
        />
      )}
      {storyOpen !== null && (
        <StoryReader
          start={storyOpen >= 0 ? storyOpen : undefined}
          onClose={() => setStoryOpen(null)}
          onTurnOff={() => {
            setStoryOn(false);
            setStoryOpen(null);
          }}
        />
      )}
      {askName && (
        <NamePrompt
          initial={user}
          onDone={(name) => {
            setUser(name);
            store.set("labour.user", name);
            setAskName(false);
            setFocusToken((t) => t + 1);
          }}
        />
      )}
      <main>
        {message && (
          <div className="toast" role="status">
            {message}{" "}
            <button className="link" onClick={() => setMessage(null)}>
              Dismiss
            </button>
          </div>
        )}
        {!master ? (
          <p className="muted">{status && !status.connected ? "Open the workbook in Excel; this page retries every 10 seconds." : "Loading…"}</p>
        ) : page === "analysis" ? (
          <Analysis master={master} month={month} loaded={Object.keys(month).length} total={master.sheets.length} onMasterChanged={() => api.master(true).then(setMaster).catch(fail)} user={user} books={books} />
        ) : page === "supervisors" ? (
          <Supervisors
            master={master}
            month={month}
            user={user}
            waiting={new Set(queue.map((q) => `${q.input.sheet}|${q.input.calling_name}`))}
            onEdit={(inputs) => {
              // a supervisor's sheet onto the manpower sheet (here, under the list): change, push
              const waiting = new Set(queue.map((q) => `${q.input.sheet}|${q.input.calling_name}`));
              const add = inputs.filter((i) => !waiting.has(`${i.sheet}|${i.calling_name}`));
              if (add.length) addToQueue(add);
              setSupEditing(true);
              setTimeout(() => document.getElementById("sup-manpower")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
            }}
            pushed={owned}
            onMove={(inputs, owners) => {
              addToQueue(inputs);
              setMovedOwners((m) => new Map([...m, ...Object.entries(owners)]));
              setSupEditing(true);
              setTimeout(() => document.getElementById("sup-manpower")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
            }}
            editor={
              queue.length > 0 || (result && supEditing) ? (
                <section className="sql-manpower" id="sup-manpower" aria-label="Waiting to go to Excel">
                  {pushArea}
                </section>
              ) : null
            }
          />
        ) : page === "cards" ? (
          <TimeCards master={master} month={month} user={user} />
        ) : page === "codes" ? (
          <>
            <nav className="subtabs codes-tabs" role="tablist" aria-label="Codes & registration">
              {CODES_TABS.map(([t, label, hint]) => (
                <button
                  key={t}
                  role="tab"
                  aria-selected={codesTab === t}
                  className={codesTab === t ? "active" : ""}
                  title={hint}
                  onClick={() => (window.location.hash = `#codes/${t}`)}
                >
                  {label}
                </button>
              ))}
            </nav>
            {codesTab === "sql" && commandCtx && (
              <SqlWorkspace
                ctx={commandCtx}
                onApply={applyCommand}
                waiting={queue.length}
                onReview={() => document.getElementById("sql-manpower")?.scrollIntoView({ behavior: "smooth", block: "start" })}
                focusToken={commandFocus}
                docked
              />
            )}
            {codesTab === "sql" && commandCtx && (queue.length > 0 || result) && (
              <section className="sql-manpower" id="sql-manpower" aria-label="Waiting to go to Excel">
                {pushArea}
              </section>
            )}
            {codesTab === "places" && (
              <div className="codes-cards">
                <TradeLettersEditor master={master} onChanged={() => api.master(true).then(setMaster).catch(fail)} />
                {master.check_activities && <PlacesEditor onChanged={() => api.master(true).then(setMaster).catch(fail)} />}
                <div className="codes-group">
                  {master.check_activities && <DescriptionsEditor onChanged={() => api.master(true).then(setMaster).catch(fail)} />}
                  <ActivityAdder
                    master={master}
                    user={user}
                    onChanged={() => {
                      api.master(true).then(setMaster).catch(fail);
                      refreshBatches();
                      refreshStatus();
                    }}
                  />
                </div>
              </div>
            )}
            {codesTab === "checks" && (
            <MasterTools
              user={user}
              onChanged={() => {
                api.master(true).then(setMaster).catch(fail);
                refreshBatches();
                refreshStatus();
              }}
            />
            )}
            {codesTab !== "sql" && <Batches batches={batches} busy={busy} onUndo={undo} quiet={codesTab === "places"} />}
          </>
        ) : (
          <>
            <DayBar
              sheets={master.sheets}
              sheet={sheet}
              counts={Object.fromEntries(master.sheets.map((s) => [s, month[s]?.entries.length]))}
              types={Object.fromEntries(master.sheets.map((s) => [s, month[s]?.header.day_type]))}
              disrupted={disruptedDays}
              day={day}
              acknowledged={Boolean(headerAck[sheet])}
              onPick={setSheet}
              onAcknowledge={() => setHeaderAck((a) => ({ ...a, [sheet]: true }))}
              onFix={fixHeader}
              onReload={reloadFromExcel}
              reloading={reloading}
              autoReload={autoReload}
              onAutoReload={(on) => {
                setAutoReload(on);
                store.set("labour.auto.reload", on ? "1" : "0");
              }}
              lastRead={lastRead}
              askSupervisor={askSupervisor}
              onAskSupervisor={(on) => {
                setAskSupervisor(on);
                store.set("labour.askSupervisor", on ? "1" : "0");
              }}
            />
            <EntryForm
              master={master}
              sheet={sheet}
              day={day}
              month={suggestMonth}
              form={form}
              setForm={setForm}
              headerAcks={headerAcks}
              activityOrder={activityOrder}
              onQueue={onQueue}
              queued={new Set(queue.filter((q) => q.input.sheet === sheet).map((q) => q.input.calling_name))}
              queuedToday={queuedToday}
              onMedical={() => setMedicalOpen(true)}
              focusToken={focusToken}
              dialogOpen={askName || medicalOpen}
            />
            {pushArea}
            <DayList
              day={day}
              recent={recentOnSheet}
              onEdit={(v) => {
                const w = v.entry.calling_name ? workerByName.get(v.entry.calling_name) : undefined;
                if (w) setForm(fromEntry(v.entry, w, true));
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
              onClear={(v) => v.entry.calling_name && addToQueue([clearInput(sheet, v.entry.calling_name)])}
            />
            <Batches batches={batches} busy={busy} onUndo={undo} />
            {medicalOpen && (
              <MedicalDialog
                master={master}
                sheet={sheet}
                user={user}
                initialWorker={form.worker?.calling_name ?? null}
                onDone={(sheets) => {
                  api.master(true).then(setMaster).catch(fail);
                  Promise.all([...new Set(sheets)].map(reloadDay));
                  refreshBatches();
                  refreshStatus();
                }}
                onClose={() => setMedicalOpen(false)}
              />
            )}
          </>
        )}
      </main>
    </>
  );
}

/** "sheet 26 (Thu 26 Nov)" or "sheets 25 and 26" for the push dialog. */
function pushDays(sheets: string[], month: Month): string {
  const list = [...new Set(sheets)].sort((a, b) => Number(a) - Number(b));
  if (list.length === 1) {
    const iso = month[list[0]]?.header.date;
    const when = iso ? new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" }) : "";
    return `sheet ${list[0]}${when ? ` (${when})` : ""}`;
  }
  return `sheets ${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}`;
}
