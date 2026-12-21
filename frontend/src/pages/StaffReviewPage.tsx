import { useEffect, useState } from 'react';

export function StaffReviewPage() {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<'loading' | 'ready' | 'unavailable'>('loading');
  const path = '/dashboard';
  const title = 'Staff review';

  useEffect(() => {
    const controller = new AbortController();
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    let timeout: ReturnType<typeof setTimeout>;
    async function check(initial: boolean) {
      timeout = setTimeout(() => controller.abort(), 7000);
      try {
        const response = await fetch(initial ? path : '/health/live', {
          signal: controller.signal, cache: 'no-store',
        });
        if (!response.ok) throw new Error('Chatbot unavailable');
        if (initial) {
          if (!response.headers.get('content-type')?.includes('text/html')) throw new Error('UI unavailable');
          const document = new DOMParser().parseFromString(await response.text(), 'text/html');
          if (document.getElementById('root')) throw new Error('Dashboard returned instead of Chatbot');
        } else {
          const value: unknown = await response.json();
          if (typeof value !== 'object' || value === null || !('status' in value) || value.status !== 'alive') {
            throw new Error('Chatbot unavailable');
          }
        }
        if (disposed) return;
        setState('ready');
        timer = setTimeout(() => { void check(false); }, 15000);
      } catch {
        if (!disposed) setState('unavailable');
      } finally {
        clearTimeout(timeout);
      }
    }
    void check(true);
    return () => { disposed = true; clearTimeout(timer); clearTimeout(timeout); controller.abort(); };
  }, [path, attempt]);

  return (
    <section className="chatbot-page" aria-label={title}>
      <span className="eyebrow">Citizen report review</span>
      <h1>{title}</h1>
      <p>Review citizen reports and hotspot candidates in the separate Chatbot workflow. Chatbot staff access is required.</p>
      {state === 'loading' && <p role="status">Connecting to {title}…</p>}
      {state === 'unavailable' && <div className="chatbot-unavailable" role="status">
        <h2>{title} is currently unavailable</h2>
        <p>The Chatbot service could not be reached. You can continue using Overview, Sites &amp; Map and LunchBox.</p>
        <button type="button" onClick={() => { setState('loading'); setAttempt(value => value + 1); }}>Try again</button>
      </div>}
      {state === 'ready' && <iframe key={`${path}-${attempt}`} title={title} src={path}
        onLoad={event => {
          if (event.currentTarget.contentDocument?.getElementById('root')) setState('unavailable');
        }}
        sandbox="allow-scripts allow-same-origin allow-forms allow-downloads" />}
    </section>
  );
}
