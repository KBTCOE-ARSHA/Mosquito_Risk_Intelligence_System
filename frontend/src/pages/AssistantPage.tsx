import { useEffect, useRef, useState } from 'react';
import { ArrowUp, BookOpen, Check, ChevronRight, Copy, History, Leaf, MessageSquare, Plus, ShieldCheck, Square, Trash2, X } from 'lucide-react';
import { newConversation, parseReply, restoreChats, historyKey, type ChatState, type Message } from '../assistant/chat';
import '../styles-assistant.css';

const suggestions = [
  { icon: ShieldCheck, title: 'Prevent mosquito breeding', question: 'How can I prevent mosquito breeding around my home?' },
  { icon: Leaf, title: 'Understand common habitats', question: 'What kinds of standing water can become mosquito habitats?' },
  { icon: BookOpen, title: 'Explore the guidance', question: 'What reference material can you use to answer my questions?' },
];

// Use text nodes for model output; never inject answer HTML.
function AnswerText({ text }: { text: string }) {
  function inline(value: string) {
    return value.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) =>
      part.startsWith('**') && part.endsWith('**') ? <strong key={i}>{part.slice(2, -2)}</strong>
        : part.startsWith('`') && part.endsWith('`') ? <code key={i}>{part.slice(1, -1)}</code> : part);
  }
  return <div className="assistant-answer">{text.split(/\n\s*\n/).map((block, index) => {
    const lines = block.trim().split('\n');
    if (lines.length > 2 && /^\s*\|?\s*:?-{3,}/.test(lines[1]) && lines[0].includes('|')) {
      const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
      return <div className="assistant-table" key={index} tabIndex={0} role="region" aria-label="Answer table"><table>
        <thead><tr>{cells(lines[0]).map((cell, i) => <th key={i}>{inline(cell)}</th>)}</tr></thead>
        <tbody>{lines.slice(2).map((line, row) => <tr key={row}>{cells(line).map((cell, i) => <td key={i}>{inline(cell)}</td>)}</tr>)}</tbody>
      </table></div>;
    }
    if (lines.every(line => /^\s*[-*]\s+/.test(line))) return <ul key={index}>{lines.map((line, i) => <li key={i}>{inline(line.replace(/^\s*[-*]\s+/, ''))}</li>)}</ul>;
    if (lines.every(line => /^\s*\d+[.)]\s+/.test(line))) return <ol key={index}>{lines.map((line, i) => <li key={i}>{inline(line.replace(/^\s*\d+[.)]\s+/, ''))}</li>)}</ol>;
    if (lines.length === 1 && /^#{1,6}\s+/.test(block)) return <h3 key={index}>{inline(block.replace(/^#{1,6}\s+/, ''))}</h3>;
    return <p key={index}>{inline(block.replace(/^#{1,6}\s+/gm, ''))}</p>;
  })}</div>;
}

export function AssistantPage() {
  const [store, setStore] = useState<ChatState>(restoreChats);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [connection, setConnection] = useState<'checking' | 'online' | 'offline'>('checking');
  const [healthAttempt, setHealthAttempt] = useState(0);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [error, setError] = useState('');
  const [storageFailed, setStorageFailed] = useState(false);
  const [copied, setCopied] = useState('');
  const request = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const chat = store.chats.find(c => c.id === store.selected) ?? store.chats[0];

  useEffect(() => {
    try { sessionStorage.setItem(historyKey, JSON.stringify(store)); }
    catch { setStorageFailed(true); }
  }, [store]);
  useEffect(() => () => { request.current?.abort(); }, []);
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }); }, [chat.messages.length, busy, error]);
  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    async function check() {
      const timeout = setTimeout(() => controller.abort(), 7000);
      try {
        const response = await fetch('/health/live', { signal: controller.signal, cache: 'no-store' });
        const value: unknown = await response.json();
        if (!response.ok || typeof value !== 'object' || value === null || !('status' in value) || value.status !== 'alive') throw new Error();
        if (!disposed) setConnection('online');
      } catch { if (!disposed) setConnection('offline'); }
      finally {
        clearTimeout(timeout);
        if (!disposed && !controller.signal.aborted) timer = setTimeout(() => { void check(); }, 15000);
      }
    }
    void check();
    return () => { disposed = true; clearTimeout(timer); controller.abort(); };
  }, [healthAttempt]);

  function cancel() {
    request.current?.abort(); request.current = null; setBusy(false);
    setStore(current => ({ ...current, chats: current.chats.map(c => c.id === current.selected ? { ...c, pending: false } : c) }));
  }
  function select(id: string) {
    cancel(); setError(''); setDraft(''); setHistoryOpen(false);
    setStore(current => ({ ...current, selected: id })); input.current?.focus();
  }
  function start() {
    cancel(); const fresh = newConversation();
    setStore(current => ({ chats: [fresh, ...current.chats.filter(c => c.messages.length)].slice(0, 20), selected: fresh.id }));
    setDraft(''); setError(''); setHistoryOpen(false); input.current?.focus();
  }
  async function send(question = draft.trim(), retry = false) {
    if (!question || question.length > 4000 || request.current) return;
    const controller = new AbortController(); request.current = controller;
    const id = chat.id;
    setBusy(true); setError(''); setDraft('');
    const message: Message = { id: crypto.randomUUID(), role: 'user', text: question };
    setStore(current => ({ ...current, chats: current.chats.map(c => c.id === id ? {
      ...c, title: c.messages.length ? c.title : question.slice(0, 65), pending: true,
      messages: retry ? c.messages : [...c.messages, message],
    } : c) }));
    const timeout = setTimeout(() => controller.abort(), 70000);
    try {
      const response = await fetch('/ask', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal,
        body: JSON.stringify({ question, language: 'auto', request_id: crypto.randomUUID(),
          ...(chat.conversationId ? { conversation_id: chat.conversationId } : {}) }),
      });
      if (!response.ok) throw new Error('service-error');
      const value: unknown = await response.json();
      const reply = parseReply(value);
      if (request.current !== controller || controller.signal.aborted) return;
      setStore(current => ({ ...current, chats: current.chats.map(c => c.id === id ? {
        ...c, pending: false, conversationId: reply.conversationId,
        messages: [...c.messages, { id: crypto.randomUUID(), role: 'assistant', text: reply.answer, reply }],
      } : c) }));
    } catch {
      if (request.current === controller) setError(controller.signal.aborted
        ? 'The reply took too long. You can retry your question.' : 'We couldn’t get a reply. Try again in a moment.');
    } finally {
      clearTimeout(timeout);
      if (request.current === controller) {
        request.current = null; setBusy(false);
        setStore(current => ({ ...current, chats: current.chats.map(c => c.id === id ? { ...c, pending: false } : c) }));
        input.current?.focus();
      }
    }
  }
  const last = chat.messages.at(-1);
  const interrupted = !busy && (chat.pending || last?.role === 'user');

  return <section className="assistant-workspace" aria-label="ARSHA Assistant">
    <header className="assistant-header">
      <div className="assistant-identity"><span className="assistant-symbol"><Leaf size={21} /></span><div>
        <h1>ARSHA <span>Assistant</span></h1><p>Mosquito prevention &amp; public health guidance</p>
      </div></div>
      <div className="assistant-header-actions">
        <span className={`assistant-connection ${connection}`} role="status"><i />{connection === 'checking' ? 'Connecting' : connection === 'online' ? 'Service connected' : 'Service unavailable'}</span>
        <button type="button" className="assistant-icon-button" aria-label="Recent conversations" aria-expanded={historyOpen} onClick={() => setHistoryOpen(!historyOpen)}><History size={19} /></button>
        <button type="button" className="assistant-new" onClick={start}><Plus size={17} /><span>New chat</span></button>
      </div>
    </header>
    <div className="assistant-body">
      {historyOpen && <aside className="assistant-history" aria-label="Recent conversations">
        <div className="assistant-history-heading"><strong>Recent conversations</strong><button className="assistant-icon-button" aria-label="Close conversations" onClick={() => setHistoryOpen(false)}><X size={17} /></button></div>
        <p>Saved in this tab · up to 20 chats</p>
        <div className="assistant-history-list">{store.chats.map(c => <button key={c.id} aria-current={c.id === chat.id ? 'true' : undefined} onClick={() => select(c.id)}><MessageSquare size={15} /><span>{c.title}</span></button>)}</div>
        <button className="assistant-delete" onClick={() => {
          cancel(); const fresh = newConversation(); setStore({ chats: [fresh], selected: fresh.id });
          setDraft(''); setError(''); setHistoryOpen(false);
        }}><Trash2 size={15} />Clear all chats in this tab</button>
      </aside>}
      <div className="assistant-main">
        {connection === 'offline' && <div className="assistant-service-note" role="status">The assistant service could not be reached. Your conversation is still here.
          <button onClick={() => { setConnection('checking'); setHealthAttempt(n => n + 1); }}>Try again</button>
        </div>}
        <div className="assistant-scroll" tabIndex={0} aria-label="Conversation">
          {chat.messages.length === 0 ? <div className="assistant-welcome">
            <div className="assistant-welcome-mark"><Leaf size={32} strokeWidth={1.5} /></div>
            <span className="assistant-kicker">A little knowledge. Better prevention.</span>
            <h2>How can I help you today?</h2>
            <p>Ask about mosquito habitats, everyday prevention,<br className="assistant-desktop-break" /> and vector-borne disease guidance.</p>
            <div className="assistant-suggestions">{suggestions.map(({ icon: Icon, title, question }) => <button key={title} onClick={() => { setDraft(question); input.current?.focus(); }}>
              <Icon size={20} strokeWidth={1.5} /><strong>{title}</strong><span>{question}</span><ChevronRight size={16} />
            </button>)}</div>
            <div className="assistant-scope"><BookOpen size={15} /><span>Reference-based answers when available. Check the sources in each reply.</span></div>
          </div> : <div className="assistant-transcript" role="log" aria-label="Messages" aria-live="polite" aria-relevant="additions">
            {chat.messages.map(message => <article key={message.id} className={`assistant-message ${message.role}`} aria-label={message.role === 'user' ? 'You' : 'ARSHA'}>
              <div className="assistant-message-label">{message.role === 'assistant' && <Leaf size={15} />}{message.role === 'user' ? 'You' : 'ARSHA'}</div>
              {message.role === 'assistant' ? <AnswerText text={message.text} /> : <p>{message.text}</p>}
              {message.reply?.demo && <p className="assistant-demo-note">Demo data · These figures are synthetic examples, not official Nashik surveillance records.</p>}
              {message.reply?.contextReset && <p className="assistant-context-note">Earlier conversation context has expired. Please restate the topic for follow-up questions.</p>}
              {!!message.reply?.sources.length && <details className="assistant-sources"><summary><BookOpen size={14} />Sources · {message.reply.sources.length}</summary><ul>{message.reply.sources.map(source => <li key={source}>{source}</li>)}</ul></details>}
              {message.role === 'assistant' && <button className="assistant-copy" aria-label="Copy answer" onClick={() => {
                void navigator.clipboard.writeText(message.text).then(() => setCopied(message.id)).catch(() => setError('Copy is unavailable in this browser. Select the answer text to copy it.'));
              }}>{copied === message.id ? <Check size={13} /> : <Copy size={13} />}{copied === message.id ? 'Copied' : 'Copy'}</button>}
            </article>)}
            {busy && <div className="assistant-thinking" role="status"><span />ARSHA is preparing a reply…</div>}
          </div>}
          {!busy && (error || interrupted) && <div className="assistant-reply-error" role="alert">
            <span>{error || 'The previous reply was interrupted. It was not sent again automatically.'}</span>
            {last?.role === 'user' && <button onClick={() => { void send(last.text, true); }}>Retry question</button>}
          </div>}
          <div ref={end} />
        </div>
        <div className="assistant-compose-area">
          {chat.messages.length > 0 && !chat.conversationId && last?.role === 'assistant' && <p className="assistant-context-note">This saved chat has no resumable server context. Restate the topic for follow-up questions.</p>}
          <form className="assistant-composer" onSubmit={event => { event.preventDefault(); void send(); }}>
            <textarea ref={input} value={draft} onChange={event => setDraft(event.target.value)} aria-label="Message ARSHA" placeholder="Ask ARSHA a question…" rows={2} maxLength={4000} disabled={busy}
              onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(); } }} />
            <div className="assistant-composer-bottom"><span>English · हिंदी · मराठी</span>{busy
              ? <button type="button" className="assistant-send" aria-label="Stop reply" onClick={cancel}><Square size={15} fill="currentColor" /></button>
              : <button type="submit" className="assistant-send" aria-label="Send message" disabled={!draft.trim()}><ArrowUp size={20} /></button>}</div>
          </form>
          <p className="assistant-disclaimer">ARSHA can make mistakes. Verify important guidance. Chat does not submit a field report.</p>
          {storageFailed && <p className="assistant-context-note" role="status">Browser storage is unavailable. Chats will be lost when you leave this page.</p>}
        </div>
      </div>
    </div>
  </section>;
}
