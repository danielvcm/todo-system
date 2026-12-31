export function applyRangeClick<T extends string | number>(
  current: T[],
  clicked: T,
  compare: (a: T, b: T) => number = (a, b) => (a < b ? -1 : a > b ? 1 : 0)
): T[] {
  if (current.length !== 1) {
    return [clicked];
  }
  const [start] = current;
  const order = compare(start, clicked);
  if (order === 0) {
    return [start];
  }
  return order < 0 ? [start, clicked] : [clicked, start];
}

export function parseIsoDate(isoDate: string): Date {
  const [year, month, day] = isoDate.split('-').map(Number);
  return new Date(year, month - 1, day);
}

export function toIsoDate(year: number, monthIndex: number, day: number): string {
  const yyyy = String(year).padStart(4, '0');
  const mm = String(monthIndex + 1).padStart(2, '0');
  const dd = String(day).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

export function formatShortDate(isoDate: string, locale?: string): string {
  return new Intl.DateTimeFormat(locale, {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  }).format(parseIsoDate(isoDate));
}

export function formatDateRangeSummary(range: string[], locale?: string): string {
  if (range.length === 0) {
    return '';
  }
  if (range.length === 1) {
    return formatShortDate(range[0], locale);
  }
  const [startIso, endIso] = range;
  const start = parseIsoDate(startIso);
  const end = parseIsoDate(endIso);
  const startUtc = Date.UTC(start.getFullYear(), start.getMonth(), start.getDate());
  const endUtc = Date.UTC(end.getFullYear(), end.getMonth(), end.getDate());
  const days = Math.round((endUtc - startUtc) / 86400000) + 1;

  const sameYear = start.getFullYear() === end.getFullYear();
  const startLabel = new Intl.DateTimeFormat(locale, {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' })
  }).format(start);
  const endLabel = formatShortDate(endIso, locale);
  return `${startLabel} – ${endLabel} (${days} ${days === 1 ? 'day' : 'days'})`;
}
