// Print time cards for every workbook open in the tool in one run: for each workbook, its card
// sheet (and the calling name cell found on it) and everyone who worked this month in it; one
// workbook after the other, each card from its own workbook. Pause, stop and continue work across
// them (the run on the server). A card whose EPF No. is not looked up is pointed out first.
import { useState } from "react";
import { api, type BookCards, type Master, type PrintJob } from "../api";
import type { Month } from "../history";

const bookLabel = (w: string) => w.replace(/^Labour Entry Sheet\s+\S+\s+\d{4}\s*-\s*/i, "").replace(/\.(xlsb|xlsx|json)$/i, "");

interface Row {
  workbook: string;
  practice: boolean;
  sheets: BookCards["sheets"];
  sheet: string; // the card sheet chosen
  names: string[]; // everyone who worked this month in that workbook
  on: boolean;
  note: string | null;
  fillEpf: boolean | null; // null: the default (on when the card does not look the EPF No. up)
}

/** Calling names with an entry this month, in Labour Detail's order. */
function workedIn(master: Pick<Master, "workers">, days: Record<string, { entries: { entry: { calling_name: string | null } }[] }>): string[] {
  const seen = new Set(Object.values(days).flatMap((d) => d.entries.map((v) => v.entry.calling_name)));
  return master.workers.filter((w) => seen.has(w.calling_name)).map((w) => w.calling_name);
}

