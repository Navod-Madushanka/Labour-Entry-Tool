// Before time cards print: the card as it will come out of the printer (as a PDF, with a worker's
// calling name in it) beside the printer and the page setup. What prints: the tool's copy of the
// card (app/cardcopy.py: Excel fills the card, the tool copies it into a hidden workbook of its own
// and writes the EPF No. from Labour Detail on it, External cards only unless ticked), or Excel's
// card as before. A change
// updates the preview by itself a moment later; ◀ ▶ steps through the workers. The page setup is
// the time card sheet's own (saved in the workbook, like Excel's Page Layout); the printer is used
// for this run (Excel's own is put back after). Both sides and the paper tray are the printer's own
// settings: Excel cannot set them.
import { useEffect, useRef, useState } from "react";
import { api, type CardMode, type PageSetup, type PrintSetupView } from "../api";
import { PdfView } from "./PdfView";

const PAPERS = ["A4", "A5", "A3", "Letter", "Legal"] as const;

export function PrintPreview({ sheet, cell, names, copies: copies0, onPrint, onClose }: {
  sheet: string;
  cell: string;
  names: string[];
  copies: number;
  onPrint: (printer: string | null, copies: number, mode: CardMode) => void;
  onClose: () => void;
}) {
  const [toolCopy, setToolCopy] = useState(true);
  const [setup, setSetup] = useState<PrintSetupView | null>(null);
  const [page, setPage] = useState<PageSetup | null>(null);
  const [printer, setPrinter] = useState<string | null>(null);
  const [copies, setCopies] = useState(copies0);
  const [idx, setIdx] = useState(0);
  const [pdf, setPdf] = useState<Blob | null>(null);
  const [epfNow, setEpfNow] = useState<{ cell: string; value: string } | null>(null); // on this card
  const [place, setPlace] = useState<string | null>(null); // the card measured on the page
  const [busy, setBusy] = useState<string | null>("Opening the card…");
  const [error, setError] = useState<string | null>(null);
  const [epf, setEpf] = useState<boolean | null>(null); // null: as the card (External: on)
  const [copyInfo, setCopyInfo] = useState<{ epf_cell: string | null; epf_default: boolean } | null>(null);
  const seq = useRef(0); // only the latest preview is shown
  const saved = useRef<string>(""); // the page setup Excel has now (JSON)

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e));
  const name = names[Math.min(idx, names.length - 1)];

  // the printer and page setup: the tool's copy's (kept in the tool) or Excel's card's
  useEffect(() => {
    setPage(null);
    api
      .printSetup(sheet, toolCopy)
      .then((v) => {
        setSetup(v);
        setPage(v.page);
        setPrinter(v.printer);
        saved.current = JSON.stringify(v.page);
      })
      .catch((e) => {
        fail(e);
        setBusy(null);
      });
  }, [sheet, toolCopy]);

  // the tool's copy: where its EPF No. goes; closed (without saving) when the preview closes
  useEffect(() => {
    if (!toolCopy || copyInfo) return;
    api.cardCopy(sheet).then(setCopyInfo).catch(() => undefined); // the preview says what failed
  }, [sheet, toolCopy, copyInfo]);
  useEffect(() => () => void api.closeCardCopies().catch(() => undefined), []);
  const epfOn = epf ?? copyInfo?.epf_default ?? /external/i.test(sheet);
  const mode: CardMode = { tool_copy: toolCopy, epf: toolCopy ? epfOn : null };
  const modeKey = JSON.stringify(mode);

  // a change: saved to the card's page setup, then the preview again (a moment later, so a few
  // quick changes make one preview); a worker stepped to: the preview at once
  useEffect(() => {
    if (!page || !name) return;
    const n = ++seq.current;
    const changed = JSON.stringify(page) !== saved.current;
    const t = setTimeout(
      async () => {
        setBusy(changed ? "Applying the page setup…" : "Making the preview…");
        setError(null);
        try {
          if (changed) {
            const v = await api.savePrintSetup(sheet, page, toolCopy);
            if (n !== seq.current) return;
            saved.current = JSON.stringify(page);
            setSetup(v);
            setBusy("Making the preview…");
          }
          const r = await api.printPreview(sheet, cell, name, JSON.parse(modeKey));
          if (n !== seq.current) return;
          setPdf(r.blob);
          setEpfNow(r.epf);
          setPlace(r.place);
        } catch (e) {
          if (n === seq.current) fail(e);
        } finally {
          if (n === seq.current) setBusy(null);
        }
      },
      changed ? 500 : 0,
    );
    return () => clearTimeout(t);
  }, [page, name, sheet, cell, modeKey]);

  const set = (patch: Partial<PageSetup>) => setPage((p) => (p ? { ...p, ...patch } : p));
  const total = names.length * copies;
  return (
    <div className="modal-backdrop" onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="modal wide print-preview" role="dialog" aria-label="Print preview">
        <div className="section-head">
          <h2>
            Print preview · {sheet}
            {setup?.practice && <span className="muted small"> · practice: nothing prints</span>}
          </h2>
          <button className="link" onClick={onClose}>
            Close
          </button>
        </div>
        <div className="pp-body">
          <div className="pp-paper">
            <div className="pp-steps" role="group" aria-label="Worker in the preview">
              <button className="small" aria-label="Previous worker" disabled={idx === 0} onClick={() => setIdx((i) => Math.max(0, i - 1))}>
                ◀
              </button>
              <span className="small">
                <b>{name}</b> <span className="muted">({Math.min(idx, names.length - 1) + 1} of {names.length})</span>
              </span>
              <button className="small" aria-label="Next worker" disabled={idx >= names.length - 1} onClick={() => setIdx((i) => Math.min(names.length - 1, i + 1))}>
                ▶
              </button>
              {busy && (
                <span className="muted small" role="status">
                  <span className="spinner" aria-hidden /> {busy}
                </span>
              )}
            </div>
            {pdf ? (
              <div className="pp-frame">
                <PdfView data={pdf} stale={!!busy} label={`Time card of ${name}`} />
              </div>
            ) : (
              <div className="pp-frame pp-empty muted">{error ? "No preview." : "The card appears here."}</div>
            )}
            {error && <p className="error-text small">{error}</p>}
          </div>

          {page && setup && (
            <div className="pp-settings">
              <fieldset className="pp-group">
                <legend>What prints</legend>
                <div className="seg" role="group" aria-label="What prints">
                  <button className={toolCopy ? "active" : ""} aria-pressed={toolCopy} onClick={() => setToolCopy(true)}
                    title="Excel fills the card; the tool prints its own copy of it (same look), with the EPF No.">
                    Tool's copy
                  </button>
                  <button className={!toolCopy ? "active" : ""} aria-pressed={!toolCopy} onClick={() => setToolCopy(false)}
                    title="Excel's own card, as before (no EPF No. added)">
                    Excel's card
                  </button>
                </div>
                {toolCopy && (
                  <>
                    <label className="check small">
                      <input type="checkbox" checked={epfOn} disabled={copyInfo?.epf_cell === null} onChange={(e) => setEpf(e.target.checked)} /> EPF No.
                      from Labour Detail
                      {copyInfo?.epf_cell && <span className="muted"> (in {copyInfo.epf_cell})</span>}
                    </label>
                    {copyInfo?.epf_cell === null && <span className="warn-text small">No "EPF No." label found on this card.</span>}
                    {epfOn && epfNow && !busy && (
                      epfNow.value ? (
                        <span className="ok-text small" role="status">
                          {name}: EPF No. <b>{epfNow.value}</b> written in {epfNow.cell}
                        </span>
                      ) : (
                        <span className="warn-text small" role="status">
                          {name} has no EPF No. in Labour Detail (column H): printed without it.
                        </span>
                      )
                    )}
                    {place && !busy && (
                      <span className="ok-text small" role="status" data-testid="card-place">
                        Measured on the page and put in the middle: {place}
                      </span>
                    )}
                    <span className="muted small">
                      At the start the tool makes its own card from Excel's card: the look, the exact sizes, the pictures. Then for each
                      worker: it clears its card, takes the values Excel works out, checks them against Excel's card, and prints. Before the first card it saves the card as it would print, measures
                      the space above, below, left and right of it, and moves the margins so it sits in the middle of the page. The
                      workbook is not changed and no copy is kept. If the copy looks wrong, choose Excel's card.
                    </span>
                  </>
                )}
              </fieldset>
              <label className="field">
                Printer
                <select aria-label="Printer" value={printer ?? ""} onChange={(e) => setPrinter(e.target.value || null)}>
                  {!setup.printers.length && <option value="">Excel's printer</option>}
                  {setup.printers.map((p) => (
                    <option key={p} value={p}>
                      {p}
                      {p === setup.printer ? " (Excel's now)" : ""}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Copies of each
                <input aria-label="Copies of each" type="number" min={1} max={5} value={copies}
                  onChange={(e) => setCopies(Math.min(5, Math.max(1, Number(e.target.value) || 1)))} />
              </label>
              <fieldset className="pp-group">
                <legend>Paper</legend>
                <select aria-label="Paper size" value={page.paper ?? ""} onChange={(e) => set({ paper: (e.target.value || null) as PageSetup["paper"] })}>
                  {page.paper === null && <option value="">As set in Excel</option>}
                  {PAPERS.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
                <div className="seg" role="group" aria-label="Orientation">
                  {(["portrait", "landscape"] as const).map((o) => (
                    <button key={o} className={page.orientation === o ? "active" : ""} aria-pressed={page.orientation === o} onClick={() => set({ orientation: o })}>
                      {o === "portrait" ? "Portrait" : "Landscape"}
                    </button>
                  ))}
                </div>
              </fieldset>
              <fieldset className="pp-group">
                <legend>Size on the page</legend>
                <select aria-label="Scaling" value={page.fit} onChange={(e) => set({ fit: e.target.value as PageSetup["fit"] })}>
                  <option value="page">Fit the card on one page</option>
                  <option value="width">Fit the width on one page</option>
                  <option value="none">Percentage</option>
                </select>
                {page.fit === "none" && (
                  <label className="pp-inline small">
                    <input aria-label="Percentage" type="number" min={10} max={400} value={page.zoom}
                      onChange={(e) => set({ zoom: Math.min(400, Math.max(10, Number(e.target.value) || 100)) })} />{" "}
                    %
                  </label>
                )}
              </fieldset>
              <fieldset className="pp-group">
                <legend>Margins</legend>
                <select aria-label="Margins" value={page.margins} onChange={(e) => set({ margins: e.target.value as PageSetup["margins"] })}>
                  {page.margins === "custom" && <option value="custom">As set in Excel</option>}
                  <option value="normal">Normal</option>
                  <option value="narrow">Narrow</option>
                  <option value="wide">Wide</option>
                </select>
                <label className="check small">
                  <input type="checkbox" checked={page.center_h} onChange={(e) => set({ center_h: e.target.checked })} /> Centre across the page
                </label>
                <label className="check small">
                  <input type="checkbox" checked={page.center_v} onChange={(e) => set({ center_v: e.target.checked })} /> Centre down the page
                </label>
                {toolCopy && (
                  <label className="small" title="For a printer that prints a little low (or high): moves the card up; a minus number moves it down.">
                    Move up (mm){" "}
                    <input
                      type="number"
                      min={-30}
                      max={30}
                      step={1}
                      style={{ width: "5em" }}
                      value={page.shift_up_mm ?? 0}
                      onChange={(e) => {
                        const v = Number(e.currentTarget.value);
                        if (Number.isFinite(v)) set({ shift_up_mm: Math.max(-30, Math.min(30, v)) });
                      }}
                    />
                  </label>
                )}
              </fieldset>
              <label className="check small">
                <input type="checkbox" checked={page.black_white} onChange={(e) => set({ black_white: e.target.checked })} /> Black and white
              </label>
              <p className="muted small">
                {toolCopy
                  ? "This page setup is the tool's own for this card (kept in the tool; Excel's card is not changed). "
                  : "The page setup is saved with the time card sheet (Excel prints the same). "}
                Both sides and the paper tray: set them in the printer's own settings.
              </p>
              <button className="primary big" disabled={!!busy && !pdf} onClick={() => onPrint(printer, copies, mode)}>
                🖨 Print {names.length} time card{names.length === 1 ? "" : "s"}
                {copies > 1 ? ` (${total} pages)` : ""}
              </button>
              <span className="muted small">{printer ? `to ${printer}` : "to Excel's printer"}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
