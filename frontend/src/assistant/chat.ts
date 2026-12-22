export type Reply = { answer: string; sources: string[]; demo: boolean; contextReset: boolean; conversationId?: string };
export type Message = { id: string; role: 'user' | 'assistant'; text: string; reply?: Reply };
export type Conversation = { id: string; title: string; messages: Message[]; conversationId?: string; pending?: boolean };
export type ChatState = { chats: Conversation[]; selected: string };
export const historyKey = 'arsha_frontend_chats_v1';

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function parseReply(value: unknown): Reply {
  if (!record(value) || typeof value.answer !== 'string' || !value.answer.trim()
    || !Array.isArray(value.sources) || !record(value.metadata)) throw new Error('invalid-response');
  if (value.metadata.error_type) throw new Error('service-error');
  const sources = value.sources.flatMap((source: unknown) => {
    if (!record(source)) return [];
    const label = source.title ?? source.document ?? source.source;
    // Show document labels, without exposing internal paths or chunk identifiers.
    if (typeof label !== 'string' || /[\\/]|chunk/i.test(label)) return [];
    const page = typeof source.page === 'string' || typeof source.page === 'number' ? ` · p. ${source.page}` : '';
    return [label.slice(0, 200) + page];
  });
  const evidence = Array.isArray(value.evidence) ? value.evidence : [];
  return {
    answer: value.answer, sources: [...new Set(sources)].slice(0, 10),
    demo: value.metadata.data_provenance === 'synthetic_demo_surveillance_database'
      || evidence.some((item: unknown) => record(item) && item.source_kind === 'synthetic_demo'),
    contextReset: value.conversation_reset === true,
    conversationId: typeof value.conversation_id === 'string' ? value.conversation_id : undefined,
  };
}

export function newConversation(): Conversation {
  return { id: crypto.randomUUID(), title: 'New conversation', messages: [] };
}

export function restoreChats(): ChatState {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(historyKey) ?? 'null');
    if (record(value) && Array.isArray(value.chats) && typeof value.selected === 'string') {
      const chats: Conversation[] = [];
      for (const chat of value.chats.slice(0, 20)) {
        if (!record(chat) || typeof chat.id !== 'string' || typeof chat.title !== 'string' || !Array.isArray(chat.messages)) continue;
        const messages: Message[] = [];
        for (const message of chat.messages) {
          if (!record(message) || typeof message.id !== 'string' || typeof message.text !== 'string'
            || (message.role !== 'user' && message.role !== 'assistant')) continue;
          let reply: Reply | undefined;
          if (message.role === 'assistant' && record(message.reply)) {
            reply = { answer: message.text,
              sources: Array.isArray(message.reply.sources) ? message.reply.sources.filter((s): s is string => typeof s === 'string') : [],
              demo: message.reply.demo === true, contextReset: message.reply.contextReset === true };
          }
          messages.push({ id: message.id, role: message.role, text: message.text, reply });
        }
        chats.push({ id: chat.id, title: chat.title, messages,
          conversationId: typeof chat.conversationId === 'string' ? chat.conversationId : undefined,
          pending: chat.pending === true });
      }
      if (chats.length) return { chats, selected: chats.some(c => c.id === value.selected) ? value.selected : chats[0].id };
    }
  } catch { /* Storage may be disabled or corrupt; chat still works in memory. */ }
  const chat = newConversation();
  return { chats: [chat], selected: chat.id };
}
