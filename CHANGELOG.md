# Changelog

## Time cards: solid black lines and letters in black and white (26 Dec 2026)

- **Fixed:** printed in black and white, some lines and letters were faint, like a copy of a bad
  copy. Lines and text in dark greys or colours came out of the printer as grey dots, and hairline
  borders nearly vanished, more so with the card shrunk to fit A4. On the tool's copy in black and
  white, every line and letter that shows is now solid black, hairlines are printed as thin lines,
  and lines and text of drawn shapes are black too. White text and white lines stay unseen, and no
  line is added where the card has none. Excel's card is not changed.
- The tool's copy never prints in Excel's "Draft quality" (which leaves out most lines).

## Time cards: the tool's card is measured on the page and put in the middle (26 Dec 2026)

- Excel's own centring could still leave more room above the card than below: it centres what is
  in the print area, also what does not show on paper. Now, before the first card of a card sheet
  prints (and for the preview), the tool saves its card as a PDF exactly as it would print, finds
  where the ink is on the page, and moves the margins until the space above equals the space
  below and left equals right; then measures again to check (at most three times). The margins'
  sums stay the same, so the card's size on paper does not change. This works for every kind of
  time card, without settings.
- The preview shows what was measured: "Measured on the page and put in the middle: top … mm,
  bottom … mm, left … mm, right … mm".
- Only where the page setup says centre (across, down the page: on by default). **Move up (mm)**
  is added after the measuring, for a printer that itself prints a little low or high.
- The measuring uses pypdfium2 (the PDF engine in Chrome), now in the Windows package; the
  package's self-test checks it. If a card cannot be measured, it prints with Excel's centring.

## Time cards: no empty space above the card; Move up (mm) (25 Dec 2026)

- **Fixed:** still more room above the card than below. Excel centres everything it prints, empty
  rows included, so empty space inside the print area moved the card:
  - The EPF row above the print area was added to every copy, also when no EPF No. is printed
    (the Internal card): an empty row at the top. It is added only when the EPF No. is printed.
  - Rows repeated at the top of each page (Excel's print titles) were copied: one card is one page,
    they are no longer used on the tool's copy.
  - Empty rows and columns at the edges of the print area (no value that can be seen, no line, no
    fill, no picture; text made white counts as empty) are left out on the tool's copy, so what is
    centred is what prints.
- **Move up (mm)**, in the preview's page setup for the tool's copy: for a printer that prints a
  little low or high, moves the card up (a minus number moves it down). Kept with the tool's page
  setup.

## Time cards: the tool's card sits in the middle of the A4 page (25 Dec 2026)

- **Fixed:** printed with the defaults, the card sat low on the page. The tool's copy kept Excel's
  card's own margins and centring, which can be uneven (more room at the top) or not centred down
  the page. The tool's defaults are now: A4, fitted on one page, black and white, **normal margins
  (equal top and bottom), centred across and down the page**.
- A card with no print area set prints Excel's "used range", which formatting left below or beside
  the card stretches with empty rows and columns. The tool's copy now leaves out empty rows and
  columns around the card (no value, fill, line or picture in them), so it is centred on what is
  printed.
- If you changed the tool's page setup in the preview before, your saved setting is kept: tick
  **Centre down the page** and choose **Normal** margins there.

## Time cards: the tool's card measures exactly what Excel's card measures; A4 and black and white by default (25 Dec 2026)

- **Exact measurements.** Some printed cards were slightly out of line. Three causes, all fixed:
  - Excel measures column widths in characters of the workbook's default font, and a new workbook
    has a different default font and theme (Aptos on newer Excel, where the card uses its own). The
    tool's card now takes the card workbook's theme fonts and colours and its default font, then
    sets every column so its width **in points** is Excel's card's (checked and corrected), and
    every row height in points; hidden rows and columns stay hidden.
  - The sizes were set after the card was copied in, so a picture or line that moves with its cells
    could land a little off. Sizes now come first, and every picture, line and box is then put at
    exactly the place and size it has on Excel's card.
  - Excel's card can change a row's height for a worker (a long name that wraps); the tool's card
    kept the first worker's heights. It now takes each card's row heights, and the check stops a
    card whose heights differ.
- **The process**, as asked: at the start of a print queue the tool makes its own card from Excel's
  card once (look, sizes, pictures, page setup). Then for each worker: clear the tool's card, get
  the values Excel works out on its card, copy them, check them against Excel's card, print.
- **A4, fitted on one page, black and white** by default for the tool's copy. Its page setup is
  now the tool's own, kept in the tool for each workbook kind and card sheet; changing it in the
  preview no longer changes Excel's card. Excel's card (the other choice) keeps its own.

## Time cards: unseen shapes stay unseen; no card copy kept on the PC (19 Dec 2026)

- **Shapes:** a drawn line or text box made white (the dotted line above "Checked By") no longer
  prints black in black and white. On the tool's copy, a shape whose lines and text are white and
  which has no fill is taken off; a white box that may cover something keeps its fill and loses
  its white line and white text. Pictures (the logo), charts and controls are kept. Only the copy
  changes, never the workbook's card.
- **Nothing kept on the PC:**
  - the hidden copy is never saved: Excel's AutoRecover is off for it (no copy saved during a
    long run or after a crash), and it is marked as having nothing to save, so if Excel is closed
    while a copy is still open it does not ask "Save changes to Book2?";
  - open copies are closed without saving when the tool stops (as well as after a run, when the
    preview closes, and when Excel is reconnected);
  - the preview's PDF is removed as soon as it has been read (tried again for a few seconds while
    Windows or Excel still holds it); the page asks the browser not to keep it.
  - Printed jobs leave the Windows print queue once printed, unless the printer is set to "Keep
    printed documents" (a printer setting, Printer properties > Advanced).

## Time cards: text made white stays unseen in black and white (19 Dec 2026)

- **Fixed:** parts of the card a company no longer uses and hides by making the text white (the
  "Checked By … Accounts Assistant" box) printed black when **Black and white** was ticked: Excel's
  black-and-white printing turns every coloured text black, white too. The tool's copy now leaves
  text no one can see empty (white text with no fill or a white fill, or text the colour of its
  own fill), so it prints in neither colour nor black and white. White text on a dark fill is seen
  and is kept. In black and white the copy also has no white lines (a white dotted line above
  "Checked By" would print black).
- Excel's card (the other choice in the preview) prints as Excel does: in black and white the
  white text shows there.

## Time cards: workers picked by the filters go in the list in order (19 Dec 2026)

- **Put in the list** and **Add to the list** now put the picked workers in calling name order:
  pick Mason and the list starts INM-01, INM-02, … (letters first, then the number counted as a
  number, so INM-02 comes before INM-10; a medical line INM-01 M right after INM-01; plain numbers
  like 5005, 5007 count up). Adding puts the new names, in order, after the ones already in the
  list; names typed or loaded by hand keep their order.

## Time cards: the card check leaves out cells hidden under merged boxes (19 Dec 2026)

- **Fixed:** "Check failed … C6 on the tool's copy is '', Excel's card has 'Site'". C6 is hidden
  under the merged "Site" box (B6:C6) and still holds an old value in Excel; Excel keeps only a
  merged box's first cell on the copy, and the hidden cell is never printed. The check now finds
  the hidden cells under merged boxes once per run and leaves them out; every cell that prints is
  still compared.

## Time cards: fixed "cannot access local variable 'epf_cell'" (19 Dec 2026)

- **Fixed:** the preview and printing of the tool's copy failed with Excel error "cannot access
  local variable 'epf_cell' …", a mistake in the previous version.
- New test: the Excel side of the copy (open, fill, the check, print, close) now runs in the tests
  against a stand-in for Excel, so a mistake like this one is caught before it reaches you. The
  stand-in is laid out like the External card: the protected sheet, the print area with the
  sheet's name, the NIC No. kept as text, and G1 left as Excel fills it.

## Time cards: every card checked before it prints; headers and footers copied (19 Dec 2026)

- **A check on every card** of the tool's copy: after Excel fills the card and the tool fills its
  copy, the tool reads the copy back and compares every cell with Excel's card (the EPF box
  aside), and checks that the card shows that worker's calling name. If anything differs, that
  card is **not printed**: the run stops at that worker, says which cell differs and what each
  side has, and Continue goes on from there. A finished run says "Each one checked against
  Excel's card before printing."
- **Headers and footers** of the card's page setup are copied too (left, centre, right; first page
  and even pages when set; header pictures such as a logo), with the print titles and page
  order. File name and folder codes print the workbook's name, not the copy's; the copy's sheet
  has the card's name.

## Time cards: the NIC No. prints in full on the tool's copy (19 Dec 2026)

- **Fixed:** on the tool's copy of the card a NIC No. like 197502400844 showed as 1.98E+11: Excel
  turned the text into a number when the tool wrote it. Text from the card now goes in as text
  (Excel's ' prefix, not shown or printed), so long numbers, leading zeros and date-like text
  look exactly as on Excel's card.

## Time cards: the EPF No. goes in the box in front of the label (19 Dec 2026)

- **Fixed:** the EPF number went into G1, which holds the calling name. It now goes in the empty
  box directly in front of "EPF No.", in the same column as the NIC No. value below it (D1 on both
  cards). G1 is left as Excel fills it. The tool no longer looks along the row for a filled cell.

## Time cards: the EPF No. shows on the tool's External card (19 Dec 2026)

- The EPF box on the External card (D1) never held anything in Excel, so on the tool's copy it
  could keep a blank cell's look. It now gets the NIC No. value's look (font, size, alignment,
  merged cells, black text), and the number is written as text (leading zeros kept). If the print
  area starts below the EPF row, the copy prints that row too.
- Beside the preview: "INR-02: EPF No. 12345 written in D1", or "… has no EPF No. in Labour Detail
  (column H)", for the worker shown.

## Time cards: the tool's copy works on the External card (19 Dec 2026)

- **Fixed:** the preview of the External card failed with "Excel refused to change a protected
  cell". Excel can give a card's print area with the sheet's name in it, and the tool's copy then
  pointed back at the protected card itself. The tool now takes the cells only (B1:I42), and checks
  that its copy is a workbook of its own before writing to it.
- **Fixed:** "No EPF No. label found" on the External card. The EPF box was looked for by what the
  card showed at that moment (empty while the card shows no worker). It is now found from the
  cells themselves: the cell with a formula or value beside "EPF No.", else the column of the NIC
  No. cell (D1 on the External card). A merged EPF box gets the number in its first cell.
- An error now says which step failed (putting the calling name in the card, or writing the copy).

## Time cards: the tool's copy of the card, with the EPF No. (19 Dec 2026)

- Time cards now print from **the tool's own copy** of the card instead of Excel's card. Excel
  still fills the card (the calling name goes in as before), then the tool copies it into a hidden
  workbook of its own: the look (merged cells, borders, fonts, column widths, row heights, logo,
  page setup) once per run, and each worker's values. On the **External** card it writes the
  worker's **EPF No. from Labour Detail** in the cell beside the "EPF No." label. The workbook is
  not changed: no formula is edited and no password is needed. The copy is closed without saving
  when the run or the preview ends.
- The print preview has a **What prints** switch: *Tool's copy* (the default) or *Excel's card*
  (as before). For the tool's copy, **EPF No. from Labour Detail** is ticked by itself on External
  cards; you can tick it for the Internal card too. The preview shows which cell gets the number.
- After a run, workers with no EPF No. in Labour Detail are listed ("printed without it").
- **Print for every open workbook** prints the tool's copy too, with the EPF No. on External cards.
- If Excel refuses to copy a card, the run stops and says so; choose *Excel's card* to print as before.

## Time cards: print preview and printer settings (19 Dec 2026)

- **Print time cards** now opens a preview first: the card as it will come out of the printer,
  for a worker of the list (◀ ▶ steps through them), large, beside the settings:
  - **Printer** (the printers installed on this PC; Excel's own printer is put back after the
    run) and **Copies of each**;
  - **Paper** (A4, A5, A3, Letter, Legal) and **Portrait / Landscape**;
  - **Size on the page**: fit the card on one page, fit the width, or a percentage;
  - **Margins** (normal, narrow, wide), centre across / down the page, **Black and white**.
  A change updates the preview by itself a moment later (a few quick changes make one preview),
  and is saved as the time card sheet's page setup in the workbook, so Excel prints the same.
  Printing on both sides and the paper tray are not reachable through Excel: the printer's own
  settings.
- The preview is **Excel's own print of the card** as a PDF, with that worker's calling name in
  it (the cell is put back after); the page draws it itself (PDF.js, loaded only with the
  preview), so it shows even where the browser would download a PDF. Practice copies show a
  drawn stand-in with the settings, so the flow can be tried.
- The page setup is applied in one go (Excel's PrintCommunication off while it is set): some
  printer drivers are slow when asked after every single setting.
- An unknown printer is refused before anything prints. The .mjs file type is registered for
  the page's files (Windows may not know it).
- Tests: `test_timecards.py` (setup read and saved, preview PDF following the settings, printing
  to a chosen printer and Excel's put back), `e2e/print-preview.cjs`; `e2e/timecards-pause.cjs`
  goes through the preview.

## Time cards picker: medical leave lines kept apart (19 Dec 2026)

- New row in the picker: **Medical leave lines (… M, n): Leave out · Only these · Include**. A
  medical leave line is a calling name with " M" at the end (INC-14 M), as Medical leave makes
  them. **Leave out** is the default, so a run for a trade or for everyone who worked has no
  medical lines; **Only these** gives just them; **Include** both.
- The trade chips' numbers follow the choice (a trade with only medical lines left out shows 0).
- Test: `e2e/timecards-medical.cjs` (a medical line made through Medical leave; left out, only,
  included).

## Time cards: pick the workers by trade and days worked (19 Dec 2026)

- Under "Workers to print", a picker:
  - **Trade**: a chip for each trade group in Labour Detail with its number of workers
    ("Barbender (60)"); tick one or several, or "All trades";
  - **Who**: "Worked at least [N] days this month" (type the number) or "Everyone in Labour Detail";
  - the number of workers it gives, with the first names, then **Put in the list** (replaces it) or
    **Add to the list** (adds to what is there, never twice). They go in Labour Detail's order.
- It takes the place of the "Everyone who worked this month" and "Everyone in Labour Detail"
  buttons (All trades + worked at least 1 day, and All trades + everyone, do the same).
  "Load from Excel file…" and "Clear" are as before.
- Days worked count the day sheets with an entry for that calling name (as read in the tool).
- Test: `e2e/timecards-picker.cjs` (counts against the day sheets and Labour Detail, put and add,
  no doubles).

## Time cards: the EPF fixing taken out (19 Dec 2026)

As asked ("they do not work properly, I have a better plan later"): everything that checked or
fixed the EPF No. on the time cards is removed.

- Gone from the page: the "The EPF No. on N time cards …" banner with **Fix all** / **Undo**, and
  the EPF warnings in "Print for every open workbook" (its list and the question before printing).
- Gone from the server: the check of each card's EPF No. cell, the single-card and every-workbook
  fix and undo (`/api/timecards/epf`, `/api/timecards/epf/all`), and the tool writing a formula
  into a time card (the only place it did).
- Kept: printing time cards, for one workbook and for every open workbook. The list of every open
  workbook's card sheets that the latter uses is now `/api/timecards/all` (no EPF check in it).
  Labour Detail's EPF No column is still read as before (worker details, registration).
- Nothing the earlier "Fix all" wrote into a workbook is changed back: a card fixed with it keeps
  its formula until changed in Excel.
- Tests: the EPF tests and `e2e/timecards-epf-all.cjs` removed; `test_timecards.py` checks the
  list of every workbook's cards.

## Standard rates per workbook (10 Dec 2026)

- **Everything in the standard rates is now for one workbook only**: the daily rate per trade (as
  before), and now also the multipliers (overtime, Sunday, public holiday, hours in a day) and the
  "use Labour Detail's Daily Rate" choice. Before, the multipliers were one set for every workbook:
  saving them in one changed them in all.
- "One workbook" is the workbook's name without month and year: every month of it shares its
  rates, and so does **Excel's recovered copy** ("… (AutoRecovered)", "(Recovered)",
  "[Repaired]"), which until now counted as another workbook, without rates (and without its
  months, place names and other settings: those follow it now too).
- Rates saved before are kept: each workbook starts from its trades as saved and the multipliers
  that were shared.
- The rates window says it: "For this workbook only: DEMO A, every month of it … Saving here does
  not change any other workbook; these have rates of their own: …"; "Multipliers (this workbook)".
- Profile: a workbook's rates that this PC lacks come along (each workbook's own entry is merged).
- Tests: `test_rates.py` (each workbook its own, a next month and a recovered copy sharing them,
  rates saved before), `test_profile.py`, `e2e/rates-per-workbook.cjs`.

## Analysis: "← Back" off once back at the start (9 Dec 2026)

- Going back with the browser's Back button to the view and filters Analysis opened with now
  always turns "← Back" off. In a quick sequence a step could be recorded twice, leaving it on with
  nothing left to undo (pressing it then left Analysis). Seen as an intermittent failure of
  `e2e/analysis-back.cjs`, also before the small-screen change.

## Smaller screens (9 Dec 2026)

- **The top bar** stays at the top only where it fits (1100 px wide and 700 px tall, or more).
  Narrower or shorter (a small laptop, a tablet, a phone) it scrolls away with the page, instead
  of covering a quarter to a third of it as it grew to three or six rows.
- A box that takes the focus (the Worker box) scrolls clear of the bar, so its label is never
  hidden under it. What else stays in sight (Analysis filters, the Codes & registration tabs,
  notices) sits right under the bar, or at the top when the bar scrolls away.
- **Phones**: the tabs are one row you swipe sideways (the last fading out), the page's own tab
  scrolled into sight; the workbook menu takes its own row; "Add a worker" with the day under it.
- **Every pop-up window** fits the screen and scrolls inside itself when taller (Medical leave and
  Ask an AI were cut off on a short screen, like Recover… before), its parts keeping their height.
- Test: `e2e/small-screens.cjs` (the bar at five screen sizes, the phone tabs, four windows on a
  1280×600 laptop and a phone).

## Profile: work on another PC without losing anything (9 Dec 2026)

Seen: a colleague pushed into the same workbook from another PC, and that PC had no supervisors,
no sheets per supervisor and no paper checks: they live in the tool's own files, not in Excel.

- New **Profile…** (beside Recover…): **Save profile file** makes one file
  (`Labour Entry Tool profile YYYY-MM-DD.ltprofile`) with everything the tool knows outside the
  workbook: the change log (pushes and their cells, whose sheet each worker-day came from, paper
  checks, lost time), the settings (supervisor names added or hidden, place names, descriptions,
  rates, trade letters, limits, months, BP-bill layouts), the month history used by Analysis, and
  this page's own data (the entries still waiting to be pushed, the page's choices). Not in it: the
  workbooks, backups and whole copies.
- On the other PC, **Take in a profile file…** merges it: what that PC lacks is added (pushes with
  their cells, so they can be undone there; supervisors; checks; lost time; months of history; a
  settings value that PC does not have; supervisor names from both); nothing there is overwritten,
  and the same file taken in twice adds nothing. Waiting entries come back for workbooks with none
  waiting there; the user's name there is kept. It says what was added, with "Reload the page".
  Done both ways, it keeps two PCs in step.
- So that copied-in rows (new numbers on that PC) never count as newer than local ones, "the
  latest" is now by time: whose sheet a worker-day is, the latest check, lost time, the supervisor
  list's order, the recent pushes, the change log's order, and save tracking.
- Tests: `test_profile.py` (two PCs: supervisors, names, checks, settings, cells for undo, history;
  twice adds nothing; newer local work kept; not a profile), `e2e/profile.cjs`.

## Recover…: "Clean up now" reachable (9 Dec 2026)

- The Recover… window was limited to the screen's height but did not scroll, so on a laptop
  screen the sections below the comparison (whole copies, and "Space used by the tool" with
  **Clean up now**) were cut off. It scrolls now.
- Whole copies and "Space used by the tool" show at once, without waiting for the comparison
  (slow on big workbooks, and failing while Excel is busy); "Space used" is open by default.
- Its parts keep their height while it scrolls (the lost-entries list was squeezed, its tick boxes
  out of reach: fixed in a follow-up the same day).
- Test: `e2e/storage.cjs` on a 1366×640 screen (the button reachable); `e2e/recovery.cjs`.

## Less space, and old files cleaned up by themselves (9 Dec 2026)

The workbook's name changes every month ("… November 2026 …", "… December 2026 …", an
"(AutoRecovered)" copy), so the limits "per workbook" never reached last month's backups and
copies: they stayed for ever (a 13 MB workbook: about 130 MB of backups and 150 MB of copies per
workbook per month). The change log also only grew.

