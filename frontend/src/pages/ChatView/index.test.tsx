import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import ChatView from './index';

const mockChatState = {
  currentSessionId: '11111111-1111-4111-8111-111111111111',
  sessions: [
    {
      id: '11111111-1111-4111-8111-111111111111',
      title: 'Strategy: EMA Cross',
    },
  ],
  messages: {
    '11111111-1111-4111-8111-111111111111': [],
  },
  stopCodingProjectsForSession: vi.fn(),
  clearMessages: vi.fn(),
  createSession: vi.fn(),
  setError: vi.fn(),
  error: null,
  fetchSessions: vi.fn(async () => undefined),
  fetchMessages: vi.fn(async () => undefined),
  fetchSessionDetail: vi.fn(async () => undefined),
};

vi.mock('@/stores/chat', () => ({
  isChatStreamBusyForSession: () => false,
  useChatStore: Object.assign(
    (selector: (state: any) => unknown) =>
      selector(mockChatState),
    {
      getState: () => ({
        currentSessionId: mockChatState.currentSessionId,
        stopCodingProjectsForSession: mockChatState.stopCodingProjectsForSession,
        fetchSessions: mockChatState.fetchSessions,
        fetchMessages: mockChatState.fetchMessages,
      }),
      persist: {
        hasHydrated: () => true,
        onFinishHydration: () => () => undefined,
      },
    },
  ),
}));

vi.mock('@/stores/artifact', () => ({
  useArtifactStore: (selector: (state: any) => unknown) =>
    selector({ openTabIds: [], artifacts: {} }),
}));

vi.mock('@/stores/layout', () => ({
  useLayoutStore: (selector: (state: any) => unknown) =>
    selector({
      workspaceOpen: false,
      setWorkspaceOpen: vi.fn(),
      focusMode: false,
      toggleFocusMode: vi.fn(),
      setChatHistoryOpen: vi.fn(),
    }),
}));

vi.mock('@/hooks/useAskUserResume', () => ({
  useAskUserResume: () => vi.fn(),
}));

vi.mock('@/hooks/useMobile', () => ({
  useMediaQuery: () => true,
}));

vi.mock('@/hooks/useStrategyChat', () => ({
  useApplyStrategyCodeProposal: () => ({
    isPending: false,
    mutate: vi.fn(),
  }),
}));

vi.mock('@/components/ui/Toaster', () => ({
  useToast: () => ({ toast: vi.fn() }),
}));

vi.mock('@/components/chat/ChatMessages', () => ({
  ChatMessages: () => <div>chat-messages</div>,
}));

vi.mock('@/components/chat/ChatPinnedStrip', () => ({
  ChatPinnedStrip: () => <div>pinned-strip</div>,
}));

vi.mock('@/components/chat/ChatInput', () => ({
  ChatInput: () => <div>chat-input</div>,
}));

vi.mock('@/components/chat/ChatComposerUserInputGate', () => ({
  ChatComposerUserInputGate: () => <div>user-input-gate</div>,
}));

vi.mock('@/components/chat/ChatFabBar', () => ({
  ChatFabBar: () => <div>fab-bar</div>,
}));

vi.mock('@/components/chat/ChatErrorToast', () => ({
  ChatErrorToast: () => <div>error-toast</div>,
}));

vi.mock('@/components/chat/ChatCommandPalette', () => ({
  ChatCommandPalette: () => null,
}));

vi.mock('@/components/chat/RightPanel', () => ({
  RightPanel: () => <div>right-panel</div>,
}));

vi.mock('@/components/strategies/StrategyCodeProposalModal', () => ({
  StrategyCodeProposalModal: () => null,
}));

describe('ChatView strategy quick chat welcome', () => {
  it('shows the first-visit strategy welcome message for an empty strategy chat', async () => {
    mockChatState.sessions = [
      {
        id: '11111111-1111-4111-8111-111111111111',
        title: 'Strategy: EMA Cross',
      },
    ];
    mockChatState.messages = {
      '11111111-1111-4111-8111-111111111111': [],
    };

    render(
      <MemoryRouter
        initialEntries={[
          {
            pathname: '/home',
            state: {
              strategyChat: {
                strategyId: 'strategy-1',
                title: 'EMA Cross',
                description: 'fast EMA crosses slow EMA',
              },
            },
          },
        ]}
      >
        <ChatView />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText("Hello! I can see you'd like to customize this strategy."),
    ).toBeInTheDocument();
    expect(
      screen.getByText('• which part of the strategy you want to modify'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Whatever you\'re thinking, just say it directly.'),
    ).toBeInTheDocument();
  });

  it('does not show the strategy welcome block for a non-strategy session even with stale route state', () => {
    mockChatState.sessions = [
      {
        id: '11111111-1111-4111-8111-111111111111',
        title: 'General chat',
      },
    ];
    mockChatState.messages = {
      '11111111-1111-4111-8111-111111111111': [],
    };

    render(
      <MemoryRouter
        initialEntries={[
          {
            pathname: '/home',
            state: {
              strategyChat: {
                strategyId: 'strategy-1',
                title: 'EMA Cross',
                description: 'fast EMA crosses slow EMA',
              },
            },
          },
        ]}
      >
        <ChatView />
      </MemoryRouter>,
    );

    expect(screen.queryByText('Current strategy conversation:')).not.toBeInTheDocument();
    expect(
      screen.queryByText("Hello! I can see you'd like to customize this strategy."),
    ).not.toBeInTheDocument();
  });
});
