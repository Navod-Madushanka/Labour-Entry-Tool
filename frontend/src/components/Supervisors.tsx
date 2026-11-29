import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type DayView, type EntryInput, type ExportTable, type Master, type Owned, type Review, type Supervisor } from "../api";
import type { Month } from "../history";
import { fingerprint, ManpowerRecord, recordColumns } from "./ManpowerSheet";
import { CardHelp } from "./CardHelp";
import { EmptyState } from "./EmptyState";
import { clearInput } from "../form";
import { codeLabel } from "../codes";
import { formatClock } from "../time";
import { SupervisorCalendar } from "./SupervisorCalendar";

type ReviewState = "todo" | "ok" | "problem" | "changed";
const REVIEW_LABEL: Record<ReviewState, string> = {
  todo: "Not checked yet",
  ok: "✓ Matches the paper",
  problem: "⚠ Doesn't match",
  changed: "↻ Changed since checked",
};
type CheckFilter = "" | "check" | "problem" | "ok"; // "check": not checked yet, or changed since


interface Group {
  key: string; // "26|Kamal"
  sheet: string;
  supervisor: string;
  owned: Owned[];
  last: string; // latest push
  users: string[];
}

const when = (iso: string) =>
  new Date(iso).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
const dayText = (iso: string | null | undefined) =>
  iso
    ? new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, {
        weekday: "short",
        day: "numeric",
        month: "short",
      })
    : "";

/** Each day's entries by supervisor (whose manpower sheet they came from, given at push): find a
 * supervisor's sheet again and compare it with the paper. */
/** A worker's entry as it is in Excel now (as pushed when it is not there any more): to change it
 * on the manpower sheet and push again (it replaces what is in Excel). */
export function editInput(o: Owned, day: DayView | undefined): EntryInput {
  const num = (v: unknown) => (typeof v === "number" ? v : null);
  const v = day?.entries.find((e) => e.entry.calling_name === o.calling_name)?.entry;
  if (!v) return { ...o.entry, sheet: o.sheet, calling_name: o.calling_name, overwrite: !day, acknowledged: [] };
  return {
    sheet: o.sheet,
    calling_name: o.calling_name,
    time_in: num(v.time_in),
    time_out: num(v.time_out),
    activities: v.activities
      .filter((a) => (typeof a.code === "string" && a.code.trim()) || typeof a.hours === "number")
      .map((a) => ({ code: typeof a.code === "string" ? a.code.trim() : null, hours: num(a.hours) })),
    additional: num(v.additional),
    remark: v.remark === null || v.remark === undefined || v.remark === "" ? null : String(v.remark),
    overwrite: true,
    acknowledged: [],
  };
}

/** A supervisor's sheet moved to another day, in one push: each worker's entry (as in Excel now)
 * onto the new day, and cleared from the old one; all of them stay the supervisor's. */
export function moveInputs(owned: Owned[], from: DayView | undefined, to: string, target: DayView | undefined, supervisor: string) {
  const inputs: EntryInput[] = [];
  const owners: Record<string, string> = {};
  for (const o of owned) {
    const there = target ? target.entries.some((e) => e.entry.calling_name === o.calling_name) : true; // day not read: replace if there
    inputs.push({ ...editInput(o, from), sheet: to, overwrite: there, acknowledged: [] });
    owners[`${to}|${o.calling_name}`] = supervisor;
    if (!from || from.entries.some((e) => e.entry.calling_name === o.calling_name)) {
      inputs.push(clearInput(o.sheet, o.calling_name));
      owners[`${o.sheet}|${o.calling_name}`] = supervisor;
    }
  }
  return { inputs, owners };
}

const clock = (h: number | null) => (h === null ? null : `${formatClock(h)}${h >= 24 ? " (+1)" : ""}`);
const r2 = (n: number | null) => (n === null ? null : Math.round(n * 100) / 100);

/** The sheets shown (filters applied) as Excel tables: one row per sheet with its check, one per
 * worker, one per activity line, and a total per supervisor. */
