// A short guide to the SQL panel, written for an AI chat (ChatGPT, Claude, Gemini, …): the user
// copies it, adds what they need, and gets back one query to paste into the panel. Built from the
// table definitions in sql.ts, so it never lists a column that is not there. It holds no workbook
// data (no names, no entries): only the tables, the rules and examples.
import { SQL_SCHEMA } from "./sql";

const TYPE: Record<string, string> = { number: "number", text: "text", date: "date YYYY-MM-DD", time: "time HH:MM" };

export function sqlGuide(month?: string): string {
  const tables = SQL_SCHEMA.map((t) => {
    const cols = t.cols.map((c) => `  - ${c.name} (${TYPE[c.type] ?? c.type}${c.writable ? ", can be changed" : ""}): ${c.help}`).join("\n");
    return `### ${t.name}${t.writable ? " (SELECT, INSERT, UPDATE, DELETE)" : " (SELECT only)"}\n${t.help}\n${cols}`;
  }).join("\n\n");
  return `# Labour Entry Tool: SQL panel guide for an AI assistant

You are helping me write ONE query for the SQL panel of my Labour Entry Tool. It reads one month of
a labour timesheet workbook${month ? ` (${month})` : ""}: one day sheet per day of the month (day = 1 to 31),
workers by calling name (e.g. INB-19, INB-19 CH). Reply with the query in a code block and one line
saying what it does. Use only the tables and columns below. If my request cannot be done with these
rules, say so and suggest the closest query, or two queries to run one after the other.

## Tables

${tables}

## Rules of this SQL (a MySQL-like dialect, read in the browser)

- One statement at a time. One table per query (FROM one table).
- NOT supported: JOIN, UNION, WITH (CTE), sub-queries (IN (SELECT …)), CREATE/ALTER/DROP.
  Use the ready-made tables instead: absences (days with no entry), workers.days_worked,
  supervisors, days.
- Supported: SELECT [DISTINCT] … WHERE … GROUP BY … HAVING … ORDER BY … LIMIT/OFFSET; AND, OR, NOT,
  IN (…), BETWEEN, LIKE ('%' and '_'), IS NULL, CASE WHEN; aggregates COUNT, COUNT(DISTINCT x), SUM,
  AVG, MIN, MAX, GROUP_CONCAT(x ORDER BY … SEPARATOR ', '); window functions (… OVER (PARTITION BY …
  ORDER BY …)); date functions MONTH, YEAR, DAY, DAYNAME, DATE_FORMAT(date, '%d/%m'); ROUND, UPPER,
  LOWER, CONCAT, COALESCE and most usual MySQL functions.
- Text in single quotes: calling_name = 'INB-19'. Times as '07:00' or '22:30'; a Time Out past
  midnight is the next morning. Dates as '2026-10-01'. Matching text ignores upper/lower case.
- A worker can have several activity lines: in entries, code joins them with + (e.g.
  '03-11-00-00-P+03-20-00-00-C-8') and hours is their total. For hours per code use the activities
  table (one row per line).
- The day's type (Normal Day, Saturday, Sunday, Holiday) is day_type; weekday names are in the days
  and absences tables, or DAYNAME(date).
- Changes (INSERT, UPDATE, DELETE on entries) are never written straight away: they go onto a list
  for me to check and push to Excel. Only these columns can be SET: in, out, code, hours, additional,
  remark. UPDATE … SET code = 'NEW' WHERE code = 'OLD' changes only that code line (other codes of the
  worker stay). DELETE needs a WHERE and clears the worker's entry for that day.
- INSERT INTO entries (calling_name, day, in, out, code) VALUES ('INB-19', 12, '07:00', '19:00', '03-11-00-00-P')

## Examples

\`\`\`sql
-- Absence dates of one worker
SELECT day, date, weekday, day_type FROM absences WHERE calling_name = 'INB-19' ORDER BY day;

-- Workers with 20 days or fewer this month
SELECT calling_name, full_name, days_worked FROM workers WHERE days_worked <= 20 ORDER BY days_worked;

-- Hours and overtime per activity code
SELECT code, SUM(hours) AS hours FROM activities GROUP BY code ORDER BY hours DESC;

-- Who worked past 22:00, and on which days
SELECT day, calling_name, in, out FROM entries WHERE out > '22:00' ORDER BY day;

-- Overtime per worker on Sundays and holidays
SELECT calling_name, SUM(ot) AS ot FROM entries WHERE day_type IN ('Sunday', 'Holiday') GROUP BY calling_name;

-- One supervisor's code changed on their entries only
UPDATE entries SET code = '03-11-00-00-P' WHERE code = '03-11-00-00' AND supervisor = 'Kamal';

-- Time Out 20:00 for one worker on days 1 to 10
UPDATE entries SET out = '20:00' WHERE calling_name = 'INB-01' AND day BETWEEN 1 AND 10;
\`\`\`

## What I need

(write it here, e.g. "the workers who were absent on more than 3 Saturdays")
`;
}
