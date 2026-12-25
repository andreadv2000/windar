/** How many things of these widths fit on one line, leaving `rest` for the "+2" when some do not. */
export function fitting(widths: number[], room: number, gap: number, rest: number): number {
  const taken = (n: number) => widths.slice(0, n).reduce((sum, w) => sum + w + gap, 0);
  if (taken(widths.length) - gap <= room) return widths.length;
  let n = widths.length - 1;
  while (n > 1 && taken(n) + rest > room) n--;
  return n;
}