export function supervisorTables(
  shown: Group[],
  month: Month,
  master: Master,
  check: (g: Group) => { state: ReviewState; review?: Review },
): ExportTable[] {
  const who = new Map(master.workers.map((w) => [w.calling_name, w]));
  const order = [...shown].sort((a, b) => Number(a.sheet) - Number(b.sheet) || a.supervisor.localeCompare(b.supervisor));
  const sheets: ExportTable["rows"] = [], workers: ExportTable["rows"] = [], lines: ExportTable["rows"] = [];
  const bySup = new Map<string, { sheets: number; entries: number; hours: number; ot: number; ok: number; problem: number; check: number }>();
  for (const g of order) {
    const date = month[g.sheet]?.header.date ?? null;
    const day = [Number(g.sheet), date] as const;
    const cols = recordColumns(g.owned, month[g.sheet]);
    const st = check(g);
    const hours = cols.reduce((t, c) => t + (c.normal ?? 0) + (c.ot ?? 0), 0);
    const ot = cols.reduce((t, c) => t + (c.ot ?? 0), 0);
    sheets.push([...day, g.supervisor, cols.length, r2(hours), r2(ot), REVIEW_LABEL[st.state].replace(/^[✓⚠↻]\s*/, ""),
      st.review?.note ?? null, st.review ? `${st.review.user}, ${when(st.review.created_at)}` : null,
      cols.filter((c) => c.note).length, when(g.last), g.users.join(", ")]);
    for (const c of cols) {
      const w = who.get(c.name);
      workers.push([...day, g.supervisor, c.name, w?.name == null ? null : String(w.name), w?.trade_group == null ? null : String(w.trade_group),
        w?.employee_code == null ? null : String(w.employee_code), clock(c.tin), clock(c.tout), r2(c.normal), r2(c.ot),
        c.acts.map((a) => `${a.code} (${a.hours ?? ""})`).join(", ") || null, c.note ?? null]);
      for (const a of c.acts) lines.push([...day, g.supervisor, c.name, a.code, codeLabel(a.code, master.places, master.descriptions), a.hours]);
    }
    const t = bySup.get(g.supervisor) ?? { sheets: 0, entries: 0, hours: 0, ot: 0, ok: 0, problem: 0, check: 0 };
    t.sheets++; t.entries += cols.length; t.hours += hours; t.ot += ot;
    if (st.state === "ok") t.ok++; else if (st.state === "problem") t.problem++; else t.check++;
    bySup.set(g.supervisor, t);
  }
  return [
    { name: "Sheets", note: "One row per supervisor's manpower sheet (day). Check: compared with the paper on the Supervisors page.",
      columns: ["Day", "Date", "Supervisor", "Workers", "Hours worked", "OT", "Check", "What is different", "Checked by", "Changed in Excel since push", "Last push", "Pushed by"], rows: sheets },
    { name: "Workers", note: "One row per worker on each sheet, as in Excel now. Note: where Excel differs from what was pushed.",
      columns: ["Day", "Date", "Supervisor", "Calling name", "Name", "Trade", "Employee code", "In", "Out", "Normal hrs", "OT", "Activity codes (hours)", "Note"], rows: workers },
    { name: "Activity lines", note: "One row per activity line: for sums by code, place or supervisor (PivotTable).",
      columns: ["Day", "Date", "Supervisor", "Calling name", "Code", "Description", "Hours"], rows: lines },
    { name: "By supervisor", columns: ["Supervisor", "Sheets", "Worker-days", "Hours worked", "OT", "Matches the paper", "Doesn't match", "To check"],
      rows: [...bySup].sort((a, b) => a[0].localeCompare(b[0])).map(([n, t]) => [n, t.sheets, t.entries, r2(t.hours), r2(t.ot), t.ok, t.problem, t.check]) },
  ];
}

