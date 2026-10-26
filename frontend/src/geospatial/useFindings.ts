import { useEffect, useState } from 'react';
import { parseFindings } from './findings';
import type { Finding } from './findings';
export function useFindings() {
  const [findings, setFindings] = useState<Finding[]>([]);
  const [findingState, setState] = useState('Loading findings…');
  const [attempt, retryFindings] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setState('Loading findings…');
    void fetch(`${import.meta.env.BASE_URL}data/aerial-findings.json`, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Findings could not be loaded.');
      const value: unknown = await response.json(); const rows = parseFindings(value);
      if (!controller.signal.aborted) { setFindings(rows); setState(rows.length ? '' : 'No findings supplied.'); }
    }).catch(error => { if (!controller.signal.aborted) { setFindings([]); setState(error instanceof Error ? error.message : 'Findings unavailable.'); } });
    return () => controller.abort();
  }, [attempt]);
  return { findings, findingState, retryFindings: () => retryFindings(value => value + 1) };
}
