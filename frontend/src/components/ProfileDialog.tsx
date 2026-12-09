// The tool's profile (backend/app/profile.py): everything it knows outside the workbook (pushes
// and their supervisors, paper checks, lost time, settings such as supervisor names and place
// names, month history, and this page's waiting entries), in one file to take to another PC. Taken
// in there, it is merged: nothing on that PC is lost or overwritten.
import { useRef, useState } from "react";
import { api, type ProfileImport } from "../api";

/** The page's own data (labour.* in this browser), to go with the profile. */
function browserData(): Record<string, string> {
  const out: Record<string, string> = {};
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && k.startsWith("labour.")) out[k] = localStorage.getItem(k) ?? "";
    }
  } catch {
    /* private window: the server part still goes */
  }
  return out;
}

/** Keys this browser does not have yet (or an empty waiting list): nothing here is overwritten. */
function restoreBrowser(data: Record<string, string>): number {
  let n = 0;
  try {
    for (const [k, v] of Object.entries(data)) {
      if (!k.startsWith("labour.")) continue;
      const here = localStorage.getItem(k);
      const emptyQueue = k.startsWith("labour.queue.") && (!here || /"inputs":\s*\[\s*\]/.test(here));
      if (here === null || emptyQueue) {
        localStorage.setItem(k, v);
        n++;
      }
    }
  } catch {
    /* blocked storage: the server part is in */
  }
  return n;
}

export function ProfileDialog({ onClose }: { onClose: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [res, setRes] = useState<(ProfileImport & { restored: number }) | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const exportProfile = async () => {
    setBusy("Making the profile…");
    setError(null);
    try {
      const { blob, name } = await api.profileExport(browserData());
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
      setSaved(name);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };
  const importProfile = async (f: File) => {
    setBusy(`Taking in ${f.name}…`);
    setError(null);
    setRes(null);
    try {
      const r = await api.profileImport(f);
      setRes({ ...r, restored: restoreBrowser(r.browser) });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
      if (file.current) file.current.value = "";
    }
  };
  const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");
  const nothing = res && !res.pushes && !res.supervisor_rows && !res.reviews && !res.lost_time && !res.settings && !res.supervisor_names && !res.months && !res.restored;

  return (
    <div className="modal-backdrop" onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="modal wide profile-dialog" role="dialog" aria-label="Profile">
        <div className="section-head">
          <h2>Profile: work on another PC</h2>
          <button className="link" onClick={onClose}>
            Close
          </button>
        </div>
        <p className="muted small">
          Everything the tool knows that is not in the workbook: pushes and whose sheet they came from, paper checks, lost time, supervisor
          names, place names and other settings, month history, and the entries still waiting to be pushed. The workbooks themselves are
          not in it.
        </p>

        <section className="profile-step">
          <h3>1. On this PC: save the profile</h3>
          <p className="small">Copy the file to the other PC (USB stick, e-mail, shared folder).</p>
          <button className="primary" disabled={!!busy} onClick={exportProfile}>
            Save profile file
          </button>
          {saved && (
            <p className="ok-text small" role="status">
              ✓ Saved as <b>{saved}</b> (in Downloads).
            </p>
          )}
        </section>

        <section className="profile-step">
          <h3>2. On the other PC: take it in</h3>
          <p className="small">
            Added to what that PC has already: nothing there is lost or overwritten, and taking the same file in twice adds nothing. Do it
            both ways to keep two PCs in step.
          </p>
          <input
            ref={file}
            type="file"
            accept=".ltprofile"
            hidden
            aria-label="Profile file"
            onChange={(e) => e.target.files?.[0] && importProfile(e.target.files[0])}
          />
          <button disabled={!!busy} onClick={() => file.current?.click()}>
            Take in a profile file…
          </button>
        </section>

        {busy && (
          <p className="muted small" role="status">
            <span className="spinner" aria-hidden /> {busy}
          </p>
        )}
        {error && <p className="error-text small">{error}</p>}
        {res && (
          <div className="profile-result" role="status">
            {nothing ? (
              <p className="ok-text">✓ Nothing new: this PC has all of it already.</p>
            ) : (
              <>
                <p className="ok-text">
                  ✓ Taken in{res.created ? ` (profile of ${when(res.created)})` : ""}:
                </p>
                <ul className="small">
                  {res.pushes > 0 && <li>{res.pushes} push{res.pushes === 1 ? "" : "es"} ({res.cells} cells, can be undone here)</li>}
                  {res.supervisor_rows > 0 && <li>{res.supervisor_rows} worker-days with their supervisor</li>}
                  {res.supervisor_names > 0 && <li>{res.supervisor_names} supervisor name{res.supervisor_names === 1 ? "" : "s"}</li>}
                  {res.reviews > 0 && <li>{res.reviews} paper check{res.reviews === 1 ? "" : "s"}</li>}
                  {res.lost_time > 0 && <li>{res.lost_time} lost-time reason{res.lost_time === 1 ? "" : "s"}</li>}
                  {res.settings > 0 && <li>{res.settings} setting{res.settings === 1 ? "" : "s"} this PC did not have</li>}
                  {res.months > 0 && <li>{res.months} month{res.months === 1 ? "" : "s"} of history</li>}
                  {res.restored > 0 && <li>{res.restored} item{res.restored === 1 ? "" : "s"} of the page (waiting entries, page choices)</li>}
                </ul>
                <button className="primary small" onClick={() => window.location.reload()}>
                  Reload the page to see them
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