- **New: housekeeping** (`app/housekeeping.py`), when the tool starts (two minutes after, in the
  background) and once a day, by age:
  - backups: the newest 5 of each workbook; older than 60 days removed, but the newest of each
    workbook kept 180 days;
  - whole copies (snapshots): a workbook not changed for 7 days keeps only its newest copy; its
    folder goes after 60 days;
  - change log: the cell-by-cell part of pushes older than 180 days is removed, then the file is
    compacted (at most monthly); the pushes, supervisors, checks and lost time are kept. Undoing
    such an old push now says it is too old instead of doing nothing;
  - suggestion logs older than 6 months; dated daily site reports older than 90 days (only the
    tool's own "Labour report … YYYY-MM-DD.html" files in the report folder).
  A file in use (open in Excel) is left for next time; one part failing never stops the others.
- **Less space**: backups 5 per workbook (was 10); whole copies the newest 6 plus one a day for 7
  days, at most 200 MB per workbook (was 12, 14 days, 400 MB).
- **Recover… › Space used by the tool**: what the tool takes on this PC (backups, whole copies,
  change log, logs), free disk space, the last clean-up and what it freed, the rules, and
  **Clean up now**.
- Tests: `test_housekeeping.py` (backups across months, quiet workbooks' copies, old change-log
  lines with pushes and supervisors kept, logs and reports, the endpoints, undo of a cleaned
  push), `e2e/storage.cjs`.

## Time cards: "Fix all" never silent (4 Dec 2026)

Seen on an office PC: pressing **Fix all 2** left the banner as it was, with no message.

- After writing, the tool reads the card again. If the EPF No. cell still does not look the number
  up, it says so on that card: "Excel did not keep the lookup in G1: it now holds … Type it in
  Excel: =IFERROR(VLOOKUP(…))", and it is never counted as fixed.
- A card whose formulas Excel will not show (hidden on a protected sheet): "The formulas on … are
  hidden (the sheet is protected) … Review > Unprotect Sheet, then press Fix again"; nothing is
  written.
- Any other failure is said under the banner ("Not fixed: …"), and every fix and failure goes to
  the log (labour-tool.log), so it can be looked at.
- The button shows a spinner while it works.
- Tests: `test_timecards.py` (a fix Excel does not keep, hidden formulas),
  `e2e/timecards-epf-all.cjs` (the reason shown).

## Time cards: the EPF fix in one step (4 Dec 2026)

Simpler, as asked ("can't we just fix the Excel sheet formula in one go?"):

- **Taken out**: filling in the EPF No. while printing (reverted), the per-card EPF banner and the
  "Check every open workbook" table.
- **Now**: when Time cards opens, every open workbook's cards are checked by themselves. Cards
  whose EPF No. does not look the number up in Labour Detail are named in one banner ("The EPF No.
  on 2 time cards will not print the worker's EPF number (Company · Time Card (Internal), …)")
  with one button, **Fix all 2** (asks first). Each gets the Labour Detail lookup in its own EPF
  No. cell, in its own workbook; nothing else is changed. Then "✓ EPF No. fixed on 2 time cards"
  with **Undo**. When every card is right, nothing is shown.
- Test: `e2e/timecards-epf-all.cjs` (rewritten; the single-card test removed).

## Time cards: print for every open workbook (4 Dec 2026)

- New section on Time cards, **Print for every open workbook**: **Set up a run for every
  workbook** lists each workbook open in the tool with everyone who worked this month in it and
  a choice of its time card sheet (Internal / External). Untick a workbook to leave it out.
- **Print N time cards from K workbooks** (asks first, listing each workbook, its card and count):
  one run, one workbook after the other, each card from its own workbook's sheet and calling name
  cell; each workbook's cell gets its value back when its cards are done. The progress line names
  the workbook and card being printed.
- Pause, Stop and Continue work across workbooks: after a stop, Continue prints the rest of that
  workbook, then the ones after it; no card twice.
- A card whose EPF No. is not looked up from Labour Detail is marked, and named in the question
  before printing.
- Checked before anything prints: every name in its workbook's Labour Detail, a time card sheet
  and a single cell, the workbook open in the tool.
- Practice copies take part as practice (nothing prints).
- Tests: `test_timecards.py` (two workbooks, each from its own card; refusals; stop and continue
  across workbooks), `e2e/timecards-print-all.cjs`.

## Time cards: the EPF fix for every open workbook (4 Dec 2026)

- New section on Time cards, **EPF No. on the time cards of every open workbook**: **Check every
  open workbook** lists each workbook's time card sheets with their EPF No. cell and whether it
  is looked up from Labour Detail (✓), holds something else (⚠ e.g. `=E8`), or is empty.
  Practice copies and workbooks not connected are listed and skipped.
- **Fix N cards** (asks first, naming each card): every card flagged gets the Labour Detail
  lookup in its own EPF No. cell, each in its own workbook, one card after another; one that
  fails is reported and the others go on. Cards already right are never written to.
  **Undo all** puts every fixed cell back as it was.
- Each workbook read or written as its own short job on the Excel thread (no long block).
  Not while cards are printing.
- Tests: `test_timecards.py` (two workbooks: only the wrong cards written, a workbook not open
  reported, undo all), `e2e/timecards-epf-all.cjs`.

## Time cards: the EPF No. checked, and fixed for that card only (4 Dec 2026)

Seen in one workbook: "Time Card (Internal)" had EPF No. (G1) = `=E8`, the calling name, and
"Time Card (External)" had no EPF formula at all, while Labour Detail's EPF No column (H) held
the EPF numbers (different from the calling names). Printed cards showed the calling name, or
nothing.

- The Time cards page now checks each card's EPF No. cell (beside the "EPF No." label; when
  empty, in the column of the card's NIC No. value). When it does not look up Labour Detail's
  EPF No column, a warning says what the cell holds, with **Fix the EPF formula**: the tool puts
  `=IFERROR(VLOOKUP(<calling name cell>,'Labour Detail'!$A$3:$H$502,8,0),"")` into that one cell
  of that card. Other cards, other workbooks and the day sheets are not touched; a card that is
  already right is never written to. **Undo** puts back what the cell held.
- A card that is fine shows "✓ EPF No. comes from Labour Detail". A workbook whose cards have no
  "EPF No." label shows nothing.
- Not while cards are printing. Practice copies are not changed.
- Tests: `test_timecards.py` (finding and checking the cell; fix and undo touch that cell only;
  never a day sheet), `e2e/timecards-epf.cjs`.

## Excel closing on a fourth workbook, and a full disk (30 Nov 2026)

From a log of an office PC (8 GB): Excel closed 1.6 s after the tool asked it to open a fourth
32-sheet workbook with about 1.3 GB of memory free, then answered "Unknown name" for over a
minute; on 28 Nov the disk was full for 14 minutes (every save failed, retried every 30 s).

- **Low memory**: before Excel opens another workbook from a file, the tool checks free memory.
  Under 1.5 GB it stops with "Only 1.3 GB of memory is free (of 8 GB). Opening … may make Excel
  close, with every workbook open in it. Close a workbook you do not need, or other programs…";
  the start page offers **Check again** and **Open it anyway**. A workbook already open in Excel
  is only attached to (no warning).
- **"Unknown name" / "Unspecified error"** (an Excel starting up after closing, or showing
  Document Recovery or a "locked / damaged file" window): retried for a moment, then said in
  plain words: "Excel is not answering: it may be starting up …, or showing a window of its own
  (Document Recovery, a locked or damaged file). Finish or close that window in Excel, then try
  again." One running Excel that does not answer no longer hides the workbooks open in another;
  a workbook not found while one Excel does not answer is never opened a second time.
- **Disk**: no whole copy (snapshot) when the disk has under 2 GB free; Recover… shows the free
  space and why ("No copy: only 1.2 GB is free on the disk …"). A copy that failed (other than
  Excel busy) is tried again after 10 minutes, not 30 seconds. An auto-save refused for a full
  disk says so plainly ("empty the Recycle Bin, delete old files in Downloads") and is tried
  every 2 minutes.
- Tests: `test_xlwings_adapter.py` (Unknown name, one Excel not answering, low memory),
  `test_snapshots.py` (nearly full disk), `test_autosave.py` (full disk), `e2e/low-memory.cjs`.

## Site report: wording for several workbooks (30 Nov 2026)

With other workbooks ticked in Analysis (advanced mode), the site report and the monthly labour
return added them up, but read as if they were the open workbook alone. Now:

- The heading names every workbook ("DEMO A + DEMO C") and says "From the daily labour sheets of
  2 workbooks"; the same on the monthly labour return.
- New **By workbook** table in the report: hours, overtime, headcount, worker-days (and cost)
  of each. The report still prints on one A4 page.
- "No previous period in these workbooks" instead of "this workbook".
- Costs: shown when any of the workbooks has standard rates; the footer names a workbook with
  none (its hours are counted, at no cost).
- Lost time: reasons are recorded per workbook. A reason for a sheet and supervisor in the open
  workbook was also given to another workbook's hours on the same sheet and supervisor (in the
  report and on the Lost time tab); now only to its own workbook's hours, and the report says
  "reasons recorded in <workbook>".
- One workbook alone: the report reads exactly as before.
- Tests: `analysis.test.cjs` (reasons per workbook, wording), `e2e/site-report-books.cjs`.

## Supervisors: search by date range (29 Nov 2026)

- **From** and **To** dates beside Day on the Supervisors page: only the sheets of those days are
  listed (either end may be left open; typed the wrong way round it is still read as a range).
- One day or a range: picking a Day clears the range, and typing a date clears the Day. Clear
  filters clears both; a day picked in the calendar clears the range.
- Export to Excel and Print take the range (the file name says it, e.g.
  "Supervisor sheets 2026-10 - Thu, Oct 8 to Thu, Oct 15.xlsx").
- Test: `e2e/supervisor-range.cjs`.

## Test fix: site report browser test (29 Nov 2026)

- `e2e/site-report.cjs` looked for a report line containing "OT", which the big demo writes
  ("OT share fell …") but the small demo does not ("Overtime 93 h …"): run on the small demo it
  failed. It now finds the overtime line in either wording, and says what the report held if
  there is none. Passes on both demos. No change to the app.

## Supervisors: Print (29 Nov 2026)

- **🖨 Print (N)** at the top of the Supervisors page prints the sheets shown (with the filters),
  and **🖨 Print** on an opened sheet prints just that one.
- One landscape A4 page per sheet, laid out like the paper "Daily record of manpower" (over 10
  workers: a page per 10), with the workers, pushed by and when, the check against the paper
  (with what is different and who checked), and a line for "Checked by / Signature / Date".
- Only the sheets go on paper (no buttons, filters or the rest of the page); black on white,
  also in dark mode. Over 40 sheets: asked first.
- Test: `e2e/supervisor-print.cjs` (the printout made as a PDF and read back).

## Supervisors: Export to Excel (29 Nov 2026)

- **Export to Excel (N sheets)** at the top of the Supervisors page: the sheets shown, with the
  filters applied (supervisor, day, check, search), as an .xlsx named after the month and the
  filters. Four worksheets:
  - **Sheets**: day, date, supervisor, workers, hours worked, OT, the check against the paper
    (with what is different and who checked), workers changed in Excel since the push, last push;
  - **Workers**: each worker on each sheet as in Excel now (name, trade, employee code, In, Out,
    normal hours, OT, codes with hours, and a note where Excel differs from what was pushed);
  - **Activity lines**: one row per code line with its description and hours (for a PivotTable);
  - **By supervisor**: sheets, worker-days, hours, OT, and how many match / don't match / to check.
- Made on this PC from what the page has loaded; the workbook in Excel is not read or changed.
- Test: `e2e/supervisor-export.cjs` (exports, reads the file back, and a filtered export).

## Phone width: no page scrolls sideways (29 Nov 2026)

- The top tabs (Entry, Codes & registration, …) wrap onto a second row on narrow screens
  instead of making every page about 25 px wider than the phone.
- Trades, places & activity codes: the trade letters, places and descriptions tables shrink
  their boxes to the screen.
- Test: `e2e/phone-width.cjs` (every page at 390 and 360 px). Wider screens are unchanged.

## SQL: "Ask an AI…", a short guide to copy into any AI chat (29 Nov 2026)

- New **✨ Ask an AI…** in the SQL panel: write what you need, press **Copy for the AI**, paste
  it into ChatGPT, Claude, Gemini, Copilot or any other chat; paste the query it gives back into
  the panel and press Run. **Download (.md)** keeps the guide as a file.
- The guide (about 145 lines) is built from the panel's own table definitions, so it always
  lists the real tables and columns, with the rules of this SQL (no JOIN, UNION, WITH or
  sub-queries; times, dates, codes joined with +; what UPDATE/INSERT/DELETE do) and examples.
  It holds **no workbook data**: no names, entries or codes from the workbook, only the month.
- An answer pasted as AI chats give it, inside a ```sql fence and ending with ";", now runs
  as it is (the fences are ignored).
- Tests: `sql.test.cjs` (every table and column is in the guide, every example runs) and
  `e2e/sql-ai-guide.cjs` (copy, paste back and run, phone width).

## SQL: the absences table (29 Nov 2026)

- New table **`absences`**: one row per worker (Labour Detail) per day with no entry, with
  `day`, `date`, `weekday`, `day_type`, `calling_name`, `full_name`, `trade`, `employee_code`
  and `days_worked`. E.g. `SELECT day, date FROM absences WHERE calling_name = 'INB-19'`.
- Days nobody has an entry on (not entered yet, or a day off for everyone) are left out.
- One person with several calling names (same employee code, e.g. INB-01 and INB-01 CH) is
  present when any of them has an entry. A day with only a remark (leave) counts as present.
- `days_worked` 0 = no entry all month (left, or not started): filter with `WHERE days_worked > 0`.
- Two new Examples; the sub-query message points to it. Tests: `sql.test.cjs`, `e2e/sql-panel.cjs`.

## Supervisors: move a supervisor's sheet to another day (27 Nov 2026)

- Each opened sheet on the Supervisors page has **Move to another day…**: every worker of
  that sheet goes onto the manpower sheet for the new day, with a "clear the day" entry for the
  old one, so one push writes the new day and empties the old. They stay that supervisor's
  (no supervisor to pick again). Workers already on the new day in Excel are named in the
  confirmation and replaced.
- A worker cleared from a day no longer stays on that supervisor's sheet as "Not in Excel now".
- After a push, the Supervisors list reads the sheets again (an edited or moved sheet shows at
  once, without "≠ Excel").
- The manpower sheet's own "Move to" (for entries not pushed yet) now warns when the workers
  are already in Excel on that day: those stay there, and it points to the Supervisors page.
- Tests: `test_moving_a_sheet_to_another_day_keeps_the_supervisor`; `e2e/supervisor-edit.cjs`
  extended with a move.

## Supervisors: edit a supervisor's sheet in place (27 Nov 2026)

- Each opened sheet on the Supervisors page has **✎ Edit this sheet**: its workers, as they are
  in Excel now, go onto the editable manpower sheet right under the list (the same one as on
  the Entry page: change In/Out, hours, tick or add codes, remove a worker), then **Push**.
- The pushed changes replace what is in Excel and stay that supervisor's sheet (the dialog
  keeps the supervisor for corrections). Workers already waiting on the manpower sheet are not
  replaced; once all are there the button reads **✎ Being edited below**.
- Browser test: `e2e/supervisor-edit.cjs`.

## Rolling snapshots: whole copies of the workbook kept by the tool (27 Nov 2026)

Recovery option 2: for what the change log cannot know (typed straight into Excel).

- Every **10 minutes**, when the workbook **changed** since the last copy (the tool wrote to it,
  it was saved, or Excel holds unsaved changes), the tool saves a **whole copy** with Excel's
  "save a copy": the workbook in use, its name and its saved state are not touched. Only while
  the Excel thread is free (never in the middle of a push or a read); Excel busy: tried again
  half a minute later. Live workbooks only (not practice copies).
- Kept in `Labour Entry Tool\snapshots\<workbook>\` (its recovered copy shares the folder): the
  **newest 12** (about two hours of work), plus the **newest of each day for 14 days**, and never
  more than **400 MB** per workbook (the oldest go first).
- In **Recover…**: "Whole copies of the workbook": the list (time, size) with **Open** (opens the
  copy in Excel as a separate workbook, to copy from), **Make a copy now**, **Show folder**, and the
  switch (on unless turned off; kept in the tool's settings).
- Tests: a copy when changed (by the tool, or typed in Excel) and not otherwise, once per
  interval; the switch, a copy by hand, nothing opened outside the folder; the keeping rules and
  the size limit; `e2e/recovery.cjs` makes a copy from the dialog.

## Recover pushed entries from the tool's own change log; save tracking (27 Nov 2026)

Asked for (options 1 + 4 of the recovery research): the tool's own recovery, better than Excel's
AutoRecover.

- **Recover…** (beside "Check workbook"): compares everything the tool pushed (its change log on
  this PC, written before Excel is touched) with the workbook open now, worker-day by worker-day:
  - **present**: the cells hold what the tool last wrote;
  - **lost**: back to what was there before the tool wrote (a crash before a save, Excel's
    recovered copy used for a while, an older file opened): listed with what was pushed, when
    and by whom, ticked, and **"Put N entries back on the manpower sheet"**: checked there and
    pushed as usual. An entry of a worker already waiting is not ticked again;
  - **changed in Excel since** (or the row now someone else's): shown, never touched.
  Pushes made while the same file had another name ("… (AutoRecovered).xlsb", "(Recovered)",
  "[Repaired]") count, and undos are taken into account. Read-only: one read per day sheet, one
  sheet at a time (the tool keeps answering). Day-sheet entries only (not header fixes or
  Labour Detail codes).
- **Save tracking**: each save from the tool records the newest push in the file. Opening a file
  that pushes from before this session never reached (saved into another copy, or never saved
  before a crash) shows an amber bar: "This file does not have 9 pushes made between 12 Oct and
  20 Oct … — Check and recover". It starts from the first save with this version, so older
  gaps (like the one in November) are found with Recover… itself.
- Tests: lost / present / changed on the made-up workbook, putting a lost entry back and pushing
  it, pushes under the recovered copy's name, save tracking; `e2e/recovery.cjs` (screen flow).

## Excel's recovered copy: said on every page; never saved somewhere hidden (26 Nov 2026)

From a log of 5–26 Nov, after "the PC froze and I lost data": from 17 Nov 18:12 the tool had been
working on **"… Supply(AutoRecovered).xlsb"**, the copy Excel opens after a crash, not the
workbook file. Every push and save for nine days went into that copy; the file "… Supply.xlsb"
stayed as it was on 17 Nov. Opening the file again on 26 Nov looked like lost work.

- **A red banner on every page** while the open workbook is Excel's recovered copy ("(Auto-
  Recovered)", "(Recovered)", "[Repaired]") or has never been saved to a file: it says where
  pushes and saves actually go, that the workbook file is not updated, and what to do (in Excel,
  File › Save As over the workbook file, then choose it again).
- **No saving into a hidden place**: a workbook never saved to a file has no folder, and the Excel
  library then saved it in the tool's own working folder (where nobody looks). Saving such a
  workbook is now refused, saying to use File › Save As first; auto-save says it is waiting.
- The status now carries the workbook's file path and whether it is a recovered copy.
- Tests: the refusal, the recovered-copy names; `e2e/recovered-banner.cjs` (status faked): the
  banner on every page, none for the normal file.

## Auto-save done by the tool itself, also for changes typed in Excel (26 Nov 2026)

Reported: the workbook was not saved automatically; the PC froze, had to be restarted, and some
work was lost.

- **The gaps**: auto-save ran in the browser page. It saved only when the page noticed a write:
  a write the page did not follow (medical leave, employee codes, added activity codes, time
  cards) waited for its status check, which pauses while the tool is minimised or behind Excel.
  So after a push and a switch to Excel the save could wait until you came back. And nothing
  typed straight into Excel was ever saved by the tool.
- **Now the tool saves by itself**, whether the page is open, hidden or closed:
  - a few seconds after any write by the tool (push, undo, header fix, codes, medical leave…);
  - every 2 minutes, if Excel says the workbook holds unsaved changes, including ones typed in
    Excel;
  - only while no push or read is running; Excel busy (a cell being edited, a dialog open):
    tried again 30 s later, and the status bar says "Auto-save waiting".
- The **Auto-save** tick beside "Save Excel file" is now the tool's own setting (kept in its
  settings file, so it holds with the page closed). On unless turned off. "✓ Saved 10:42" shows
  the tool's latest save. The backup made before the first write of the session is untouched.
- Tests: saved after a push without the page, the switch, Excel's own unsaved changes, Excel busy
  (retried, said); `e2e/autosave-no-page.cjs`: a push through the API with no page open is saved
  within seconds.

## SQL panel: HAVING with a name from the SELECT list; a clear word on sub-queries (25 Nov 2026)

Asked: the SQL to list workers who worked 20 days or less.

- **Fixed**: `HAVING days <= 20` after `COUNT(DISTINCT day) AS days` checked the day column (also
  called "days") instead of the count, so workers with more days came back too. HAVING now looks
  at the names given in the SELECT list first, as ORDER BY does.
- A query inside another (`IN (SELECT …)`) is not supported: it now says so, and points to the
  workers table's `days_worked` column (which also lists workers with no day at all).
- Unit tests with made-up data.

## The browser always loads the new screen after an update (23 Nov 2026)

Reported: after pulling the latest version the new "Ask supervisor at push" tick did not show.

- The page itself (index.html) was sent without a caching rule, so a browser could keep using
  an old copy for a while after an update, and an old copy loads the old screen. Now the page is
  checked with the tool every time it is opened ("no-cache"); the code files have their content's
  hash in their names and are kept by the browser as before (they never change).
- To pick up the new screen once, now: restart the tool and press Ctrl+F5 on the page.
- Test: the page answers "no-cache", the code files "immutable".

## Choosing a supervisor at push is optional (23 Nov 2026)

Asked for: make entering the supervisor optional, with a tick beside "Reload from Excel".

- **"Ask supervisor at push"** (tick beside Reload from Excel and Auto, remembered on this PC):
  ticked, Push asks "Whose manpower sheet is this?" as before; not ticked, Push writes at once,
  with no supervisor and no dialog. A correction of an entry pushed earlier with a supervisor
  still keeps that supervisor.
- Ticked unless turned off, so nothing changes until you untick it. Without a supervisor the
  entries do not show on the Supervisors page and the lost-time question (in the same dialog) is
  not asked.
- `e2e/ask-supervisor.cjs` (made-up data): off pushes at once without a supervisor, the choice is
  remembered, on asks again.

## Supervisors: "Manpower sheets entered" made clear: one day at a time (19 Nov 2026)

Feedback: the day-by-day grid did not look good or clear enough.

- **One day at a time** (the latest day entered, to start): a line per supervisor with a big
  coloured status: **✕ Not entered**, **! 1 of 2 sheets entered**, **✓ Entered · 2 sheets**
  (or day off / not started), the ones still to do first and shaded. Each line says how many
  sheets they usually hand in, the workers, whether it was checked against the paper, and has an
  **Open** button for the sheet. Over the list: "Tuesday, October 6 — 1 of 3 supervisors complete"
  with a progress bar.
- **A strip of the month's days** above it, each day coloured by how complete it is (green all
  in, amber some, red none) with "2/3"; click a day to see it.
- **Whole month**: the grid is still there behind a switch, with bigger cells (✓, 1/3, ✕), the key
  above it, and day numbers that open that day.
- Days with entries but no supervisor given (pushed before the tool asked, or typed in Excel) say
  so instead of looking like a day off. Light, dark and phone widths checked.
- `e2e/supervisor-calendar.cjs` updated: the day list and its order, the day strip, switching
  days, the month grid and Open.

## Supervisors: manpower sheets entered, day by day (18 Nov 2026)

Asked for: a diagram on the Supervisors page showing, for each day, whether each supervisor's
manpower sheets were entered, knowing some supervisors hand in several sheets a day and others one.

- **A grid at the top of the page**: one row per supervisor, one column per day sheet.
  - **Green with a number**: that many of the supervisor's sheets entered that day (a sheet is
    one push with that supervisor).
  - **Amber "1/3"**: fewer than the supervisor usually hands in. "Usually" is the number seen most
    often for them this month, shown by the name (Kamal ×2), so a supervisor with three sheets a
    day and only one entered stands out as much as one with none.
  - **Red "–"**: nothing entered on a working day, between the supervisor's first sheet and the
    last day anyone has entered.
  - Grey: Sunday / holiday with nothing; dashed: not entered yet.
  - A small ✓ / ! on a cell: checked against the paper / does not match.
- **The line at the top** says it for the latest day: "Sheet 17 (Mon 17 Nov): 4 of 6 supervisors
  complete · still to enter: Nimal, Saman". A **Complete** row under the grid gives it for every
  day (green when all are done), and **Gaps** at the end of each row counts that supervisor's.
- **Click a cell** to open that supervisor's sheet for that day below.
- A correction pushed later with the same supervisor counts as another sheet (said in the key).
- `e2e/supervisor-calendar.cjs` (made-up pushes): two sheets a day, one sheet, a short day, a missing
  day, the summary line, and the click.

## Export to Excel no longer fails with error 500 on odd characters (18 Nov 2026)

Reported: with four workbooks ticked, "Export for the QS" in the BP bill check gave "Internal
Server Error 500".

- **The cause**: a control character in one cell (an invisible character, e.g. pasted into a
  worker or business partner cell from another program). The library that writes the .xlsx
  refuses the whole file for one of them. Four workbooks together make one far more likely.
- **Fixed**: such characters are dropped from every exported cell, column title, note and sheet
  name. This covers every "Export to Excel" in Analysis, which all use the same export.
- Also: up to 250 sheets (was 50; the BP bill check makes one per business partner), and sheet
  names Excel refuses are adjusted (an apostrophe at either end; "History", which Excel reserves).
- Test with made-up values: control characters in names, notes and sheet names, odd sheet names,
  84 sheets; the file opens and the text is kept without the bad characters.

## Several workbooks together: the tool keeps answering while the others are read (18 Nov 2026)

From a log of 17 Nov (four workbooks open: Indian, Sub Contract, Company, Supply) and a report of
errors while trying the BP bill over them. The log itself had no failed request for it (it only
records server errors and slow calls), but one weakness fits:

- Reading the other workbooks for Analysis (advanced mode) was one long job per workbook on the
  Excel thread: every day sheet not read yet, through Excel. With three live workbooks on an
  office PC that is a minute or more, and since 16 Nov a job over 15 s makes every other request
  answer "Excel is busy…" at once: the status, the automatic reload, the checks of waiting
  entries. Now each workbook is read one sheet per job, so the rest of the tool keeps answering
  in between.
- Test: the other workbook's sheets read slowly; a day request in the middle is answered (it was
  "Excel is busy" before the change).

## "Whose manpower sheet is this?" scrolls on small screens (17 Nov 2026)

Asked for: the supervisor pop-up at push should scroll on smaller screens.

- The dialog now fits the window and scrolls as a whole (the supervisor list, the typed name,
  the lost-time reasons); the **Push** button stays pinned at the bottom, always in view.
- Short windows (laptops at 600 px or less, zoomed in) give the supervisor list a little less
  height; on a phone the Push button is full width and the margins smaller.
- `e2e/supervisor-dialog-small.cjs` (made-up data, 40 made-up supervisors, lost time open):
  1366×600, 1280×520, 1280×420, 390×700 and 360×560 — the dialog fits, scrolls where needed, the
  last lost-time reason can be reached and Push is in view after choosing a supervisor.

## SQL panel: a misspelt name after != or NOT IN stops the change (17 Nov 2026)

Asked: is "not equal" there (UPDATE … WHERE code = '03-11-00-00' AND calling_name != 'INB-01')?

- Yes: `!=`, `<>` and `NOT IN (…)` leave workers out, in UPDATE, DELETE and SELECT.
- **New safety check**: a name after `!=`, `<>` or `NOT IN` that is no worker in Labour Detail (a
  typo such as 'INB=01') leaves nobody out, so the UPDATE would also change the very worker it
  was meant to spare. Now an UPDATE or DELETE stops instead: "'INB=01' is not a calling name, so
  it leaves nobody out (did you mean INB-01?). Nothing was changed: correct the name and run it
  again." A SELECT says the same as a note.
- Unit tests with made-up names.

## Workbooks with employee numbers as calling names now work (17 Nov 2026)

Asked: why one company's November workbook did not work with the tool. Checked read-only.

- **The cause**: its calling names are employee numbers ("1234"), not "INB-01". Labour Detail holds
  them as text, but on the day sheets the block's formula shows them as **numbers**, and the tool
  took only text there as a name (a number in that cell usually means a reference to a blank
  cell, which Excel shows as 0). So every worker on every day sheet looked nameless: no entry
  matched Labour Detail, nothing could be shown, checked or written.
- **Fixed**: a whole number in a block's calling-name cell is read as its text ("1234"), in the
  file reader and when Excel is read live and before a write (the "is this still the same worker"
  check). 0 still means no name.
- **Check**: number-only calling names are no longer reported as "does not follow the INX-00
  format" (93 warnings on that workbook).
- Still reported on that workbook, as warnings (nothing blocked by them): its employee codes look
  like "A1234" / "AB123", not X##### or XIN###; and one BLOCK to look at: sheet 24 says Holiday
  while the 24th is not in the holiday list (confirm it on the start page, or fix the cell).
- Tests with made-up numbers: the reader, the name match, the check. The workbook itself is not in
  the repository.

## Analysis, advanced mode: several workbooks together, above all for the BP bill (16 Nov 2026)

Asked for: an advanced mode in Analysis for the data of several workbooks, especially the BP bill.

- **Workbooks: this one ▾** (Analysis header, when more than one workbook is open in the tool):
  tick other open workbooks of the same month (e.g. Supply + Company 02) to analyse them together
  with this one. Remembered on this PC; "↻ Read them again" after changes in Excel; "Only this one"
  goes back. Read-only: Excel is not changed. A workbook of another month cannot be ticked (the
  days would not line up).
- **Every view covers them all**: the totals, trades, places, programme, overtime, fatigue,
  export… Each workbook keeps its own business partners, trades and standard rates. A calling
  name used in two workbooks shows "AAA-01 · Supply" so two people are never added up as one. A
  **Workbook** filter (and chip) shows one of them; ← Back undoes it like any filter.
- **BP bill check**: a table of **billable worker-days by business partner and workbook** (who bills
  what, in which workbook, and how many workers to check), a Workbook column in each business
  partner's list, workers with no business partner kept per workbook, and a new check, **same
  day in another workbook**: the same employee code with an entry on the same day in two
  workbooks (one person billed twice?). "Export for the QS" adds the workbook column and a "By
  workbook" sheet.
- Server: `GET /api/combined?name=…` gives each open workbook's Labour Detail, days and supervisors
  (from the tool's copy where read already). Tests: server, analysis unit test (merge, names kept
  apart, the filter, the new check), `e2e/analysis-books.cjs` (made-up data).

## "Lost connection to Excel" on an office PC: a busy Excel no longer looks like a lost one (16 Nov 2026)

From a colleague's log file (version 1.0.0, 31 Oct – 16 Nov). What happened, several times a day:
one call into Excel did not come back while Excel was busy (14 minutes once): a dialog or
message box open, a cell being edited, or a long calculation. Every other request (the status
every 10 s, the day, the checks) queued behind it on the one Excel thread, up to 41 of them, and
each gave up after 2 minutes, so the screen said Excel was not answering. Restarting the tool did
not help while Excel was still busy (listing the open workbooks took 72–84 s).

- **The status answers at once while Excel is busy**, from the last status, with how long Excel
  has been busy: the bar shows **"Excel busy 45 s · waiting (check Excel for an open dialog)"**
  instead of an error. The connection is still there; nothing is lost.
- **No pile-up**: while Excel has not answered a call for 15 s, new requests are told at once
  "Excel is busy … check Excel for an open dialog … nothing is lost" instead of queueing for 2
  minutes each. Everything works again as soon as Excel answers.
- **One status check at a time** from the page (they no longer stack up while Excel hangs).
- **"Member not found"** (what a busy Excel answers some calls with) is now retried as "busy",
  not reported as an error; **"The interface is unknown"** (Excel closing) means Excel was closed.
- **Excel closed** (in the evening): said as "Lost the connection to Excel. Is the workbook still
  open?", no longer "no sheet 'Labour Detail' in the workbook".
- **Fixed**: a blank cell (only spaces) in Labour Detail's activity-code list broke the place
  names page ("'NoneType' object has no attribute 'split'"), seen in the same log.
- Already in newer versions than 1.0.0: the status check calls Excel at most every 30 s and not at
  all while the tool is behind Excel. That PC should get this build.
- Tests: a read held for seconds on the made-up workbook: the status answers within a second with
  the busy time, a day read is told "busy" at once, and all is normal after; the new error codes.

## Analysis: Back undoes the last filter or tab change (16 Nov 2026)

Asked for: after filtering in Analysis there was no way back except reloading the page.

- **← Back** at the start of the filter bar undoes the last change, one step at a time: a filter
  set from a drop-down, a chart or a table row (e.g. clicking a Gantt row), a chip removed, "Clear
  filters", or another tab. Greyed out when there is nothing to go back to.
- **The browser's Back and Forward buttons** (and the mouse's back button) do the same, with no
  page reload. Back past the first step leaves Analysis for the page before, as usual.
- `e2e/analysis-back.cjs` (made-up data): three steps undone by ← Back and the browser's Back,
  Forward brings one back, and the page is never reloaded.

## Automatic save and reload from Excel (16 Nov 2026)

Asked for: "Save Excel file" and "Reload from Excel" should happen by themselves. (The automatic
program updates added just before were taken back out: not wanted yet.)

- **Auto-save** (switch beside "Save Excel file", on unless turned off on this PC): a few seconds
  after the tool writes to Excel (a push, an undo, a header fix, codes), the workbook is saved, as
  the button does. Never while a push runs. Excel busy (a cell being edited, a dialog open): the
  bar says "Auto-save waiting" and it tries again 30 s later, quietly. The status bar shows
  "✓ Saved 10:42". The backup made before the first write of the session is kept as it was.
- **Auto reload** (switch "Auto" beside "Reload from Excel", on unless turned off): Labour Detail
  and the open day are read again when you come back from Excel (as before) and now also every
  2 minutes while the tool is on screen. The other days of the month are read again about every
  10 minutes, one at a time, only while nobody has typed for a minute; it stops as soon as someone
  types or a push starts. Unchanged sheets cost nothing (the "not modified" answers); a change
  re-checks the waiting entries. "read 10:42" beside the switch says when.
- "Reload from Excel" stays for an immediate full read.
- `e2e/auto-save-reload.cjs` (made-up data, clock fast-forwarded): saved by itself after a push;
  switched off it stays unsaved; an entry written behind the page's back shows up within 2 minutes.

## Manpower sheet: code suggestions, remove a code, rows that stay put (15 Nov 2026)

Asked for: on the manpower sheet, a code added there got no suggestions, a code could not be
removed, and the rows kept re-ordering themselves, which was disorienting.

- **Suggestions for "+ code"** (and when changing a code): the workbook's activity codes with
  their description and place, the codes already used that day first, then the most used this
  month. Type part of a code or of its description; picking one from the list adds the row at once.
- **Remove a code row**: a ✕ beside the code (shown when you point at the row). A row nobody is
  ticked on goes at once; a row with workers on it asks first ("Take 03-20-00-00-C-8 off AAA-01?"),
  and their worked hours go to their other codes. Not shown for a code a worker already in Excel
  (grey) has.
- **The rows stay where they are**: a code keeps the row it first appeared on and new codes go to
  the bottom. Ticking, unticking, changing hours or renaming a code never moves the rows.
- `e2e/sheet-codes.cjs`: the suggestions, the row order through ticks and unticks, removing an
  unused row and a used one.

## The manpower sheet under the SQL panel (14 Nov 2026)

Asked for: an SQL UPDATE or INSERT goes to the manpower sheet, but that is on another tab (Entry);
put it in the SQL tab.

- **The waiting entries show right under the SQL panel** (Codes & registration → SQL & data):
  the manpower sheet, its checks (Waiting to go to Excel) and **Push**, the same as on the Entry
  page. Adding changes to the waiting list scrolls down to them; "Go to the manpower sheet ↓"
  does the same.
- **Push from there**: the supervisor question, the push and its result all stay on the SQL tab.
  Discard sheet, Move to another day, the confirmations and Remove work there too.
- **Edit** on a waiting entry still opens it in the entry form (the tool goes to the Entry page).
- The section shows only while something waits (or after a push, with its result).
- `e2e/sql-supervisor.cjs`: an UPDATE is checked and pushed from the SQL tab, and is in Excel.

## Codes with no ending are a place too, named by the office (14 Nov 2026)

Asked for: an activity code with no place ending (03-11-00-00, not -P, -C-1, -C-8) is not "no
place"; let the user decide which place it is.

- **"no ending" is a row in the place names**, on the start page and on Codes & registration
  (Trades, places & activity codes), with an example code, the lines used this month and the code
  count. Name it like any ending, e.g. "Main building". It is asked once per project like the
  others, and kept for every workbook of the project.
- **Everywhere a place is shown it follows**: the entry screen's code hint ("Concrete Forming ·
  Main building"), the SQL panel's place column, the site report and Analysis (By place, the
  place filter).
- **Before it has a name**, Analysis shows those hours as **"No ending (not named)"**, apart from
  **"No place"**, which now means only hours with no activity code at all.
- **Flowline**: once named, it is a level of its own, ordered with the other places.
- Stored under the key "_" (never a real ending). Tests: server, analysis unit test,
  `e2e/places-edit.cjs` (names it and checks the entry screen).

## Supervisors page: one clear job, status first, plain words (14 Nov 2026)

Asked for: make the Supervisors tab more user friendly and easier to understand.

- **One sentence says what the page is for**: check each supervisor's day against their paper
  manpower sheet. The longer explanation is three numbered steps (Push → Open → Compare) under
  "How this works", folded away once read.
- **Four status tiles at the top**: To check, Doesn't match, Matches the paper, All sheets, each with
  its count. Click one to show only those sheets (they replace the Review drop-down).
- **Plain words**: "Not checked yet", "✓ Matches the paper", "⚠ Doesn't match", "↻ Changed since
  checked" (was Not reviewed / Problem / Changed since review), as coloured pills.
- **The question sits above each sheet**: "Does this match Kamal's paper sheet for Sun, Oct 4?"
  with **✓ Yes, it matches** and **⚠ No, something is different…**. "No" opens a note box right
  there (no pop-up window). "Undo my answer" replaces "Take back the review".
- **Table**: status is the first column; click anywhere on a row (or Open ▾ / Hide ▴, now on every
  row) to open that sheet. "Changed in Excel" says how many workers.
- **Filters**: Find comes first with a wider box; "Clear filters" appears when any is set, also on
  "No sheet matches."
- **No sheets yet**: three steps to get the first one. Entries with no supervisor stand out in an
  amber note. The name list is "Manage supervisor names".
- Light and dark checked; `e2e/supervisors.cjs` updated for the new wording and the note box.

## Undo puts the entries back on the manpower sheet (14 Nov 2026)

Asked for: when undoing, load the entries into the manpower sheet first, so they can be edited and
pushed again, or the sheet discarded.

- **Undo no longer loses the work.** Undoing a push takes its entries out of Excel as before, and
  puts them back on the manpower sheet as they were pushed (times, activity lines, additional,
  remark). There you can correct them and push again, or press **Discard sheet N** to drop them.
  The tool goes to the entry page and that sheet; the message says how many came back.
- An undone correction comes back marked to replace: pushing it again replaces the entry the
  undo brought back, as the first push did.
- A worker already waiting on that sheet is kept as it is (not replaced); the message says so.
- A push that cleared a worker brings nothing back. Header fixes, employee codes and new workers
  undo as before.
- `e2e/undo-to-sheet.cjs` (made-up data): push, undo, edit, push again, undo, discard.

## Lighter on a busy office PC: fewer Excel reads, an indexed log, less redrawing (14 Nov 2026)

Asked for: the tool is too heavy on an 8 GB, 10th-gen i5 PC that also runs two or three
workbooks, and it slows down over a long day. Measured on made-up data with the CPU slowed 4×.

- **Unchanged Excel reads cost the screen nothing.** Labour Detail and each day sheet now come with
  a fingerprint (ETag). Back from Excel, the tool still checks the sheets, but when nothing changed
  the server answers "not modified". The screen keeps what it has: nothing is parsed or drawn
  again, and Analysis and the suggestions are not worked out again.
- **Fewer calls into Excel.** The status check (every 10 s) pauses while the tool is minimised or
  behind Excel, so it no longer waits on Excel while you type there, and it asks Excel for the
  workbook name at most every 30 s. Switching back from Excel re-reads at most every 10 s (was 3 s).
- **The audit log is indexed and in WAL mode.** The log keeps every month of every workbook, so it
  only grows. It now has indexes for this workbook's batches, the supervisors list, owners by
  push and undo lookups, and the history file has an index for its quantities. WAL journalling
  with normal sync makes a push's log write about 5× faster on disk, with no risk to the file.
  Query statistics are refreshed on start and close.
- **Analysis opens faster.** Number and date formatters are made once instead of on every label
  (thousands per chart). The month's data is kept between visits and is no longer worked out twice
  (before and after the supervisors arrive). Opening Analysis: 3.7 s → 1.3 s of busy time at the
  slowed speed; opening it again: 0.6 s.
- **A smaller server.** The Excel-export library (with numpy and Pillow) loads only when you export:
  about 25 MB less memory all day and a quicker start (198 → 174 MB on the big made-up month).
- `e2e/soak.cjs` takes `CPU_SLOW=4` (an office PC) and `NO_RELOAD=1` (a whole day without
  reloading the page). Eight days of 40 workers: memory and timings stay flat.

## As-built programme: calmer default, one colour language, a readable flowline (13 Nov 2026)

Asked for: less density, an easier Gantt, the same colours across the four charts, a cleaner
flowline, and stronger headers with the help tucked away.

- **The Gantt and the manpower histogram lead.** The S-curves and the flowline sit under
  **Deeper analysis**, each opened with its own switch (+ S-curves, + Flowline), closed at first and
  remembered on this PC. More space between the sections.
- **Gantt**: rows a little taller with the code on one line and its description (up to 44
  characters) under it in a wider label column; alternate rows faintly shaded; Sunday and holiday
  columns much fainter; hours right-aligned in bold with "peak" quieter beside them. The tooltip
  gives the description, the place, the dates (3 Oct – 20 Oct), the days with work, the hours and
  the peak. Compact: 18-px rows with the code only (the description in the tooltip).
- **One colour per activity**: an activity (the code without its place) has the same colour in the
  S-curves and the flowline: the six with most hours get their own, the rest the grey of "Other".
  In the S-curves the same activity at a second place is dashed; "All work" is the thick light
  line. The Gantt stays one colour (crew size as shade); the histogram keeps the trade colours.
- **Flowline**: the 5 activities with most hours by default (3, 5 or 7); heavier lines for the
  biggest; a shaded band for every other place and bold place names; hover a line or its legend
  entry to pick that activity out (the others fade), click the legend entry to keep it picked out.
  The place order is a clear panel ("bottom to top, as the work moves").
- **Headers**: the explanations fold under "How this works" on each chart (open on the first
  visit); Save image stays at the right of every chart header. The histogram's daily totals are
  smaller and lighter.
- Tests: `programme` opens the two deeper charts and checks they start closed; programme, analysis,
  rupees and lost-time pass on made-up data. `site-report` fails as before (date-dependent).

## Analysis overview: hierarchy and colour with meaning (13 Nov 2026)

Asked for: stronger tiles, colour that says something, a softer chart, the two lists as equal
partners, and a quieter header.

- **Tiles**: the number bright and heavy, the label next, the note small and muted; more padding
  and gap. Hours worked and headcount carry a teal edge and a larger number; overtime is warm
  amber; unallocated hours (ZIDLE) turn coral at 5% or more of the hours and stay quiet grey below.
  A tiny share reads "<0.1%" instead of "0%".
- **Headcount chart**: the Saturday, Sunday and holiday columns are fainter (also in saved images).
- **Top activities / Hours by trade**: stronger titles; "all →" and "by trade →" underline on
  hover; values right-aligned with even figures and each item's share beside them; the bars are
  thicker and share one scale within each list (the largest item fills its bar).
- **Header**: the note is one short line (the full sentence on hover) and hidden in Compact.
  Compact also tightens the tabs, the tiles, the card titles and the tables.
- **Filters that match nothing**: "Nothing matches these filters" with what was filtered and
  "Clear all filters", instead of a page of zeros.
- Tests: analysis, rupees, programme, productivity, fatigue, lost-time, bp-check and supervisors
  pass on made-up data.

## Entry screen: one focused stage (13 Nov 2026)

Asked for: a tighter form with quieter optional fields, a Worker box with more presence and a
clear confirmation, a stronger "This day so far" panel, a lifted entry card with better input
contrast, and a success moment after Add. Same fields, order, keys and suggestions.

- **Entry card lifted** off the page (dark: a lighter card, inputs a step lighter with clearer
  edges); every box gets an orange focus ring that eases in.
- **Worker box**: taller, larger text, a thicker border. A picked worker shows as a confirmation
  chip with a green ✓ (calling name, name, trade, employee code, this month's days and hours).
- **Optional fields**: under a dashed "Optional" divider, with smaller muted labels and smaller
  boxes. They stay visible because the dinner rule fills them (-1 and "dinner").
- **Add worker** stays the one strong button; Clear is a quiet outline. After each Add:
  "✓ INB-01 added to the manpower sheet" beside the buttons for about 2.5 seconds, and the new
  row on the manpower sheet flashes green once.
- **This day so far**: the count large; hours worked and overtime as a pair of tiles (overtime
  with its share of the hours) and a thin overtime bar; Waiting below in small print. The panel
  has a left accent (orange; green, amber or red while a worker is being checked).
- **Day header**: "Saturday, October 31, 2026 · Sheet 31 · 12 entered"; the day-type badge shows
  only when it says more than the date (a holiday, a Normal Day on a Saturday, none). Reload from
  Excel is quiet until hovered.
- **Key hints**: one smaller, quieter line (full strength on hover).
- Motion is off for people who ask their system for reduced motion.
- Tests: `reload` reads the new "12 entered". On made-up data these pass: dinner, suggest-fill,
  reload, queue-restore, month, discard-sheet, manpower-edit, daylist-order, move-sheet,
  sheet-codes, supervisors, lost-time, medical-days, suggest-log, and soak (11 days × 40 workers,
  about 40 ms a pick, no errors). `next-and-crew` and `mates-by-trade` fail the same way on the
  previous code (their made-up "previous month" depends on today's date).

## Codes & registration: trades, places & activity codes, a design pass (13 Nov 2026)

Asked for: clearer hierarchy, places that look intentional rather than unfinished, softer colours
with orange only for the main actions, easier tables, tighter trades, and the code adder joined to
the code table.

- **Hierarchy**: card titles larger with a thin orange bar, and a count beside each (6 letters,
  0 named, 3 described by you, 207 in the list). The long explanations fold under **How this
  works**: open on the first visit, then remembered per card on this PC once folded.
- **Places**: endings that need a name come first under "Need a name (n)", then "Named". An
  All / Need a name switch with counts. Empty boxes read "Name this place…" with a dashed amber
  border, so they look like a to-do, not missing data. The default list is the endings used this
  month or named ("Show n more" for the rest, and back). Usage right-aligned with even figures.
- **Colours**: the dark theme's page is a soft blue-grey (#14171d) and cards sit lighter
  (#1d212a) with a shadow, across the app. On this tab orange is only the Save buttons: "Back to
  the tool's list", "Show more" and the ✕ buttons are quiet text; the switch is neutral.
- **Tables**: header rows set apart (shaded, with a rule); the code table's header stays at the top
  while its list scrolls; a soft hover on rows; "Used this month" right-aligned.
- **Activity codes**: a larger search box with "Showing n of N", the "Also codes not used this
  month" switch as a chip with its count, and **Add activity codes** joined under the table as one
  group.
- **Trades**: the letters as round chips; "Back to the tool's list" asks before replacing the
  letters.
- **Recent batches**: lighter and smaller under the configuration cards on this tab.
- Tests: `trade-letters` accepts the new question; `places-edit`, `trade-letters`,
  `descriptions`, `sql-panel`, `supervisors` and `analysis` pass on made-up data.

## SQL panel: the functions of the common databases (12 Nov 2026)

Asked for: every SQL function usable in any relational database.

- **223 functions** (`frontend/src/sqlfuncs.ts`), under each database's own names where they
  differ (MySQL / MariaDB, PostgreSQL, SQL Server, Oracle, SQLite): IFNULL / ISNULL / NVL,
  SUBSTRING / SUBSTR / MID, LEN / LENGTH, DATEADD / DATE_ADD, GETDATE / NOW, CHARINDEX / INSTR /
  LOCATE / POSITION / STRPOS, STRING_AGG / GROUP_CONCAT / LISTAGG, and so on.
  - String (51): CONCAT, CONCAT_WS, LEFT, RIGHT, LPAD, RPAD, TRIM (LEADING / TRAILING / BOTH …
    FROM), REPLACE, TRANSLATE, REVERSE, REPEAT, SPLIT_PART, SUBSTRING_INDEX, STUFF, OVERLAY,
    INITCAP, SOUNDEX, DIFFERENCE, LEVENSHTEIN, REGEXP_LIKE / REPLACE / SUBSTR / INSTR / COUNT, HEX,
    base64, FIELD, ELT, FIND_IN_SET, …
  - Number (43): ROUND, CEIL, FLOOR, TRUNC, MOD (and %, MOD, DIV), POWER, SQRT, EXP, LN, LOG,
    LOG10, LOG2, trigonometry, GREATEST, LEAST, GCD, LCM, FACTORIAL, WIDTH_BUCKET, ISNUMERIC, …
  - Date and time (60): YEAR … SECOND, EXTRACT, DATE_PART / DATEPART, DATENAME, DAYNAME,
    WEEKOFYEAR, WEEK, LAST_DAY / EOMONTH, DATEADD, DATE_ADD / DATE_SUB with INTERVAL, ADD_MONTHS,
    DATEDIFF (both forms), TIMESTAMPDIFF, MONTHS_BETWEEN, TIMEDIFF, AGE, DATE_TRUNC, DATE_FORMAT,
    STRFTIME, TO_CHAR, MAKE_DATE / DATEFROMPARTS, NOW / GETDATE / CURRENT_DATE, …; date +
    INTERVAL 7 DAY, date + 3 (days), date - date (days). The in / out columns are clock hours and
    the time functions read them: HOUR(out), TIMEDIFF(out, in), TIME(out).
  - Conditional and NULL: CASE (both forms), IF, IIF, COALESCE, NVL2, NULLIF, DECODE, CHOOSE, …
  - Conversion: CAST(x AS type), TRY_CAST, x::type, CONVERT (SQL Server with styles, and MySQL),
    TO_NUMBER, TO_DATE, TO_TIMESTAMP, STR_TO_DATE, FORMAT (MySQL and .NET patterns), …
  - Aggregates (34): COUNT, SUM, AVG, MIN, MAX, GROUP_CONCAT (DISTINCT, ORDER BY, SEPARATOR),
    STRING_AGG, LISTAGG … WITHIN GROUP, ARRAY_AGG, STDDEV / VARIANCE (sample and population),
    MEDIAN, PERCENTILE_CONT / DISC, MODE, BOOL_AND / OR, CORR, COVAR, REGR_*, and FILTER (WHERE …).
  - Window functions: ROW_NUMBER, RANK, DENSE_RANK, PERCENT_RANK, CUME_DIST, NTILE, LAG, LEAD,
    FIRST_VALUE, LAST_VALUE, NTH_VALUE, and every aggregate with OVER (PARTITION BY … ORDER BY …
    [ROWS / RANGE BETWEEN …]), also after GROUP BY (SUM(SUM(hours)) OVER ()).
  - Operators: REGEXP / RLIKE / ~ / ~* / SIMILAR TO, ILIKE, IS [NOT] DISTINCT FROM, <=>, IS TRUE,
    %, DIV, MOD, || and + for joining texts; ORDER BY … NULLS FIRST / LAST.
- **SELECT without FROM** (or FROM dual) to try functions: `SELECT UPPER('abc'), NOW()`.
- **In the panel**: a Functions list under the tables (by kind, with a search box; hover for the
  signature and what it does, click to put it in the query); functions coloured in the editor;
  Ctrl+Space completes any function name or alias; the help line explains a function under the
  cursor; a misspelt name says "Did you mean UPPER?". Functions also work in UPDATE … SET and
  WHERE (changes still go to the waiting list).
- Worked-out numbers show as computed (ROUND(PI(), 4) = 3.1416); column values still show to 2
  decimals.
- Not included: functions on things these tables do not hold (JSON, XML, spatial, full-text,
  encryption and hashing, sequences, system and session functions of a server).
- Tests: 8 new SQL unit tests checking about 250 function results; e2e `sql-functions.cjs` (made-up
  data). `sql-panel` and `sql-supervisor` still pass.

## SQL panel: supervisors (12 Nov 2026)

Asked for: `SELECT * FROM entries WHERE supervisor = "Kamal";` and
`UPDATE entries SET code = "03-20-00-00-P" WHERE code = "03-20-00-00" AND supervisor = 'Kamal';`.

- **`supervisor` column** on `entries` and `activities`: whose manpower sheet the entry was pushed
  from (the Supervisors page's record, latest push of each entry); empty for entries typed straight
  into a day sheet. Aliases: foreman, owner. Compared without regard to case, like the other text
  columns; it works in WHERE, GROUP BY, ORDER BY, IN (…), LIKE and IS NULL.
- **`supervisors` table**: supervisor, days, entries, workers, hours, first_day, last_day.
- **Double-quoted values**: `supervisor = "Kamal"` reads "Kamal" as text, as MySQL does, when it is
  not the name of a column (`"supervisor" = "Nimal"` still compares the column with the text).
- **Help when nothing matches**: `supervisor = 'Kamall'` says who there is ("did you mean Kamal?");
  part of a name suggests `LIKE '%Kam%'`; with no supervisor pushed yet it says so. Completion after
  `supervisor =` offers the supervisors' names. Three new examples in the Examples list.
- **`supervisor` cannot be SET**: it records whose paper the entries came from; the message points
  to Supervisors → Reassign for moving a sheet to someone else.
- **Corrections keep their supervisor at push**: an UPDATE on Kamal's entries goes to the waiting
  list as before, and the push dialog now shows "2 of them are corrections to sheets pushed before:
  they stay with Kamal (2)"; the supervisor chosen gets only the new entries. When every entry is a
  correction no supervisor needs choosing ("Push 2 corrections, keeping Kamal"). "Give all to the
  supervisor chosen below instead" moves them as before. A lost-time reason given at push goes to
  each supervisor whose entries were on that sheet.
  - Backend: `POST /api/entries` takes `owners` ("sheet|calling name" -> supervisor) for entries
    that keep their own; the rest go to `supervisor`. Undo is unchanged.
- Tests: SQL unit tests for both statements, quoting, notes, the table and completion; a backend
  test for kept owners; e2e `sql-supervisor.cjs` (made-up data) pushes Kamal's and Nimal's sheets,
  selects and updates Kamal's entries, and checks the owners after mixed and corrections-only
  pushes. `sql-panel`, `supervisors`, `supervisor-order`, `lost-time` and `analysis` still pass.

## Analysis tab: visual system, sticky filters, clearer interactions (12 Nov 2026)

Asked for: a design pass on the Analysis tab, in this order: the visual system, a sticky header
with filter chips, progressive disclosure and empty states, chart micro-interactions, then dark
mode and accessibility.

- **Colours with meaning** (`styles.css`, defined on `:root` so saved chart images match):
  primary/selected is a deep teal (`--primary`); positive green, caution amber (overtime,
  fatigue) and critical coral (data problems) as tokens for both themes. Chart series `--c1..c6`
  re-picked to stay apart in light and dark; `--c7` stays the single grey for "Other". In the
  Analysis tab the selected tab, Hours/Rs, primary buttons and links use the teal; the orange
  stays the brand mark in the status bar and the rest of the app.
- **Spacing and numbers**: one 20 px gap between the major blocks, more padding in cards and
  tiles; the tile number is 30 px, medium weight, tabular lining figures, with label, note and
  definition stepping down; tiles stretch to fill the row. A **Comfortable / Compact** switch
  (remembered on this PC) tightens gaps and table rows and hides the tile definitions.
- **Sticky filters and tabs**: the filter bar and view tabs stay under the status bar while the
  page scrolls (not on narrow or short screens); the tabs scroll sideways in one row. Active
  filters show as **chips**, each with ✕ to remove it, next to "Clear filters".
- **Progressive disclosure**:
  - rows that open a breakdown show a caret (▸, ▾ when open), open with Enter or Space too, and
    the table says so under it;
  - As-built bars: hovering a row highlights it and shows "filter ⏵"; rows are keyboard
    focusable; Task timeline rows show a "filter" hint on hover. The tooltips say a click
    filters every view;
  - Productivity: a short empty state with the three steps when no code has a measured week; a
    one-time hint about the measured mile once quantities exist but no day is tagged as
    disrupted; a sentence explaining the measured mile above its table;
  - Supervisors: the tab is hidden until some sheet was pushed with a supervisor (a saved view
    shows an empty state instead);
  - Rs: the labour cost and cost per worker-day tiles get a **partial** badge when rates are
    known for under 100% of the hours.
- **Day charts**: Saturday, Sunday and holiday columns are tinted; days tagged as disrupted
  (Lost time) get an amber marker over the day number, on Overview, Daily manpower, Overtime,
  the manpower histogram and the fatigue trend. One tooltip per day gives the day type, each
  series, the total, the planned headcount with the difference, and whether it was disrupted.
- **Tables**: header rows stick inside scrolling tables, rows highlight on hover, numbers use
  tabular figures.
- **Accessibility**: a teal focus ring on everything focusable in the tab; chips, the spacing
  switch and the expandable rows work from the keyboard.

Not changed: the figures, filters and exports. Checked on the made-up demo workbook in light and
dark. The e2e tests for the Analysis views pass, except `site-report` and `history`, which fail
the same way on the previous code.

## BP bill check: against the BP Bill sheet and the supplier's claim (12 Nov 2026)

Asked for: the BP Bill comparison left open in roadmap #8, with an educated guess at the sheet's
layout until its real layout is known.

- **Against the workbook's BP Bill sheet** (Analysis → BP bill check): the sheet is read from
  the saved .xlsb with pyxlsb (Excel is not used), or from a copy of the workbook sent to the tool
  (.xlsb or .xlsx), and compared worker by worker and day by day with the day sheets.
  - Its **layout is found, not assumed** (`app/bpbill.py`): the header row with "Calling Name"
    (else the column full of calling names), day columns headed 1–31 or with dates of the month
    (in the header row or the row above/below), totals headed "Total days", "Total hours",
    "Amount", a business partner column, and whether the day cells hold hours or day counts (only
    1 and 0.5 values). What was found is shown ("header row 6, calling names in B, days 1–31 in
    E–AI (day counts), total days in AJ") with any notes, and **Correct the layout** sets the
    header row, the calling-name, day-1 and total-days columns and what the day cells hold (kept
    per kind of workbook; "Back to finding it" undoes it).
  - Differences listed: days counted on the BP Bill under 6 h on the sheets (or 6+ h not
    counted), hours that differ, total days against the days at 6+ h, workers billed with no hours
    and workers with 6+ h days missing from the bill. Calling names match with or without the
    hyphen.
- **Against the supplier's claim**: a file (.xlsx or .csv) with Business partner, Calling name,
  Days billed, Hours billed (optional), columns found by their headings, and a blank template to
  download. Each worker against the days at 6+ h on the sheets (more or fewer days, hours that
  differ, billed with no hours), and that partner's workers on the sheets missing from the claim.
- API: `GET /api/bp-bill/check`, `POST /api/bp-bill/check-file?filename=`, `POST
  /api/bp-bill/layout`, `POST /api/bp-bill/claim?filename=`.
- Tests: `backend/tests/test_bpbill.py` (the guessed layout, another layout with day counts,
  dates and no "Calling Name" heading, nothing found, differences, the claim, the API with a
  workbook copy and a hand correction), `e2e/bp-bill.cjs` (made-up BP Bill with a planted mistake
  and a claim with an over-claim). Only made-up sheets: the real layout is still to be confirmed.

## Phase 0 cleanup: soak test, flaky test, README (12 Nov 2026)

Asked for: the roadmap's Phase 0 cleanup before people depend on the tool.

- **`e2e/soak.cjs` works again**: the command step uses the SQL panel (Ctrl+K, a query and a
  command) instead of the old command box, a day also opens Analysis, and the entry keystrokes
  take the first suggestion with ↓ when the activity box is not filled (since the box is filled
  only when the crew agrees). Full run (11 days × 40 workers, made-up data): every worker
  queued, push 0.3–0.7 s, server memory flat at 196–199 MB, page heap 8 → 11 MB, no errors. The
  slow rise in event listeners is per row of lists that really grow (batches, days); window and
  document listeners stay constant (checked).
- **`e2e/next-and-crew.cjs` is no longer flaky**: the fourth worker's keystrokes now wait for
  each step (the worker picked, then the activity box) and for the suggestion to settle before
  reading it; it failed about 1 run in 6 before, 10 of 10 pass now.
- **README** brought up to date: the SQL and commands window on Codes & registration → SQL &
  data, the keyboard flow with the "probably next" list and the confident fill, the manpower sheet
  and push (supervisor, lost time), medical leave days, a new section on Analysis, reports and
  sharing for the PM and QS (every view, standard rates, the site report, the evening report, the
  network viewer, code descriptions) and the files the tool keeps; the removed day builder is gone.

## Roadmap #10, sharing with the PM and QS: evening report to a folder, read-only viewer (12 Nov 2026)

Asked for: roadmap #10, both ways; the report in a shared folder for now (until IT opens the
network).

- **Site labour report** (`app/report.py`): one self-contained HTML page (opens in any browser,
  prints to PDF): the latest week against the week before (per day with work) and the month to
  date (hours, overtime, headcount, worker-days, unallocated hours, and labour cost when
  allowed), people on site by day and trade, how many worked over the 7-day hours limit, the top
  activities with descriptions, hours by trade, business partners' billable days, disrupted days.
  **No worker names or calling names, no figures per person**; rupees only when switched on
  ("at standard rates"). Built from the saved workbook file with pyxlsb (Excel is not used) or
  the practice copy.
- **Evening report to a folder** (Analysis → **Share with PM & QS**): the folder (a shared folder
  the PM and QS can open), the time (default 18:30), on/off, rupees on/off. While the tool runs, it
  writes `Labour report <kind> <date>.html` and `… latest.html` once a day after that time;
  **Write it now** and **Preview** buttons; the last file written and any problem are shown.
- **Read-only viewer on the office network** (off by default): with *Let colleagues open the
  read-only report from their PCs* on, the next start of the tool listens on the network and
  other PCs can open `http://<this PC>:8000/viewer`, the same report, live. **Other PCs get that
  page only** (every other address answers 403: no entry screen, no Excel, no writing). IT may
  need to allow port 8000 in Windows Firewall.
- API: `GET/POST /api/report/settings`, `POST /api/report/write`, `GET /viewer`.
- Tests: `backend/tests/test_report.py` (write now, no names in the file, rupees off by default,
  the viewer, other PCs only get /viewer, the evening scheduler writes once), `e2e/share-report.cjs`
  (settings, write now, files in the folder, /viewer); made-up data.

## Roadmap #9, month history: trends, the site's own norms, runs across the month end (12 Nov 2026)

Asked for: roadmap #9, keep every month so trends and the site's own norms become possible.

- **`history.db`** in the data folder (SQLite, `app/history.py`): each month entry by entry
  (calling name, person, trade, business partner, supervisor, times, worked hours, OT,
  unallocated hours, activity lines) and the month's quantities with their units. No names or ID
  numbers. Saving the same kind of workbook for the same month again replaces it.
- A month is read from the **saved workbook file with pyxlsb** (Excel is not used; save in Excel
  first; the tool says so when Excel has unsaved changes), or from the practice copy.
- Analysis → **Month history**:
  - **Save this month to history**, **Add a past month (.xlsb)** (any month's workbook, read
    and stored; the file itself is not kept), the months kept, and taking one out;
  - **Month by month**: hours and average headcount chart, and a table of hours, OT, OT share,
    worker-days, people, headcount, peak, unallocated hours, hours by trade and by the 12
    largest activities (with descriptions), for each kind of workbook;
  - **The site's own productivity norms**: hours per unit in every stored week with a quantity
    and hours, the median and range per code, and **Use as norm** (source "Site history").
- **Runs across the month end**: Fatigue & OT risk adds the days in a row each person had at the
  end of last month (from the history) to a run that starts on this month's first site day
  ("12 (+5 last month)").
- API: `GET /api/history`, `POST /api/history/save`, `POST /api/history/import?filename=` (the
  file as the body), `DELETE /api/history/{id}`, `GET /api/history/rows?ids=`,
  `GET /api/history/carry`.
- Tests: `backend/tests/test_history.py` (save, rows without personal data, replace, import,
  carry, delete), `tests/analysis.test.cjs` (trends, own norms, carried runs),
  `e2e/history.cjs` (made-up September and October books).

## Roadmap #8, BP bill check before the QS certifies (12 Nov 2026)

Asked for: roadmap #8, catch over-claims before a labour supplier's bill is certified.

- New Analysis view **BP bill check**, one card per business partner (Labour Detail column F;
  a workbook without one shows as one group):
  - workers, **billable worker-days** by the BP Bill's own rule (a day at 6 or more effective
    hours), the days with entries, hours, OT, Sunday/holiday days and, with rates, the cost at
    standard rates;
  - per worker (a BP Bill row is a calling name): days, billable days, days under 6 h (not
    counted), hours, OT, Sundays/holidays, cost, and **what to check**: double booking (W03),
    no employee code, long run (over the fatigue limit, roadmap #7) and **changed after
    review** (a supervisor's sheet checked against the paper, then changed);
  - only the workers to check by default; **Export for the QS**: a summary sheet and a sheet per
    business partner.
- `/api/master` workers carry `bp`.
- Not yet: the side-by-side with the workbook's own BP Bill sheet; it needs that sheet's layout
  (which columns hold the calling name and the day counts).
- Tests: `tests/analysis.test.cjs` (billable and short days, a row per calling name, every flag),
  `e2e/bp-check.cjs` (made-up data).

## Roadmap #7, fatigue and OT risk (12 Nov 2026)

Asked for: roadmap #7, long weeks shown as a risk to output, not only to compliance.

- New Analysis view **Fatigue & OT risk**:
  - Limits are **settings** (*Change limits…*): worked hours in any 7 days (default 60), overtime
    in any 7 days (20), days in a row without a day off (13), rest between shifts (8 h, as W02).
    Defaults until HR confirms them (the building trade's Wages Board decision or company
    policy). `POST /api/setup/limits`; `/api/master` carries `limits`.
  - Counts of people over each limit and Sunday/holiday worker-days.
  - **People over the 7-day hours limit, by day**: the site's fatigue trend.
  - **Why it matters for output**: the CII scheduled-overtime finding (50–60 hour weeks lost about
    12–14% efficiency over several weeks) and, once quantities exist (roadmap #6), this site's own
    productivity index in its high-overtime weeks against the others.
  - **By person** (over a limit, or everyone; searchable): most hours and most OT in any 7 days,
    days in a row, short rests between consecutive days (with the shortest rest), Sundays and
    holidays worked, and which limits are crossed; riskiest first.
- Rolling windows are 7 calendar days up to each day; a person's base and role calling names
  count together; a day with nobody on site breaks no one's run (as on Attendance).
- Tests: `tests/analysis.test.cjs` (7-day hours and OT, runs, rests, the trend), `backend/tests/
  test_rates.py` (limits saved and checked), `e2e/fatigue.cjs` (stricter limits flag more
  people); made-up data.

## Roadmap #6, productivity and unit cost: hours and Rs per unit against a norm (12 Nov 2026)

Asked for: roadmap #6, the QS's own language: Rs per m³ against the BOQ.

- New Analysis view **Productivity**:
  - **Quantities done (weekly)**: add 5–10 cost-significant codes (most hours first), each with
    its unit (m3, t, m2…), a norm in labour hours per unit and its source (BOQ, BSR, other), and
    the quantity done each week of the month. A block copied from Excel can be pasted (rows
    starting with a code go to that code). Quantities are kept per workbook (month); units and
    norms per project, so they carry on to next month. Excel is not changed.
    `POST /api/setup/quantities`; `/api/master` carries `quantities`, `units`, `norms`.
  - A read-out per code ("Concrete Forming: 1.2 h per m2 · index 0.92 this month (1.15 in days
    19–25) · Rs 450 per m2 at standard rates").
  - **Hours and cost per unit**: quantity, hours, hours per unit, Rs per unit (with rates), norm,
    the **productivity index** (earned hours = quantity × norm, over actual hours; below 1 is
    slower than the norm, coloured), and the hours not measured; a row opens its weeks.
  - Without a norm, the code's own weekly median is used ("site median", from two weeks on).
  - **Measured mile**: hours per unit in clean weeks against weeks with a disrupted day (Lost
    time, roadmap #5) while the code had hours, and the extra hours that implies
    ((disrupted rate − clean rate) × quantity in disrupted weeks).
- A week counts once it has both a quantity and hours: a quantity for days not entered yet
  would make the rate look better than it is. "Quantities to day N" says how far it goes.
- Tests: `tests/analysis.test.cjs` (hours per unit, index, norm source, site median rule,
  disrupted weeks, weeks without hours left out), `backend/tests/test_rates.py`
  (quantities, units and norms saved and checked), `e2e/productivity.cjs` (made-up quantities,
  norm and rates; measured mile with a rainy day).

## Roadmap #5, lost-time reasons: unallocated hours become evidence (12 Nov 2026)

Asked for: roadmap #5, one optional pick at push so ZIDLE hours say why.

- **At push** ("Whose manpower sheet is this?") an optional **Lost time** section: the sheet's
  unallocated hours are shown ("3 h unallocated on this sheet") with the causes to pick from,
  and the day can be tagged as disrupted, with a note. Causes and who is responsible: rain or
  weather (neutral), waiting for concrete (supplier), no materials (contractor), no drawings or
  instructions (client / consultant), plant breakdown (contractor), power cut (neutral), client or
  consultant instruction (client / consultant), other (see note). Nothing is required.
- Kept in the tool's log (`audit.db`, table `lost_time`, the latest answer wins, no causes clears
  it); Excel is not changed. `GET/POST /api/lost-time`.
- **Day strip**: a disrupted day gets a ☂ (rain) or ! mark and says why on hover.
- **Analysis → Lost time**: unallocated hours, how much has a reason, disrupted days; hours by
  cause and by responsible party (a sheet given two causes shares its hours); disrupted days
  compared with clean days (headcount, hours per person-day, unallocated share, OT share), with
  each disrupted day's causes and note; a reason can be picked or changed for every supervisor
  sheet with unallocated hours, and any day tagged later.
- **Site report**: a line on the period's disrupted days and the unallocated hours with a reason.
- Tests: `backend/tests/test_losttime.py`, `tests/analysis.test.cjs` (causes, parties, disrupted
  vs clean), `e2e/lost-time.cjs` (pick at push, day mark, view, change a reason, report line);
  made-up data.

## Roadmap #4, one-click site report and monthly labour return (12 Nov 2026)

Asked for: roadmap #4, a one-page weekly (and monthly) report and a monthly labour return.

- **Site report** button on Analysis opens an A4 sheet; **Print / Save as PDF** prints only the
  sheet (the browser's print, "Save as PDF" makes the file; nothing installed). Esc closes.
  - Period: each week of the month (Monday to Sunday, cut at the month's ends; the last week with
    hours by default) or the whole month, compared with the week before.
  - Headline tiles: hours, overtime, headcount (average and peak), worker-days, unallocated hours
    and, with rates, labour cost and OT premium.
  - **What changed**, written by rules (no AI, no worker names): hours against the previous
    period, headcount, the biggest movers by trade, activities started and activities with no
    hours any more, the OT share change and the trade and activity that drove it, unallocated
    spikes and the worst day, workers with 14+ days in a row (a count). A week still being entered
    (or a short first week) is compared **per day with work**, so a part-week does not read as a
    fall. Each line has a "table →" link to the Analysis view behind it.
  - Manpower by day and trade, the top 8 activities (description, place, hours, people, cost) and
    their as-built bars.
- **Monthly labour return**: people of each trade (class of personnel) on site each day, with
  worker-day totals and Prepared / Checked / Approved (Engineer) lines; one landscape A4 page.
- Both are checked to print on exactly one page.
- Tests: `tests/analysis.test.cjs` (periods, the change rules, per-day comparison, the return),
  `e2e/site-report.cjs` (prints both to PDF and counts the pages; a line's link opens its table),
  on made-up data.

## Roadmap #3, rupee lens: labour cost at standard rates (12 Nov 2026)

Asked for: roadmap #3, hours turned into rupees for the QS.

- **Standard rates** (Analysis → *Standard rates…*): a daily rate per trade for this workbook's
  labour source (INDIAN, SUB CONTRACT, … kept apart), the hourly rate shown beside it, and the
  multipliers: overtime on a normal day or Saturday 1.5×, every hour on a Sunday 1.5×, every hour
  on a public holiday 2×, an 8-hour standard day (defaults, to be confirmed with HR). Optionally
  Labour Detail's own Daily Rate column wins where it is filled. Kept on this PC (settings file),
  never written to Excel. Costing rates, not pay: no figure is shown per person.
- **Hours / Rs switch** on Analysis (remembered):
  - Overview gets four tiles: labour cost, OT premium (only the amount above the normal rate),
    unallocated cost (ZIDLE) and cost per worker-day, with how much of the hours have a rate.
  - Activities, Places, Trades and Supervisors tables get Cost (Rs), OT premium (Rs) and Cost
    share columns and sort by cost; the top-activities and trade lists show rupees; Overtime by
    trade shows the OT premium.
  - A line says every figure is "at standard rates" and that OT per activity is attributed.
  - Without rates, Rs shows a small "Add rates to see rupees" card instead of zeros.
- Cost per slice = normal hours × hourly rate + OT hours × hourly rate × the day's multiplier
  (Excel counts every Sunday and holiday hour as OT, so those days cost hours × rate × their
  multiplier); every table still adds up to the same totals.
- **Excel export**: when rates exist, the Activities, Places, Trades and Supervisors sheets get
  Cost and OT premium columns and the Summary sheet the cost figures and the rate coverage.
- API: `GET/POST /api/setup/rates`; `/api/master` carries `rates` for this labour source.
- Tests: `backend/tests/test_rates.py`, cost checks in `tests/analysis.test.cjs` (worked by hand),
  `e2e/rupees.cjs` (made-up rates); `e2e/programme.cjs` now picks the S-curve's Hours button.

## Roadmap #2, as-built programme: Gantt, manpower histogram with the plan, S-curves, flowline (12 Nov 2026)

Asked for: roadmap #2, the programme drawn straight from the daily sheets.

- New Analysis view **As-built programme** (second tab; every filter applies):
  - **Programme bars**: one row per activity code with its description, from its first to its last
    day with hours; each day shaded by the crew on it (darker = more people), gaps left empty,
    Sundays and holidays marked; hours and peak crew at the end. The 10/20/40/all activities with
    most hours, sorted by start. Click a row to filter by that code.
  - **Manpower histogram by trade** with a dashed **planned headcount** line. The plan is typed or
    pasted from the PM's look-ahead in Excel (people a day per trade per week, week commencing
    Monday; rows starting with a trade name go to that trade). With a trade filter the line is that
    trade's plan. Kept per workbook file (`POST /api/setup/plan`).
  - **S-curves**: cumulative labour hours by day for all work and the 6 activities (or places)
    with most hours, in hours or % of each one's total.
  - **Flowline**: time across, places up the side; each activity (code without its place) is a
    line climbing through the places, one segment per place from its first to last day there. The
    PM orders the places once (▲ ▼, Save order), kept for the project
    (`POST /api/setup/place-order`); places not ordered yet follow by name.
  - **Save image** on every chart: a PNG with the chart's title, in the page's colours, for the
    progress meeting.
- The day bar chart moved to `components/charts.tsx` (shared) and can draw a line over the bars.
- `/api/master` carries `place_order` and `plan`.
- Tests: `tests/analysis.test.cjs` (bars, crew per day, S-curves, flowline levels and segments, week
  of a date, planned headcount), `backend/tests/test_descriptions.py` (place order and plan saved and
  checked), `e2e/programme.cjs` (paste a look-ahead row, save, plan line, % S-curves, reorder places,
  PNG download); made-up data.

## Roadmap #1, speak their language: descriptions beside codes, plain words in Analysis (12 Nov 2026)

Asked for: go through the PM & QS roadmap one by one; #1 first.

- **Every activity code has a description.** It starts with its MasterFormat title from the code's
  numbers (03-11 Concrete Forming, 03-20 Concrete Reinforcing, 03-31 Structural Concrete, 31-23-23
  Fill; a code not in the list takes its broader section, then its division; 00-00-10-00 is
  Medical leave). The office can type its own on **Codes & registration → Trades, places &
  activity codes → What each activity code is** (search, used this month, empty a box to go back
  to the standard title). Kept per project with the place names; Excel is not changed.
- Shown beside the code under the activity box and in the suggestion chips and code list
  ("Concrete Forming · Parking area"), in the **manpower sheet's Description column** (the open
  question about that column is answered), on the Supervisors page's sheets, in Analysis
  (Activities, top activities, task timeline, where each supervisor's people worked), in the
  Excel export (Activities, Activity by trade, Supervisor place activity) and as
  `codes.description` in SQL.
- **Plain words in Analysis**: ZIDLE is "Unallocated (ZIDLE)" / "unallocated hours (ZIDLE)"
  everywhere (views, Compare months, export); "people" is "headcount"; every KPI tile has a
  one-line definition (what counts as overtime, that worker-days count a person's two calling
  names twice, that the average headcount counts days with work only).
- API: `GET/POST /api/setup/descriptions`; `/api/master` carries `descriptions`.
- Tests: `backend/tests/test_descriptions.py`, `e2e/descriptions.cjs` (made-up data);
  `e2e/places-edit.cjs` now expects "Concrete Forming · Car park" under the activity box.

## Time cards: grouped printer settings, job size before printing (12 Nov 2026)

Asked for (design review of the Time cards page).

- Time card sheet, Calling name cell and Copies of each sit in one card, "Printer
  configuration", apart from the worker list. A line under them reminds you that the print area,
  page setup and printer come from Excel.
- The cell hint is a small badge: green "✓ Found next to "Calling Name" · now INB-01" when the
  tool found the cell, amber when there is a problem, grey when you typed your own cell.
- Next to the print button a summary shows the size of the job: "231 time cards × 2 copies =
  462 pages, from "Time Card", name into E8". It turns amber from 50 cards up.
- The button says the exact job: "🖨 Print 231 time cards", with "(462 pages)" when there is more
  than one copy. It is larger, and the confirm question before printing is unchanged.

## Codes & registration: three sub-tabs, a dark SQL editor, clearer edit boxes (12 Nov 2026)

Asked for (design review of the Codes & registration tab).

- The tab has three sub-tabs instead of one long page:
  - **SQL & data**: the SQL panel, always open there.
  - **Trades, places & activity codes**: trade letters and place names side by side on a wide
    screen, with the new activity codes below.
  - **Validation & fixes**: employee codes, registration vs Labour Detail, registration check.
  Each part is its own card with a coloured top edge. The tool remembers the last sub-tab; links
  `#codes/sql`, `#codes/places` and `#codes/checks` open one directly. Ctrl+K still jumps to
  the SQL editor from any tab.
- The SQL editor is a dark code box (#0D1117, crisp border, blue focus ring) with its own
  syntax colours in both themes. Table names in the tree are bold with a small TABLE tag.
- The boxes in the trade-letter and place-name tables all have the same padding and a stronger
  border, so they read as editable; endings are shown as small code chips.
- Recent batches (undo) shows on the two other sub-tabs, not on SQL & data.

## Manpower sheet: crisper grid, quiet Discard (11 Nov 2026)

Asked for (visual polish of the manpower sheet).

- Every line inside the sheet is now one solid, clearly visible grid colour. The faint dashed
  lines between activity rows are gone, and the row under the mouse is lightly highlighted.
- "Discard sheet N" is a quiet grey outline button. It turns red only when you point at it.
- "Push N entries to Excel" is a little larger, with a soft orange glow, so it is the one
  obvious next step.

## Medical leave dialog: tiers and a clear button (11 Nov 2026)

Asked for (design review of the Medical leave dialog).

- The intro is a short info strip: "One entry per working day on the worker's medical line …
  Sundays are skipped; holidays too if you tick it."
- Three tiers: worker and first day; the days of leave (box, one-click counts and the span
  under them) in one panel; In, Out, activity and "Skip holidays too".
- The button says what it will do: "Generate medical leave entries" until there is something to
  write (never "Write 0 days"), then "Write 14 days of medical leave for INC-08 M" or "Add INC-08
  M and write 14 days"; larger, solid orange.

## Manpower help, empty waiting list, batch log (11 Nov 2026)

Asked for (design review of the lower entry page).

- Manpower sheet: the paragraph of instructions is a closed **How it works** drawer with four
  short points.
- Waiting to go to Excel, when empty: a count badge (0) and a dashed panel with an icon,
  "Nothing waiting yet" and one line on what comes here, instead of an empty box.
- Recent batches: the batch number and what it did (write, header fix, undo of #…) bold and
  bright, then the sheet and cells; the time and the user dimmed at the end.

## Worker list and scrollbars (11 Nov 2026)

Asked for (design review): the worker list ran onto the Add worker button; scrollbars too dark
to see.

- The worker list is at most 300 px or a third of the window high (whichever is smaller), so
  on a zoomed or small screen it ends above the buttons; it has a clear edge and a deeper shadow,
  and the buttons have more room above them.
- Scrollbars: thin, with a lighter thumb (#3A3F4C in dark) that brightens on hover.

## Entry page with a worker picked: clearer who, cleaner suggestions, codes by the box (11 Nov 2026)

Asked for (a design review of the entry page with a worker picked).

- The worker card: the calling name in orange, the name and the trade bold and bright, on its
  own tinted strip with an orange edge, so the right person is confirmed at a glance.
- "Usually on the same record": a solid **+ Add all N** button at the top; the pills lighter with
  the calling name bright and the "5/10" in a small blue tag; still in rows by trade, each with
  "add these N".
- The suggested activity codes are under the Activity code boxes ("Suggested codes (↓ in the
  box)") instead of in the side panel, next to where the code is typed. The side panel keeps the
  usual times and the copy of yesterday.
- "✓ Looks right. Press Enter to add." shows Enter as a key cap.

## Entry page: calmer day strip, the day so far, two-column form, key caps (11 Nov 2026)

Asked for (a design review of the entry page).

- Day strip: one signal per meaning. The day you are on: solid orange. Days with entries: green
  tint and edge. Saturday / Sunday or holiday: the number in amber / red only. No more dots or a
  second fill colour. The legend says so.
- The side panel before a worker is picked: **This day so far**, with the workers entered on
  the sheet, their hours and overtime, how many have hours without an activity code, and how many
  wait to be pushed. With a worker it shows their day, as before.
- The form in two equal columns: Time In | Time Out (Next day under it), Activity code | Hours,
  Additional hours | Remark; the worker box across the top.
- Keyboard hints as key caps (Enter, Esc, ↑ ↓, Alt ← →): a raised key with a lighter face.

## Ready list: warnings stand out and have a quick fix (11 Nov 2026)

Asked for (a design review of the Ready step): a warning among the green ticks is read past;
there is no way to fix it from there.

- A row with a warning (amber) or a failure (red) is tinted, with a coloured edge and a frame,
  and its text is brighter, so it stands out from the green ticks.
- Its button goes straight to the fix: **Fix codes** (the employee-code card, where the
  registration files fill them in), **Fix sheets** (dates and day types), **See them** (Excel's
  formulas disagreeing), **Set the month**. Back on Check and fix the page scrolls to that card;
  nothing is read again.

## Check and fix: colour by severity, structured rows, buttons in reach (11 Nov 2026)

Asked for (a design review of the check page): real errors must stand out from notes; the
issue rows are hard to scan; Continue is buried under long lists.

- Colour means severity: **red** (with an "Error" badge) for mistakes to correct and the sheet
  dates/day types to fix; **amber** ("Check") for things worth checking; quiet **slate/blue**
  ("Note") for small notes with nothing to do.
- Each issue: where it is as pills (sheet · row · column/cell · worker), what is wrong on its own
  line under them, and what to do last; a coloured left edge per severity.
- "Check again" and "Continue" stay at the bottom of the window while scrolling, with a short
  summary ("No mistakes · 925 worth checking", or "3 to correct").

## Start page: clearer first step, crisper dark theme (11 Nov 2026)

Asked for (a design review of the start page): more contrast between page, card, fields and the
drop zone; a stronger title and readable helper text; one clear way in instead of two
competing ones.

- A workbook already open in Excel shows first, as a "Detected in Excel" card with its name and
  a **Use this workbook** button; "or open another workbook" and the drop zone come below it.
  With nothing detected the drop zone is the main way in (its Browse… is the main button).
- The drop zone has a file icon, a visible dashed edge, a glow on hover, and the whole zone opens
  the file choice (click, Enter or Space).
- Title bigger and bolder with room around it; the steps sit under it. Helper text 14 px in a
  readable grey instead of small dim text; the practice-mode line larger.
- Dark theme (every page): page #121417, cards #1A1D24 with a #2A2E39 edge, input boxes sunk
  into the card with a crisp edge, orange #FF7A00, secondary text #9CA3AF. The light theme keeps
  its look.

## Supervisors: the last three on top, everyone else A–Z (11 Nov 2026)

Asked for: with many supervisors they are hard to find; put them in alphabetical order with the
last three used on top.

- The question at push ("Whose manpower sheet is this?"): a **Recent** row with the last three
  supervisors used (latest first), then everyone else A–Z in a row per first letter. Typing a
  name that is not on the list narrows the buttons to those containing it.
- The supervisor filter on the Supervisors page: "Recent" (the last three) and "All supervisors
  (A–Z)" groups.

## Medical leave: any number of days (11 Nov 2026)

Asked for: the medical leave days vary with the report (14, 10, 2, 20 …); make them adjustable.

- "Days of leave" is a number box (1 to 90 working days; it was capped at 31) with one-click
  counts: 2, 3, 5, 7, 10, 14, 20, 30. It still starts at 10.
- Under it: the first and last sheet of the leave, and how many days fall in next month's
  workbook ("Sheet 10 to 31, then 6 more in next month's workbook"). Sundays never count;
  holidays only when "Skip holidays too" is ticked.

## "Start day from previous days" removed (11 Nov 2026)

Asked for: remove "⟲ Start day from previous days".

- Removed: the button and its dialog (a whole sheet proposed from the workers' last days, in
  crews to tick), the `/api/days/{sheet}/build` endpoint, `app/domain/daybuilder.py` and its
  tests, the start page's "Start day from previous days" readiness line, and the day-builder
  numbers in `scripts/replay.py`. Nothing else used them.
- The previous month's last days are still read for the suggestions on the 1st (carry-over).

## Crew entry removed (11 Nov 2026)

Asked for: remove the crew feature; it has never been used.

- Removed: the "☰ Crew entry" button and its dialog (pick workers by trade or search, save named
  crews, queue them with the form's times or yesterday's), and the "+ crew …" buttons of saved
  crews under "Same entry also for". Saved crews in the browser are no longer read.
- Kept (they need nothing set up, they come from the days already entered): the "Crew today"
  suggestion, the ⚠ crew mark on the manpower sheet, "Start day from previous days", and
  "crew of INB-03" in commands.

## Suggested workers in rows by trade (11 Nov 2026)

Asked for: the suggestion box is hard to read; put the suggested workers in rows by trade
(Barbenders in one row, Carpenters in another).

- "Same entry also for": the usual-crew suggestions ("Usually on the same record") and the search
  results ("Found:") are in rows by trade, labelled (BARBENDER, CARPENTER …), the trade of the
  worker being entered first, then the biggest groups. Each suggested row has "add these N";
  "add all" adds every suggestion. The trade is the one from the calling name's letter (else
  Labour Detail's column). The arrow keys go through the found workers in the order shown.

## Trade from the calling name's letter, Labour Detail's column as the fallback (11 Nov 2026)

Asked for: take the trade from the last letter of the calling name (INR-01 is a Rigger, ADB-100
a Barbender), and fall back to Labour Detail's trade column when the letter does not tell it.

- A worker's trade = the trade of the last letter before the "-" (INR-01 → R → Rigger, ADB-100 →
  B → Barbender, INB-04 CH → B); a two-letter group like PL is looked up whole first. A letter not
  in the list, or a name that does not follow the pattern, takes the trade column (as before).
- Letters to start with: B Barbender, C Carpenter, H Helper, M Mason, R Rigger, S Supervisor.
- **Codes & registration → Trades by calling-name letter**: change, add or remove letters (kept
  in the settings file, for every workbook); it lists Labour Detail's letters that have no trade
  yet and how many workers take the column now. "Back to the tool's list" restores the six.
- Used everywhere the trade is shown: Analysis (trade filter, hours by trade, daily manpower,
  exports), the SQL panel's `trade` column, crews. Excel is not changed; the API also gives
  `trade_column` (Labour Detail's value) and `trade_source` ("name" or "column").

## SQL: change one code for chosen workers with UPDATE (5 Nov 2026)

Asked for: `update entries set code = '03-11-00-00-P' where code = '03-11-00-00' and calling
name = (…)` for days 1 to 31.

- `UPDATE entries SET code = 'new' WHERE code = 'old' …` now changes only the matching code line:
  a worker's other codes that day and every line's hours stay (it used to put the new code in
  place of all of them). Also with `code IN (…)` and `code LIKE '…%'` in the WHERE.
- `WHERE code = 'X'` on entries finds a worker who has X among several codes that day
  (entries.code shows them joined with "+"); `!=` means none of them.
- `calling_name = (INB-01, INB-02)` is read as `IN (…)`; names in a list need no quotes;
  `calling name` with a space works. A name in the list that is no worker is said, with the
  workers it starts ("AAW" → "4 start with it … use calling_name LIKE 'AAW%'").
- Workers with many activity lines (up to 5): only the matching lines change. When that leaves
  a code on two lines (the old code was on two lines, or the worker had the new code already),
  they become one line with the hours added; the line freed is emptied in Excel. The same for the
  `replace` command.
- The days: `AND day BETWEEN 1 AND 31` (or leave the day out for the whole month).
- New example in Examples…: "Change a code for some workers (their other codes stay)".

## Codes typed oddly in Excel are found by replace and SQL (5 Nov 2026)

Asked for: "replace 01-51-23-00 with 01-51-23-00-P for all on 1-31" said "Nothing matches"
although a SELECT showed rows with that code.

- A code in the sheet with a trailing space, a non-breaking hyphen or an en dash (easy to get in
  Excel) looks the same but did not match "replace" or "=" letter for letter. Codes are now
  compared as codes: case, spaces and look-alike dashes ignored (REPLACE, and SQL =, IN and
  comparisons on the code column). Replacing writes the clean new code, so such cells get fixed.
- When REPLACE still finds nothing, it lists the codes those entries do have that look like the
  one asked for ("Codes like it there: "01-51-23-00-P" (14)…").

## SQL panel: pasted queries, and why a query found no rows (5 Nov 2026)

Asked for: queries pasted into the SQL panel showed no rows.

- Text pasted from a chat, Word or a web page often has curly quotes (‘ ’ “ ”), look-alike dashes
  (a non-breaking hyphen or an en dash in a code looks like "-" but matches nothing) and
  non-breaking spaces. They are made plain before a query or command runs.
- A SELECT that finds no rows on a code now says why, under the result: the codes in this
  workbook that look like the one asked for (with how often they are used), that "=" needs the
  whole code (place ending too: use LIKE '…%'), and that entries.code holds all of a worker's
  codes joined with "+" (use the activities table, one row per code). If no code is like it:
  "check the code, or that the right workbook is open".
- Editor fix: keys typed right after Tab took a completion could land in the wrong place
  ("selectcalling_name…", the space lost): the cursor was put back a moment later from an old
  copy. The completion and the Tab indent now go straight into the box. Run also reads the query
  from the box itself, so Ctrl+Enter right after typing runs all of it.

## "Start the next month" removed; staying connected to Excel while printing (5 Nov 2026)

Asked for: the tool loses its connection to Excel now and then, most often when printing; remove
the create-new-workbook feature entirely without breaking anything.

- **Removed**: "📅 Start the next month from this workbook…" (the menu item, its dialog, the
  `/api/setup/new-month` endpoints, `app/newmonth.py`, the cell-clearing Excel call it used, its
  tests). Nothing else used them. The guard test that the tool never closes Excel moved to
  `tests/test_excel_safety.py`. Changing a workbook's month (🗓) stays.
- **Connection, while printing** (what was found in the code):
  - Attaching to Excel listed its open workbooks without waiting for a busy Excel, so attaching
    while Excel was printing (or a cell was being edited) failed at once and showed "not
    connected". It now waits for a busy Excel like every other call.
  - After each card, Excel keeps spooling with its "Printing…" box and turns calls away; the tool
    gave up after 10 s. Now it waits until Excel says it is ready again (up to 2 minutes per
    card), and if Excel stays busy the message names the card and says to check the printer,
    then press Continue (instead of "finish editing the cell").
  - "The remote procedure call failed", which Excel gives for a moment while printing, was taken
    as "Excel is gone". It is now retried first (never for the print itself, which must not run
    twice). A read that still finds the connection lost attaches again and is tried once more;
    writes are not repeated.
- When it happens again, `labour-tool.log` in the "Labour Entry Tool" folder (in the user's home
  folder) has the Excel errors with their times.

## Analysis: worker × supervisor × date, whose worker, supervisor × place × activity (5 Nov 2026)

Asked for: in Analysis, know that this worker worked under this supervisor on this date, that
this worker belongs to this supervisor, and that this supervisor worked on this place on this
activity code.

Three new tables in Analysis → Supervisors, each with its own search box; they follow the filters
(supervisor, trade, place, activity, days) and go into the Excel export:

- **Who worked under whom, by date**: date, worker, name, trade, supervisor, hours, OT, codes.
  Export sheet "Worker days by supervisor".
- **Whose worker**: each worker's main supervisor (most of their days; a supervisor counts
  before "No supervisor", a tie goes to the latest), the share of their days, and every
  supervisor they worked under with days and first–last day. Export sheet "Whose worker".
- **Where each supervisor's people worked**: supervisor × place × activity code with hours, OT,
  people, days, first and last day. Export sheet "Supervisor place activity".

## Supervisors: search and review; supervisors in Analysis (5 Nov 2026)

Asked for: search and review the supervisors' sheets; supervisor data in the Analysis section.

- **Search** (Supervisors page): a worker (calling name or name), an activity code, a supervisor,
  a sheet number or a date. Matching sheets are listed, the workers found are named ("AAA-03 on
  sheet 4 (Kamal)") and highlighted on the sheet.
- **Review**: on each sheet, "✓ Matches the paper" or "⚠ Problem…" (with a note); "Take back the
  review" undoes it. The table shows each sheet's review, who did it and when; filter by Not
  reviewed / Matches / Problem / Changed since review. A review remembers what the sheet looked
  like: when it changes afterwards (edited in Excel, pushed again, moved to another supervisor)
  it shows "Changed since review" until checked again. Kept in the change log (`sheet_reviews`);
  renaming a supervisor renames their reviews too.
- **Analysis**: a Supervisor filter (every view and the Excel export follow it), and a new
  Supervisors view: hours, OT, people and days by supervisor, with their sheets, reviewed sheets
  and problems; people per day by supervisor. Entries without a supervisor show as "No
  supervisor". The export gets "Supervisors" and "Supervisor by activity" sheets.
- Entry form fix: ↓ then Enter Enter at full speed could lose the last Enter (the code box took
  the cursor back a frame later), so the worker was not added. It now keeps the cursor where the
  Enter moved it.
- Top bar: below 1500 px wide it wraps to a second line instead of running off the screen.

## Supervisors: each pushed manpower sheet belongs to a supervisor (5 Nov 2026)

Asked for: when pushing to Excel, ask who the supervisor is, so a day's entries can be checked
again later against that supervisor's paper manpower sheet; pick a supervisor or type a new one.

- Push → "Whose manpower sheet is this?": the supervisors used before (most recent first) as
  buttons, or type a name (a new one joins the list; "kamal" becomes the known "Kamal").
- New **Supervisors** page: each day's entries by supervisor, laid out like the paper form, with
  what is in Excel now. "≠ Excel" marks a worker changed in Excel after the push (hover: what
  changed). Filter by supervisor and day; entries of a day with no supervisor are listed.
- Wrong supervisor chosen: "Give this sheet to …" moves it. The supervisor list (rename,
  remove, add) is at the bottom of the page; removing a name keeps it on its sheets.
- Storage: SQLite, in the change log the tool already keeps (`audit.sqlite` in the data
  folder), table `sheet_owners`: one row per pushed entry with its supervisor and the entry as
  pushed, linked to the push. An entry belongs to the supervisor of its latest push that is not
  undone, so Undo gives it back to the supervisor before. The list of typed names is in the
  settings file. Practice copies keep theirs in the practice folder, as before.
- API: `supervisor` on `POST /api/entries` (optional for other callers), `GET/POST
  /api/supervisors`, `/api/supervisors/remove`, `/api/supervisors/rename`,
  `GET /api/supervisor-sheets`, `POST /api/supervisor-sheets/reassign`.

## The tool never closes Excel or a workbook (4 Nov 2026)

Asked for: check whether the tool can close Excel under any condition, and remove it.

- Found one: when "Start the next month" failed half-way while clearing the new copy in Excel, it
  closed that copy in Excel without saving. It never closed the month's own workbook, and
  nothing quit Excel. That call and the adapter's `close()` are removed.
- Now on such an error the copy stays open in Excel, not saved, and the message says to close it
  there without saving and delete the file (the copy is deleted when Windows allows it).
- "✕ / Close" on the workbook list only takes a workbook off the tool's list, as before.
- A test fails if any code that talks to Excel calls close, or anything calls quit, kill or
  taskkill.

## Time cards: pause, resume, and continue after a stop (4 Nov 2026)

Asked for: a pause button for printing time cards; after Stop, printing started again from the
beginning.

- While printing: "⏸ Pause" waits after the card being printed (Excel is free meanwhile);
  "▶ Resume" goes on with the next card. Stop still works, also while paused.
- After a stop, or a printer error: "▶ Continue from AAA-004 (37 left)" prints only the cards not
  printed yet; the card that failed is printed again. "Print the whole list again" is still there.
- Backend: `POST /api/timecards/pause` and `/resume`; the job has `paused` and `left`.

## Month asked once per workbook; change it any time (3 Nov 2026)

Asked for: how does the tool know the month? Ask the user when a new workbook is opened, set the
days for that month and year, and allow changing the month of any workbook.

- Before: the month came from the file name ("… November 2026 …"), else from the dates on most
  sheets, without asking.
- Now the start page asks once per workbook: "Which month is this workbook for?", pre-filled with
  that guess and where it came from. The answer is kept for the file (settings), so it is not
  asked again, also after a restart.
- The sheet checks (date in F3, day type in H3, sheet no. in F4) use that month: an empty
  November workbook gets 30 dates, Saturdays/Sundays/holidays as day types, and "Fix all N
  sheets" writes them. Sheet 31 is flagged as not a day of November.
- Change it any time: workbook menu → "🗓 Change the month of this workbook…", or "Change month"
  on the start page. The checks run again for the new month.
- A workbook made with "Start the next month" is already confirmed for its new month.

## Manpower sheet: a worker on up to 4 codes (3 Nov 2026)

Asked for: ticking a worker on a second code took them off the first; allow up to 4 codes, the
hours split from In/Out by the number of ticks.

- Ticking a worker on a code adds it to their codes (up to 4; a fifth tick box is disabled until
  one is unticked). The worked hours (from In and Out, lunch/dinner and additional hours counted)
  are shared equally over the ticked codes in quarter hours: 11 h over 2 = 5.5 + 5.5, over 3 =
  3.75 + 3.75 + 3.5, over 4 = 2.75 each.
- Unticking shares the hours over the codes left (none left: the "No activity code" warning).
- Another split (6 + 5) is still made with ✎ in the form, or by clicking the hours on the sheet.

## Place names editable at any time (3 Nov 2026)

Asked for: the code-ending (place) registration was only shown when a workbook was first opened;
make it possible to edit and update it.

- Codes & registration → **Places in the activity codes**: change a name, empty a box to remove it,
  or add an ending ahead of its codes (e.g. -S = Skywalk). Saved for every workbook of the project;
  the entry screen and the manpower sheet show the new names at once.
- Endings named by hand show in the list even before a code in the activity list has them.
- The start page still asks once for a new project.
- Tests: `e2e/places-edit.cjs`, place editing in `backend/tests/test_setup.py`.

## Start the next month (2 Nov 2026)

Asked for: in a new month, make a folder named after the month, copy the old workbook into it with
the name the user wants, and clear only the entries (keep Labour Detail and the rest).

- Workbook menu → **📅 Start the next month from this workbook…**: month (next one suggested),
  folder (suggested: a "November 2026" folder next to the "October 2026" folder, or inside the
  workbook's folder), file name (the old name with the new month; editable).
- Cleared on every day sheet, in blocks with input only: Time In/Out (G:H), activity lines (J:K,
  five rows), Additional hours (L), Remarks (R). Kept: Labour Detail (workers, employee codes,
  activity list), every formula, the ERP upload columns, summary and time card sheets.
- Each day sheet gets the new month's date (F3), day type (H3: Saturday, Sunday, holidays from the
  holiday list) and sheet number (F4); a sheet the month does not have (31 in November) keeps its
  header and is only cleared.
- With Excel: the copy is opened in Excel, cleared in a few large calls, saved, read back to check
  that no entry is left and no worker is lost, then opened in the tool (the check page follows).
  Anything fails: the copy is closed without saving and removed; the old file is never changed.
  Unsaved changes in the old workbook: "Save Excel file" first. A file already there: refused.
- Tests: `backend/tests/test_newmonth.py` (names, folders, what is cleared, the endpoint, the Excel
  steps with a stand-in), `e2e/new-month.cjs`. Not yet run against real Excel.

## One query window for SQL and commands (2 Nov 2026)

Asked for: the command box above the SQL panel is no longer needed.

- The command box is gone from Codes & registration. The SQL panel's editor takes SQL **and** the
  plain commands (copy, fill, move, swap, set, shift, clear, replace, round, show), with
  suggestions and explanations for both; SHOW gives a grid, and every change (SQL or command)
  waits under "Changes waiting for you" old -> new before it goes to the waiting list.
- Ctrl+K from any tab opens the SQL panel with the cursor in the editor. Command examples are in
  the Examples list.

## SQL panel like a database browser (2 Nov 2026)

Asked for: the SQL part was hard to work with; a HeidiSQL-like view under the command box.

- New **SQL panel** on Codes & registration, under the command box:
  - **Tables tree**: entries, activities, workers, codes, days with their row counts; each column
    with its type (✎ = can be changed with UPDATE). Click a column to put it in the query; click a
    table to browse it.
  - **Query editor**: line numbers, colours (keywords, tables, columns, text, numbers), completion
    as you type (Ctrl+Space, Tab/Enter), the word under the cursor explained, several statements
    with `;` (Run takes the one under the cursor or the selection), `--` comments, examples and
    history. Ctrl+Enter or F9 runs. Errors are shown and the wrong word is underlined.
  - **Result grid**: row numbers, click a header to sort, (NULL) shown, time taken, Copy (CSV) and
    Export to Excel; the first 1,000 rows are shown.
  - **Data tab**: `SELECT * FROM <table> WHERE …` with a filter box; on entries, double-click In,
    Out, code, hours, additional or remark to change it (the cell shows the new value in yellow).
  - **Changes waiting for you**: INSERT / UPDATE / DELETE and grid edits are listed old -> new per
    worker and day before anything happens; "Add N changes to the waiting list" or Discard.
- Test: `e2e/sql-panel.cjs`; `splitSql`, row counts and schema in `tests/sql.test.cjs`.

## Reload from Excel shows what it did (2 Nov 2026)

Asked for: the "Reload from Excel" button gave no sign it was clicked and did not refresh the page.

- While it runs the button shows a spinner and what it is reading; at the end a message says what
  changed: "sheet 9: 1 new, 2 changed; Labour Detail: +1 activity codes" or "no changes".
- It now also checks the waiting entries again against the fresh sheet (an entry now in Excel
  shows as such), and reads the other days of the month in the background (suggestions, the day
  list and Analysis use them).
- Test: `e2e/reload.cjs` (a worker written behind the page shows up after Reload).

## Missing activity code warns; codes editable on the manpower sheet (2 Nov 2026)

Asked for: an entry without an activity code (where codes are needed) went to Excel without any
warning; and a quick way to change codes on the manpower sheet before pushing.

- New check W10 "No activity code": an entry with worked hours and no activity line at all, in a
  workbook kept with codes, is a warning that must be ticked "It's correct" before Push (it was
  only a note, W08, before). Workbooks kept without codes (SUB CONTRACT) are not affected.
- Manpower sheet (waiting entries only):
  - Click a code to rename it for every waiting worker on that page who has it.
  - "+ code" adds a row for a new code; tick a worker on any code row to put their whole day on
    it (one line, all worked hours); untick to take them off (no code left: the W10 warning).
  - A split over several codes or a part of the day is still made with ✎ in the form.
- Tests: `e2e/sheet-codes.cjs`, helpers in `tests/dinner.test.cjs`, W10 in the backend tests.

## Suggestions measured and tuned (1 Nov 2026)

Asked for: measure the suggestions continuously, then try a list of accuracy and fewer-keys
changes, keeping only what the replay shows is better.

**Measuring**
- `cd backend && python ../scripts/replay.py` replays every workbook in `fixtures/private` (in sheet
  order and crew by crew) and reports per book: codes (first guess, top 3, per rule, filled boxes
  and how often a fill is wrong), times (per rule), whole record, worker search keys, the "probably
  next" list, chips, the crew warning (false alarms and planted misreads caught), and the day
  builder (ticks right, carried exactly, actions to finish a day). A baseline per book is kept next
  to the workbooks; the run fails if any book gets worse (`--update` accepts new numbers).
- Suggestion log on the office PC (`Labour Entry Tool/logs/suggestions-YYYY-MM.jsonl`, no names):
  which rule offered the times and the code, kept or typed over, keys and seconds per entry.
  Analysis → Suggestions shows it.

**Kept (October replay: INDIAN / SUB CONTRACT)**
- Previous month carry-over: the last 7 days of last month's workbook (found next to this one) are
  days 0, -1, … for the suggestions and the day builder. First week: codes right 63.5 -> 70.9%,
  times 70 -> 73.9% / 35 -> 56.8% (tested by splitting October in two).
- Crews for workbooks without codes (same In and Out): SUB CONTRACT times right 36.6 -> 51.7%.
- The worker's own times weigh recent days most (0.8 per day back): 71.1 -> 71.4% / +0.5.
- Day builder: gaps counted in working days, a working day's entry carried over a Sunday's, and
  holidays run like Sundays: INDIAN actions to finish a day 164.6 -> 159.0, workers left to type
  19.8 -> 16.0 a day. (Holidays could not be measured: no holiday entries in the data.)
- A code fills the box only when 2+ partners agree and they are at least 75% of the crew entered
  today ("3/3 crew today"); other suggestions are chips and ↓ steps through them. Silent wrong
  codes (accepted with Enter) 24.3 -> 3.9% of entries; the box is filled for 51% of entries.
- A crew's record of several lines (with the hour split) fills every line when the crew agrees
  (12 of 13 right); whole record right 55.4 -> 55.8%.
- Empty worker box: "probably next" (3 of the last worker's crew, then the last day's workers in
  sheet order). The next worker is in the list 4% -> 75% of the time (crew order, top 12); ↓ and
  Enter picks, a plain Enter never does.
- Worker search: `inb3` finds INB-03 (leading zeros optional).
- "⚠ crew" on the manpower sheet when the code differs from 3+ of the worker's usual partners in
  that day: fires on 3-4% of correct entries, catches 41% of planted misread codes.

**Tried and rolled back**
- Partners with Out within ±1 h (or 2 h): times worse (SUB CONTRACT 51.7 -> 44.6%), codes no better.
- Working-day distance in the browser suggestions: within ±0.3 points, so left out.
- Day builder crews for workbooks without codes: SUB CONTRACT 56 -> 83 actions a day.
- Companion chips: fewer chips (8) find fewer crew members (2.3 vs 2.8 right per entry); lowering
  recently absent workers changed nothing.

## Analysis tab (1 Nov 2026)

Asked for: an analysis part with everything the data can give; the QS will say what to drop.

- New **Analysis** tab, worked out in the browser from the loaded month (Excel is not asked):
  - **Overview**: hours, normal and overtime hours, OT share, worker-days, people, average and
    peak headcount, ZIDLE hours; headcount by day; top activities and trades.
  - **Activities**: hours, normal, OT, worker-days, people, days, first/last day and share per
    code with its place; click a row for its trades.
  - **Places & trades**: the same per place (from the code's place ending) and per trade.
  - **Daily manpower**: people on site per day stacked by trade, Sundays and holidays marked,
    with a table per day.
  - **Task timeline**: hours per activity per day as a heat map (when each task ran).
  - **Overtime**: by day, by trade (share, per person) and by person (late and past-midnight days).
  - **Attendance**: days, days away, Saturdays/Sundays/holidays, longest and current run without
    a day off (14+ flagged); one person with two calling names counts once.
  - **Data quality**: the tool's checks by rule, workers with entries but no valid employee code,
    ZIDLE hours, entries without a code, codes not in the activity list, codes used once or
    twice, days over 14 hours.
  - **Compare months**: each workbook's totals, trades and top codes side by side (kept in the
    browser once a workbook's month has loaded).
- Filters for trade, place, activity and day range apply to every view.
- **Export to Excel**: all tables as sheets of one .xlsx (`POST /api/analysis/export`, openpyxl;
  text that looks like a formula stays text).
- Overtime and worker-days of an entry are shared over its activity lines by their hours, so every
  table adds up to the same totals.
- The top bar wraps below 1280 px wide so the new tab fits on laptop screens.
- Tests: `tests/analysis.test.cjs` (in `npm test`), `backend/tests/test_analysis_export.py`,
  `e2e/analysis.cjs`; made-up data only.

## Out at 22:00 takes off dinner (1 Nov 2026)

Asked for: when Time Out is 22, 2 hours must come off (in Excel, -1 in Additional hours); it
did not happen automatically.

- Typing or picking Time Out exactly 22:00 now fills **-1** in Additional hours and *dinner* in
  Remarks (an existing remark is kept). Worked hours and the activity hours update at once.
- Changing Out away from 22:00 takes the automatic values out again. Clearing Additional by hand
  (no dinner taken) is left alone; a value typed in Additional is never replaced.
- Not for 22:00 the next morning (Excel already takes off 2 h after 22:00).
- Tests: `tests/dinner.test.cjs` (in `npm test`) and `e2e/dinner.cjs`, on made-up data.

## SQL in the command box (1 Nov 2026)

Asked for: full SQL in the command feature (names starting with B or ending with S, SELECT …
WHERE ZIDAL = …, GROUP BY with SUM, INSERT, UPDATE, DELETE).

- The command box takes **SELECT** (DISTINCT, expressions, COUNT/SUM/AVG/MIN/MAX with DISTINCT,
  GROUP BY, HAVING, ORDER BY by column, alias or number, LIMIT/OFFSET; WHERE with AND/OR/NOT,
  = != <> < > <= >=, LIKE with % and _, IN, BETWEEN, IS NULL, + - * /, ROUND, UPPER, LOWER,
  LENGTH, TRIM, ABS, COALESCE), **INSERT … VALUES** (several rows), **UPDATE … SET … WHERE**
  (values may use columns: `SET out = out + 1`) and **DELETE … WHERE**.
- Tables: `entries` (also labor, labour, work, timesheet: worker-days from Excel plus the queue,
  with worked, OT and normal hours), `activities` (one row per activity line), `workers` (Labour
  Detail), `codes` (the activity list) and `days`.
- Column names are forgiving: case, spaces, underscores and a final s do not matter, and common
  other names work (`` `in times` `` = in, `` `ot hours` `` = ot, `` `activity codes` `` = code,
  ZIDAL = employee_code). Dates with times pick the day and the time; LIKE '2026-10-01%' works on
  In and Out.
- Same safety as the commands: SELECT changes nothing; INSERT, UPDATE and DELETE only fill the
  queue (checked, on the manpower sheet, one undoable push). UPDATE and DELETE without WHERE are
  refused; OT, worked and normal hours cannot be set (Excel works them out from the times), and
  the message says what to change instead. Workers, codes and days cannot be changed with SQL.
- While typing: SQL is recognised from the first word in capitals, suggestions offer tables (by
  any of their names), columns, functions and keywords, and the card explains each keyword,
  table and column ("ZIDAL" means employee_code). The box is now several lines: Enter runs,
  Shift+Enter adds a line. The help lists the tables and their columns.
- Fixed while testing: the suggestions stayed open after running and covered the button to the
  queue; a SELECT showed "in the queue now".
- Tests on made-up data: `frontend/tests/sql.test.cjs` (14 tests, the examples asked for) in
  `npm test`, and `frontend/e2e/sql.cjs`.

## All day without a restart: reliability and data cleaning (1 Nov 2026)

Asked for: the tool must work all day without crashing or slowing down, safely, with the
suggestions as good as before. Measured first, on made-up data only:

- **A long day** (`frontend/e2e/soak.cjs`, a made-up month of 250 workers): 11 days x 60 workers
  entered at full speed with the suggestions, a push a day, window switches, tab changes and
  commands. Picking a worker stayed at 45-60 ms from the first day to the last, pushes 0.3 s,
  the server at 143-148 MB, the page at 7-8 MB; the page only grows by the new rows of Recent
  batches (kept to 200). No leak: an early reading that looked like one was the test tool
  holding on to elements, not the app.
- **Waiting entries are kept.** The queue is saved per workbook as it changes: a reload, a
  browser crash, a restart of the PC or a switch to another workbook no longer loses entries
  that were not pushed yet ("Restored 12 entries that were waiting…"). Switching workbooks no
  longer asks; closing a workbook asks, then drops its entries. Saved entries older than 3 days
  are dropped.
- **The Excel thread restarts itself** if it stopped (e.g. Excel crashed during a call), instead
  of every request waiting until it timed out.
- **Temporary copies are deleted**: a dropped workbook's copy (~100 MB) and its practice folder
  when it is replaced or closed (its change log closed first: Windows keeps open files, and a
  closed workbook no longer holds one open all day), the session folder when the tool stops, and leftovers of earlier runs older than a day
  at start (Windows' temp folder no longer fills up over the weeks).
- **Recent batches** shows the batches of the workbook in use only (the log holds all of them;
  undo of another workbook's batch was refused anyway).
- **Data cleaning:** odd cell values (text in times, #N/A, true/false, huge numbers, dates in
  odd places) were fed through the readers, the calculations, every check and the health check
  (`backend/tests/test_fuzz.py`, 40 rounds) and through the suggestions and the commands
  (`frontend/tests/fuzz.test.cjs`, 300 runs): no crash. Requests with impossible values (times
  past 48, hours out of range, huge remarks) are refused with a 422 instead of a server error.
- **Suggestions unchanged:** `frontend/tests/suggestions.test.cjs` compares every code, time and
  "usually together" suggestion for a made-up month with a saved reference (916 entries,
  identical). The "usually on the same record" chips are now worked out only when their inputs
  change.
- Story progress older than two weeks is dropped from the browser's storage.
- Two health-check tests no longer depend on the current month.
- `npm test` runs the command, suggestion and junk-value tests.

## Commands moved to Codes & registration (31 Oct 2026)

- The command box is now at the top of the **Codes & registration** tab, out of the way of
  daily entry. **Ctrl+K** still works from any tab: it opens that tab with the cursor in the box.
- After a command, **Check and push N waiting entries →** goes to the entry screen, where the
  queue and the manpower sheet are.

## Commands: change many entries at once by typing (31 Oct 2026)

Asked for: a programmable way to do bulk changes ("out 19 to 20 on 10 days", "copy these four
workers' day 26 to day 21"), with as many control words as possible, good suggestions and a box
that explains each word (typing `insert` explains ADD).

- **Commands** above the entry form (Ctrl+K). Eleven commands, each with plain-English synonyms
  (about 70 words in all): SET, SHIFT, ADD, COPY, FILL, MOVE, SWAP, CLEAR, REPLACE, ROUND, SHOW.
  Workers by name, range, prefix, all, crew of, trade, except; days by number, range, weekdays,
  saturdays, sundays, holidays, today/yesterday; WHERE with =, !=, <, >, <=, >=, like, contains,
  empty, joined with and. Times as 7, 7.30, 19:00; amounts as +1, -0.5, +30m, 1:30.
- While typing: suggestions complete the word (Tab), a card explains the word under the cursor
  (a synonym names its command; a number after a time field reads as a time, after FROM as a
  day), and a preview says what Enter will do or what is wrong ("Did you mean set?"). ↑ recalls
  earlier commands; *All commands* lists every command with clickable examples.
- Safe by design: a command only puts ordinary entries in the queue (the queue counts as the
  current state, so commands build on each other). They get the usual checks, show on the
  manpower sheet where each can be changed or removed, and are written only by Push, as one
  undoable batch. Hours follow new times. Copying onto entries already in Excel asks for Replace
  in the queue unless OVERWRITE is added. No AI: a strict parser.
- Tests on made-up data only: `npm test` (the command engine, `frontend/tests/commands.test.cjs`)
  and `frontend/e2e/commands.cjs` (the box, down to what a push writes).

## Add activity codes from the tool (31 Oct 2026)

Asked for: add new activity codes to Labour Detail without switching to Excel.

- **Codes & registration** tab, **Activity codes**: type new codes (one per line or comma
  separated). Each is checked as you type: letters, digits and dashes only, already in the list,
  typed twice, not the usual NN-NN-NN-NN form, or a place ending not named yet. **Add N codes to
  Labour Detail** asks first, then writes each code (trimmed, in capitals) into the next empty
  or space-only cell of column L, rows 3 to 502 (the INDIAN list is full to L311 and padded with
  spaces below, so new codes go to L312 on). Like every write: checked again on a fresh read,
  backup first, read back, logged, and undoable from Recent batches. The codes can be used in
  entries at once; they are not saved in Excel until **Save Excel file**.
- Only those column L cells are allowed for this write (E09 guard); undo of them needs no worker
  on the row.
- If Labour Detail is protected in Excel, Excel refuses the write and the tool says so.
- `POST /api/activities/add`; tests in `backend/tests/test_setup.py` and
  `frontend/e2e/add-activity.cjs`. Two older browser tests updated (the new section comes first
  on the tab; a timing race).

## Slow PCs: less reading through Excel, progress, a log (30 Oct 2026)

Reported: on coworkers' PCs (i5 10th gen, 8 GB, 3 GB of it for graphics) the tool kept loading.
In practice mode it is light (about 150 MB for the server, 11 MB for the page, a worker picked in
0.1-0.2 s with the CPU slowed 4x), so the cost is in live mode, where every read goes through
Excel. Found and changed:

- **Half the reading.** A day sheet was read whole through Excel: 3,508 rows x 18 columns, 31
  times on every check. Now only the blocks that can hold a worker are read (the last worker in
  Labour Detail plus 10 blocks): about 1,780 rows for the INDIAN workbook. Rows past them are
  blank, so the result is the same.
- **No pile-up.** The check gave up after 2 minutes while Excel went on reading, and pressing
  Check again queued a second full read behind the first. The check now has 15 minutes, a second
  one is refused while one reads, and re-reading on switching back from Excel is skipped while
  the last one is still on its way.
- **Progress.** While the start page reads it shows "Reading from Excel: sheet 12 (12 of 32)" with
  a bar, instead of a spinner.
- **A log on each PC**: `Labour Entry Tool/logs/labour-tool.log` (path printed at start): version,
  Windows and memory at start, Excel steps over 2 s, requests over 5 s, errors.

## Day list newest first; batches list scrolls (30 Oct 2026)

- **Already in Excel for this day** shows the workers pushed most recently at the top, each with
  "added 12:54" (the push time), newest push first. The workbook keeps no entry times, so the
  order comes from the tool's change log; rows typed in Excel directly have no time and follow
  below in sheet order. Undone pushes don't count.
- **Recent batches** keeps a fixed height (240 px) and scrolls; it now loads the last 200 pushes.
- `frontend/e2e/daylist-order.cjs` tests both on made-up data.

## Time cards from an Excel list (30 Oct 2026)

Asked for: print time cards from an Excel file of calling names instead of typing them.

- On the Time cards tab, **Load from Excel file…** (or drop the file on the list box) reads an
  .xlsx, .xlsm or .csv and fills the list with its calling names **in the file's order**, which
  is the print order. A file with several columns works too: the column with the most names
  from Labour Detail is used, a header row is skipped, other columns (names, NIC) are not read.
  Names not in Labour Detail are listed as "Not found" before printing.
- The file is only read, in memory: nothing is saved or changed.
- `POST /api/timecards/list`; tests in `backend/tests/test_timecards.py` and
  `frontend/e2e/timecards-list.cjs` (made-up files).

## Entered on the wrong day: move a sheet (30 Oct 2026)

Found in use: entries typed without checking the day only showed up as wrong in the manpower
sheet, and the only way out was to discard the sheet and type it all again.

- Under each day of the manpower sheet: **Move to [another day…]** moves all of that sheet's
  waiting entries to the chosen day, after a confirmation naming both days. A worker already
  waiting on that day is replaced (said in the confirmation), not doubled. The moved entries are
  checked again for the new day (confirmations and overwrite start over), and the entry screen
  follows to it. Nothing is written to Excel until the push.
- The form heading shows the day being entered: "Add a worker · Friday, October 9 (sheet 9)", in
  orange, so the day is in view while typing.
- `frontend/e2e/move-sheet.cjs` tests it on made-up data, down to what reaches the workbook.

## Reverted: suggestions for workbooks without codes (30 Oct 2026)

The change that found partners by times alone and grouped workers by calling-name prefix
(commit 12387d8) broke the suggestions in use and was reverted: suggestions work as before it.

## Close a workbook from the top bar (30 Oct 2026)

- The workbook name in the top bar is now a menu of the workbooks open in the tool: click one to
  work on it, **✕ Close** to take it off the list, or **Open another workbook** (was *+ Workbook*).
  Closing asks first and only takes the workbook off the list: the file and Excel are not
  changed, and it can be opened again later.
- Closing one that is not in use leaves the entry screen and its waiting entries as they are.
  Closing the one in use warns if entries are still waiting, then moves to another open
  workbook; closing the last one goes back to choosing a workbook.
- The made-up demo (`scripts/demo_two_books.py`) now opens three workbooks;
  `frontend/e2e/close-workbook.cjs` tests closing them.

## Test pass: two bugs fixed (30 Oct 2026)

Every test run end to end: 354 backend tests (with the golden tests on the sanitized October
snapshot), lint, type checks, and all 12 browser tests on practice copies.

- **Fixed: "Next day" kept from a suggestion.** A worker whose suggested times run past midnight
  (e.g. 07:00-03:00) got "Next day" with the suggestion; typing a day shift over it (Out 19)
  kept "Next day", so 07:00-19:00 counted as 34 hours. Typing over suggested times now works
  "Next day" out again from the times typed.
- **Fixed: a fast Enter after taking a suggested code.** The second activity box only appeared
  a moment after the code was taken, so a quick next Enter moved to it instead of adding the
  worker (4 of 20 workers in a fast run). The box is now there beforehand, and the times and
  code move the cursor on at once: name and Enter five times adds a worker at any speed.
- Lint: the lines the rename made too long (the pre-commit check would have refused a commit).
- `fixtures/sanitized/*.json` is now ignored by git: the snapshot is built from the real
  workbook and stays on the PC (nothing of it was ever committed).
- Two older browser tests (`ui-smoke`, `same-for-many`) updated for the cleared form.
- Data note, not a bug: in the October INDIAN workbook, sheet 25 (Sunday 25 Oct) has day type
  "Holiday" while 25 Oct is not in the holiday list; the tool blocks a push there until the day
  type is fixed or 25 Oct is added as a holiday.

## Discard a whole sheet before pushing (30 Oct 2026)

- Under each day of the manpower sheet: **Discard sheet N** removes all of that sheet's waiting
  entries, after a confirmation that names the sheet, its date and how many entries go. Other
  sheets stay in the queue and Excel is not changed. (Entries already pushed are taken back with
  Undo, as before.)
- `frontend/e2e/discard-sheet.cjs` tests it on made-up data.

## Suggested times filled in (30 Oct 2026)

Found in testing: the suggested times were only shown in the empty boxes; they had to be typed.

- Picking a worker now **fills in** Time In and Time Out with the suggested times (orange until
  changed) and selects Time In. Right: Enter, Enter goes on to the activity. Wrong: type, and the
  new time replaces it (also when typed straight after picking the worker). Typing another name
  takes the suggested times away again; times already in the form are never replaced.

## A clean form after each worker, with suggested times (30 Oct 2026)

Found in testing: after adding a worker (or a set of workers) or pushing, the times and activity
code stayed in the form, so the next worker's suggestions never showed.

- After **Add worker** the form is cleared, and after a push too (unless a worker is being
  typed). Keeping the last entry was there for crews; the suggestions now cover that, because the
  workers just added count as "today" for their partners.
- **Suggested times**: the empty Time In and Time Out show the suggested times; Enter on Time In
  takes both and goes to the activity. From the times most of the worker's usual partners have
  today, else their usual times this month, else their trade's times today. Replayed on the
  October INDIAN workbook: exactly right for 71% of 4,074 entries (code suggestions unchanged:
  76% first, 89% top three).
- A worker of a crew is now four Enters when the suggestions are right: name, Enter (times),
  Enter (code), Enter (add).
- `frontend/e2e/suggest-fill.cjs` tests it on made-up data.

## Change entries on the manpower sheet before pushing (30 Oct 2026)

Found in testing: the manpower sheet only showed the waiting entries; nothing could be adjusted
there before pushing.

- Click an **In**, **Out** or **hours** cell to change it in place (Enter saves, Esc cancels). A
  new In or Out also scales the activity hours when they added up to the worked hours (as the
  entry form does): 07:00-19:00 with 11 h becomes 07:00-21:00 with 13 h. Times accept the same
  input as the form (7, 7.30, =16-7); an Out earlier than In is the next morning.
- Under each worker's name: **✎** moves the entry back into the form, **✕** removes it.
- The queue re-checks after every change; while it does, the sheet says "Checking…" instead of
  showing the entries as problems.
- `frontend/e2e/manpower-edit.cjs` tests it on made-up data, down to what reaches the workbook.

## Name: Pattern-Based Labour Entry Assistant (29 Oct 2026)

The tool is now called the **Pattern-Based Labour Entry Assistant** ("Labour Entry Assistant" in
the top bar and the browser tab): pattern recognition on the workbook's own entries, by counting,
with no AI and no internet. The data folder (`Labour Entry Tool`), `LabourEntryTool.exe` and the
repository keep their names, so nothing moves.

## v1.0.0 (29 Oct 2026)

First release: the Windows package (`LabourEntryTool-windows.zip` on the Releases page) and
everything below.

## Windows package: no Python needed (29 Oct 2026)

Asked for: run the tool on a PC where Python is not installed.

- `LabourEntryTool.exe` in a folder with Python and every package inside (PyInstaller, one
  folder, about 60 MB unzipped). Double-click starts the tool and opens the browser, like
  `start.bat`; double-clicked again while it runs, it just opens the browser. An error stays on
  screen instead of the window vanishing. An optional `config.yaml` goes next to the .exe.
- Built on GitHub's Windows machines on every push to main
  (`.github/workflows/windows-package.yml`): tests, build, a self-test of the parts that load
  late (Excel COM, the Browse dialog, the .xlsb readers), a start-up check against the start
  page, then `LabourEntryTool-windows.zip` under the run's Artifacts. A `v*` tag also publishes
  it as a release.
- `start.bat` (with Python and `git pull`) still works as before.

## Place names and better activity code suggestions (29 Oct 2026)

Research on the INDIAN October workbook (read only): the activity list is the project's WBS
codes, numbered after MasterFormat: four pairs for the kind of work (`03-11` formwork, `03-20`
reinforcing, `04-22` block masonry, `01-54-23` scaffolding, ...) and an optional suffix for the
place (on this project `-P` parking area, `-A` arcade, `-C` core, `-S` skywalk, `-C-1` core 1,
`-C-8` core 8). Codes and suffixes differ per project, so none is written into the tool.

- **Place names, asked once.** After the first check of a workbook, the start page lists the
  suffixes found in its activity list (most used first; the rare ones folded away) and asks what
  they mean. The names are kept per project (the sheets' Project / Activity Centre), so every
  workbook of the site shares them, and they survive restarts. A suffix is asked about once,
  named or left blank; a new one appearing in a later list is the only thing asked again.
  *Place names* on the start page edits them.
- The entry screen shows the place under the activity code, in the code list and on the
  suggestion chips; the manpower sheet shows it in the Description column.
- **Code suggestions, partners first.** Replaying the whole month showed what predicts a
  worker's code best: the code their usual partners (same code and times on the last days) have
  today, then workers of the trade with the same times, their own last day, the trade today and
  this month. First guess right for 76% of the 4,075 entries, top three 89% (own last day first,
  as before: 64% and 85%). The best one shows in the empty first Activity box; **Enter takes
  it**. The others are chips ("Codes:") with the place and why they are suggested; the code
  list puts them first.

## Several workbooks; activity checks per workbook (29 Oct 2026)

Asked for: the SUB CONTRACT workbook has the same layout as the INDIAN one, but no activity codes
(Excel books all the hours to ZIDLE). Work on several workbooks, and make the activity-code and
hours check a setting of each workbook.

- **Several workbooks at once.** *+ Workbook* (top bar) opens another workbook on the start page;
  the ones already open stay open, each with its own connection, month, checks and undo. A menu in
  the top bar switches between them; one already checked opens straight on the entry screen. If
  entries are still waiting to go to Excel, switching asks first (they belong to the workbook
  they were made for). The start page lists the open workbooks, to switch to or close.
  *Change workbook* is now *Check workbook*.
- **Check activity codes and hours**, a tick box on the start page, per workbook. Off: the rules
  on activity codes and their hours (E04, E05, E06, M05, M06, W08, and E03 on activity hours)
  are left out of the health check, the queue and the day list; the readiness check no longer
  asks for an activity list or the medical code; the entry form has no activity boxes (Enter on
  Time Out adds the worker); medical leave is hidden; the manpower sheet has no activity rows.
- The tool unticks it by itself for a workbook whose activity list is empty, or where many
  entries have times and none has a code. A choice made by hand is remembered for that kind of
  workbook (next month's "... November 2026 - SUB CONTRACT" too), in `workbooks.json` in the data
  folder.
- On the SUB CONTRACT file (read only, nothing changed): its activity list is empty, and none of
  its 1,497 entries with times has a code. Its health check had 1,496 "unallocated hours go to
  ZIDLE" (W08) notes; with the box unticked they are gone.
- `scripts/demo_two_books.py` and `frontend/e2e/workbooks.cjs`: two made-up workbooks, one with
  codes and one without, to try or test this.

## The page waiting forever for Excel (29 Oct 2026)

Found in testing: the page stayed blank on start. The server was running, but `/api/setup`
never answered. It asks Excel for its open workbooks, and Excel answers no other program while
a message box or dialog is open (or a cell is being edited).

- The start page waits at most 5 seconds for that list, then shows: "Excel isn't answering.
  Check Excel for an open message box or dialog (or a cell being edited), close it, then press
  Check again", with a Check again button.
- Every other request to Excel gives up after 2 minutes with the same advice instead of hanging.
- If anything in the page breaks, the error is shown on screen with a Reload button instead of
  a blank page.

## Time cards on protected sheets (29 Oct 2026)

Found in testing: opening the Time cards tab showed "Excel error: '-2147352567 Exception
occurred. (0, None, None, None, 0, -2146827284)'". That is Excel's 0x800A03EC ("can't do that
here"), raised while reading a time card sheet's formulas to find the Calling Name cell. Excel
refuses that read on a protected sheet whose formula cells are hidden.

- The Calling Name cell is then found from the labels and values alone (E8 on Time Card
  (Internal)). A sheet Excel won't read no longer breaks the tab: it shows a note, and the cell
  can be typed by hand.
- Excel's error inside a COM exception is now decoded: 0x800A03EC reads "Excel refused the
  request. The sheet may be protected, or a cell locked." (or Excel's own description), never
  the raw numbers.
- If the calling name can't be written (a locked cell on a protected sheet), the message says
  how to fix it: unlock the cell (Format Cells > Protection > untick Locked) or unprotect the
  sheet. Printing itself works on protected sheets.

## Print time cards in one go (29 Oct 2026)

- New **Time cards** tab. Give it a list of workers (`INB-01 to INB-20`, a comma list, "everyone
  who worked this month" or "everyone in Labour Detail"); it shows the exact cards and flags names
  it can't find. For each worker it writes the calling name into the time card sheet's Calling
  Name cell, lets Excel recalculate the card, and prints the sheet through Excel (`PrintOut`) with
  the print area, page setup and printer set in Excel, without the print dialog.
- The time card sheets ("Time Card" in the name) and their input cell are found automatically:
  the cell right of the "Calling Name" label that the card's formulas refer to (E8 on Time Card
  (Internal)). The cell can be changed on the page.
- Runs card by card on the Excel thread, with a progress bar ("Printing 5 of 20: INB-05"), 1
  second between cards for the print queue, 1 to 5 copies each, and "Stop after this card".
  Afterwards the cell gets its original value back; nothing is saved. Only a time card sheet's
  single cell can be written this way, never a day sheet or Labour Detail.
- Practice mode goes through the list without printing.
- Tests: `backend/tests/test_timecards.py` (cell detection, the job, refusals, stop), an xlwings
  stand-in test (write, recalculate, print in that order), `frontend/e2e/timecards.cjs`.

## A look with more colour (29 Oct 2026)

- Site palette: a dark slate top bar with an orange brand mark and orange rule, safety orange for
  the main actions and step numbers, a warm paper background and white cards with a soft shadow.
  Dark mode follows the same scheme.
- Each part of the screen has its own coloured top edge: day row (slate), entry form (orange),
  manpower sheet (blue), waiting list (green), day list and batches (grey). The start page cards
  use orange.
- Day row: Saturdays amber, Sundays and holidays red (from each sheet's day type), a green dot
  under days that have entries, the open day solid orange, and a small legend.
- The quick-fill tools are dark slate buttons, apart from the orange main flow; worked hours in
  large orange type (green when all is well).

## Search inside the suggestions box (29 Oct 2026)

- The blue box under the worker now starts with a search field ("Search for another worker…").
  While something is typed, the buttons show matching workers from the whole Labour Detail (up
  to 12; "entered" marks workers who already have the day). With the box empty, the "usually on
  the same record" suggestions come back. It shows even when there are no suggestions.
- A click on a result adds it and keeps the results, to click several. Enter adds the top (or
  highlighted, ←/→) result and clears the box for the next name. A comma list still works; Esc
  clears the search; Backspace on an empty box removes the last added worker.
- This replaces the separate "+ add a worker" box in the "Same entry also for" row.

## Day list scrolls in its own box (29 Oct 2026)

- "Already in Excel for this day" (200+ rows on a full day) now scrolls inside a box of at most
  520 px (60% of the window on small screens), with its column headings fixed at the top. The
  rest of the page no longer stretches.

## Hours follow each worker's own times (29 Oct 2026)

- A worker given their own times in a group gets hours that fit their own day, typed hours
  included: 7–19 typed as 11 h becomes 13 h for a worker at 7–21, and 11 h for one at 7–19.
  - One activity: always that worker's own worked hours.
  - Several activities whose typed hours fill the main worker's day: shared again in the same
    proportions over the other worker's day, in quarter hours (5.5 + 5.5 at 7–19 → 6.5 + 6.5 at
    7–21).
  - Typed hours that don't fill the day stay as typed; blank ones share the rest.
- `frontend/e2e/own-times.cjs` checks the typed case: 11 typed at 7–19 → 13 written at 7–21.

## Own times for one worker in a group (29 Oct 2026)

- Right-click a name in "Same entry also for" (or click it) to give that worker their own Time In
  and Time Out (Enter saves, Esc cancels). The chip then shows them, e.g. "INB-05 · 08:00–17:00".
  Activities stay shared. Hours left blank are worked out from that worker's own times; typed
  hours stay as typed. "Same as the others" removes the own times, and removing the chip removes
  them too.
- New browser test `frontend/e2e/own-times.cjs`: three workers, one with 08:00–17:00, are written
  as 7–19 (11 h), 7–19 (11 h) and 8–17 (8 h).

## Excel-style sums in the number boxes (29 Oct 2026)

- Hours, Additional hours, Time In and Time Out accept a sum starting with "=", as in an Excel
  cell: `=16-7` → 9, `=21-5` → 16, `=(21-5)/2` → 8, `=6+24` → 06:00 next day. The answer shows
  under the box while typing ("= 9"); leaving the box replaces the formula with its number, which
  is what gets written to Excel. Enter adds the worker straight from a formula.
- Only numbers, + − × ÷ (or * /) and brackets: a small parser (`frontend/src/calc.ts`), never
  `eval`. A wrong formula ("=16-", "=1/0") is flagged: "Check the formula, e.g. =16-7".
- New browser test `frontend/e2e/formulas.cjs`.

## Very long days are allowed (29 Oct 2026)

- A day over 16 worked hours (e.g. 07:00 to 06:00 next morning = 21 h) is now a note, not a
  warning: still shown ("Very long day … Nothing to do if the times are right"), but it no longer
  needs "It's correct" ticked and never holds up the push. Rule W01 is INFO.
- "✓ Looks right" also shows when the only messages are notes.

## Changes made in Excel show up without reloading (29 Oct 2026)

Found in testing: an activity code added to Labour Detail in Excel was rejected as unknown,
because the tool kept the copy of Labour Detail it read at the start.

- **Back from Excel:** when the tool's window gets focus again, it reads Labour Detail (workers,
  activity codes) and the open day again, at most once every 3 seconds. A code or worker added
  in Excel appears in the suggestions, and entries changed in Excel show in the day list.
- **Unknown code or worker:** before an entry is called wrong for an unknown activity code (E04)
  or a worker not on the sheet (E07), the server reads Labour Detail and the sheet again, at most
  once every 3 seconds so a code typed letter by letter doesn't trigger a read per key.
- Unchanged: a push always re-reads everything it checks, and *Reload from Excel* still forces a
  full re-read.
- Practice mode works on the copy taken when the file was opened; changes made in Excel reach it
  only after saving and opening the file again on the start page.

## "Usually on the same record" suggestions (28 Oct 2026)

- **The pattern in the October file:** 96% of worker-days have at least one other worker with
  exactly the same entry that day (same In, Out, activities and hours), and 23% are in groups of
  20 or more.
- **Suggestion buttons:** when a worker is picked, the form shows up to 12 workers who most
  often shared that exact entry on the same day in the last 10 days, more recent days weighing
  more. Workers already entered or waiting for the day are left out. "9/10" = together on 9 of
  the last 10 days. A click adds the worker to "Same entry also for" and the list re-ranks around
  everyone chosen so far; "add all" adds the whole list.
- **Measured:** replaying October in entry order and clicking only correct suggestions, 65% of
  worker names would be one click instead of typing (2,264 of 3,504).

## Same entry for several workers (28 Oct 2026)

- **Several names at once:** type them in the Worker box, separated by commas, e.g.
  `INB-01, INB-02, INB-05 ⏎ 7 ⏎ 19 ⏎ code ⏎ ⏎`. The first becomes the worker and the others get
  exactly the same entry: times, activities, hours, additional hours and remark. A pasted
  column of names becomes a comma list.
- **"Same entry also for" row** under the worker card: add more names (search with ↑/↓ and
  Enter; a comma list works too), add a saved crew with one click, remove one with ×. Backspace
  on the empty box removes the last name; Enter on it moves on to Time In. Workers already
  entered for the day are marked.
- The Add button shows how many will be added ("Add 3 workers"). Names that match nothing are
  reported ("Not found: XYZ-99") while the others are kept. Each worker is checked separately in
  the waiting list and on the manpower sheet.
- New browser test `frontend/e2e/same-for-many.cjs`.

## Daily stories from GitHub, traditional tales (28 Oct 2026)

- **New stories without updating:** stories now live in `stories/stories.json` at the top of the
  repository. The file is built into the app, and the app fetches a fresh copy from GitHub
  (raw.githubusercontent.com) at most once a day. Without internet it keeps the last copy, then
  the built-in one. Downloaded stories are checked (shape and size, shown as plain text) before
  use. The day's story stays fixed once its first chapter is open.
- **Real tales replace the invented ones:** traditional tales, researched and retold with their
  source credited under each chapter:
  - *Nasreddin Hodja: Seven Short Tales*: "Do you know what I'm going to say?", "Eat, my coat,
    eat!", the cauldron that had a baby, the ring under the streetlamp, riding backwards, the
    smell of the soup, and "Whom do you believe?".
  - *Andare, the King's Jester*: behave like an ox, the king's sugar, moving the hill, the golden
    mango, the eggs in the pond, the minister who couldn't sleep, and the last joke.
  - *Mahadenamutta and His Five Pupils*: the wise man, waiting for the river to sleep, sowing
    without footprints, the missing pupil, and the goat and the pot.
- Stories can have 1 to 7 chapters; the top bar shows progress out of the day's total.
- The hidden items now come from these tales (the dead cauldron, the king's "sand", the golden
  mango, Pol Bae Muna's torch…).
- `backend/tests/test_stories.py` checks the stories file.

## Lighter and faster (28 Oct 2026)

Measured on the October INDIAN workbook (practice mode, same machine):

| | Before | After |
|---|---|---|
| Start-up until ready | 8.8 s | 1.9 s |
| Reading the .xlsb (31 day sheets) | 9.0 s | 1.4 s |
| Python imports at start | 1.1 s | 0.45 s |
| Month of day sheets sent to the browser | 4.6 MB | 1.9 MB |
| App bundle (gzip) | 78 KB | 39 KB |
| Installed packages (disk) | 58 MB | 41 MB |
| Backend test suite | 32 s | 13 s |

- **Day sheets are read with python-calamine** (Rust); Labour Detail is still read with pyxlsb so
  `#N/A` codes are kept. The two readers give an identical snapshot of the October workbook;
  pyxlsb is the fallback if calamine is missing.
- **Day views no longer send Excel's cached formula results** (two thirds of each day; the
  screen uses the computed values).
- **openpyxl is loaded only when a registration file is read.**
- **Plain `uvicorn` instead of `uvicorn[standard]`:** uvloop, httptools, watchfiles, websockets
  and python-dotenv are not needed for a local single-user server.
- **The UI runs on Preact (preact/compat)** instead of React: the same components, half the
  bundle.
- `ROADMAP.md` keeps the parked plans: daily stories from a file on GitHub, the update prompt in
  `start.bat`, and the open items.

## Daily story (28 Oct 2026)

- A small reward for entering data, text only (about 4 KB compressed, no images):
  - **Chapter 1** of the day's story unlocks on the first push once 15 workers have been pushed
    to Excel that day.
  - **The other 6 chapters** unlock as hidden points grow: one point per worker pushed, half a
    point more for each entry without warnings.
  - **Three funny site stories** rotate, a new one each day: the helmet-stealing crow, the singing
    concrete mixer, and the case of the empty tea flask.
  - **Hidden items:** a push now and then "finds" one of 12 funny items for a collection.
  - **Never in the way:** a small note in the corner that can be ignored, a 📖 button in the top
    bar to read (it shows chapters unlocked, e.g. 1/7), and "Turn the story off" (click 📖 to turn
    it back on). Progress is kept in the browser and resets each day.
- Typing into Time In, Time Out, Additional hours or an activity code now replaces what is there
  (the box's text is selected on focus), so the times and codes kept from the last worker can be
  overtyped without deleting them first.

## Entry screen design pass (28 Oct 2026)

- **Plain words everywhere:** every problem the API returns now carries its plain-language form
  (`Issue.plain`: title, where, what, what to do). The entry form, queue, day list, header banner
  and dialogs show that instead of rule codes and messages. A warning is confirmed with an
  "It's correct" tick.
- **Entry form:**
  - numbered steps (1 Worker, 2 Time In, 3 Time Out, 4 Activity code) and larger 16 px inputs;
  - example hints under the time boxes, and form errors in plain words;
  - only the filled activity lines plus one empty line are shown;
  - Quick fill tools (Start day from previous days, Crew entry, Medical leave) are grouped at the
    top as their own buttons; "Add worker" is the main button;
  - a keyboard help line.
- **Faster keyboard flow:** Enter on an activity code moves to the next activity line, because the
  hours fill themselves; Enter on an empty activity line adds the worker. A one-activity worker is
  `name ⏎ 7 ⏎ 19 ⏎ code ⏎ ⏎`.
- **"This worker's day" panel** (was "Excel will show"): worked hours in large type, then Normal,
  Overtime, Time at work, hours with no activity (only when there are some) and how the day
  counts. The border is green, yellow or red by status. On the 22:00 warning, a one-click
  "Yes, they had dinner" fills -1 additional hours and the remark.
- **Day bar:** the full date ("Monday, October 26, 2026"), day type and workers entered.
- **Queue and day list:** plain column names (Worked, Overtime, Status) with no ZIDLE; a
  "✓ Ready" pill; "Replace what's in Excel" instead of "Overwrite existing"; "Remove all" and
  "Clear" ask before acting; success messages say what happened and remind you to save.
- The push bar is no longer sticky (it was covering the sheet).

## Check against the manpower sheet (28 Oct 2026)

- The manpower sheet is now part of the entry screen, under the form, and updates live: each entry
  added shows up as a new worker column straight away. **Push N entries to Excel** sits at its
  bottom (it replaces the Write button in the queue), so the sheet is always seen before writing.
  The queue below still lists the problems and the Edit/Remove links.

- Each sheet starts with the day's date in large type ("Monday, October 26, 2026") and the time it
  was entered. Every tick shows that activity's hours in brackets, e.g. ✓ (5.5).

- **Check as manpower sheet** (in the queue) draws the waiting entries like the paper "Daily
  record of manpower" form, so they can be compared with the paper before anything is written:
  - workers across the top, 10 per sheet (more workers spill onto further pages);
  - the Emp.No (calling name), In, Out, Normal Hrs and OT rows, with Normal and OT split the
    way Excel does (8 h on a Normal Day, 5.5 on Saturday, 0 on a Sunday or holiday);
  - activity codes down the side, with a tick where a worker did that activity (with each line's
    hours when a worker has more than one);
  - the date, sheet number, prepared by, project and day type from the day sheet.
  Workers already in Excel for that day can be shown too, in grey. *It matches: write to Excel*
  writes the queue. The Description column stays blank because the workbook has no activity
  descriptions.

## Two or three activities: hours shared out automatically (28 Oct 2026)

- Activities whose Hours box is left empty share the worked hours equally, in quarter hours:
  7-19 (11 h) over 2 activities gives 5.5 + 5.5, and over 3 gives 3.75 + 3.75 + 3.5. Hours
  typed on one line are taken off first; the rest is shared by the empty ones. The shared hours
  show in green as "(auto)" and follow the times when they change.

## One activity: hours filled in automatically (28 Oct 2026)

- With one activity and its Hours box left empty, the entry gets all the worked hours: Out - In,
  less 1 h for lunch (Out after 12:00), or 2 h for lunch and dinner (Out after 22:00), plus any
  additional hours. Examples: 7-19 is 11 h, 7-23 is 14 h, 7-03 next morning is 18 h. The box
  shows the number as "11 (auto)" and follows the times when they change. Typing a number
  overrides it, and with several activities the hours are typed as before.

## Problems in plain words (28 Oct 2026)

- The start page describes every problem the way an Excel user sees it, with no rule codes or
  tool terms ("effective", "ZIDLE", "ERP", "block"). Each problem has a short title, where it is
  (sheet, row, column name and cell, worker) and what is wrong with the actual values, plus a
  "What to do" line. Problems are grouped by what is wrong; the summary reads "8 mistakes to
  correct, 712 things worth checking". The wording comes from `app/domain/plain.py`.

## Guided start page (28 Oct 2026)

- **Start page:** the tool now starts empty. Drop the workbook on the page, browse to it, or pick
  one that is already open in Excel. Then it checks the workbook, offers fixes, runs the readiness
  checks and says when entry can start:
  1. *Check and fix*: the full health check of the live workbook. The tool can fix sheet dates and
     day types (one click per sheet, or all at once, with undo). "It's a holiday" / "Keep as
     holiday" marks a date as a holiday instead. Missing employee codes can be filled from
     registration files dropped on the page. Errors it can't fix are listed by sheet, cell and
     worker, with *Check again*. Warnings and notes are folded away.
  2. *Ready*: workbook and mode, month, headers, workers, employee codes, activity list, medical
     code, Excel formulas agreeing with the tool, the day builder for the next day, and the
     backup folder. *Start entering data* opens entry at the next day to enter.
- **Practice mode** on the start page: a copy in memory, so nothing reaches Excel or the file. It
  is always on where Excel can't be driven.
- **No config needed:** the month comes from the file name ("October 2026"), falling back to the
  sheet dates. Holidays are set on the start page. Backups and the audit database go to
  `~/Labour Entry Tool` ($LABOUR_TOOL_DATA). `config.example.yaml` is no longer loaded
  automatically.
- **`start.bat`:** double-click to set up on first run and then start; it opens the browser.
- `--demo FILE` still goes straight to entry; *Change workbook* returns to the start page.

## Code review fixes (27 Oct 2026)

- **Excel left on manual calculation:** if switching calculation back failed after a batch (Excel
  busy at that moment), the error was lost and the workbook could stay on manual. Each restore
  step (calculation, screen updating, recalculation) is now tried separately, and a failure is
  reported with the steps to fix it in Excel.
- **Read-back failure after a good write** (entries, employee codes): the batch stayed "pending"
  and the UI reported a failure for data that was written. Now: status written, audit done, and a
  message that only the check failed.
- **Labour Detail read capped** at the worker rows + 500 (formatting far down could stretch Excel's
  used range to a million rows).
- **Activity list gaps:** a blank cell in column L no longer hides the codes below it.
- **"7.30" typed as a time** now means 07:30 (it was read as 7.3 decimal hours = 07:18 and
  rejected). .15/.30/.45 are never quarter-hour decimals, so this is unambiguous.
- **Queue:** entries added while a write is running are no longer cleared when it finishes.
- **Reload from Excel** on the day bar, for changes made directly in Excel.
- **Medical leave** from a sheet that is not a day of the month now explains instead of failing.
- Browser smoke tests for medical leave and the codes page added to `frontend/e2e/`.

## Automation: start a day from previous days (27 Oct 2026)

Patterns measured on the October INDIAN data (4,075 worker-days): 84% of a day's workers worked
the day before; 82% of entries are identical to ≥5 others that day; crews change together (Out
and/or activity, In almost never); 97% have one activity and 100% book all effective hours;
Sundays use 07:00–16:00 (74%) and a different set of workers.

- `domain/daybuilder.py`: carry each worker's last usable entry (≤3 days back) into crews of
  identical entries; attendance ticked for 1–2 days back (85%/64% came) and unticked for 3 (55%);
  Sundays tick last Sunday's workers and apply the most used Sunday shift. Single-activity crews
  leave hours to be computed from In/Out.
- `GET /api/days/{sheet}/build`; UI **Start day from previous days…** with crew-level edits,
  untick/split per worker, then the normal queue, checks, write and read-back.
- Queue: one click confirms a warning type for every entry that has it.
- Golden replay test: ≥97% of workers proposed, ≥75% of attendance ticks right.

Demo (sheet 26): 101 workers in 15 crews built in 0.4 s; 91 queued, checked in 0.35 s, written in
one batch after 2 bulk confirmations.

## Medical leave (27 Oct 2026)

Office practice (from the site office): a worker on medical leave gets a medical line `<base> M` (e.g.
`INC-08 M`) with 10 days, Sundays skipped, In 7 Out 16, activity `00-00-10-00`.

- `domain/medical.py`: medical name and working-day planning (Sundays skipped, holidays optional,
  days past the month listed separately).
- `service.medical_preview` / `medical_leave`: adds the line to the first empty Labour Detail row
  when new (copying name, trade, ID, employee code from the base; approved, audited, undoable only
  once its days are undone), then writes the days as one batch through the normal checks.
  Previews plan against the sheets as they will be (the new block already named).
- New warning W09: a medical day with OT (Saturday 2.5 h, holiday 8 h, as Excel computes it).
- Write guard: Labour Detail A–H only for the specific new row. The fake workbook now derives
  each block's column A from Labour Detail like the real formula.
- API `POST /api/medical/preview`, `POST /api/medical` (needs `approve`); UI **Medical leave…**.

On the INDIAN demo, `INC-08` from 26 Oct: row 251 added, 6 days written (26–31 Oct), 4 listed for
November; from 20 Oct the preview flags 21–24 Oct (he worked those days) and Saturday OT.

## Phase 4 — Employee codes and registration (27 Oct 2026)

**Built**
- `registration/reader.py`: openpyxl reader that finds columns by header text (Indian layout with
  the extra Designation column, supply layout, or a plain calling-name list). Real Excel dates are
  kept as ISO text.
- `registration/checks.py`: R01–R06 (calling names, duplicate codes/IDs, designation/trade
  spelling, NIC format and NIC vs date of birth/gender with the Feb-29 rule, unreadable/mixed dates,
  under 18, list vs registration) and the next free calling name per prefix.
- `registration/proposals.py`: code proposals for blank/#N/A/0 rows (registration by normalised
  calling name, else base code), soft notes (ID differs, code given twice in the registration),
  hard conflicts (code already used by another person); ID cross-check registration ↔ Labour
  Detail (name differs / one character / not found).
- `service.write_codes`: approved writes into Labour Detail G with a fresh re-check per row,
  backup, audit, read-back; undo restores codes (former `#N/A` formulas come back blank, with a
  note). The write guard is now sheet-aware: day-sheet inputs only on day sheets, F3/H3/F4 only
  for an approved header fix, Labour Detail G only for approved codes.
- API `/api/registration` (+ CSV), `/api/codes`, `/api/codes/conflicts.csv`, `/api/codes/write`;
  CLI `python -m app.registration`; `--registration` for the server/demo; UI tab
  **Codes & registration**.

**On the files provided** (September 2026 supply registration + its 73-name list): 17 findings,
including 5 dates of birth that disagree with the NIC, 3 invalid NIC numbers, 2 unreadable dates
of birth, 2 dates written yyyy.mm.dd, `Supply-Supervior` twice, 1 trade group ≠ calling name, and
2 names only on the list (checked by `test_golden_registration.py`).

**Not possible yet:** the plan's Indian numbers (36 codes from the registration, 13 duplicate XIN,
29 ID conflicts) need the Indian registration file, which is not available. These supply files
have no employee codes and no Indian workers, so for INDIAN only `INC-46 M` (base code) can be
proposed; the other 37 can be typed in from the office's list.

## Phase 3 — Entry UI (27 Oct 2026)

**Built**
- React + TypeScript + Vite app (`frontend/`), built into `backend/app/static/app/` and served at
  `/`. Committed build, so the office PC needs only Python.
- Name prompt (once per browser), status bar (workbook, DEMO badge, unsaved changes, Save
  workbook), day bar with entry counts and a header banner (H01–H03) offering **Fix** or **write
  anyway**.
- Keyboard-first entry form: worker search (calling name/name/employee code, fuzzy and
  hyphen-free), HH:MM times with 15-minute arrow steps and automatic overnight, 5 activity lines
  with hours prefilled from the remaining effective hours, additional hours and remark.
- Live preview from the server (total, effective, OT, ZIDLE, SUMMARY day count, BP Bill day) with
  every check inline; existing entry notice with **Edit** (overwrite).
- Suggestions: usual In/Out, copy of yesterday, the trade's activity and times today, recent codes;
  activity codes ordered by use this month. Month stats per worker (days, hours).
- Queue re-checked on the server whenever it changes (batch entries see each other); warnings are
  confirmed per entry; **Write to Excel** commits one batch and shows the read-back.
- Crew entry: by trade, search or saved crew (browser storage); same as the form or copy of
  yesterday. Day list with Edit/Clear. Recent batches with Undo.
- Backend: cached master/day reads for previews (writes still re-read), `GET /api/master`,
  `GET /api/days/{sheet}`, W02/W03 for new entries (`domain/crosscheck.py`), header fix with
  approval, audit and undo (`POST /api/days/{sheet}/header-fix`), `python -m app.main --demo`.

**Demo**
```powershell
python -m app.main --demo fixtures/sanitized/indian_2026-10.json   # http://localhost:8000
python -m pytest backend/tests -q   # 243 passed with the real .xlsb in fixtures/private/
node frontend/e2e/ui-smoke.cjs      # keyboard flow, crew, edit, undo, header fix: passed
```
On the INDIAN demo: 248 workers queued for one sheet are checked in 0.8 s; the 18 flagged W03
are the role-suffix codes and shared IDs booked at the same time (correct). Two bugs found by the
browser test and fixed: focus moved a tick late after Enter (fast typists lost keys), and the form
took focus from the name prompt.

**Not verified yet:** the "done when" items on real Excel (writes, read-back, timing) wait for the
Phase 2 smoke test on Windows.

## Phase 2 — Live Excel adapter (27 Oct 2026)

**Built**
- `domain/writes.py`: `EntryInput` → `EntryPlan` (ranges, old values, preview, issues) with the
  write-time checks E07 (calling name in exactly one block), E08 (overwrite must be confirmed) and
  E09 (only §5.4 input cells). BLOCK stops a write; every WARN and H01/H02 must be acknowledged.
- `service.EntryService`: preview, commit, read-back, undo, save. A commit re-reads each day sheet,
  plans every entry, writes only if all pass: backup → audit rows (pending) → one batched write →
  read-back of Excel's E/ZIDLE/OT and the written inputs against the preview.
- Undo writes the old values back through the same guard; refused when a cell changed since or the
  block now belongs to another calling name. Works for failed (partly written) batches too.
- `audit/store.py` (sqlite, before/after per cell), `audit/backups.py` (copy before the first write
  of a session, newest N kept), `excel/worker.py` (one thread runs every workbook call in order).
- `excel/xlwings_adapter.py`: attach by name pattern, bulk reads into the shared grid builder,
  batched writes with calculation paused and restored, SaveCopyAs, save, busy retry with backoff.
- `excel/grid.py`: grid → models code shared by the pyxlsb reader and the live adapter.
- `excel/fake_adapter.FakeWorkbook`: writable in-memory workbook that recalculates D, E and M–Q
  like Excel. Golden test: it reproduces Excel's cached results for all 4,075 INDIAN entries.
- API: `/api/status`, `/api/preview`, `/api/entries`, `/api/batches`, `/api/batches/{id}/undo`,
  `/api/save`. Config: `audit.db`, `excel.enabled`, `excel.busy_timeout`.
- `scripts/excel_smoke.py`: the Phase 2 "done" check for a copy of the workbook in Excel
  (`--fake snapshot.json` runs it without Excel).

**Demo**
```powershell
python -m pytest backend/tests -q   # 232 passed with the real .xlsb in fixtures/private/
python scripts/excel_smoke.py --fake fixtures/sanitized/indian_2026-10.json   # ALL PASSED
```
Golden rehearsal on the fake: the busiest day (200+ workers) re-entered on sheet 26 as one batch,
every read-back equal to the preview, undo leaves the sheet exactly as before.

**Decision:** PLAN.md §8 says to write `J:L` as a 5×3 block, but §5.4 forbids writing `L` in
block rows 2–5. The tool writes `J:K` (5 rows) and `L` (row 1) as separate ranges.

**Not verified yet (needs Windows + Excel):** the smoke test on a copy of the INDIAN workbook:
protection errors, Excel's recalculated values vs preview, undo, backup, and write timing (§8: if
one write takes > 3 s, write in batches only). Cross-entry warnings W02/W03 for new entries come
with the entry UI (Phase 3).

## Phase 1 — Health check (27 Oct 2026)

**Built**
- `domain/validators.py`: the §7 catalogue (`RULES`) and per-entry checks E01–E06, W01, W04–W06,
  W08, M06, plus header checks H01–H03. Pure functions, reused by the entry UI in Phase 3.
- `domain/health.py`: `run_health(snapshot, month_start, holidays)` adds the month-wide checks:
  M01–M05 (master data), W02 (< 8 h rest before the next sheet's shift), W03 (same base code,
  employee code or ID with overlapping times), W07 (upload lines per worker with a blank/0
  employee). H01/H02 messages state the impact (worker-days, hours, OT under the right rule).
- `rules.upload_line_count`: lines Excel builds per entry (K filled and non-zero, ZIDLE ≠ 0, OT > 0).
- CLI `python -m app.health` (console summary + CSV), FastAPI app `python -m app.main` with
  `GET /api/health`, `/api/health.csv`, `/api/rules` and a self-contained report page at `/health`
  (filters, search, editable holidays). The page moves into the React frontend in Phase 3.
- Config: `workbook_file` (the `.xlsb` the health check reads). Holidays stay editable in
  `config.yaml`, per run with `--holiday` / `--no-holidays`, or on the page. LAN stays off unless
  `allow_lan: true`.
- Messages use calling names only, never names or ID numbers.

**Demo** (INDIAN snapshot; every Appendix B item with its count, checked by `test_golden_indian.py`)
```powershell
python -m app.health "fixtures/private/Labour Entry Sheet October 2026 - INDIAN (2).xlsb"
# Errors: 7   Warnings: 712   Info: 12   -> 731 rows in the CSV
python -m pytest backend/tests -q   # 159 passed, 8 skipped (with the real .xlsb in fixtures/private/)
```

**Severity choices** (the plan gives none for M rules): M01–M03 and M06 are WARN, M04/M05 INFO.
Existing entries are reported under their own E/W rule (M07 in the plan).

**Not in this phase**
- Registration cross-checks (§5.8): need the registration `.xlsx`, so they come with the
  registration reader in Phase 4.
- Holidays for 2026 are still unconfirmed (§12 q5). The example config lists only 2026-10-25.

## Phase 0 — Verified against the real INDIAN workbook (27 Oct 2026)

The 26 Oct snapshot (SHA-256 matches PLAN.md §5.1) passes every golden test: Appendix A, and
effective / OT / ZIDLE recomputed = Excel's cached values for 4,074/4,074 complete entries.

**Fixed**
- `xlsb_reader`: the activity list stopped only at an empty cell, but `Labour Detail!L312:L502`
  hold a single space, so it read 500 codes. Whitespace-only now ends the list (309 codes).
- `rules.zidle_hours`: Excel's ZIDLE cell (P, block row 6) is
  `IFERROR(E - (IF(P1="",0,P1) + … + IF(P5="",0,P5)), "")`, decoded from the `.xlsb` formula
  records. It uses `+`, not SUM, so a non-numeric hours cell (`INC-74` day 15, `13\``) hides the
  whole ZIDLE line. `Computed.zidle` is now `None` in that case; numeric text is coerced like `+`.
  `activity_hours` keeps SUM semantics for display and allocation counts.
- Golden test: Appendix A's "73 distinct codes" counts codes as typed. Trimmed it is 72, because
  `INC-41` day 16 has `" 03-11-00-00-C-8 "` (M06).

**Demo**
```powershell
python -m pytest backend/tests -q   # 110 passed, 8 skipped (synthetic .xlsb needs Excel)
```

## Phase 0 — Foundations (26 Oct 2026)

**Built**
- Repo scaffold (PLAN.md §4): `.gitignore` covering every privacy path, `config.example.yaml` plus a
  Pydantic config loader, `ruff.toml`, and pre-commit hooks (ruff lint/format, pytest, and a hook
  that refuses `.xlsb`/`.xlsx`/`fixtures/private/`). The hooks run offline from the venv.
- `domain/models.py`: Worker, ActivityCode, DayHeader, Entry, Computed, Issue and snapshot models.
  Cells are stored raw. Excel errors are kept as text (`"#N/A"`).
- `domain/rules.py`: effective, OT, ZIDLE, total, SUMMARY/BP Bill day counts and the quarter grid,
  mirroring §5.5 including the boundary quirks. Day-type matching is case-insensitive and not
  trimmed, like Excel's `=`. Activity hours are summed like Excel `SUM` (text is ignored).
- `domain/codes.py`: calling-name grammar, normalisation (`INH22` ≡ `INH-22`), base/role-suffix
  person key, employee-code status (valid / missing / `#N/A` / 0 / invalid), activity trim and shape.
- `excel/xlsb_reader.py`: pyxlsb bulk reader for Labour Detail, the activity list, day types, all
  31 headers and all 500 blocks per sheet (inputs plus cached D/E/M–Q). pyxlsb returns errors as hex;
  the reader translates them to Excel error text.
- `excel/fake_adapter.py` with JSON save/load; `sanitize.py` with deterministic fakes that keep
  equality.
- `scripts/snapshot_fixture.py` (real `.xlsb` → sanitized JSON) and `scripts/make_synthetic_xlsb.py`
  (fake template workbook built by a hidden Excel instance, used for reader tests).

**Demo**
```powershell
python -m pytest backend/tests -q   # 105 passed, 12 skipped (golden: no INDIAN file yet)
python scripts/snapshot_fixture.py fixtures/synthetic/template_synthetic.xlsb -o $env:TEMP/snap.json
```

**Not yet verified: the Phase 0 "done" condition.** The real INDIAN workbook was not on this PC.
`backend/tests/test_golden_indian.py` encodes Appendix A and the 4,074/4,074 recompute check, and it
skips until the file is placed in `fixtures/private/`. Some counts depend on interpretations to
confirm against the real file:
- "worker-day with input" = any of G/H/J/K/L/R filled;
- "activity line" = non-blank J in block rows 1–5;
- upload-line counts are derived from the rules (activities + ZIDLE ≠ 0 + OT > 0);
- cached ZIDLE is read from P (block row 6) and cached OT from Q (block row 7).
