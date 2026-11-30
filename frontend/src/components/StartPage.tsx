import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  ApiError,
  type CodeProposal,
  type HealthReport,
  type Issue,
  type Readiness,
  type SetupState,
  type PlainIssue,
  type PlacesView,
} from "../api";
import { PlacesCard } from "./PlacesCard";
import { store } from "../store";

type Step = "choose" | "check" | "ready";
const HEADER = ["H01", "H02", "H03"];
const FIELD: Record<string, string> = {
  H01: "date",
  H02: "day_type",
  H03: "sheet_no",
};
const CODES = ["M02", "W07"];
const ICON = { ok: "✓", warn: "!", fail: "✗" };

interface Props {
  initial: SetupState;
  adding?: boolean; // opening one more workbook: start at step 1, keep the others open
  onDone: (state: SetupState) => void;
  onCancel?: () => void; // back to the entry screen without adding one
  editMonth?: boolean; // opened to change the workbook's month
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

function monthLabel(month: string | null): string {
  if (!month) return "unknown month";
  const [y, m] = month.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString(undefined, {
    month: "long",
    year: "numeric",
  });
}

function sheetDate(month: string | null, sheet: string | null): Date | null {
  if (!month || !sheet || !/^\d+$/.test(sheet)) return null;
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1, Number(sheet));
  return d.getMonth() === m - 1 ? d : null;
}

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** Choose the workbook -> check it and fix what can be fixed -> readiness -> entry. */
export function StartPage({
  initial,
  adding = false,
  onDone,
  onCancel,
  editMonth = false,
}: Props) {
  const [setup, setSetup] = useState(initial);
  const [monthOpen, setMonthOpen] = useState(editMonth);
  const [step, setStep] = useState<Step>(
    initial.workbook && !adding ? "check" : "choose",
  );
  const [practice, setPractice] = useState(
    !initial.live_available || initial.mode === "demo",
  );
  const [user, setUser] = useState(() => store.get("labour.user") ?? "");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lowMemory, setLowMemory] = useState(false); // the error is "little memory free": offer "Open it anyway"
  const [report, setReport] = useState<HealthReport | null>(null);
  const [ready, setReady] = useState<Readiness | null>(null);
  const [places, setPlaces] = useState<PlacesView | null>(null); // shown while not null
  const [reading, setReading] = useState<{
    done?: number;
    total?: number;
    step?: string;
  } | null>(null);

  // While the check reads every sheet through Excel, show how far it has got (asked every second;
  // answered without waiting for Excel).
  useEffect(() => {
    if (!busy) {
      setReading(null);
      return;
    }
    const t = setInterval(
      () =>
        api
          .setupProgress()
          .then(setReading)
          .catch(() => undefined),
      1000,
    );
    return () => clearInterval(t);
  }, [busy]);
  const started = useRef(false);

  // Dropping a file anywhere on the page must not make the browser open it instead.
  useEffect(() => {
    const stop = (e: DragEvent) => e.preventDefault();
    window.addEventListener("dragover", stop);
    window.addEventListener("drop", stop);
    return () => {
      window.removeEventListener("dragover", stop);
      window.removeEventListener("drop", stop);
    };
  }, []);

  const run = async <T,>(
    label: string,
    fn: () => Promise<T>,
  ): Promise<T | undefined> => {
    setBusy(label);
    setError(null);
    setLowMemory(false);
    try {
      return await fn();
    } catch (e) {
      setError(message(e));
      setLowMemory(e instanceof ApiError && e.status === 507);
      return undefined;
    } finally {
      setBusy(null);
    }
  };

  // anyway === true: "Open it anyway" after the low-memory warning (a click event is not "anyway")
  const check = useCallback(async (anyway?: unknown) => {
    setStep("check");
    setReady(null);
    const res = await run("Reading every sheet and checking it…", async () => {
      const r = await api.setupCheck(anyway === true);
      setSetup(await api.setup());
      return r;
    });
    if (res) {
      setReport(res);
      // Place names: asked once per project, then only for suffixes added to the list later.
      api
        .setupPlaces()
        .then((v) => setPlaces(v.new.length && v.places.length ? v : null))
        .catch(() => undefined);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const editPlaces = async () => {
    const v = await run("Reading the activity codes…", api.setupPlaces);
    if (v) setPlaces(v);
  };

  const savePlaces = async (names: Record<string, string>) => {
    // Every suffix shown counts as asked, named or not, so the card does not come back.
    const all = Object.fromEntries(
      (places?.places ?? []).map((p) => [p.suffix, names[p.suffix] ?? ""]),
    );
    const s = await run("Saving the place names…", () =>
      api.saveSetupPlaces(all),
    );
    if (s) {
      setSetup(s);
      setPlaces(null);
    }
  };

  // Back on the start page with a workbook already chosen: check it straight away.
  useEffect(() => {
    if (initial.workbook && !adding && !started.current) {
      started.current = true;
      check();
    }
  }, [initial.workbook, adding, check]);

  // Back to a workbook already open in this session: straight in when it was checked before.
  const switchTo = async (name: string) => {
    const s = await run(`Switching to ${name}…`, () => api.setupSwitch(name));
    if (!s) return;
    if (s.ready) onDone(s);
    else chosen(s);
  };

  const closeBook = async (name: string) => {
    const s = await run(`Closing ${name}…`, () => api.setupClose(name));
    if (s) setSetup(s);
  };

  const setActivities = async (on: boolean) => {
    const s = await run("Saving…", () => api.setupOptions(on));
    if (!s) return;
    setSetup(s);
    if (step === "ready") toReadiness();
    else if (step === "check") check();
  };

  const chosen = (s: SetupState | undefined) => {
    if (!s) return;
    setSetup(s);
    setReport(null);
    check();
  };

  const saveUser = (name: string) => {
    setUser(name);
    if (name.trim()) store.set("labour.user", name.trim());
  };

  const toReadiness = async () => {
    setStep("ready");
    const r = await run("Checking the automation…", api.setupReadiness);
    if (r) setReady(r);
  };

  const start = async () => {
    const s = await run("Opening the entry screen…", () =>
      api.setupReady(true),
    );
    if (!s) return;
    if (ready?.next_sheet) store.set("labour.sheet", ready.next_sheet);
    onDone(s);
  };

  // A warning on the Ready list: back to the card that fixes it (the report is kept, nothing is
  // read again), or the month question.
  const goFix = (id: string) => {
    if (id === "month") {
      setMonthOpen(true);
      setStep("check");
      return;
    }
    setStep("check");
    const target = { codes: "fix-codes", headers: "fix-sheets", formulas: "fix-excel" }[id];
    if (target) setTimeout(() => document.getElementById(target)?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  };

  return (
    <main className="start">
      <header className="start-head">
        <h1>Pattern-Based Labour Entry Assistant</h1>
        <ol className="steps">
          {(["choose", "check", "ready"] as Step[]).map((s, n) => (
            <li key={s} className={s === step ? "active" : ""}>
              {n + 1}.{" "}
              {s === "choose"
                ? "Choose the workbook"
                : s === "check"
                  ? "Check and fix"
                  : "Ready"}
            </li>
          ))}
        </ol>
      </header>

      {setup.workbook && step !== "choose" && (
        <p className="chosen">
          <b>{setup.workbook}</b> · {monthLabel(setup.month)} ·{" "}
          {setup.mode === "live"
            ? "writes into the workbook open in Excel"
            : "practice copy (Excel is not changed)"}{" "}
          <button
            className="link"
            onClick={() => setStep("choose")}
            disabled={!!busy}
          >
            Change
          </button>
          {setup.month_confirmed && (
            <>
              {" · "}
              <button
                className="link small"
                onClick={() => setMonthOpen(true)}
                disabled={!!busy}
              >
                Change month
              </button>
            </>
          )}
          {setup.month_note && (
            <span className="warn-text block">{setup.month_note}</span>
          )}
          <label className="check block activity-toggle">
            <input
              type="checkbox"
              checked={setup.check_activities}
              disabled={!!busy}
              onChange={(e) => setActivities(e.target.checked)}
            />{" "}
            Check activity codes and hours{" "}
            <span className="muted small">
              {setup.check_activities
                ? "(untick for a workbook kept without activity codes: all hours then go to ZIDLE)"
                : "(off for this workbook: no activity boxes, each worker's hours go to ZIDLE)"}
            </span>
          </label>
          {setup.check_activities && (
            <button
              className="link small"
              onClick={editPlaces}
              disabled={!!busy}
            >
              Place names
            </button>
          )}
        </p>
      )}

      {error && (
        <div className="banner BLOCK">
          <p>{error}</p>
          {step === "check" && (
            <div className="actions">
              <button onClick={() => check()}>Check again</button>
              {lowMemory && (
                <button className="link" onClick={() => check(true)} title="Excel may close with every workbook in it if memory runs out">
                  Open it anyway
                </button>
              )}
            </div>
          )}
        </div>
      )}
      {setup.excel_note && step === "choose" && !busy && (
        <div className="banner WARN">
          <p>{setup.excel_note}</p>
          <div className="actions">
            <button
              onClick={() =>
                run("Asking Excel again…", api.setup).then(
                  (s) => s && setSetup(s),
                )
              }
            >
              Check again
            </button>
          </div>
        </div>
      )}
      {busy && (
        <div className="busy">
          <p>{busy}</p>
          {reading && reading.total ? (
            <div className="read-progress" role="status">
              <div className="tc-bar">
                <span
                  style={{
                    width: `${Math.round(((reading.done ?? 0) / reading.total) * 100)}%`,
                  }}
                />
              </div>
              <small className="muted">
                Reading from Excel: {reading.step} ({reading.done} of{" "}
                {reading.total}). On a slow PC this can take a few minutes; keep
                Excel open and don't click in it meanwhile.
              </small>
            </div>
          ) : null}
        </div>
      )}

      {step === "choose" && (
        <ChooseStep
          setup={setup}
          onSwitch={switchTo}
          onClose={closeBook}
          onCancel={onCancel}
          practice={practice}
          setPractice={setPractice}
          user={user}
          setUser={saveUser}
          busy={!!busy}
          onFile={(f) =>
            run(`Reading ${f.name}…`, () => api.setupUpload(f, practice)).then(
              chosen,
            )
          }
          onBrowse={() =>
            run(
              "Waiting for the file dialog (it may open behind this window)…",
              () => api.setupBrowse(practice),
            ).then((r) => r && !r.cancelled && chosen(r.state))
          }
          onOpen={(name) =>
            run(`Connecting to ${name}…`, () => api.setupOpen(name)).then(
              chosen,
            )
          }
        />
      )}

      {step === "check" &&
        setup.workbook &&
        !busy &&
        (!setup.month_confirmed || monthOpen) && (
          <MonthCard
            setup={setup}
            onCancel={
              setup.month_confirmed ? () => setMonthOpen(false) : undefined
            }
            onSave={async (month) => {
              const s = await run("Saving the month…", () =>
                api.setupMonth(month),
              );
              if (s) {
                setSetup(s);
                setMonthOpen(false);
                check(); // the sheets against this month: dates, Saturdays, Sundays, holidays
              }
            }}
          />
        )}

      {places &&
        step !== "choose" &&
        !busy &&
        setup.check_activities &&
        setup.month_confirmed && (
          <PlacesCard
            view={places}
            busy={!!busy}
            onSave={savePlaces}
            onLater={() => setPlaces(null)}
          />
        )}

      {step === "check" &&
        report &&
        !busy &&
        setup.month_confirmed &&
        !monthOpen && (
          <CheckStep
            setup={setup}
            report={report}
            user={user}
            setUser={saveUser}
            run={run}
            onChanged={() => check()}
            onSetup={setSetup}
            onContinue={toReadiness}
          />
        )}

      {step === "ready" && ready && !busy && (
        <section className="card">
          <h2>{ready.ready ? "Ready to enter data" : "Not ready yet"}</h2>
          <ul className="checks">
            {ready.checks.map((c) => {
              const fix = c.status !== "ok" ? QUICK_FIX[c.id] : undefined;
              return (
                <li key={c.id} className={c.status}>
                  <span className="icon">{ICON[c.status]}</span>
                  <div className="check-text">
                    <b>{c.title}</b>
                    <div className="muted">{c.detail}</div>
                  </div>
                  {fix && (
                    <button className="small quick-fix" onClick={() => goFix(c.id)}>
                      {fix}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {ready.ready ? (
            <div className="go">
              <p>
                Everything the tool needs is in place.
                {ready.next_sheet && (
                  <>
                    {" "}
                    Entry starts at <b>sheet {ready.next_sheet}</b>.
                  </>
                )}
              </p>
              <button className="primary big" onClick={start} autoFocus>
                Start entering data
              </button>
            </div>
          ) : (
            <div className="actions">
              <button onClick={() => check()}>Back to the fixes</button>
              <button onClick={start}>Start anyway</button>
            </div>
          )}
        </section>
      )}
    </main>
  );
}

// --- step 1 ------------------------------------------------------------------------------------

interface ChooseProps {
  setup: SetupState;
  practice: boolean;
  setPractice: (v: boolean) => void;
  user: string;
  setUser: (v: string) => void;
  busy: boolean;
  onFile: (f: File) => void;
  onBrowse: () => void;
  onOpen: (name: string) => void;
  onSwitch: (name: string) => void;
  onClose: (name: string) => void;
  onCancel?: () => void;
}

function ChooseStep(props: ChooseProps) {
  const {
    setup,
    practice,
    setPractice,
    user,
    setUser,
    busy,
    onFile,
    onBrowse,
    onOpen,
    onSwitch,
    onClose,
    onCancel,
  } = props;
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const live = setup.live_available && !practice;
  const nameMissing = !user.trim();

  const browse = () => {
    if (setup.browse_available) onBrowse();
    else input.current?.click();
  };

  return (
    <section className="card">
      {setup.books.length > 0 && (
        <div className="open-books">
          <h3>Open in this tool</h3>
          <ul>
            {setup.books.map((b) => (
              <li key={b.name}>
                <button
                  className="link"
                  disabled={busy}
                  onClick={() => onSwitch(b.name)}
                >
                  {b.name}
                </button>{" "}
                <span className="muted small">
                  {monthLabel(b.month)} ·{" "}
                  {b.mode === "live" ? "Excel" : "practice copy"}
                  {!b.check_activities && " · no activity codes"}
                  {b.ready ? "" : " · not checked yet"}
                </span>{" "}
                <button
                  className="link muted small"
                  disabled={busy}
                  onClick={() => onClose(b.name)}
                  title="Take it off this list (the file is not changed)"
                >
                  Close
                </button>
              </li>
            ))}
          </ul>
          <p className="muted small">
            Click one to work on it, or choose another workbook below to open it
            as well.
            {onCancel && (
              <>
                {" "}
                <button className="link" onClick={onCancel}>
                  Back to the entry screen
                </button>
              </>
            )}
          </p>
        </div>
      )}
      <div className="field name-field">
        <label htmlFor="start-user">Your name (kept with every change)</label>
        <input
          id="start-user"
          value={user}
          onChange={(e) => setUser(e.target.value)}
          placeholder="e.g. Site clerk"
          autoFocus={nameMissing}
        />
      </div>

      {live && setup.open_workbooks.length > 0 && (
        <div className="detected" role="group" aria-label="Open in Excel now">
          <div className="detected-head">
            <span className="detected-dot" aria-hidden /> Detected in Excel
          </div>
          {setup.open_workbooks.map((name, n) => (
            <div key={name} className="detected-book">
              <FileIcon />
              <span className="detected-name">{name}</span>
              <button className={n === 0 ? "primary" : ""} onClick={() => onOpen(name)} disabled={busy || nameMissing} aria-label={`Use ${name}`}>
                Use this workbook
              </button>
            </div>
          ))}
          <p className="detected-note">Entries go straight into this open workbook.</p>
        </div>
      )}
      {live && setup.open_workbooks.length > 0 && <div className="or-line">or open another workbook</div>}

      <div
        className={`drop${over ? " over" : ""}${busy || nameMissing ? " disabled" : ""}`}
        role="button"
        tabIndex={busy || nameMissing ? -1 : 0}
        aria-label="Choose the workbook file"
        onClick={(e) => {
          if (!busy && !nameMissing && !(e.target as HTMLElement).closest("button")) browse();
        }}
        onKeyDown={(e) => {
          if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget && !busy && !nameMissing) {
            e.preventDefault();
            browse();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          const f = e.dataTransfer.files[0];
          if (f && !busy && !nameMissing) onFile(f);
        }}
      >
        <FileIcon big />
        <p className="drop-title">Drop the labour entry workbook (.xlsb) here</p>
        <p className="muted">or click to choose it</p>
        <button
          className={live && setup.open_workbooks.length > 0 ? "" : "primary"}
          onClick={browse}
          disabled={busy || nameMissing}
        >
          Browse…
        </button>
        <input
          ref={input}
          type="file"
          accept=".xlsb"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) onFile(f);
          }}
        />
        {nameMissing && (
          <p className="warn-text small">Type your name first.</p>
        )}
      </div>

      <label className="check practice">
        <input
          type="checkbox"
          checked={practice}
          disabled={!setup.live_available || busy}
          onChange={(e) => setPractice(e.target.checked)}
        />{" "}
        Practice mode: work on a copy in memory, Excel and the file are not
        changed
      </label>
      <p className="helper">
        {!setup.live_available
          ? "Excel can't be used from this computer, so the tool runs in practice mode."
          : live
            ? setup.browse_available
              ? "Browse… opens the workbook in Excel if it isn't open yet. A dropped file must already be open in Excel: entries go into the open workbook."
              : "A dropped file must already be open in Excel: entries go into the open workbook."
            : "Nothing you enter is saved anywhere. Use it to try the tool."}
      </p>
    </section>
  );
}

// --- step 2 ------------------------------------------------------------------------------------

interface CheckProps {
  setup: SetupState;
  report: HealthReport;
  user: string;
  setUser: (v: string) => void;
  run: <T>(label: string, fn: () => Promise<T>) => Promise<T | undefined>;
  onChanged: () => void;
  onSetup: (s: SetupState) => void;
  onContinue: () => void;
}

function CheckStep({
  setup,
  report,
  user,
  setUser,
  run,
  onChanged,
  onSetup,
  onContinue,
}: CheckProps) {
  const issues = report.issues;
  const header = issues.filter((i) => HEADER.includes(i.rule));
  const codes = issues.filter((i) => CODES.includes(i.rule));
  const rest = issues.filter(
    (i) => !HEADER.includes(i.rule) && !CODES.includes(i.rule),
  );
  const other = rest.filter((i) => i.severity === "BLOCK");
  const warns = rest.filter((i) => i.severity === "WARN");
  const info = rest.filter((i) => i.severity === "INFO");
  const errors = issues.filter((i) => i.severity === "BLOCK").length;
  const warnings = issues.filter((i) => i.severity === "WARN").length;
  const s = report.stats;
  const needName = !user.trim();

  const bySheet = useMemo(() => {
    const m = new Map<string, PlainIssue[]>();
    for (const i of header)
      m.set(i.sheet ?? "", [...(m.get(i.sheet ?? "") ?? []), i]);
    return [...m.entries()].sort((a, b) => Number(a[0]) - Number(b[0]));
  }, [header]);

  const fixSheets = async (sheets: [string, PlainIssue[]][]) => {
    const done = await run(
      `Fixing ${sheets.length === 1 ? `sheet ${sheets[0][0]}` : `${sheets.length} sheets`}…`,
      async () => {
        for (const [sheet, list] of sheets) {
          const res = await api.headerFix(
            sheet,
            [...new Set(list.map((i) => FIELD[i.rule]))],
            user.trim(),
          );
          if (res.status === "failed" || res.status === "rejected")
            throw new Error(`Sheet ${sheet}: ${res.error ?? res.status}`);
        }
        return true;
      },
    );
    if (done) onChanged();
  };

  const setHolidays = async (dates: string[]) => {
    const st = await run("Saving the holidays…", () =>
      api.setupHolidays(dates),
    );
    if (st) {
      onSetup(st);
      onChanged();
    }
  };

  const inMonth = setup.holidays.filter((d) => d.startsWith(report.month));

  return (
    <>
      <section className="card">
        <h2>
          {errors === 0 && warnings === 0
            ? "No problems found"
            : `${errors} mistake${errors === 1 ? "" : "s"} to correct, ${warnings} thing${warnings === 1 ? "" : "s"} worth checking`}
        </h2>
        <p className="muted">
          {s.workers} workers in Labour Detail; {s.entries} worker-days entered
          on {s.sheets_with_entries} sheets.
        </p>
        <div className="holidays">
          <span>Holidays this month:</span>
          {inMonth.length === 0 && <span className="muted">none set</span>}
          {inMonth.map((d) => (
            <span key={d} className="chip static">
              {d}{" "}
              <button
                className="link"
                title="Remove"
                onClick={() =>
                  setHolidays(setup.holidays.filter((x) => x !== d))
                }
              >
                ×
              </button>
            </span>
          ))}
          <input
            type="date"
            aria-label="Add a holiday"
            min={`${report.month}-01`}
            max={`${report.month}-31`}
            onChange={(e) =>
              e.target.value && setHolidays([...setup.holidays, e.target.value])
            }
          />
        </div>
      </section>

      {needName && (header.length > 0 || codes.length > 0) && (
        <section className="card">
          <div className="field name-field">
            <label htmlFor="check-user">Your name (needed to make fixes)</label>
            <input
              id="check-user"
              value={user}
              onChange={(e) => setUser(e.target.value)}
            />
          </div>
        </section>
      )}

      {bySheet.length > 0 && (
        <section className="card sev-block" id="fix-sheets">
          <div className="section-head">
            <h2>Sheet dates and day types: the tool can fix these</h2>
            <button
              className="primary"
              disabled={needName}
              onClick={() => fixSheets(bySheet)}
            >
              Fix all {bySheet.length} sheet{bySheet.length === 1 ? "" : "s"}
            </button>
          </div>
          <p className="muted small">
            A wrong date or day type makes overtime come out wrong. Each fix can
            be undone.
          </p>
          <ul className="fix-list">
            {bySheet.map(([sheet, list]) => {
              const date = sheetDate(report.month, sheet);
              const h02 = list.find((i) => i.rule === "H02");
              const markedHoliday =
                !!h02 && h02.message.includes("marked Holiday");
              const maybeHoliday =
                !!h02 && date && (date.getDay() !== 0 || markedHoliday);
              return (
                <li key={sheet}>
                  <div>
                    <b>Sheet {sheet}</b>
                    {list.map((i) => (
                      <div key={i.rule} className={`issue ${i.severity}`}>
                        <b>{i.plain.title}.</b> {i.plain.what}
                      </div>
                    ))}
                  </div>
                  <div className="row-actions">
                    <button
                      disabled={needName}
                      onClick={() => fixSheets([[sheet, list]])}
                    >
                      Fix
                    </button>
                    {maybeHoliday &&
                      date &&
                      !setup.holidays.includes(iso(date)) && (
                        <button
                          title="Mark this date as a holiday instead"
                          onClick={() =>
                            setHolidays([...setup.holidays, iso(date)])
                          }
                        >
                          {markedHoliday ? "Keep as holiday" : "It's a holiday"}
                        </button>
                      )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {codes.length > 0 && (
        <CodeFixer
          setup={setup}
          codeIssues={codes}
          user={user}
          run={run}
          onSetup={onSetup}
          onChanged={onChanged}
        />
      )}

      {other.length > 0 && <ExcelIssues issues={other} mode={setup.mode} />}

      {warns.length > 0 && (
        <details className="card sev-warn">
          <summary>
            <span className="sev-badge WARN">Check</span>
            {warns.length} thing{warns.length === 1 ? "" : "s"} worth checking
            on days already entered (not required): click to see
          </summary>
          <IssueGroups issues={warns} />
        </details>
      )}

      {info.length > 0 && (
        <details className="card sev-info">
          <summary>
            <span className="sev-badge INFO">Note</span>
            {info.length} small note{info.length === 1 ? "" : "s"} (nothing to
            do): click to see
          </summary>
          <IssueGroups issues={info} />
        </details>
      )}

      <div className="actions footer sticky-actions">
        <span className="sticky-summary">
          {other.length || header.length ? (
            <span className="sev-badge BLOCK">{other.length + header.length} to correct</span>
          ) : (
            <span className="sev-badge OK">No mistakes</span>
          )}
          {warns.length > 0 && <span className="muted small"> · {warns.length} worth checking</span>}
        </span>
        <button onClick={onChanged}>Check again</button>
        <button className="primary" onClick={onContinue}>
          {other.length || header.length ? "Continue anyway" : "Continue"}
        </button>
      </div>
    </>
  );
}

function ExcelIssues({
  issues,
  mode,
}: {
  issues: PlainIssue[];
  mode: SetupState["mode"];
}) {
  return (
    <section className="card sev-block" id="fix-excel">
      <h2>
        <span className="sev-badge BLOCK">Error</span> Mistakes to correct in Excel
      </h2>
      <p className="muted small">
        {mode === "live"
          ? "Correct them in the open workbook, then press Check again. They are on days already entered, so you can also go on and enter new days first."
          : "This is a practice copy: correct them in Excel, save, and drop the file here again. You can also go on and try the tool."}
      </p>
      <IssueGroups issues={issues} />
    </section>
  );
}

/** "Labour Detail sheet, row 62, ID number column (cell D62), worker INB-59" -> one pill each,
 * so the place reads at a glance and the problem gets its own line. */
function wherePills(where: string): string[] {
  const parts = where.split(/,\s*(?![^()]*\))/).map((p) => p.trim()).filter(Boolean);
  return parts.length ? parts : [where];
}

function IssueGroups({ issues }: { issues: PlainIssue[] }) {
  const groups = useMemo(() => {
    const m = new Map<string, PlainIssue[]>();
    for (const i of issues)
      m.set(i.plain.title, [...(m.get(i.plain.title) ?? []), i]);
    return [...m.entries()];
  }, [issues]);
  return (
    <div className="groups">
      {groups.map(([title, list]) => (
        <IssueGroup key={title} title={title} list={list} />
      ))}
    </div>
  );
}

function IssueGroup({ title, list }: { title: string; list: PlainIssue[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? list : list.slice(0, 5);
  const sameFix = list.every((i) => i.plain.fix === list[0].plain.fix);
  return (
    <div className="group">
      <h3 className="group-title">
        {title}{" "}
        <span className="muted">
          ({list.length === 1 ? "1 place" : `${list.length} places`})
        </span>
      </h3>
      {sameFix && <p className="todo">What to do: {list[0].plain.fix}</p>}
      <ul className="issues plain">
        {shown.map((i, n) => (
          <li key={n} className={`issue ${i.severity}`}>
            <div className="where" aria-label={i.plain.where}>
              {wherePills(i.plain.where).map((p, k) => (
                <span key={k} className="loc-pill">
                  {p}
                </span>
              ))}
            </div>
            <div className="what">{i.plain.what}</div>
            {!sameFix && <div className="todo">What to do: {i.plain.fix}</div>}
          </li>
        ))}
      </ul>
      {list.length > shown.length && (
        <button className="link" onClick={() => setAll(true)}>
          Show all {list.length}
        </button>
      )}
    </div>
  );
}
// --- employee codes from the registration files --------------------------------------------------

interface CodeProps {
  setup: SetupState;
  codeIssues: Issue[];
  user: string;
  run: CheckProps["run"];
  onSetup: (s: SetupState) => void;
  onChanged: () => void;
}

function CodeFixer({
  setup,
  codeIssues,
  user,
  run,
  onSetup,
  onChanged,
}: CodeProps) {
  const [proposals, setProposals] = useState<CodeProposal[] | null>(null);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const workers = new Set(
    codeIssues.filter((i) => i.rule === "M02").map((i) => i.calling_name),
  ).size;
  const files = setup.registration_files;

  const load = useCallback(() => {
    if (!files.length) return;
    api
      .codes()
      .then((c) => setProposals(c.proposals))
      .catch(() => setProposals([]));
  }, [files.length]);

  useEffect(() => {
    load();
  }, [load]);

  const add = async (list: FileList | null) => {
    if (!list?.length) return;
    let last: SetupState | undefined;
    for (const f of Array.from(list))
      last =
        (await run(`Reading ${f.name}…`, () => api.setupRegistration(f))) ??
        last;
    if (last) onSetup(last);
  };

  const ready = (proposals ?? []).filter((p) => p.selectable && p.proposed);
  const write = async () => {
    const lines = ready.map((p) => `${p.calling_name}: ${p.proposed}`);
    if (
      !window.confirm(
        `Write ${ready.length} employee code(s) into Labour Detail column G?\n\n${lines.join("\n")}\n\nA backup is made first; the batch can be undone.`,
      )
    )
      return;
    const res = await run("Writing the codes…", () =>
      api.writeCodes(
        ready.map((p) => ({
          row: p.row,
          calling_name: p.calling_name,
          code: p.proposed!,
        })),
        user.trim(),
      ),
    );
    if (res && res.status !== "written")
      window.alert(res.error ?? res.problems.join("\n"));
    if (res) onChanged();
  };

  return (
    <section className="card" id="fix-codes">
      <h2>Employee codes</h2>
      <p>
        {workers > 0
          ? `${workers} worker${workers === 1 ? "" : "s"} ha${workers === 1 ? "s" : "ve"} no valid employee code`
          : "Some upload lines have no employee code"}
        : their hours can be entered, but their lines in the payroll upload stay
        blank. The tool can find the codes in the registration files.
      </p>
      <div
        className={`drop small-drop${over ? " over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          add(e.dataTransfer.files);
        }}
      >
        Drop registration files (.xlsx) here, or{" "}
        <button className="link" onClick={() => input.current?.click()}>
          browse
        </button>
        <input
          ref={input}
          type="file"
          accept=".xlsx,.xlsm"
          multiple
          hidden
          onChange={(e) =>
            add(e.target.files).then(() => (e.target.value = ""))
          }
        />
        {files.length > 0 && (
          <div className="muted small">
            Using: {files.map((f) => f.split(/[\\/]/).pop()).join(", ")}
          </div>
        )}
      </div>
      {proposals && (
        <>
          {ready.length > 0 ? (
            <>
              <ul className="code-list">
                {ready.map((p) => (
                  <li key={p.row}>
                    <b>{p.calling_name}</b> → {p.proposed}{" "}
                    <span className="muted small">
                      (
                      {p.source === "registration"
                        ? p.found_in
                        : "same person's other line"}
                      )
                    </span>
                  </li>
                ))}
              </ul>
              <button
                className="primary"
                disabled={!user.trim()}
                onClick={write}
              >
                Write {ready.length} code{ready.length === 1 ? "" : "s"}
              </button>
            </>
          ) : (
            <p className="muted">No codes found for them in these files.</p>
          )}
          {proposals.length > ready.length && (
            <p className="muted small">
              {proposals.length - ready.length} need a look by hand: see the
              Codes &amp; registration tab after you start.
            </p>
          )}
        </>
      )}
    </section>
  );
}

const SOURCE: Record<string, string> = {
  "file name": "from the file name",
  "sheet dates": "from the dates on most of its sheets",
  you: "as you set it",
};

/** Which month the workbook is for: asked once for a new workbook (the guess filled in),
 * changeable at any time. The sheets are then checked against it. */
function MonthCard({
  setup,
  onSave,
  onCancel,
}: {
  setup: SetupState;
  onSave: (month: string) => void;
  onCancel?: () => void;
}) {
  const today = new Date();
  const [month, setMonth] = useState(
    setup.month ??
      `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`,
  );
  const changing = setup.month_confirmed;
  return (
    <section className="card month-card">
      <h2>
        {changing
          ? "Change the month of this workbook"
          : "Which month is this workbook for?"}
      </h2>
      <p className="muted small">
        {changing
          ? "The sheets are then checked against the new month, and the tool offers to set every sheet's date and day type."
          : "The dates, Saturdays, Sundays and holidays of every day sheet are checked against this month, and the tool offers to set them. You are asked once for each workbook."}
      </p>
      {!changing && (
        <p className="small">
          {setup.month ? (
            <>
              Suggested: <b>{monthText(setup.month)}</b>{" "}
              {setup.month_source ? (SOURCE[setup.month_source] ?? "") : ""}.
            </>
          ) : (
            <span className="warn-text">
              The month could not be told from the file name or the sheets:
              choose it.
            </span>
          )}
          {setup.month_note && (
            <span className="warn-text block">{setup.month_note}</span>
          )}
        </p>
      )}
      <div className="actions">
        <label className="month-pick">
          Month{" "}
          <input
            type="month"
            aria-label="Month of this workbook"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
          />
        </label>
        <button
          className="primary"
          disabled={!/^\d{4}-\d{2}$/.test(month)}
          onClick={() => onSave(month)}
        >
          {changing ? `Use ${monthText(month)}` : `Yes, ${monthText(month)}`}
        </button>
        {onCancel && (
          <button className="link" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </section>
  );
}

function monthText(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return y && m
    ? new Date(y, m - 1, 1).toLocaleDateString(undefined, {
        month: "long",
        year: "numeric",
      })
    : month;
}

/** A spreadsheet file, for the workbook choices. */
function FileIcon({ big = false }: { big?: boolean }) {
  const size = big ? 40 : 22;
  return (
    <svg className={`file-icon${big ? " big" : ""}`} width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M6 2h8l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M14 2v5h5" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M8 12h8M8 15.5h8M8 19h5M11 12v7" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

/** Ready list: the warnings that have a fix on the Check and fix step. */
const QUICK_FIX: Record<string, string> = {
  codes: "Fix codes",
  headers: "Fix sheets",
  formulas: "See them",
  month: "Set the month",
};

