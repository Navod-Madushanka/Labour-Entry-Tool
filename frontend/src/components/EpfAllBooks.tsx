// The EPF No. on the time cards, in one step: when the Time cards page opens, every open
// workbook's cards are checked (does the EPF No. cell look the number up in Labour Detail?). Any
// that do not: one banner, one button, every one fixed (one cell of each card; cards already right
// are not touched), with Undo. Nothing to see when they are all right.
import { useEffect, useState } from "react";
import { api, type BookCards, type EpfAllResult, type EpfFixed } from "../api";

type Done = EpfAllResult & { cell: string }; // the card's calling name cell, for Undo

const bookLabel = (w: string) => w.replace(/^Labour Entry Sheet\s+\S+\s+\d{4}\s*-\s*/i, "").replace(/\.(xlsb|xlsx|json)$/i, "");

export function EpfAllBooks({ running, onChanged }: { running: boolean; onChanged: () => void }) {
  const [books, setBooks] = useState<BookCards[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Done[] | null>(null); // the last fix, for Undo

  const check = () =>
    api
      .epfAll()
      .then(setBooks)
      .catch(() => setBooks([])); // a workbook Excel won't read: no banner, printing still works
  useEffect(() => {
    void check();
  }, []);

  const todo = (books ?? []).flatMap((b) =>
    b.sheets.filter((s) => s.epf && !s.epf.ok && s.epf.fix && s.cell).map((s) => ({ workbook: b.workbook, sheet: s.sheet, cell: s.cell! })),
  );
  const run = async (items: { workbook: string; sheet: string; cell: string; undo?: EpfFixed }[], after: (r: EpfAllResult[]) => void) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.epfFixAll(items);
      const failed = res.filter((r) => r.error);
      if (failed.length) setError(failed.map((r) => `${bookLabel(r.workbook)} · ${r.sheet}: ${r.error}`).join(" "));
      else if (!res.some((r) => r.fixed) && !items.some((i) => i.undo)) setError("Excel did not change any card. Check Excel for an open message, then press Fix again.");
      after(res);
      await check();
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const fixAll = () => run(todo, (res) => setDone(res.map((r, i) => ({ ...r, cell: todo[i].cell })).filter((r) => r.fixed)));
  const undo = () =>
    done && run(done.map((r) => ({ workbook: r.workbook, sheet: r.sheet, cell: r.cell, undo: r.fixed! })), () => setDone(null));

  if (done?.length && !todo.length)
    return (
      <p className="small ok-text tc-epf-done" role="status">
        ✓ EPF No. fixed on {done.length} time card{done.length === 1 ? "" : "s"}: each now looks up Labour Detail. Auto-save saves the
        workbooks.{" "}
        <button className="link small" disabled={busy || running} onClick={undo}>
          Undo
        </button>
      </p>
    );
  if (!todo.length) return error ? <p className="error-text small">{error}</p> : null;
  const books_ = [...new Set(todo.map((t) => t.workbook))];
  return (
    <div className="banner WARN tc-epf-all" role="alert">
      <p>
        <b>
          The EPF No. on {todo.length} time card{todo.length === 1 ? "" : "s"} will not print the worker's EPF number
        </b>{" "}
        ({todo.map((t) => `${bookLabel(t.workbook)} · ${t.sheet}`).join(", ")}): {todo.length === 1 ? "it does" : "they do"} not look it up
        in Labour Detail.
      </p>
      {error && (
        <p className="error-text small" role="alert">
          <b>Not fixed:</b> {error}
        </p>
      )}
      <div className="actions">
        <button className="primary" disabled={busy || running} onClick={fixAll}>
          {busy ? (
            <>
              <span className="spinner" aria-hidden /> Fixing…
            </>
          ) : (
            `Fix ${todo.length === 1 ? "it" : `all ${todo.length}`}`
          )}
        </button>
        <span className="muted small">
          Puts the Labour Detail lookup in the EPF No. cell of {todo.length === 1 ? "that card" : "those cards"} in{" "}
          {books_.length === 1 ? bookLabel(books_[0]) : `${books_.length} workbooks`}; nothing else is changed.
        </span>
      </div>
    </div>
  );
}