export function Supervisors({ master, month, user, waiting = new Set(), onEdit, onMove, editor, pushed }: {
  pushed?: unknown; // changes after each push (the app's own copy): read the sheets again
  master: Master;
  month: Month;
  user: string;
  waiting?: Set<string>; // "sheet|calling name" already on the manpower sheet
  onEdit?: (inputs: EntryInput[]) => void; // a sheet onto the manpower sheet, to change and push
  onMove?: (inputs: EntryInput[], owners: Record<string, string>) => void; // the sheet to another day
  editor?: React.ReactNode; // the manpower sheet of waiting entries, with Push
}) {
  const [owned, setOwned] = useState<Owned[] | null>(null);
  const [names, setNames] = useState<Supervisor[]>([]);
  const [who, setWho] = useState(""); // "" = everyone
  const [sheet, setSheet] = useState(""); // "" = every day
  const [from, setFrom] = useState(""); // date range (YYYY-MM-DD), "" = open
  const [to, setTo] = useState("");
  const [open, setOpen] = useState<string[] | null>(null); // sheets opened; null: the default (all, when 3 or fewer)
  const [error, setError] = useState<string | null>(null);
  const [moveTo, setMoveTo] = useState<Record<string, string>>({});
  const [newName, setNewName] = useState("");
  const [query, setQuery] = useState("");
  const [reviewFilter, setReviewFilter] = useState<CheckFilter>("");
  const [noteFor, setNoteFor] = useState<string | null>(null); // the sheet whose "what is different" box is open
  const [noteText, setNoteText] = useState("");
  const [reviews, setReviews] = useState<Review[]>([]);
  const [renaming, setRenaming] = useState<{
    old: string;
    text: string;
  } | null>(null);

  const [exporting, setExporting] = useState(false);
  const [printing, setPrinting] = useState<Group[] | null>(null); // sheets laid out for the printer
  // print once the pages are on the page; the browser's dialog closes: back to normal
  useEffect(() => {
    if (!printing) return;
    document.body.classList.add("printing-sup");
    const done = () => {
      document.body.classList.remove("printing-sup");
      setPrinting(null);
    };
    window.addEventListener("afterprint", done, { once: true });
    const t = setTimeout(() => window.print(), 60);
    return () => {
      clearTimeout(t);
      window.removeEventListener("afterprint", done);
      document.body.classList.remove("printing-sup");
    };
  }, [printing]);
  const printSheets = (list: Group[]) => {
    if (list.length > 40 && !window.confirm(`Print ${list.length} sheets (one page each, or more for over 10 workers)?`)) return;
    setPrinting([...list].sort((a, b) => Number(a.sheet) - Number(b.sheet) || a.supervisor.localeCompare(b.supervisor)));
  };
  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e));
  const load = () => {
    api.supervisorSheets().then(setOwned).catch(fail);
    api.supervisors().then(setNames).catch(fail);
    api.supervisorReviews().then(setReviews).catch(fail);
  };
  useEffect(load, []);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) first.current = false;
    else api.supervisorSheets().then(setOwned).catch(fail);
  }, [pushed]); // eslint-disable-line react-hooks/exhaustive-deps

  const groups = useMemo(() => {
    const by = new Map<string, Group>();
    for (const o of owned ?? []) {
      const key = `${o.sheet}|${o.supervisor}`;
      const g = by.get(key) ?? {
        key,
        sheet: o.sheet,
        supervisor: o.supervisor,
        owned: [],
        last: o.created_at,
        users: [],
      };
      g.owned.push(o);
      if (o.created_at > g.last) g.last = o.created_at;
      if (!g.users.includes(o.user)) g.users.push(o.user);
      by.set(key, g);
    }
    return [...by.values()].sort(
      (a, b) => Number(b.sheet) - Number(a.sheet) || a.supervisor.localeCompare(b.supervisor),
    );
  }, [owned]);

  // review state of each sheet: its latest review, and whether the sheet changed since
  const reviewOf = useMemo(() => new Map(reviews.map((r) => [`${r.sheet}|${r.supervisor}`, r])), [reviews]);
  const state = (g: Group): { state: ReviewState; review?: Review; fp: string } => {
    const fp = fingerprint(recordColumns(g.owned, month[g.sheet]));
    const r = reviewOf.get(g.key);
    if (!r || r.status === "cleared") return { state: "todo", fp };
    return { state: r.fingerprint === fp ? r.status : "changed", review: r, fp };
  };

  // search: a worker (calling name or name), an activity code, a supervisor, a sheet number or date
  const workerName = useMemo(
    () => new Map(master.workers.map((w) => [w.calling_name, String(w.name ?? "")])),
    [master.workers],
  );
  const q = query.trim().toLowerCase();
  const hit = (g: Group, o: Owned): boolean => {
    if (!q) return false;
    const now = month[g.sheet]?.entries.find((v) => v.entry.calling_name === o.calling_name)?.entry;
    const codes = [...o.entry.activities, ...(now?.activities ?? [])].map((a) => String(a.code ?? "").toLowerCase());
    return (
      o.calling_name.toLowerCase().includes(q) ||
      (workerName.get(o.calling_name) ?? "").toLowerCase().includes(q) ||
      codes.some((c) => c.includes(q))
    );
  };
  const matches = (g: Group): boolean => {
    if (!q) return true;
    const date = month[g.sheet]?.header.date;
    const sheetHit = /^(sheet\s*)?\d+$/.test(q) ? q.replace(/\D/g, "") === g.sheet : false;
    return (
      sheetHit ||
      g.supervisor.toLowerCase().includes(q) ||
      (!!date && (date.includes(q) || dayText(date).toLowerCase().includes(q))) ||
      g.owned.some((o) => hit(g, o))
    );
  };
  // a sheet's date: its header, else the month and the sheet number
  const dateOf = (sh: string): string | null => {
    const d = month[sh]?.header.date;
    if (d) return d;
    const n = Number(sh);
    return /^\d{4}-\d{2}$/.test(master.month) && n >= 1 && n <= 31 ? `${master.month}-${String(n).padStart(2, "0")}` : null;
  };
  const [lo, hi] = from && to && from > to ? [to, from] : [from, to]; // typed the wrong way round: still a range
  const inRange = (sh: string): boolean => {
    if (!lo && !hi) return true;
    const d = dateOf(sh);
    return !!d && (!lo || d >= lo) && (!hi || d <= hi);
  };
  const shown = groups.filter(
    (g) =>
      (!who || g.supervisor === who) &&
      (!sheet || g.sheet === sheet) &&
      inRange(g.sheet) &&
      (!reviewFilter || (reviewFilter === "check" ? ["todo", "changed"].includes(state(g).state) : state(g).state === reviewFilter)) &&
      matches(g),
  );
  const workerHits = q ? shown.flatMap((g) => g.owned.filter((o) => hit(g, o)).map((o) => ({ g, o }))) : [];

  const review = async (g: Group, status: Review["status"], note: string | null = null) => {
    try {
      setReviews(
        await api.reviewSheet({
          sheet: g.sheet,
          supervisor: g.supervisor,
          status,
          note,
          fingerprint: state(g).fp,
          user,
        }),
      );
    } catch (e) {
      fail(e);
    }
  };
  const counts = useMemo(() => {
    const c = new Map<string, number>();
    for (const g of groups) c.set(g.supervisor, (c.get(g.supervisor) ?? 0) + 1);
    return c;
  }, [groups]);
  const days = [...new Set(groups.map((g) => g.sheet))].sort((a, b) => Number(a) - Number(b));
  // entries on the chosen day that no supervisor was given for (pushed before, or typed in Excel)
  const unowned = sheet
    ? (month[sheet]?.entries ?? []).filter(
        (v) =>
          v.entry.calling_name &&
          !(owned ?? []).some((o) => o.sheet === sheet && o.calling_name === v.entry.calling_name),
      )
    : [];
  const defaultOpen = shown.length <= 3 ? shown.map((g) => g.key) : [];
  const visible = open ?? defaultOpen;

  const move = async (g: Group) => {
    const to = (moveTo[g.key] ?? "").replace(/\s+/g, " ").trim();
    if (!to || to === g.supervisor) return;
    if (!window.confirm(`Give sheet ${g.sheet} of ${g.supervisor} (${g.owned.length} workers) to ${to}?`)) return;
    try {
      setOwned(
        await api.reassignSheets(
          g.owned.map((o) => o.id),
          to,
        ),
      );
      setOpen((o) => o && o.map((k) => (k === g.key ? `${g.sheet}|${to}` : k)));
      api.supervisors().then(setNames).catch(fail);
    } catch (e) {
      fail(e);
    }
  };

  const tally = { check: 0, problem: 0, ok: 0 };
  for (const g of groups) {
    const st = state(g).state;
    if (st === "ok") tally.ok++;
    else if (st === "problem") tally.problem++;
    else tally.check++;
  }
  const filtered = !!(q || who || sheet || reviewFilter || from || to);
  const clearFilters = () => {
    setQuery("");
    setWho("");
    setSheet("");
    setFrom("");
    setTo("");
    setReviewFilter("");
  };
  const toggle = (key: string) =>
    setOpen((o) => {
      const now = o ?? defaultOpen;
      return now.includes(key) ? now.filter((k) => k !== key) : [...now, key];
    });
  const saveNote = async (g: Group) => {
    if (!noteText.trim()) return;
    await review(g, "problem", noteText.trim());
    setNoteFor(null);
  };

  const doExport = async () => {
    setExporting(true);
    setError(null);
    try {
      const range = lo || hi ? `${lo ? dayText(lo) : "start"} to ${hi ? dayText(hi) : "end"}` : "";
      const parts = [who, sheet && `sheet ${sheet}`, range, reviewFilter && { check: "to check", problem: "not matching", ok: "matching" }[reviewFilter], q && `"${query.trim()}"`].filter(Boolean);
      const title = `Supervisor sheets ${master.month}${parts.length ? ` - ${parts.join(", ")}` : ""}`.replace(/[^\w .,()-]/g, "").slice(0, 120);
      const blob = await api.exportAnalysis(title, supervisorTables(shown, month, master, state));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${title}.xlsx`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
    } catch (e) {
      fail(e);
    } finally {
      setExporting(false);
    }
  };

  return (
    <section className="supervisors">
      <div className="section-head">
        <h2>Supervisors' sheets</h2>
        {owned && groups.length > 0 && (
          <button
            className="small"
            disabled={exporting || !shown.length}
            onClick={doExport}
            title="The sheets shown below (with the filters) as an Excel file: sheets with their check, workers, activity lines and a total per supervisor"
          >
            {exporting ? "Exporting…" : `Export to Excel (${shown.length} ${shown.length === 1 ? "sheet" : "sheets"})`}
          </button>
        )}
        {owned && groups.length > 0 && (
          <button
            className="small sup-print"
            disabled={!shown.length || !!printing}
            onClick={() => printSheets(shown)}
            title="Print the sheets shown below (with the filters), one page each, laid out like the paper, with the check and a signature line"
          >
            🖨 Print ({shown.length})
          </button>
        )}
      </div>
      <p className="sup-lead">Check each supervisor's day in the tool against their paper manpower sheet.</p>
      <CardHelp id="supervisors">
        <ol className="sup-steps">
          <li>
            <b>Push</b> entries from the Entry page: the tool asks whose paper sheet they came from.
          </li>
          <li>
            <b>Open</b> a sheet below: that supervisor's workers for that day, laid out like their paper.
          </li>
          <li>
            <b>Compare</b> it with the paper and answer <i>Does this match?</i>: <b>✓ Yes</b>, or <b>⚠ No</b> with a
            note of what is different.
          </li>
        </ol>
        <p>
          A cell marked <b>≠ Excel</b> was changed in Excel after the push. A sheet that changes after you checked it
          shows <b>↻ Changed since checked</b>: check it again. Undoing a push gives the entries back to the supervisor
          before it. Picked the wrong supervisor at push? Use <b>Move to</b> under the sheet.
        </p>
      </CardHelp>
      {error && <p className="error-text">{error}</p>}

      {owned && groups.length > 0 && (
        <div className="sup-tiles" role="group" aria-label="Show sheets by check">
          {(
            [
              ["check", "To check", tally.check, "Not checked yet, or changed since"],
              ["problem", "Doesn't match", tally.problem, "Marked as different from the paper"],
              ["ok", "Matches the paper", tally.ok, "Checked: the same as the paper"],
              ["", "All sheets", groups.length, "Every supervisor sheet"],
            ] as const
          ).map(([k, label, n, hint]) => (
            <button
              key={k || "all"}
              className={`sup-tile tile-${k || "all"}${reviewFilter === k ? " on" : ""}`}
              aria-pressed={reviewFilter === k}
              title={hint}
              onClick={() => setReviewFilter(k)}
            >
              <span className="sup-tile-n">{n}</span>
              <span className="sup-tile-label">{label}</span>
            </button>
          ))}
        </div>
      )}

      {owned && groups.length > 0 && (
        <SupervisorCalendar
          owned={owned}
          month={month}
          sheets={master.sheets}
          reviewState={(sh, sup) => {
            const g = groups.find((x) => x.sheet === sh && x.supervisor === sup);
            return g ? state(g).state : "todo";
          }}
          onPick={(sh, sup) => {
            setWho(sup);
            setSheet(sh);
            setFrom("");
            setTo("");
            setReviewFilter("");
            setOpen([`${sh}|${sup}`]);
            setTimeout(() => document.querySelector(`.mp-day[data-sheet="${sh}"][data-supervisor="${CSS.escape(sup)}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
          }}
        />
      )}

      <div className="sup-filters row">
        <label className="field sup-search">
          Find
          <input
            type="search"
            aria-label="Search sheets"
            placeholder="A worker, name, code, supervisor, sheet no. or date"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label className="field">
          Supervisor
          <select aria-label="Supervisor" value={who} onChange={(e) => setWho(e.target.value)}>
            <option value="">Everyone</option>
            {(() => {
              // the last three used on top, then everyone A–Z
              const recent = names.filter((s) => s.last_used).slice(0, 3);
              const rest = names.filter((s) => !recent.includes(s)).sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
              const option = (s: Supervisor) => (
                <option key={s.name} value={s.name}>
                  {s.name} ({counts.get(s.name) ?? 0} {counts.get(s.name) === 1 ? "sheet" : "sheets"})
                </option>
              );
              return (
                <>
                  {recent.length > 0 && <optgroup label="Recent">{recent.map(option)}</optgroup>}
                  <optgroup label="All supervisors (A–Z)">{rest.map(option)}</optgroup>
                </>
              );
            })()}
            {[...counts.keys()]
              .filter((n) => !names.some((s) => s.name === n))
              .map((n) => (
                <option key={n} value={n}>
                  {n} ({counts.get(n)}, off the list)
                </option>
              ))}
          </select>
        </label>
        <label className="field">
          Day
          <select
            aria-label="Day"
            value={sheet}
            onChange={(e) => {
              setSheet(e.target.value);
              if (e.target.value) {
                setFrom(""); // one day, or a range: not both
                setTo("");
              }
            }}
          >
            <option value="">Every day</option>
            {days.map((s) => (
              <option key={s} value={s}>
                Sheet {s}
                {month[s]?.header.date ? ` · ${dayText(month[s].header.date)}` : ""}
              </option>
            ))}
          </select>
        </label>
        {(() => {
          const dates = master.sheets.map(dateOf).filter((d): d is string => !!d).sort();
          const pick = (set: (v: string) => void) => (e: { target: { value: string } }) => {
            set(e.target.value);
            if (e.target.value) setSheet("");
          };
          return (
            <div className="sup-range" role="group" aria-label="Date range">
              <label className="field">
                From
                <input type="date" aria-label="From date" value={from} min={dates[0]} max={dates[dates.length - 1]} onChange={pick(setFrom)} />
              </label>
              <label className="field">
                To
                <input type="date" aria-label="To date" value={to} min={dates[0]} max={dates[dates.length - 1]} onChange={pick(setTo)} />
              </label>
            </div>
          );
        })()}
        {filtered && (
          <button className="link sup-clear" onClick={clearFilters}>
            Clear filters
          </button>
        )}
      </div>

      {owned && groups.length > 0 && (
        <p className="small muted sup-summary" role="status">
          {filtered ? `Showing ${shown.length} of ${groups.length} sheets` : `${groups.length} ${groups.length === 1 ? "sheet" : "sheets"}`} ·{" "}
          {tally.check + tally.problem ? (
            <span className="warn-text">
              {tally.check} to check{tally.problem ? `, ${tally.problem} not matching` : ""}
            </span>
          ) : (
            <span className="ok-text">all checked ✓</span>
          )}
        </p>
      )}
      {workerHits.length > 0 && (
        <p className="small sup-hits" role="status">
          Found:{" "}
          {workerHits.slice(0, 20).map(({ g, o }, i) => (
            <span key={o.id}>
              {i > 0 && ", "}
              <b>{o.calling_name}</b> on sheet {g.sheet} ({g.supervisor})
            </span>
          ))}
          {workerHits.length > 20 ? ` … and ${workerHits.length - 20} more` : ""}
        </p>
      )}
      {owned === null ? (
        <p className="muted">Loading…</p>
      ) : groups.length === 0 ? (
        <EmptyState
          title="No supervisor sheets yet"
          steps={[
            "Enter a supervisor's workers on the Entry page.",
            "Press Push: the tool asks whose paper sheet it is. Pick or type the supervisor.",
            "Come back here to check that sheet against the paper.",
          ]}
        />
      ) : (
        <>
          <div className="table-wrap">
            <table className="sup-index">
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Day</th>
                  <th>Supervisor</th>
                  <th className="num">Workers</th>
                  <th title="Workers changed in Excel after the push">Changed in Excel</th>
                  <th>Pushed</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {shown.map((g) => {
                  const changed = recordColumns(g.owned, month[g.sheet]).filter((c) => c.note).length;
                  const isOpen = visible.includes(g.key);
                  return (
                    <tr
                      key={g.key}
                      className={`sup-row-link${isOpen ? " on" : ""}`}
                      onClick={(e) => !(e.target as HTMLElement).closest("button") && toggle(g.key)}
                    >
                      <td>
                        <ReviewBadge {...state(g)} compact />
                      </td>
                      <td>
                        Sheet {g.sheet} <span className="muted">{dayText(month[g.sheet]?.header.date)}</span>
                      </td>
                      <td>
                        <b>{g.supervisor}</b>
                      </td>
                      <td className="num">{g.owned.length}</td>
                      <td>
                        {changed ? (
                          <span className="warn-text" title="Changed in Excel after the push (≠ Excel on the sheet)">
                            {changed} {changed === 1 ? "worker" : "workers"}
                          </span>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td className="muted small">
                        {when(g.last)} by {g.users.join(", ")}
                      </td>
                      <td>
                        <button
                          className="link sup-open"
                          aria-expanded={isOpen}
                          aria-label={`${isOpen ? "Hide" : "Open"} sheet ${g.sheet} of ${g.supervisor}`}
                          onClick={() => toggle(g.key)}
                        >
                          {isOpen ? "Hide ▴" : "Open ▾"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {shown.length === 0 && (
            <p className="muted">
              No sheet matches.{" "}
              <button className="link" onClick={clearFilters}>
                Clear filters
              </button>
            </p>
          )}
          {unowned.length > 0 && (
            <p className="sup-unowned small">
              <b>
                {unowned.length} {unowned.length === 1 ? "entry" : "entries"} on sheet {sheet} {unowned.length === 1 ? "has" : "have"} no
                supervisor
              </b>{" "}
              <span className="muted">
                (pushed before the tool asked, or typed straight into Excel):{" "}
                {unowned
                  .slice(0, 12)
                  .map((v) => v.entry.calling_name)
                  .join(", ")}
                {unowned.length > 12 ? " …" : ""}
              </span>
            </p>
          )}

          {editor}
          <div className="manpower-pages">
            {shown
              .filter((g) => visible.includes(g.key))
              .map((g) => {
                const st = state(g);
                return (
                  <div key={g.key} className="mp-day" data-sheet={g.sheet} data-supervisor={g.supervisor}>
                    <div className={`sup-check st-${st.state}`}>
                      <div className="sup-check-q">
                        <b>
                          Does this match {g.supervisor}'s paper sheet for {dayText(month[g.sheet]?.header.date) || `sheet ${g.sheet}`}?
                        </b>
                        <ReviewBadge {...st} />
                      </div>
                      {noteFor === g.key ? (
                        <div className="sup-note">
                          <input
                            aria-label={`What is different on sheet ${g.sheet} of ${g.supervisor}`}
                            placeholder="What is different? e.g. AAA-02 out 18:00 on the paper"
                            value={noteText}
                            autoFocus
                            maxLength={500}
                            onChange={(e) => setNoteText(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") saveNote(g);
                              if (e.key === "Escape") setNoteFor(null);
                            }}
                          />
                          <button className="small primary" disabled={!noteText.trim()} onClick={() => saveNote(g)}>
                            Save note
                          </button>
                          <button className="link small" onClick={() => setNoteFor(null)}>
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <div className="sup-check-actions">
                          <button className="small sup-yes" onClick={() => review(g, "ok")} disabled={st.state === "ok"}>
                            ✓ Yes, it matches
                          </button>
                          <button
                            className="small sup-no"
                            onClick={() => {
                              setNoteFor(g.key);
                              setNoteText(st.review?.note ?? "");
                            }}
                          >
                            ⚠ No, something is different…
                          </button>
                          <button className="link small" onClick={() => printSheets([g])} aria-label={`Print sheet ${g.sheet} of ${g.supervisor}`}>
                            🖨 Print
                          </button>
                          {onEdit && (() => {
                            const left = g.owned.filter((o) => !waiting.has(`${o.sheet}|${o.calling_name}`));
                            return left.length ? (
                              <button
                                className="small sup-edit"
                                title="Put this sheet on the manpower sheet below: change times, hours or codes there, then push"
                                onClick={() => onEdit(left.map((o) => editInput(o, month[g.sheet])))}
                              >
                                ✎ Edit this sheet
                              </button>
                            ) : (
                              <button
                                className="link small"
                                onClick={() => document.getElementById("sup-manpower")?.scrollIntoView({ behavior: "smooth", block: "start" })}
                              >
                                ✎ Being edited below
                              </button>
                            );
                          })()}
                          {onMove && (
                            <select
                              className="small sup-move-day"
                              aria-label={`Move sheet ${g.sheet} of ${g.supervisor} to another day`}
                              value=""
                              disabled={g.owned.some((o) => waiting.has(`${o.sheet}|${o.calling_name}`))}
                              title={
                                g.owned.some((o) => waiting.has(`${o.sheet}|${o.calling_name}`))
                                  ? "Push or remove this sheet's workers waiting below first"
                                  : "Entered on the wrong day? Moves every worker of this sheet to another day (cleared from this one), in one push"
                              }
                              onChange={(e) => {
                                const to = e.target.value;
                                if (!to) return;
                                const target = month[to];
                                const taken = target
                                  ? g.owned.filter((o) => target.entries.some((v) => v.entry.calling_name === o.calling_name)).map((o) => o.calling_name)
                                  : [];
                                const name = (s: string) => `sheet ${s}${month[s]?.header.date ? ` (${dayText(month[s].header.date)})` : ""}`;
                                const msg =
                                  `Move ${g.supervisor}'s ${g.owned.length} ${g.owned.length === 1 ? "worker" : "workers"} from ${name(g.sheet)} to ${name(to)}?\n\n` +
                                  `They go onto the manpower sheet below: on push they are written to ${name(to)} and cleared from ${name(g.sheet)}, still ${g.supervisor}'s.` +
                                  (taken.length ? `\n\nAlready on ${name(to)} in Excel, replaced: ${taken.join(", ")}.` : "");
                                if (!window.confirm(msg)) return;
                                const m = moveInputs(g.owned, month[g.sheet], to, target, g.supervisor);
                                onMove(m.inputs, m.owners);
                              }}
                            >
                              <option value="">Move to another day…</option>
                              {master.sheets
                                .filter((s) => s !== g.sheet)
                                .map((s) => (
                                  <option key={s} value={s}>
                                    Sheet {s}
                                    {month[s]?.header.date ? ` · ${dayText(month[s].header.date)}` : ""}
                                  </option>
                                ))}
                            </select>
                          )}
                          {st.review && (
                            <button className="link small" onClick={() => review(g, "cleared")}>
                              Undo my answer
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                    <ManpowerRecord
                      sheet={g.sheet}
                      day={month[g.sheet]}
                      supervisor={g.supervisor}
                      columns={recordColumns(g.owned, month[g.sheet])}
                      places={master.places}
                      descriptions={master.descriptions}
                      activities={master.check_activities}
                      highlight={q ? (c) => g.owned.some((o) => o.calling_name === c.name && hit(g, o)) : undefined}
                      footer={
                        <span className="sup-move">
                          {g.owned.length} {g.owned.length === 1 ? "worker" : "workers"} · pushed {when(g.last)} by {g.users.join(", ")} ·
                          Wrong supervisor? Move to{" "}
                          <input
                            list="sup-names"
                            aria-label={`New supervisor for sheet ${g.sheet} of ${g.supervisor}`}
                            value={moveTo[g.key] ?? ""}
                            placeholder="name"
                            onChange={(e) =>
                              setMoveTo((m) => ({
                                ...m,
                                [g.key]: e.target.value,
                              }))
                            }
                            onKeyDown={(e) => e.key === "Enter" && move(g)}
                          />{" "}
                          <button className="small" disabled={!(moveTo[g.key] ?? "").trim()} onClick={() => move(g)}>
                            Move
                          </button>
                        </span>
                      }
                    />
                  </div>
                );
              })}
          </div>
        </>
      )}
      <datalist id="sup-names">
        {names.map((s) => (
          <option key={s.name} value={s.name} />
        ))}
      </datalist>

      {printing &&
        createPortal(
          <div className="sup-print-portal" aria-hidden>
            {printing.map((g) => {
              const st = state(g);
              const r = st.review;
              return (
                <div key={g.key} className="sup-print-sheet">
                  <ManpowerRecord
                    sheet={g.sheet}
                    day={month[g.sheet]}
                    supervisor={g.supervisor}
                    columns={recordColumns(g.owned, month[g.sheet])}
                    places={master.places}
                    descriptions={master.descriptions}
                    activities={master.check_activities}
                    footer={
                      <div className="sup-print-foot">
                        <span>
                          {g.owned.length} {g.owned.length === 1 ? "worker" : "workers"} · pushed {when(g.last)} by {g.users.join(", ")}
                        </span>
                        <span>
                          Check: <b>{REVIEW_LABEL[st.state]}</b>
                          {r?.note && st.state !== "ok" ? ` (${r.note})` : ""}
                          {r && st.state !== "todo" ? ` · ${r.user}, ${when(r.created_at)}` : ""}
                        </span>
                        <span className="sup-sign">Checked by: ____________________ &nbsp; Signature: ____________________ &nbsp; Date: ___________</span>
                      </div>
                    }
                  />
                </div>
              );
            })}
          </div>,
          document.body,
        )}

      <details className="sup-list">
        <summary>Manage supervisor names ({names.length})</summary>
        <p className="muted small">
          The names offered at push: the ones used most recently first. Removing a name only takes it off this list; its
          sheets keep it. Renaming changes it on every sheet too.
        </p>
        <ul>
          {names.map((s) => (
            <li key={s.name}>
              {renaming?.old === s.name ? (
                <>
                  <input
                    aria-label={`New name for ${s.name}`}
                    value={renaming.text}
                    autoFocus
                    onChange={(e) => setRenaming({ old: s.name, text: e.target.value })}
                    onKeyDown={(e) => {
                      if (e.key === "Escape") setRenaming(null);
                      if (e.key === "Enter" && renaming.text.trim())
                        api
                          .renameSupervisor(s.name, renaming.text)
                          .then((l) => {
                            setNames(l);
                            setRenaming(null);
                            if (who === s.name) setWho(renaming.text.replace(/\s+/g, " ").trim());
                            api.supervisorSheets().then(setOwned).catch(fail);
                          })
                          .catch(fail);
                    }}
                  />{" "}
                  <span className="muted small">Enter to save, Esc to cancel</span>
                </>
              ) : (
                <>
                  <b>{s.name}</b>{" "}
                  <span className="muted small">{s.last_used ? `last used ${when(s.last_used)}` : "not used yet"}</span>{" "}
                  <button className="link small" onClick={() => setRenaming({ old: s.name, text: s.name })}>
                    Rename
                  </button>{" "}
                  <button
                    className="link small danger"
                    onClick={() =>
                      window.confirm(`Take ${s.name} off the list? Their sheets keep the name.`) &&
                      api.removeSupervisor(s.name).then(setNames).catch(fail)
                    }
                  >
                    Remove
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
        <div className="row">
          <input
            aria-label="Add a supervisor"
            placeholder="Add a supervisor"
            value={newName}
            maxLength={80}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && newName.trim())
                api
                  .addSupervisor(newName)
                  .then((l) => {
                    setNames(l);
                    setNewName("");
                  })
                  .catch(fail);
            }}
          />
          <button
            className="small"
            disabled={!newName.trim()}
            onClick={() =>
              api
                .addSupervisor(newName)
                .then((l) => {
                  setNames(l);
                  setNewName("");
                })
                .catch(fail)
            }
          >
            Add
          </button>
        </div>
      </details>
    </section>
  );
}

function ReviewBadge({ state, review, compact = false }: { state: ReviewState; review?: Review; compact?: boolean }) {
  const title = review
    ? `${review.status === "ok" ? "Matched the paper" : `Doesn't match: ${review.note ?? ""}`} · ${review.user}, ${when(review.created_at)}` +
      (state === "changed" ? " · the sheet changed after this check: check it again" : "")
    : "Not compared with the paper yet";
  return (
    <span className={`sup-badge st-${state}`} title={title}>
      {REVIEW_LABEL[state]}
      {!compact && review && state === "problem" && review.note ? `: ${review.note}` : ""}
      {!compact && review && state !== "todo" && (
        <span className="sup-badge-by">
          {" "}
          · {review.user}, {when(review.created_at)}
        </span>
      )}
    </span>
  );
}
