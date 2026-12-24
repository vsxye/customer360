export const FILTER_OP_LABELS = {
  eq: '=',
  neq: '≠',
  contains: 'contains',
  gt: '>',
  gte: '≥',
  lt: '<',
  lte: '≤',
};
export type RowFilterOp = keyof typeof FILTER_OP_LABELS;
export type RowFilter = { id: string; column: string; op: RowFilterOp; value: string };

export function applyRowFilters<T extends Record<string, unknown>>(
  rows: T[],
  filters: RowFilter[],
  search: string,
): T[] {
  const needle = search.trim().toLowerCase();
  const active = filters.filter((f) => f.column && f.value.trim() !== '');
  if (!needle && !active.length) return rows;
  return rows.filter((row) => {
    if (needle && !Object.values(row).some((v) => v != null && String(v).toLowerCase().includes(needle)))
      return false;
    return active.every(({ column, value, op }) => {
      const raw = row[column];
      // Missing values cannot satisfy thresholds, even "less than" or "not equal".
      if (raw == null) return false;
      const str = String(raw).toLowerCase();
      const target = value.trim().toLowerCase();
      if (op === 'contains') return str.includes(target);
      // Preserve leading zeros and precision for string identifiers.
      let comparison: number;
      if (typeof raw === 'number') {
        if (!/^[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?$/.test(target)) return false;
        comparison = raw - Number(target.replaceAll(',', ''));
      } else {
        comparison = str.localeCompare(target);
      }
      switch (op) {
        case 'eq':
          return comparison === 0;
        case 'neq':
          return comparison !== 0;
        case 'gt':
          return comparison > 0;
        case 'gte':
          return comparison >= 0;
        case 'lt':
          return comparison < 0;
        case 'lte':
          return comparison <= 0;
      }
    });
  });
}
