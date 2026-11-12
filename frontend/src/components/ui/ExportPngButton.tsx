import { useState, useCallback } from 'react';
import { toPng } from 'html-to-image';
import { Download, RefreshCw } from 'lucide-react';

/** Export the referenced element as a PNG download. */
export function ExportPngButton({
  targetRef,
  title = 'Export as PNG',
}: {
  targetRef: React.RefObject<HTMLElement | null>;
  title?: string;
}) {
  const [exporting, setExporting] = useState(false);

  const handleExport = useCallback(async () => {
    if (!targetRef.current || exporting) return;
    setExporting(true);
    try {
      const dataUrl = await toPng(targetRef.current, { cacheBust: true });
      const link = document.createElement('a');
      link.download = `chart-${Date.now()}.png`;
      link.href = dataUrl;
      link.click();
    } catch (e) {
      console.error('Export failed', e);
    } finally {
      setExporting(false);
    }
  }, [targetRef, exporting]);

  return (
    <button
      onClick={handleExport}
      disabled={exporting}
      title={title}
      className="flex items-center gap-1.5 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] px-2.5 py-1.5 rounded-lg transition-colors disabled:opacity-50"
    >
      {exporting
        ? <RefreshCw className="w-3.5 h-3.5 animate-spin" />
        : <Download className="w-3.5 h-3.5" />}
      PNG
    </button>
  );
}
