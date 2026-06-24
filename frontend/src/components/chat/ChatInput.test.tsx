import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { ChatInput } from './ChatInput';

vi.mock('@/stores/chat', () => ({
  isChatStreamBusyForSession: () => false,
  useChatStore: (selector: (state: any) => unknown) =>
    selector({
      currentSessionId: 'session-1',
      sessions: [
        {
          id: 'session-1',
          title: 'Strategy: BTC Enhanced Turtle Breakout',
          isPending: false,
        },
      ],
      activeStreamSessionId: null,
      isLoading: false,
      isStreaming: false,
      setError: vi.fn(),
      clearMessages: vi.fn(),
      createSession: vi.fn(),
    }),
}));

const chatDraftState = {
  composerBody: '',
  composerFiles: [],
  setComposerBody: vi.fn(),
  setComposerFiles: vi.fn(),
  composerModelId: 'auto',
  insertCounter: 0,
  composerFileRefs: [],
  removeFileRef: vi.fn(),
  pushFileRef: vi.fn(),
  folderId: null,
  folderName: null,
  clearFolderContext: vi.fn(),
  projectFolderId: null,
  projectFolderName: null,
  projectFolderPath: null,
  clearProjectFolderContext: vi.fn(),
  pendingInsertQueue: [],
  clearPendingInsertQueue: vi.fn(),
  clearPendingInsert: vi.fn(),
};

vi.mock('@/stores/chatDraft', () => ({
  buildComposerSendParams: vi.fn(() => ({
    content: '',
    attachments: [],
    folderId: null,
    fileIds: [],
    projectFolderId: null,
    modelMode: undefined,
  })),
  useChatDraftStore: Object.assign(
    (selector: (state: any) => unknown) => selector(chatDraftState),
    {
      getState: () => chatDraftState,
    },
  ),
}));

vi.mock('@/stores/layout', () => ({
  useLayoutStore: (selector: (state: any) => unknown) =>
    selector({
      toggleWorkspace: vi.fn(),
    }),
}));

vi.mock('@/stores/foldersStore', () => ({
  useFoldersStore: (selector: (state: any) => unknown) =>
    selector({
      selectedFolderId: null,
      getFolder: vi.fn(),
    }),
}));

vi.mock('@/stores/artifact', () => ({
  useArtifactStore: Object.assign(
    (selector: (state: any) => unknown) =>
      selector({
        openTabIds: [],
      }),
    {
      getState: () => ({
        openTab: vi.fn(),
      }),
    },
  ),
}));

vi.mock('@/hooks/useChat', () => ({
  useAddAuthorizedPath: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useRemoveAuthorizedPath: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useSessionAuthorizedPaths: () => ({ data: { paths: [{ path: '/tmp/demo', label: '本机文件夹' }] } }),
}));

vi.mock('@/hooks/useSkills', () => ({
  useSkillsList: () => ({
    data: {
      skills: [{ name: 'debug', display_name: 'Debug', description: 'debug skill' }],
    },
  }),
}));

vi.mock('@/lib/agentPathDisplay', () => ({
  formatAgentPathLabel: (path: string) => path,
}));

vi.mock('@/lib/utils', () => ({
  cn: (...classes: Array<string | false | null | undefined>) => classes.filter(Boolean).join(' '),
}));

vi.mock('@/lib/skillChatToken', () => ({
  buildSkillChatToken: vi.fn(() => '@skill/debug'),
}));

vi.mock('@/lib/composerTriggerToken', () => ({
  matchComposerTriggerToken: vi.fn(() => null),
}));

vi.mock('@/components/ui/Button', () => ({
  Button: ({ children, leftIcon, loading, ...props }: any) => (
    <button {...props}>
      {leftIcon}
      {loading ? 'loading' : null}
      {children}
    </button>
  ),
}));

vi.mock('@/components/ui/Modal', () => ({
  Modal: ({ children }: any) => <div>{children}</div>,
  ModalBody: ({ children }: any) => <div>{children}</div>,
  ModalFooter: ({ children }: any) => <div>{children}</div>,
  ModalHeader: ({ children }: any) => <div>{children}</div>,
}));

vi.mock('./composer/AttachmentStrip', () => ({
  AttachmentStrip: () => null,
}));

vi.mock('./composer/ComposerReferenceStrip', () => ({
  ComposerReferenceStrip: () => null,
}));

vi.mock('./composer/ModelSelector', () => ({
  ModelSelector: () => <div>model-selector</div>,
}));

vi.mock('./composer/SlashCommandPalette', () => ({
  SlashCommandPalette: () => null,
}));

vi.mock('./composer/MentionPicker', () => ({
  MentionPicker: () => null,
}));

vi.mock('./CameraCaptureModal', () => ({
  CameraCaptureModal: () => null,
}));

vi.mock('./composer/ContextUsagePopover', () => ({
  ContextUsagePopover: () => <div>context-usage</div>,
}));

vi.mock('./LocalFolderBrowser', () => ({
  LocalFolderBrowser: () => <div>local-folder-browser</div>,
}));

describe('ChatInput meta row', () => {
  it('keeps the skills and local folders row without rendering a duplicate strategy chip', () => {
    render(
      <MemoryRouter initialEntries={['/home']}>
        <ChatInput onSend={vi.fn()} onStop={vi.fn()} />
      </MemoryRouter>,
    );

    const metaRow = screen.getByTestId('chat-input-meta-row');
    expect(metaRow).toContainElement(screen.getByTestId('chat-input-skills-badge'));
    expect(screen.queryByTestId('chat-input-strategy-chip')).not.toBeInTheDocument();
  });
});
