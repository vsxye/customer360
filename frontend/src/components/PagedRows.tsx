import { useState, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

const pageSize = 50;

// Bound table DOM size even when a report returns hundreds of rows. Filter
// and sort the complete returned set before paging. An updated array resets
// to its first page. Rows beyond a server cap are never implied to be present.
export function PagedRows<T>({
  rows,
  title,
  children,
}: {
  rows: T[];
  title: string;
  children: (items: T[], start: number) => ReactNode;
}) {
  const [cursor, setCursor] = useState<{ rows: T[]; start: number }>();
  if (rows.length <= pageSize) return <>{children(rows, 0)}</>;
  const start = cursor?.rows === rows ? cursor.start : 0;
  const end = Math.min(start + pageSize, rows.length);
  return (
    <>
      {children(rows.slice(start, end), start)}
      <div className="row-pages" role="group" aria-label={title + ' table pages'}>
        <button
          aria-label="Previous rows"
          disabled={!start}
          onClick={() => setCursor({ rows, start: start - pageSize })}
        >
          <ChevronLeft size={15} />
        </button>
        <span role="status">
          {start + 1}–{end} of {rows.length} returned rows
        </span>
        <button
          aria-label="Next rows"
          disabled={end === rows.length}
          onClick={() => setCursor({ rows, start: end })}
        >
          <ChevronRight size={15} />
        </button>
      </div>
    </>
  );
}
