import { beforeEach, describe, expect, it, vi } from 'vitest';
import { applyChatStreamEvent } from './chatStreamEvents';
import { useChatStore } from '@/stores/chat';
import type { ChatSession, Message } from '@/types/chat';

const session: ChatSession = {
  id: 's1',
  title: 'Session',
  createdAt: new Date(0).toISOString(),
  updatedAt: new Date(0).toISOString(),
  messageCount: 0,
  pinnedMessageIds: [],
};

const assistantMessage: Message = {
  id: 'a1',
  role: 'assistant',
  content: '```python\nfrom nautilus_trader.trading.strategy import Strategy\n```',
  createdAt: new Date(0).toISOString(),
  isStreaming: true,
};

describe('applyChatStreamEvent', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useChatStore.setState({
      sessions: [session],
      currentSessionId: session.id,
      messages: { [session.id]: [assistantMessage] },
      messagePages: {},
      messagesLoadingSessionId: null,
      activeStreamSessionId: null,
      isLoading: false,
      isStreaming: true,
      error: null,
      synced: false,
      pendingUserInput: null,
      streamAbortController: null,
    });
  });

  it('replaces streamed assistant content when a content_replace event arrives', () => {
    applyChatStreamEvent(
      {
        type: 'content_replace',
        data: '策略已生成并完成回测：2 笔交易。',
      },
      {
        sessionId: session.id,
        assistantMsgId: assistantMessage.id,
        userMessageId: 'u1',
        t: (key) => key,
      },
    );

    const content = useChatStore.getState().messages[session.id]?.[0]?.content;
    expect(content).toBe('策略已生成并完成回测：2 笔交易。');
    expect(content).not.toContain('nautilus_trader');
  });
});
