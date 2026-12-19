// A PDF drawn in the page (PDF.js), every page under the other, as wide as the box: the time
// card preview. Not the browser's own PDF viewer, which some PCs are set to download instead.
// PDF.js is loaded only when a preview is opened.
import { useEffect, useRef, useState } from "react";

type PdfJs = typeof import("pdfjs-dist");
let lib: Promise<PdfJs> | null = null;
const load = () =>
  (lib ??= Promise.all([import("pdfjs-dist"), import("pdfjs-dist/build/pdf.worker.min.mjs?url")]).then(([pdfjs, worker]) => {
    pdfjs.GlobalWorkerOptions.workerSrc = worker.default;
    return pdfjs;
  }));

export function PdfView({ data, stale, label }: { data: Blob | null; stale?: boolean; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [pages, setPages] = useState(0);

  useEffect(() => {
    if (!data || !box.current) return;
    let gone = false;
    const el = box.current;
    (async () => {
      try {
        const pdfjs = await load();
        const doc = await pdfjs.getDocument({ data: new Uint8Array(await data.arrayBuffer()) }).promise;
        if (gone) return;
        const width = Math.max(200, el.clientWidth - 24);
        const canvases: HTMLCanvasElement[] = [];
        for (let n = 1; n <= doc.numPages; n++) {
          const page = await doc.getPage(n);
          const base = page.getViewport({ scale: 1 });
          const ratio = window.devicePixelRatio || 1;
          const view = page.getViewport({ scale: (width / base.width) * ratio });
          const c = document.createElement("canvas");
          c.width = Math.round(view.width);
          c.height = Math.round(view.height);
          c.style.width = `${Math.round(view.width / ratio)}px`;
          c.className = "pdf-page";
          c.setAttribute("aria-label", `${label}, page ${n} of ${doc.numPages}`);
          await page.render({ canvasContext: c.getContext("2d")!, viewport: view }).promise;
          canvases.push(c);
        }
        if (gone) return;
        el.replaceChildren(...canvases);
        setPages(doc.numPages);
        setError(null);
      } catch (e) {
        if (!gone) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      gone = true;
    };
  }, [data, label]);

  return (
    <div className={`pdf-view${stale ? " stale" : ""}`} data-pages={pages}>
      <div ref={box} className="pdf-pages" />
      {error && <p className="error-text small">The preview could not be drawn: {error}</p>}
    </div>
  );
}