export function PrintAllBooks({ master, month, copies, user, running, onStarted }: {
  master: Master;
  month: Month;
  copies: number;
  user: string;
  running: boolean;
  onStarted: (job: PrintJob) => void;
}) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setBusy("Reading every open workbook's time cards and who worked…");
    setError(null);
    try {
      const books = await api.epfAll();
      const others = books.filter((b) => b.workbook !== master.workbook).map((b) => b.workbook);
      const combined = others.length ? await api.combined(others) : { books: [], notes: [] };
      const worked = new Map<string, string[]>([[master.workbook, workedIn(master, month)]]);
      for (const b of combined.books) worked.set(b.workbook, workedIn(b.master, b.days));
      setRows(
        books.map((b) => {
          const names = worked.get(b.workbook) ?? [];
          const usable = b.sheets.filter((s) => s.cell);
          return {
            workbook: b.workbook,
            practice: b.practice,
            sheets: usable,
            sheet: usable[0]?.sheet ?? "",
            names,
            on: usable.length > 0 && names.length > 0,
            fillEpf: null,
            note: !usable.length ? b.note ?? "No time card sheet." : !worked.has(b.workbook) ? "Could not read who worked." : null,
          };
        }),
      );
      if (combined.notes.length) setError(combined.notes.join(" "));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };
  const set = (i: number, patch: Partial<Row>) => setRows((r) => r && r.map((x, n) => (n === i ? { ...x, ...patch } : x)));
  const chosen = (rows ?? []).filter((r) => r.on && r.sheet && r.names.length);
  const total = chosen.reduce((s, r) => s + r.names.length, 0);
  const epfOf = (r: Row) => r.sheets.find((s) => s.sheet === r.sheet)?.epf ?? null;
  const fills = (r: Row) => Boolean(epfOf(r)?.cell) && (r.fillEpf ?? !epfOf(r)?.ok);
  const epfWrong = chosen.filter((r) => {
    const e = epfOf(r);
    return e && !e.ok && !fills(r);
  });

  const print = async () => {
    const lines = chosen.map((r) => `${bookLabel(r.workbook)}: ${r.names.length} from "${r.sheet}"${fills(r) ? `, EPF No. filled in (${epfOf(r)!.cell})` : ""}${r.practice ? " (practice, nothing prints)" : ""}`);
    const warn = epfWrong.length ? `\n\nThe EPF No. on ${epfWrong.map((r) => `${bookLabel(r.workbook)} · ${r.sheet}`).join(", ")} is not looked up from Labour Detail: fix it first (above) or it prints wrong.` : "";
    if (!window.confirm(`Print ${total} time card${total === 1 ? "" : "s"}${copies > 1 ? `, ${copies} copies each` : ""}, one workbook after the other?\n\n${lines.join("\n")}${warn}\n\nExcel prints with each card's print area, page setup and printer. Check them before you start.`)) return;
    setError(null);
    try {
      const parts = chosen.map((r) => ({
        workbook: r.workbook,
        sheet: r.sheet,
        cell: r.sheets.find((s) => s.sheet === r.sheet)!.cell!,
        names: r.names,
        epf_cell: fills(r) ? epfOf(r)!.cell : null,
      }));
      onStarted(await api.printAllCards(parts, copies, user));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <section className="tc-all card">
      <div className="section-head">
        <h3>Print for every open workbook</h3>
        <button className="small" disabled={!!busy || running} onClick={load}>
          {rows ? "Read again" : "Set up a run for every workbook"}
        </button>
      </div>
      <p className="muted small">
        Everyone who worked this month in each open workbook, each on that workbook's own time card, one workbook after the other.
        Pause, Stop and Continue work across them.
      </p>
      {busy && (
        <p className="muted small" role="status">
          <span className="spinner" aria-hidden /> {busy}
        </p>
      )}
      {error && <p className="error-text small">{error}</p>}
      {rows && (
        <>
          <div className="table-wrap">
            <table className="data tc-all-table">
              <thead>
                <tr>
                  <th>Print</th>
                  <th>Workbook</th>
                  <th>Time card</th>
                  <th className="num">Workers</th>
                  <th title="Fill in each worker's EPF No. from Labour Detail while printing (the cell is put back after)">EPF No.</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const epf = epfOf(r);
                  return (
                    <tr key={r.workbook} className={r.on ? "" : "muted"}>
                      <td>
                        <input
                          type="checkbox"
                          aria-label={`Print ${bookLabel(r.workbook)}`}
                          checked={r.on}
                          disabled={!r.sheets.length || !r.names.length || running}
                          onChange={(e) => set(i, { on: e.target.checked })}
                        />
                      </td>
                      <td>
                        {bookLabel(r.workbook)}
                        {r.practice && <span className="muted small"> · practice</span>}
                      </td>
                      <td>
                        {r.sheets.length ? (
                          <select aria-label={`Time card of ${bookLabel(r.workbook)}`} value={r.sheet} disabled={running} onChange={(e) => set(i, { sheet: e.target.value })}>
                            {r.sheets.map((s) => (
                              <option key={s.sheet}>{s.sheet}</option>
                            ))}
                          </select>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td className="num">{r.names.length}</td>
                      <td>
                        {epf?.cell ? (
                          <label className="check small">
                            <input
                              type="checkbox"
                              aria-label={`Fill in the EPF No. on ${bookLabel(r.workbook)}`}
                              checked={fills(r)}
                              disabled={running}
                              onChange={(e) => set(i, { fillEpf: e.target.checked })}
                            />{" "}
                            fill in ({epf.cell})
                          </label>
                        ) : (
                          <span className="muted small">—</span>
                        )}
                      </td>
                      <td className="small">
                        {r.note ? (
                          <span className="muted">{r.note}</span>
                        ) : epf && !epf.ok && !fills(r) ? (
                          <span className="warn-text">⚠ EPF No. not from Labour Detail: fill it in, or fix the card above</span>
                        ) : epf && !epf.ok ? (
                          <span className="muted">The tool types each EPF No. in</span>
                        ) : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <button className="primary" disabled={!total || running} onClick={print}>
              <span aria-hidden="true">🖨 </span>
              Print {total} time card{total === 1 ? "" : "s"} from {chosen.length} workbook{chosen.length === 1 ? "" : "s"}
              {copies > 1 ? ` (${total * copies} pages)` : ""}
            </button>
            {epfWrong.length > 0 && <span className="warn-text small">{epfWrong.length} card{epfWrong.length === 1 ? "" : "s"} would print a wrong EPF No.</span>}
          </div>
        </>
      )}
    </section>
  );
}
