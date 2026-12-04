// The EPF No. on the time cards of every workbook open in the tool: checked card by card (does
// it look the EPF number up in Labour Detail?), and every card that does not fixed in one go, each
// in its own workbook (one cell of each card), with Undo all. Cards already right are not touched.
import { useState } from "react";
import { api, type BookCards, type EpfAllResult } from "../api";

type Done = EpfAllResult & { cell: string }; // the card's calling name cell, for Undo

const bookLabel = (w: string) => w.replace(/^Labour Entry Sheet\s+\S+\s+\d{4}\s*-\s*/i, "").replace(/\.(xlsb|xlsx|json)$/i, "");

export function EpfAllBooks({ running, onChanged }: { running: boolean; onChanged: () => void }) {
  const [books, setBooks] = useState<BookCards[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Done[] | null>(null); // the last fix, for "Undo all"
  const [undone, setUndone] = useState(false);

  const check = async () => {
    setBusy("Reading the time cards of every open workbook…");
    setError(null);
    try {
      setBooks(await api.epfAll());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };
  const todo = (books ?? []).flatMap((b) =>
    b.sheets.filter((s) => s.epf && !s.epf.ok && s.epf.fix && s.cell).map((s) => ({ workbook: b.workbook, sheet: s.sheet, cell: s.cell! })),
  );
  const fixAll = async () => {
    if (!window.confirm(`Put the EPF lookup into ${todo.length} time card${todo.length === 1 ? "" : "s"}?\n\n${todo.map((t) => `${bookLabel(t.workbook)} · ${t.sheet}`).join("\n")}\n\nOne cell of each card; nothing else is changed. Undo all puts them back.`)) return;
    setBusy(`Fixing ${todo.length} card${todo.length === 1 ? "" : "s"}…`);
    setError(null);
    setUndone(false);
    try {
      const res = await api.epfFixAll(todo);
      setDone(res.map((r, i) => ({ ...r, cell: todo[i].cell })));
      setBooks(await api.epfAll());
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };
  const undoAll = async () => {
    const back = (done ?? []).filter((r) => r.fixed).map((r) => ({ workbook: r.workbook, sheet: r.sheet, cell: r.cell, undo: r.fixed! }));
    if (!back.length) return;
    setBusy("Putting them back…");
    setError(null);
    try {
      const res = await api.epfFixAll(back);
      const failed = res.filter((r) => r.error);
      if (failed.length) setError(failed.map((r) => `${bookLabel(r.workbook)} · ${r.sheet}: ${r.error}`).join(" "));
      setUndone(true);
      setDone(null);
      setBooks(await api.epfAll());
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const fixed = (done ?? []).filter((r) => r.fixed);
  const failed = (done ?? []).filter((r) => r.error);
  return (
    <section className="tc-epf-all card">
      <div className="section-head">
        <h3>EPF No. on the time cards of every open workbook</h3>
        <button className="small" disabled={!!busy || running} onClick={check}>
          {books ? "Check again" : "Check every open workbook"}
        </button>
      </div>
      <p className="muted small">
        Each card's EPF No. should be looked up from Labour Detail's EPF No column. A card that is not (it shows the calling name, or
        nothing) can be fixed here for every workbook at once: one cell of each card, nothing else.
      </p>
      {busy && (
        <p className="muted small" role="status">
          <span className="spinner" aria-hidden /> {busy}
        </p>
      )}
      {error && <p className="error-text small">{error}</p>}
      {books && (
        <div className="table-wrap">
          <table className="data tc-epf-table">
            <thead>
              <tr>
                <th>Workbook</th>
                <th>Time card</th>
                <th>EPF No. cell</th>
                <th>Now</th>
              </tr>
            </thead>
            <tbody>
              {books.flatMap((b) =>
                b.note || !b.sheets.length
                  ? [
                      <tr key={b.workbook} className="muted">
                        <td>{bookLabel(b.workbook)}</td>
                        <td colSpan={3}>{b.note ?? "No time card sheet."}</td>
                      </tr>,
                    ]
                  : b.sheets.map((s) => (
                      <tr key={`${b.workbook}|${s.sheet}`}>
                        <td>{bookLabel(b.workbook)}</td>
                        <td>{s.sheet}</td>
                        <td>{s.epf?.cell ?? "—"}</td>
                        <td>
                          {!s.epf ? (
                            <span className="muted">No "EPF No." on this card</span>
                          ) : s.epf.ok ? (
                            <span className="ok-text">✓ From Labour Detail</span>
                          ) : (
                            <span className="warn-text">
                              ⚠ {s.epf.now ? <>holds <code>{s.epf.now}</code></> : "empty"}
                              {!s.epf.fix && " (fix it in Excel)"}
                            </span>
                          )}
                        </td>
                      </tr>
                    )),
              )}
            </tbody>
          </table>
        </div>
      )}
      {books && (
        <div className="actions">
          {todo.length > 0 ? (
            <button className="primary small" disabled={!!busy || running} onClick={fixAll}>
              Fix {todo.length} card{todo.length === 1 ? "" : "s"}
            </button>
          ) : (
            <span className="ok-text small">✓ Every card checked looks the EPF number up.</span>
          )}
          {fixed.length > 0 && (
            <>
              <span className="small">
                Fixed {fixed.length} card{fixed.length === 1 ? "" : "s"}
                {failed.length ? `; ${failed.length} not: ${failed.map((r) => `${bookLabel(r.workbook)} · ${r.sheet} (${r.error})`).join(", ")}` : ""}. Save
                the workbooks (auto-save does it within two minutes).
              </span>
              <button className="link small" disabled={!!busy || running} onClick={undoAll}>
                Undo all
              </button>
            </>
          )}
          {undone && <span className="small muted">Put back as they were.</span>}
        </div>
      )}
    </section>
  );
}
