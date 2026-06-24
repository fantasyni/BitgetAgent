import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

import { ToastProvider } from '@/components/ui/Toaster';
import StrategiesPage from './index';

const navigateMock = vi.fn();
const mutateMock = vi.fn();
const runBacktestMutateMock = vi.fn();
const selectSessionMock = vi.fn();
const fetchSessionsMock = vi.fn(async () => undefined);

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return {
    ...actual,
    useNavigate: () => navigateMock,
  };
});

vi.mock('@/hooks/useStrategies', () => ({
  useStrategies: () => ({
    data: {
      items: [
        {
          id: 'strategy-1',
          title: 'EMA Cross',
          description: 'fast EMA crosses slow EMA',
          backtest_return_pct: null,
          live_return_pct: null,
          backtest_max_drawdown_pct: null,
          live_max_drawdown_pct: null,
          total_trades: 0,
          strategy_code: 'class DemoStrategy: pass',
          market_type: 'contract',
          execution_mode: 'signal_only',
          user_config_json: JSON.stringify({
            strategy_config: {
              trade_size: '0.01',
              fast_period: 5,
            },
            user_config_schema: {
              trade_size: { type: 'string', default: '0.01' },
              fast_period: { type: 'integer', default: 5 },
            },
          }),
          created_at: '2026-06-10T00:00:00.000Z',
          updated_at: '2026-06-10T00:00:00.000Z',
        },
      ],
      total: 1,
      page: 1,
      size: 20,
    },
    isLoading: false,
  }),
  useCreateStrategy: () => ({ mutate: vi.fn(), isPending: false }),
  useUpdateStrategy: () => ({ mutate: vi.fn(), isPending: false }),
  useDeleteStrategy: () => ({ mutate: vi.fn(), isPending: false }),
  useRunBacktest: () => ({ mutate: runBacktestMutateMock, isPending: false }),
  useBacktestHistory: () => ({ data: { records: [] } }),
}));

vi.mock('@/hooks/useStrategyChat', () => ({
  useOpenStrategyChat: () => ({
    mutate: mutateMock,
    isPending: false,
  }),
}));

vi.mock('@/stores/chat', () => ({
  useChatStore: Object.assign(
    (selector: (state: { selectSession: typeof selectSessionMock }) => unknown) =>
      selector({
        selectSession: selectSessionMock,
      }),
    {
      getState: () => ({
        fetchSessions: fetchSessionsMock,
      }),
    },
  ),
}));

describe('Strategy quick chat', () => {
  beforeEach(() => {
    navigateMock.mockReset();
    mutateMock.mockReset();
    runBacktestMutateMock.mockReset();
    selectSessionMock.mockReset();
    fetchSessionsMock.mockClear();
  });

  it('renders a quick chat button for a strategy card', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter>
            <StrategiesPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByTitle('Quick Chat')).toBeInTheDocument();
  });

  it('opens the strategy chat flow when quick chat is clicked', async () => {
    mutateMock.mockImplementation((_strategyId: string, opts?: { onSuccess?: (payload: { chat_session_id: string }) => void }) => {
      opts?.onSuccess?.({ chat_session_id: 'session-123' });
    });

    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter>
            <StrategiesPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    await userEvent.click(await screen.findByTitle('Quick Chat'));

    expect(mutateMock).toHaveBeenCalledWith(
      'strategy-1',
      expect.objectContaining({
        onSuccess: expect.any(Function),
        onError: expect.any(Function),
      }),
    );
    expect(selectSessionMock).toHaveBeenCalledWith('session-123');
    await waitFor(() => {
      expect(fetchSessionsMock).toHaveBeenCalled();
      expect(navigateMock).toHaveBeenCalledWith('/chat/session-123', {
        state: {
          strategyChat: {
            strategyId: 'strategy-1',
            title: 'EMA Cross',
            description: 'fast EMA crosses slow EMA',
          },
        },
      });
    });
  });

  it('shows execution warnings in the backtest result modal', async () => {
    runBacktestMutateMock.mockImplementation(
      (
        _payload: unknown,
        opts?: {
          onSuccess?: (payload: {
            status: string;
            return_pct: number;
            max_drawdown_pct: number;
            sharpe_ratio: number;
            win_rate_pct: number;
            profit_factor: number;
            total_trades: number;
            winning_trades: number;
            losing_trades: number;
            initial_capital: number;
            final_equity: number;
            execution_mode: string;
            execution_warning: string;
          }) => void;
        },
      ) => {
        opts?.onSuccess?.({
          status: 'completed',
          return_pct: 0,
          max_drawdown_pct: 0,
          sharpe_ratio: 0,
          win_rate_pct: 0,
          profit_factor: 0,
          total_trades: 0,
          winning_trades: 0,
          losing_trades: 0,
          initial_capital: 10000,
          final_equity: 10000,
          execution_mode: 'strategy_code_fallback',
          execution_warning: "NautilusTrader execution failed: '_OrderFactory' object has no attribute 'stop_market'",
        });
      },
    );

    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter>
            <StrategiesPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    await userEvent.click(await screen.findByTitle('Run Backtest'));
    const runBacktestButtons = await screen.findAllByText('Run Backtest');
    const secondRunBacktestButton = runBacktestButtons[1];
    expect(secondRunBacktestButton).toBeDefined();
    await userEvent.click(secondRunBacktestButton!);

    expect(await screen.findByText('Execution Issue')).toBeInTheDocument();
    expect(await screen.findByText(/Execution Mode:/)).toBeInTheDocument();
    expect(await screen.findByText(/stop_market/)).toBeInTheDocument();
  });

  it('sends the edited trade_size when running a backtest', async () => {
    runBacktestMutateMock.mockImplementation((_payload: unknown, opts?: { onSuccess?: (payload: { status: string }) => void }) => {
      opts?.onSuccess?.({ status: 'completed' });
    });

    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter>
            <StrategiesPage />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );

    await userEvent.click(await screen.findByTitle('Run Backtest'));
    const tradeSizeInput = await screen.findByDisplayValue('0.01');
    await userEvent.clear(tradeSizeInput);
    await userEvent.type(tradeSizeInput, '200');
    const runBacktestButtons = await screen.findAllByText('Run Backtest');
    const secondRunBacktestButton = runBacktestButtons[1];
    expect(secondRunBacktestButton).toBeDefined();
    await userEvent.click(secondRunBacktestButton!);

    expect(runBacktestMutateMock).toHaveBeenCalledWith(
      expect.objectContaining({
        trade_size: '200',
        strategy_config: expect.objectContaining({ trade_size: '200' }),
      }),
      expect.any(Object),
    );
  });
});
