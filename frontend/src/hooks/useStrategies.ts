import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/api/client';

export interface Strategy {
  id: string;
  title: string;
  description: string | null;
  backtest_return_pct: number | null;
  live_return_pct: number | null;
  backtest_max_drawdown_pct: number | null;
  live_max_drawdown_pct: number | null;
  total_trades: number;
  strategy_code: string | null;
  market_type: string;
  execution_mode: string;
  user_config_json: string | null;
  created_at: string;
  updated_at: string;
}

export interface StrategyListResponse {
  items: Strategy[];
  total: number;
  page: number;
  size: number;
}

export interface CreateStrategyRequest {
  description: string;
}

export interface UpdateStrategyRequest {
  title?: string;
  description?: string;
  strategy_code?: string;
  backtest_return_pct?: number;
  live_return_pct?: number;
  backtest_max_drawdown_pct?: number;
  live_max_drawdown_pct?: number;
  total_trades?: number;
}

// Query keys
const STRATEGY_KEYS = {
  all: ['strategies'] as const,
  list: (page: number, size: number) => ['strategies', 'list', page, size] as const,
  detail: (id: string) => ['strategies', id] as const,
};

// --- Queries ---

export function useStrategies(page = 1, size = 20) {
  return useQuery({
    queryKey: STRATEGY_KEYS.list(page, size),
    queryFn: () =>
      apiClient.get<StrategyListResponse>(
        `/strategies?page=${page}&size=${size}`
      ),
  });
}

export function useStrategy(id: string | undefined) {
  return useQuery({
    queryKey: STRATEGY_KEYS.detail(id!),
    queryFn: () => apiClient.get<Strategy>(`/strategies/${id}`),
    enabled: !!id,
  });
}

// --- Mutations ---

export function useCreateStrategy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (req: CreateStrategyRequest) =>
      apiClient.post<Strategy>('/strategies', req),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.all });
    },
  });
}

export function useUpdateStrategy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...data }: UpdateStrategyRequest & { id: string }) =>
      apiClient.put<Strategy>(`/strategies/${id}`, data),
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.all });
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.detail(vars.id) });
    },
  });
}

export function useDeleteStrategy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.delete<{ status: string }>(`/strategies/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.all });
    },
  });
}

// --- Backtest ---

export interface BacktestRequest {
  symbol: string;
  timeframe: string;
  start_date: string;
  end_date: string;
  initial_capital: number;
  trade_size: string;
  strategy_config?: Record<string, unknown>;
}

export interface BacktestResult {
  status: string;
  record_id?: string;
  strategy_id?: string;
  execution_mode?: string;
  execution_warning?: string;
  return_pct?: number;
  max_drawdown_pct?: number;
  sharpe_ratio?: number;
  win_rate_pct?: number;
  profit_factor?: number;
  total_trades?: number;
  winning_trades?: number;
  losing_trades?: number;
  initial_capital?: number;
  final_equity?: number;
  equity_curve?: { timestamp: string; equity: number }[];
  trade_log?: { type: string; side?: string; price: number; qty?: number; pnl?: number; reason?: string; regime?: string }[];
  error?: string;
}

export interface BacktestRecord {
  id: string;
  strategy_id: string;
  config_json: string;
  result_json: string;
  status: string;
  error_message: string | null;
  created_at: string;
}

const BACKTEST_KEYS = {
  history: (strategyId: string) => ['backtests', strategyId] as const,
  detail: (recordId: string) => ['backtest', recordId] as const,
};

export function useRunBacktest() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...req }: BacktestRequest & { id: string }) =>
      apiClient.post<BacktestResult>(`/strategies/${id}/backtest`, req),
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.all });
      qc.invalidateQueries({ queryKey: BACKTEST_KEYS.history(vars.id) });
    },
  });
}

// --- Chat Session ---

export function useStrategyChatSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (strategyId: string) =>
      apiClient.post<{ strategy_id: string; chat_session_id: string; created: boolean }>(
        `/strategies/${strategyId}/chat-session`
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.all });
    },
  });
}

export function useBacktestHistory(strategyId: string | undefined) {
  return useQuery({
    queryKey: BACKTEST_KEYS.history(strategyId!),
    queryFn: () =>
      apiClient.get<{ records: BacktestRecord[]; total: number }>(
        `/strategies/${strategyId}/backtests`
      ),
    enabled: !!strategyId,
  });
}

export function useGenerateStrategyCode() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<Strategy>(`/strategies/${id}/generate-code`),
    onSuccess: (_data, id) => {
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.all });
      qc.invalidateQueries({ queryKey: STRATEGY_KEYS.detail(id) });
    },
  });
}
