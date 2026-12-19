// The order time cards are put in the print list: by calling name, naturally. Letters first
// (INM-), then the number as a number (INM-02 before INM-10), then any ending (INM-01 before
// INM-01 M, the medical line). Plain numbers (5005, 7000) count up too.
const PARTS = /^(.*?)(\d+)(\D*)$/;

export function compareCallingNames(a: string, b: string): number {
  const pa = a.trim().toUpperCase().match(PARTS);
  const pb = b.trim().toUpperCase().match(PARTS);
  if (!pa || !pb) return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });
  return (
    pa[1].localeCompare(pb[1]) ||
    Number(pa[2]) - Number(pb[2]) ||
    pa[3].trim().localeCompare(pb[3].trim()) ||
    a.localeCompare(b)
  );
}

export const inCallingNameOrder = (names: string[]): string[] => [...names].sort(compareCallingNames);
