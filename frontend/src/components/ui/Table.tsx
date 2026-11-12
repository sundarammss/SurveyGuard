import { twMerge } from 'tailwind-merge';
import type { ReactNode } from 'react';

interface Column<T> {
  key: string;
  header: string;
  render?: (item: T) => ReactNode;
  className?: string;
}

interface TableProps<T> {
  columns: Column<T>[];
  data: T[];
  onRowClick?: (item: T) => void;
  keyExtractor: (item: T) => string | number;
  className?: string;
}

export function Table<T>({ columns, data, onRowClick, keyExtractor, className }: TableProps<T>) {
  return (
    <div className={twMerge('overflow-x-auto rounded-[10px] border border-border bg-bg-secondary', className)}>
      <table className="w-full">
        <thead>
          <tr className="border-b border-border-light bg-bg-tertiary/60">
            {columns.map((col) => (
              <th
                key={col.key}
                className={twMerge(
                  'px-4 py-2.5 text-left font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-text-secondary',
                  col.className
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {data.map((item) => (
            <tr
              key={keyExtractor(item)}
              onClick={() => onRowClick?.(item)}
              className={twMerge(
                'transition-colors',
                onRowClick && 'cursor-pointer hover:bg-bg-hover'
              )}
            >
              {columns.map((col) => (
                <td key={col.key} className={twMerge('px-4 py-3 text-sm text-text-primary', col.className)}>
                  {col.render
                    ? col.render(item)
                    : ((item as Record<string, unknown>)[col.key] as ReactNode)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
