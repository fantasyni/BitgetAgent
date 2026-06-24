import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ChatSession, Message } from '@/types/chat';
import { apiClient } from '@/api/client';
import { dedupeMessagesByIdPreserveOrder, useChatStore } from './chat';

const session: ChatSession = {
  id: 's1',
  title: 'Session',
  createdAt: new Date(0).toISOString(),
  updatedAt: new Date(0).toISOString(),
  messageCount: 0,
  pinnedMessageIds: [],
};

const message = (id: string, role: Message['role'], content: string): Message => ({
  id,
  role,
  content,
  createdAt: new Date(0).toISOString(),
});

describe('dedupeMessagesByIdPreserveOrder', () => {
  it('keeps first occurrence and order', () => {
    const a = message('x', 'user', 'a');
    const b = message('y', 'assistant', 'b');
    expect(dedupeMessagesByIdPreserveOrder([a, b, { ...a, content: 'dup' }])).toEqual([a, b]);
  });
});

describe('useChatStore message operations', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    useChatStore.setState({
      sessions: [session],
      currentSessionId: session.id,
      messages: { [session.id]: [] },
      messagePages: {},
      messagesLoadingSessionId: null,
      activeStreamSessionId: null,
      isLoading: false,
      isStreaming: false,
      error: null,
      synced: false,
      pendingUserInput: null,
      streamAbortController: null,
    });
  });

  it('adds messages and updates session preview/count', () => {
    useChatStore.getState().addMessage(session.id, message('m1', 'user', 'hello world'));

    const state = useChatStore.getState();
    expect(state.messages[session.id]).toHaveLength(1);
    expect(state.sessions[0]?.messageCount).toBe(1);
    expect(state.sessions[0]?.preview).toBe('hello world');
  });

  it('updates tool call state in-place by id', () => {
    useChatStore.getState().addMessage(session.id, {
      ...message('a1', 'assistant', ''),
      toolCalls: [
        {
          id: 'tc1',
          name: 'project_read',
          arguments: { path: 'README.md' },
          status: 'running',
        },
      ],
    });

    useChatStore.getState().updateToolCall(session.id, 'a1', 'tc1', {
      status: 'success',
      result: 'content',
    });

    const toolCall = useChatStore.getState().messages[session.id]?.[0]?.toolCalls?.[0];
    expect(toolCall?.status).toBe('success');
    expect(toolCall?.result).toBe('content');
  });

  it('finalizes only unresolved tool calls', () => {
    useChatStore.getState().addMessage(session.id, {
      ...message('a1', 'assistant', ''),
      toolCalls: [
        {
          id: 'running',
          name: 'tool_argument_blob',
          arguments: {},
          status: 'running',
        },
        {
          id: 'pending',
          name: 'project_read',
          arguments: {},
          status: 'pending',
        },
        {
          id: 'awaiting',
          name: 'ask_user',
          arguments: {},
          status: 'awaiting_user',
        },
        {
          id: 'failed',
          name: 'project_write',
          arguments: {},
          status: 'error',
        },
      ],
    });

    useChatStore.getState().finalizeToolCalls(session.id, 'a1', 'success');

    const statuses = useChatStore.getState().messages[session.id]?.[0]?.toolCalls?.map((tc) => tc.status);
    expect(statuses).toEqual(['success', 'success', 'awaiting_user', 'error']);
  });

  it('truncates messages after a selected id', () => {
    const store = useChatStore.getState();
    store.addMessage(session.id, message('u1', 'user', 'first'));
    store.addMessage(session.id, message('a1', 'assistant', 'reply'));
    store.addMessage(session.id, message('u2', 'user', 'second'));

    expect(useChatStore.getState().truncateAfterMessageId(session.id, 'a1')).toBe(true);
    expect(useChatStore.getState().messages[session.id]?.map((m) => m.id)).toEqual([
      'u1',
      'a1',
    ]);
    expect(useChatStore.getState().sessions[0]?.messageCount).toBe(2);
  });

  it('keeps the pending current session selected during session reconciliation', async () => {
    const pendingSession: ChatSession = {
      id: 'temp-session',
      title: 'New Chat',
      createdAt: new Date(1).toISOString(),
      updatedAt: new Date(1).toISOString(),
      messageCount: 0,
      pinnedMessageIds: [],
      isPending: true,
    };
    const remoteSession: ChatSession = {
      id: 'remote-session',
      title: 'Older Chat',
      createdAt: new Date(2).toISOString(),
      updatedAt: new Date(2).toISOString(),
      messageCount: 3,
      pinnedMessageIds: [],
    };

    useChatStore.setState({
      sessions: [pendingSession, remoteSession],
      currentSessionId: pendingSession.id,
      messages: { [pendingSession.id]: [], [remoteSession.id]: [] },
    });

    vi.spyOn(apiClient, 'get').mockResolvedValue({
      items: [
        {
          id: remoteSession.id,
          name: remoteSession.title,
          message_count: remoteSession.messageCount,
          created_at: remoteSession.createdAt,
          updated_at: remoteSession.updatedAt,
          pinned_message_ids: [],
        },
      ],
      total: 1,
      page: 1,
      page_size: 100,
      has_next: false,
      has_prev: false,
    });

    await useChatStore.getState().fetchSessions();

    const state = useChatStore.getState();
    expect(state.currentSessionId).toBe(pendingSession.id);
    expect(state.sessions.some((s) => s.id === pendingSession.id && s.isPending)).toBe(true);
  });
});
