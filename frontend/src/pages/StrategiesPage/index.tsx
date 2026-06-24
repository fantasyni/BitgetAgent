import { useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  BarChart3,
  Trash2,
  Pencil,
  Play,
  Code2,
  Clipboard,
  History,
  MessageSquare,
} from 'lucide-react';
import { PageShell } from '@/components/layout/PageShell';
import { PageLoader } from '@/components/common/PageLoader';
import { EmptyState } from '@/components/common/EmptyState';
import { CodeBlock } from '@/components/common/CodeBlock';
import {
  Button,
  Card,
  CardContent,
  Modal,
  ModalBody,
  ModalFooter,
  ModalHeader,
  Textarea,
} from '@/components/ui';
import { useToast } from '@/components/ui/Toaster';
import {
  useStrategies,
  useCreateStrategy,
  useUpdateStrategy,
  useDeleteStrategy,
  useRunBacktest,
  useBacktestHistory,
  type Strategy,
  type BacktestResult,
} from '@/hooks/useStrategies';
import { useOpenStrategyChat } from '@/hooks/useStrategyChat';
import { useChatStore } from '@/stores/chat';
import { cn } from '@/lib/utils';

const PAGE_SIZE = 20;

type StrategyConfigSchema = {
  strategy_config?: Record<string, unknown>;
  user_config_schema?: Record<string, {
    type?: string;
    label?: string;
    default?: unknown;
    options?: unknown[];
  }>;
};

function parseStrategyConfigSchema(raw: string | null): StrategyConfigSchema {
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as StrategyConfigSchema;
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function defaultStrategyConfig(raw: string | null): Record<string, unknown> {
  const parsed = parseStrategyConfigSchema(raw);
  return { ...(parsed.strategy_config || {}) };
}

function formatConfigValue(value: unknown): string {
  if (Array.isArray(value)) return value.join(', ');
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '-';
  if (value == null || typeof value === 'object') return '-';
  return String(value);
}

function formatConfigDisplayValue(key: string, value: unknown): string {
  const formatted = formatConfigValue(value);
  if (key.endsWith('_date')) {
    return formatted.replace('T', ' ');
  }
  return formatted;
}

function getBacktestTradeSize(strategyConfig: Record<string, unknown>): string {
  const tradeSize = strategyConfig.trade_size;
  if (tradeSize == null) return '0.01';
  return String(tradeSize);
}

function StrategyCard({ strategy }: { strategy: Strategy }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const [backtesting, setBacktesting] = useState(false);
  const [viewingCode, setViewingCode] = useState(false);
  const [viewingHistory, setViewingHistory] = useState(false);
  const [detailRecord, setDetailRecord] = useState<any>(null);
  const [btSymbol, setBtSymbol] = useState('BTC/USDT');
  const [btTimeframe, setBtTimeframe] = useState('1d');
  const [btStart, setBtStart] = useState('');
  const [btEnd, setBtEnd] = useState('');
  const [btCapital, setBtCapital] = useState(10000);
  const [btStrategyConfig, setBtStrategyConfig] = useState<Record<string, unknown>>(
    () => defaultStrategyConfig(strategy.user_config_json),
  );
  const [btResult, setBtResult] = useState<BacktestResult | null>(null);
  const [symbolSearch, setSymbolSearch] = useState('');
  const [symbolList, setSymbolList] = useState<string[]>([]);
  const [showSymbolList, setShowSymbolList] = useState(false);

  const fetchSymbols = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/strategies/market-data/symbols?market_type=spot');
      const data = await res.json();
      setSymbolList(data.symbols || []);
    } catch {}
  }, []);

  const [editTitle, setEditTitle] = useState(strategy.title);
  const [editDesc, setEditDesc] = useState(strategy.description || '');
  const [editCode, setEditCode] = useState(strategy.strategy_code || '');

  const deleteMut = useDeleteStrategy();
  const updateMut = useUpdateStrategy();
  const backtestMut = useRunBacktest();
  const openStrategyChat = useOpenStrategyChat();
  const selectSession = useChatStore((state) => state.selectSession);
  const { data: btHistory } = useBacktestHistory(strategy.id);
  const { toast } = useToast();
  const strategyConfigSchema = parseStrategyConfigSchema(strategy.user_config_json);
  const editableConfig = strategyConfigSchema.user_config_schema || {};
  const _makeDefaultRange = useCallback((tf: string) => {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    const fmt = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
    const offsets: Record<string, number> = { '1h': 10080, '4h': 20160, '1d': 288000, '1w': 1051200 };
    return { start: fmt(new Date(now.getTime() - (offsets[tf] || 288000) * 60000)), end: fmt(now) };
  }, []);

  return (
    <Card className="group">
      <CardContent className="p-4">
        {/* Header */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <h3 className="text-base font-semibold text-gray-900 dark:text-white truncate">
              {strategy.title}
            </h3>
            {strategy.description && (
              <p className="mt-1 text-sm text-gray-500 dark:text-gray-400 line-clamp-2">
                {strategy.description}
              </p>
            )}
          </div>
          <div className="flex items-center gap-1 flex-shrink-0">
            <Button variant="ghost" size="sm" title={t('strategies.copyPrompt', '复制提示词')} onClick={async () => {
              try {
                const res = await fetch('/api/v1/strategies/generate-prompt');
                const data = await res.json();
                const prompt = `${data.prompt || ''}\n\nCurrent strategy description:\n${strategy.description || strategy.title}`;
                await navigator.clipboard.writeText(prompt);
                toast({ title: t('strategies.promptCopied', '已复制提示词') });
              } catch {
                toast({ title: t('common.error'), variant: 'error' });
              }
            }}>
              <Clipboard className="w-4 h-4" />
            </Button>
            <Button variant="ghost" size="sm" title={t('common.edit')} onClick={() => { setEditTitle(strategy.title); setEditDesc(strategy.description || ''); setEditCode(strategy.strategy_code || ''); setEditing(true); }}>
              <Pencil className="w-4 h-4" />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              title={t('strategies.quickChat')}
              onClick={() => {
                openStrategyChat.mutate(strategy.id, {
                  onSuccess: ({ chat_session_id }) => {
                    selectSession(chat_session_id);
                    void useChatStore.getState().fetchSessions?.();
                    navigate(`/chat/${chat_session_id}`, {
                      state: {
                        strategyChat: {
                          strategyId: strategy.id,
                          title: strategy.title,
                          description: strategy.description,
                        },
                      },
                    });
                  },
                  onError: () => {
                    toast({ title: t('strategies.quickChatFailed'), variant: 'error' });
                  },
                });
              }}
              disabled={openStrategyChat.isPending}
            >
              <MessageSquare className="w-4 h-4 text-sky-600" />
            </Button>
            <Button variant="ghost" size="sm" title={t('strategies.backtestHistory')} onClick={() => setViewingHistory(true)}>
              <History className="w-4 h-4" />
            </Button>
            <Button variant="ghost" size="sm" title={t('strategies.runBacktest')} onClick={() => {
              const { start, end } = _makeDefaultRange(btTimeframe);
              setBtStart(start); setBtEnd(end); setBtStrategyConfig(defaultStrategyConfig(strategy.user_config_json)); setBacktesting(true);
            }}>
              <Play className="w-4 h-4 text-green-600" />
            </Button>
            {strategy.strategy_code && (
              <Button variant="ghost" size="sm" title={t('strategies.viewCode', '查看代码')} onClick={() => setViewingCode(true)}>
                <Code2 className="w-4 h-4" />
              </Button>
            )}
            <Button variant="ghost" size="sm" title={t('strategies.delete')} onClick={() => { if (confirm(t('strategies.confirmDelete'))) deleteMut.mutate(strategy.id); }} disabled={deleteMut.isPending}>
              <Trash2 className="w-4 h-4 text-red-500" />
            </Button>
          </div>
        </div>

        {/* Metrics */}
        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-1">
          <span className="inline-flex items-center gap-1 text-xs font-mono">
            <span className="text-gray-500">{t('strategies.backtestReturn')}:</span>
            <span className={cn((strategy.backtest_return_pct ?? 0) >= 0 ? 'text-green-600' : 'text-red-600')}>
              {strategy.backtest_return_pct != null ? `${strategy.backtest_return_pct >= 0 ? '+' : ''}${strategy.backtest_return_pct.toFixed(2)}%` : '-'}
            </span>
          </span>
          <span className="inline-flex items-center gap-1 text-xs font-mono">
            <span className="text-gray-500">{t('strategies.backtestDrawdown')}:</span>
            <span className="text-red-600">{strategy.backtest_max_drawdown_pct != null ? `${strategy.backtest_max_drawdown_pct.toFixed(2)}%` : '-'}</span>
          </span>
          <span className="text-xs text-gray-500">
            {t('strategies.trades')}: {strategy.total_trades}
          </span>
          <span className="text-xs text-gray-500">
            {strategy.market_type} · {strategy.execution_mode}
          </span>
        </div>
      </CardContent>

      {/* Edit Modal */}
      <Modal isOpen={editing} onClose={() => setEditing(false)} size="lg" fullViewport>
        <ModalHeader>{t('strategies.edit')}</ModalHeader>
        <ModalBody>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">{t('strategies.editTitle')}</label>
              <input type="text" value={editTitle} onChange={(e) => setEditTitle(e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">{t('strategies.editDescription')}</label>
              <Textarea value={editDesc} onChange={(e: any) => setEditDesc(e.target.value)} rows={3} className="w-full" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">{t('strategies.editCode')}</label>
              <Textarea value={editCode} onChange={(e: any) => setEditCode(e.target.value)} rows={15} className="w-full font-mono text-xs" />
            </div>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={() => setEditing(false)}>{t('common.cancel')}</Button>
          <Button onClick={() => {
            updateMut.mutate({ id: strategy.id, title: editTitle, description: editDesc, strategy_code: editCode }, {
              onSuccess: () => { setEditing(false); toast({ title: t('common.success') }); },
              onError: () => toast({ title: t('common.error'), variant: 'error' }),
            });
          }} disabled={updateMut.isPending}>{updateMut.isPending ? t('common.saving') : t('common.save')}</Button>
        </ModalFooter>
      </Modal>

      {/* Code Modal */}
      <Modal isOpen={viewingCode} onClose={() => setViewingCode(false)} size="2xl" fullViewport>
        <ModalHeader onClose={() => setViewingCode(false)}>{strategy.title} — {t('strategies.strategyCode')}</ModalHeader>
        <ModalBody>
          <CodeBlock code={strategy.strategy_code || ''} language="python" showLineNumbers showCopyButton maxHeight="70vh" />
        </ModalBody>
      </Modal>

      {/* Backtest Modal */}
      <Modal isOpen={backtesting} onClose={() => setBacktesting(false)} size="lg" fullViewport>
        <ModalHeader>{t('strategies.runBacktest')}</ModalHeader>
        <ModalBody>
          <div className="space-y-5">
            <div className="space-y-3">
              <div>
                <h4 className="text-sm font-semibold text-gray-900 dark:text-white">{'\u56de\u6d4b\u914d\u7f6e'}</h4>
                <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">{'\u8bbe\u7f6e\u6807\u7684\u3001\u5468\u671f\u3001\u65f6\u95f4\u533a\u95f4\u548c\u8d44\u91d1\u53c2\u6570'}</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="relative">
                  <label className="block text-sm font-medium mb-1">Symbol</label>
                  <input
                    type="text" value={symbolSearch || btSymbol}
                    onChange={(e) => { setBtSymbol(e.target.value.toUpperCase()); setSymbolSearch(e.target.value.toUpperCase()); setShowSymbolList(true); }}
                    onFocus={() => { fetchSymbols(); setShowSymbolList(true); setSymbolSearch(btSymbol); }}
                    onBlur={() => setTimeout(() => setShowSymbolList(false), 200)}
                    placeholder="Search symbol..."
                    className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600"
                  />
                  {showSymbolList && symbolList.length > 0 && (
                    <div className="absolute z-50 w-full mt-1 max-h-48 overflow-auto rounded-lg border bg-white dark:bg-gray-800 shadow-lg">
                      {symbolList.filter(s => s.includes(symbolSearch || btSymbol)).slice(0, 50).map(s => (
                        <button
                          key={s}
                          type="button"
                          className="w-full text-left px-3 py-1.5 text-sm hover:bg-gray-100 dark:hover:bg-gray-700"
                          onMouseDown={(e) => { e.preventDefault(); setBtSymbol(s); setSymbolSearch(''); setShowSymbolList(false); }}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">Timeframe</label>
                  <select value={btTimeframe} onChange={(e) => { const tf = e.target.value; setBtTimeframe(tf); const { start, end } = _makeDefaultRange(tf); setBtStart(start); setBtEnd(end); }} className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600">
                    <option value="1h">1h</option><option value="4h">4h</option><option value="1d">1d</option><option value="1w">1w</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">{t('strategies.backtestStart')}</label>
                  <input type="datetime-local" value={btStart} onChange={(e) => setBtStart(e.target.value)} className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600" />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">{t('strategies.backtestEnd')}</label>
                  <input type="datetime-local" value={btEnd} onChange={(e) => setBtEnd(e.target.value)} className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600" />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">{t('strategies.backtestCapital')}</label>
                  <input type="number" value={btCapital} onChange={(e) => setBtCapital(Number(e.target.value))} className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600" />
                </div>
              </div>
            </div>

            {Object.keys(editableConfig).length > 0 && (
              <div className="space-y-3 border-t border-gray-200 pt-4 dark:border-gray-700">
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 dark:text-white">{'\u7b56\u7565\u53c2\u6570'}</h4>
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">{'\u4ec5\u5f71\u54cd\u7b56\u7565\u672c\u8eab\u903b\u8f91\u7684\u53ef\u8c03\u53c2\u6570'}</p>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  {Object.entries(editableConfig).map(([key, field]) => {
                    const value = btStrategyConfig[key] ?? field.default ?? '';
                    const label = field.label || key.replace(/_/g, ' ');
                    const updateValue = (next: unknown) => setBtStrategyConfig((prev) => ({ ...prev, [key]: next }));
                    return (
                      <div key={key}>
                        <label className="block text-sm font-medium mb-1">{label}</label>
                        {field.options?.length ? (
                          <select
                            value={Array.isArray(value) ? String(value[0] ?? '') : String(value)}
                            onChange={(e) => updateValue(field.type === 'array' ? [e.target.value] : e.target.value)}
                            className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600"
                          >
                            {field.options.map((option) => (
                              <option key={String(option)} value={String(option)}>{String(option)}</option>
                            ))}
                          </select>
                        ) : field.type === 'boolean' ? (
                          <select
                            value={String(Boolean(value))}
                            onChange={(e) => updateValue(e.target.value === 'true')}
                            className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600"
                          >
                            <option value="true">{t('common.yes', 'Yes')}</option>
                            <option value="false">{t('common.no', 'No')}</option>
                          </select>
                        ) : (
                          <input
                            type={field.type === 'integer' || field.type === 'number' ? 'number' : 'text'}
                            value={Array.isArray(value) ? value.join(',') : String(value)}
                            onChange={(e) => updateValue(e.target.value)}
                            className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-gray-800 dark:border-gray-600"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={() => setBacktesting(false)}>{t('common.cancel')}</Button>
          <Button onClick={() => {
            backtestMut.mutate({ id: strategy.id, symbol: btSymbol, timeframe: btTimeframe, start_date: btStart, end_date: btEnd, initial_capital: btCapital, trade_size: getBacktestTradeSize(btStrategyConfig), strategy_config: btStrategyConfig }, {
              onSuccess: (data) => {
                setBacktesting(false);
                if (data.status === 'completed') {
                  setBtResult(data);
                } else {
                  toast({ title: data.error || t('strategies.backtestFailed'), variant: 'error' });
                }
              },
              onError: () => { toast({ title: t('strategies.backtestFailed'), variant: 'error' }); setBacktesting(false); },
            });
          }} disabled={backtestMut.isPending}>
            {backtestMut.isPending ? t('common.saving') : t('strategies.runBacktest')}
          </Button>
        </ModalFooter>
      </Modal>

      {/* Backtest Result Modal */}
      <Modal isOpen={btResult !== null} onClose={() => setBtResult(null)} size="2xl" fullViewport>
        <ModalHeader onClose={() => setBtResult(null)}>
          {t('strategies.backtestResult')} — {strategy.title}
        </ModalHeader>
        <ModalBody>
          {btResult && (
            <div className="space-y-4 text-sm">
              <div className="grid grid-cols-4 gap-3">
                <div className="bg-green-50 dark:bg-green-900/20 rounded-lg p-3 text-center">
                  <div className="text-xs text-gray-500">{t('strategies.backtestReturn')}</div>
                  <div className={cn('text-xl font-bold font-mono', (btResult.return_pct ?? 0) >= 0 ? 'text-green-600' : 'text-red-600')}>
                    {(btResult.return_pct ?? 0) >= 0 ? '+' : ''}{btResult.return_pct?.toFixed(2)}%
                  </div>
                </div>
                <div className="bg-red-50 dark:bg-red-900/20 rounded-lg p-3 text-center">
                  <div className="text-xs text-gray-500">{t('strategies.backtestDrawdown')}</div>
                  <div className="text-xl font-bold font-mono text-red-600">{btResult.max_drawdown_pct?.toFixed(2)}%</div>
                </div>
                <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-3 text-center">
                  <div className="text-xs text-gray-500">Sharpe</div>
                  <div className="text-xl font-bold font-mono">{btResult.sharpe_ratio?.toFixed(2)}</div>
                </div>
                <div className="bg-purple-50 dark:bg-purple-900/20 rounded-lg p-3 text-center">
                  <div className="text-xs text-gray-500">{t('strategies.backtestWinRate')}</div>
                  <div className="text-xl font-bold font-mono">{btResult.win_rate_pct?.toFixed(0)}%</div>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-lg border p-3">
                  <div className="text-xs text-gray-500">Profit Factor</div>
                  <div className="font-mono font-semibold">{btResult.profit_factor}</div>
                </div>
                <div className="rounded-lg border p-3">
                  <div className="text-xs text-gray-500">{t('strategies.trades')}</div>
                  <div className="font-mono font-semibold">{btResult.total_trades} ({btResult.winning_trades}W / {btResult.losing_trades}L)</div>
                </div>
                <div className="rounded-lg border p-3">
                  <div className="text-xs text-gray-500">Equity</div>
                  <div className="font-mono font-semibold">${btResult.initial_capital?.toLocaleString()} → ${btResult.final_equity?.toLocaleString()}</div>
                </div>
              </div>
              {(btResult.execution_warning || btResult.error) && (
                <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 dark:border-amber-700 dark:bg-amber-900/20">
                  <div className="mb-2 text-sm font-semibold text-amber-800 dark:text-amber-300">
                    {t('strategies.backtestExecutionIssue', 'Execution Issue')}
                  </div>
                  {btResult.execution_mode && (
                    <div className="mb-1 text-xs text-amber-700 dark:text-amber-200">
                      {t('strategies.backtestExecutionMode', 'Execution Mode')}: <span className="font-mono">{btResult.execution_mode}</span>
                    </div>
                  )}
                  {btResult.execution_warning && (
                    <pre className="whitespace-pre-wrap text-xs font-mono text-amber-700 dark:text-amber-100">
                      {btResult.execution_warning}
                    </pre>
                  )}
                  {btResult.error && (
                    <pre className="mt-2 whitespace-pre-wrap text-xs font-mono text-red-700 dark:text-red-300">
                      {btResult.error}
                    </pre>
                  )}
                </div>
              )}
              {btResult.trade_log && btResult.trade_log.length > 0 && (
                <div>
                  <div className="font-semibold mb-2">交易记录 ({btResult.trade_log.length})</div>
                  <div className="max-h-48 overflow-auto">
                    <table className="w-full text-xs font-mono">
                      <thead><tr className="text-left text-gray-400 border-b"><th className="pb-1">Type</th><th className="pb-1">Side</th><th className="pb-1">Price</th><th className="pb-1 text-right">PnL</th><th className="pb-1">Reason</th><th className="pb-1">Regime</th></tr></thead>
                      <tbody>
                        {btResult.trade_log.map((t: any, i: number) => (
                          <tr key={i} className="border-b border-gray-100 dark:border-gray-800">
                            <td className="py-0.5">{t.type}</td><td className="py-0.5">{t.side || '-'}</td><td className="py-0.5">${t.price?.toFixed(2)}</td>
                            <td className={cn('py-0.5 text-right', (t.pnl ?? 0) >= 0 ? 'text-green-600' : 'text-red-600')}>{(t.pnl ?? 0) >= 0 ? '+' : ''}{t.pnl?.toFixed(2)}</td>
                            <td className="py-0.5 text-gray-500">{t.reason || '-'}</td><td className="py-0.5 text-gray-500">{t.regime || '-'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={() => setBtResult(null)}>{t('common.close')}</Button>
        </ModalFooter>
      </Modal>

      {/* History Modal */}
      <Modal isOpen={viewingHistory} onClose={() => { setViewingHistory(false); setDetailRecord(null); }} size="2xl" fullViewport>
        <ModalHeader onClose={() => { setViewingHistory(false); setDetailRecord(null); }}>{t('strategies.backtestHistory')}</ModalHeader>
        <ModalBody>
          {btHistory?.records && btHistory.records.length > 0 ? (
            detailRecord ? (
              <BacktestDetail record={detailRecord} onBack={() => setDetailRecord(null)} t={t as any} />
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-400 border-b dark:border-gray-700">
                    <th className="pb-2 font-medium">Date</th>
                    <th className="pb-2 font-medium">Symbol</th>
                    <th className="pb-2 font-medium">TF</th>
                    <th className="pb-2 font-medium text-right">Return</th>
                    <th className="pb-2 font-medium text-right">Max DD</th>
                    <th className="pb-2 font-medium text-right">Sharpe</th>
                    <th className="pb-2 font-medium text-right">Win%</th>
                    <th className="pb-2 font-medium text-right">Trades</th>
                    <th className="pb-2 font-medium text-right">Capital</th>
                    <th className="pb-2 font-medium">Status</th>
                    <th className="pb-2 font-medium"></th>
                  </tr>
                </thead>
                <tbody>
                  {btHistory.records.map((r: any) => {
                    const cfg = r.config_json ? JSON.parse(r.config_json) : {};
                    const res = r.result_json ? JSON.parse(r.result_json) : null;
                    return (
                      <tr key={r.id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50">
                        <td className="py-1.5 text-gray-500 font-mono text-xs">{r.created_at ? new Date(r.created_at).toLocaleDateString(undefined, {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}) : '-'}</td>
                        <td className="py-1.5 font-medium">{cfg.symbol || '-'}</td>
                        <td className="py-1.5 text-gray-500">{cfg.timeframe || '-'}</td>
                        <td className={cn('py-1.5 text-right font-mono text-xs', res?.return_pct >= 0 ? 'text-green-600' : 'text-red-600')}>{res ? `${res.return_pct >= 0 ? '+' : ''}${res.return_pct?.toFixed(1)}%` : '-'}</td>
                        <td className="py-1.5 text-right font-mono text-xs text-red-500">{res?.max_drawdown_pct?.toFixed(1)}%</td>
                        <td className="py-1.5 text-right font-mono text-xs">{res?.sharpe_ratio?.toFixed(2) || '-'}</td>
                        <td className="py-1.5 text-right font-mono text-xs">{res?.win_rate_pct != null ? `${res.win_rate_pct.toFixed(0)}%` : '-'}</td>
                        <td className="py-1.5 text-right font-mono text-xs">{res?.total_trades ?? '-'}</td>
                        <td className="py-1.5 text-right font-mono text-xs text-gray-500">{cfg.initial_capital ? `$${(cfg.initial_capital/1000).toFixed(0)}k` : '-'}</td>
                        <td className="py-1.5"><span className={cn('w-2 h-2 rounded-full inline-block', r.status === 'completed' ? 'bg-green-500' : r.status === 'running' ? 'bg-yellow-500' : 'bg-red-500')} title={r.error_message || r.status} /></td>
                        <td className="py-1.5"><button className="text-blue-600 text-xs font-medium" onClick={() => setDetailRecord({ ...r, _cfg: cfg, _res: res })}>{t('strategies.detail')}</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )
          ) : (
            <p className="text-center text-gray-400 py-8">{t('strategies.noHistory', '\u6682\u65e0\u56de\u6d4b\u8bb0\u5f55')}</p>
          )}
        </ModalBody>
      </Modal>
    </Card>
  );
}

function BacktestDetail({ record, onBack, t }: { record: any; onBack: () => void; t: any }) {
  const cfg = (record._cfg || {}) as Record<string, unknown>;
  const baseConfigEntries = Object.entries(cfg).filter(([key, value]) => (
    key !== 'strategy_config'
    && key !== 'strategy_config_yaml'
    && value != null
    && typeof value !== 'object'
  ));
  const strategyConfig = (
    cfg.strategy_config && typeof cfg.strategy_config === 'object' && !Array.isArray(cfg.strategy_config)
      ? cfg.strategy_config
      : {}
  ) as Record<string, unknown>;

  return (
    <div className="space-y-4 text-sm">
      <button onClick={onBack} className="text-blue-600 text-xs mb-2">&larr; {t('common.back', '\u8fd4\u56de')}</button>

      {record.status === 'failed' && record.error_message && (
        <div className="p-4 rounded-lg border border-red-300 bg-red-50 dark:bg-red-900/20 dark:border-red-700">
          <div className="flex items-center gap-2 mb-2">
            <span className="w-2 h-2 rounded-full bg-red-500" />
            <span className="font-semibold text-red-700 dark:text-red-400">Backtest Failed</span>
          </div>
          <pre className="whitespace-pre-wrap text-sm font-mono text-red-600 dark:text-red-300 max-h-48 overflow-auto">
            {record.error_message}
          </pre>
        </div>
      )}

      <div>
        <h4 className="font-semibold mb-2">{'\u56de\u6d4b\u914d\u7f6e'}</h4>
        <div className="grid grid-cols-1 gap-3 bg-gray-50 dark:bg-gray-800 rounded-lg p-3 md:grid-cols-2 xl:grid-cols-6">
          {baseConfigEntries.map(([k,v]) => (
            <div key={k} className={cn('min-w-0', k.endsWith('_date') ? 'xl:col-span-2' : 'xl:col-span-1')}>
              <div className="text-gray-500">{k}</div>
              <div className="mt-1 font-mono break-words">{formatConfigDisplayValue(k, v)}</div>
            </div>
          ))}
        </div>
      </div>

      {Object.keys(strategyConfig).length > 0 && (
        <div>
          <h4 className="font-semibold mb-2">{'\u7b56\u7565\u53c2\u6570'}</h4>
          <div className="grid grid-cols-4 gap-2 rounded-lg border border-blue-100 bg-blue-50 p-3 dark:border-blue-900 dark:bg-blue-900/20">
            {Object.entries(strategyConfig).map(([k, v]) => (
              <div key={k}>
                <span className="text-gray-500">{k}:</span>{' '}
                <span className="font-mono">{formatConfigValue(v)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {record._res && (
        <div>
          <h4 className="font-semibold mb-2">{'\u56de\u6d4b\u7ed3\u679c'}</h4>
          <div className="grid grid-cols-4 gap-2 bg-green-50 dark:bg-green-900/20 rounded-lg p-3 border border-green-200 dark:border-green-800">
            <div><span className="text-gray-500">Return:</span> <span className={cn('font-mono font-semibold', record._res.return_pct >= 0 ? 'text-green-600' : 'text-red-600')}>{record._res.return_pct >= 0 ? '+' : ''}{record._res.return_pct?.toFixed(2)}%</span></div>
            <div><span className="text-gray-500">Max DD:</span> <span className="font-mono font-semibold text-red-600">{record._res.max_drawdown_pct?.toFixed(2)}%</span></div>
            <div><span className="text-gray-500">Sharpe:</span> <span className="font-mono font-semibold">{record._res.sharpe_ratio?.toFixed(2)}</span></div>
            <div><span className="text-gray-500">Win Rate:</span> <span className="font-mono">{record._res.win_rate_pct?.toFixed(0)}%</span></div>
            <div><span className="text-gray-500">Profit Factor:</span> <span className="font-mono">{record._res.profit_factor}</span></div>
            <div><span className="text-gray-500">Total Trades:</span> <span className="font-mono">{record._res.total_trades}</span></div>
            <div><span className="text-gray-500">Winning:</span> <span className="font-mono text-green-600">{record._res.winning_trades}</span></div>
            <div><span className="text-gray-500">Losing:</span> <span className="font-mono text-red-600">{record._res.losing_trades}</span></div>
            <div><span className="text-gray-500">Initial:</span> <span className="font-mono">${record._res.initial_capital?.toLocaleString()}</span></div>
            <div><span className="text-gray-500">Final:</span> <span className="font-mono">${record._res.final_equity?.toLocaleString()}</span></div>
            <div><span className="text-gray-500">Created:</span> <span className="font-mono">{record.created_at ? new Date(record.created_at).toLocaleString() : '-'}</span></div>
            <div><span className="text-gray-500">Status:</span> <span className={cn('font-mono', record.status === 'completed' ? 'text-green-600' : 'text-red-600')}>{record.status}</span></div>
          </div>
          {(record._res.execution_warning || record._res.error) && (
            <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-3 dark:border-amber-700 dark:bg-amber-900/20">
              <div className="mb-2 font-semibold text-amber-800 dark:text-amber-300">
                {t('strategies.backtestExecutionIssue', 'Execution Issue')}
              </div>
              {record._res.execution_mode && (
                <div className="mb-1 text-xs text-amber-700 dark:text-amber-200">
                  {t('strategies.backtestExecutionMode', 'Execution Mode')}: <span className="font-mono">{record._res.execution_mode}</span>
                </div>
              )}
              {record._res.execution_warning && (
                <pre className="whitespace-pre-wrap text-xs font-mono text-amber-700 dark:text-amber-100">
                  {record._res.execution_warning}
                </pre>
              )}
              {record._res.error && (
                <pre className="mt-2 whitespace-pre-wrap text-xs font-mono text-red-700 dark:text-red-300">
                  {record._res.error}
                </pre>
              )}
            </div>
          )}
        </div>
      )}

      {record._res?.trade_log?.length > 0 && (
        <div>
          <h4 className="font-semibold mb-2">{'\u4ea4\u6613\u8bb0\u5f55'} ({record._res.trade_log.length})</h4>
          <div className="max-h-48 overflow-auto">
            <table className="w-full table-fixed text-xs font-mono">
              <thead><tr className="text-left text-gray-400 border-b"><th className="px-2 pb-1">Type</th><th className="px-2 pb-1">Side</th><th className="px-2 pb-1">Price</th><th className="px-2 pb-1 text-right">PnL</th><th className="px-2 pb-1">Reason</th><th className="px-2 pb-1">Regime</th></tr></thead>
              <tbody>
                {record._res.trade_log.map((t: any, i: number) => (
                  <tr key={i} className="border-b border-gray-100 dark:border-gray-800">
                    <td className="px-2 py-0.5">{t.type}</td><td className="px-2 py-0.5">{t.side || '-'}</td><td className="px-2 py-0.5">${t.price?.toFixed(2)}</td>
                    <td className={cn('px-2 py-0.5 text-right', (t.pnl ?? 0) >= 0 ? 'text-green-600' : 'text-red-600')}>{(t.pnl ?? 0) >= 0 ? '+' : ''}{t.pnl?.toFixed(2)}</td>
                    <td className="px-2 py-0.5 text-gray-500">{t.reason || '-'}</td><td className="px-2 py-0.5 text-gray-500">{t.regime || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export default function StrategiesPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);
  const [description, setDescription] = useState('');

  const { data, isLoading } = useStrategies(page, PAGE_SIZE);
  const createMut = useCreateStrategy();
  const { toast } = useToast();

  if (isLoading) return <PageLoader message={t('common.loading')} />;

  const strategies = data?.items ?? [];
  const total = data?.total ?? 0;

  return (
    <PageShell>
      <div className="flex flex-col h-full">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-700">
          <div className="flex items-center gap-3">
            <BarChart3 className="w-6 h-6 text-primary-600" />
            <div>
              <h2 className="text-lg font-bold text-gray-900 dark:text-white">{t('nav.strategies')}</h2>
              <p className="text-sm text-gray-500 dark:text-gray-400">{t('strategies.subtitle')}</p>
            </div>
          </div>
        </div>

        <div className="flex-1 overflow-auto px-6 py-4">
          {strategies.length === 0 ? (
            <EmptyState icon={<BarChart3 className="w-12 h-12" />} title={t('strategies.empty')} description={t('strategies.emptyHint')}
              action={{ label: t('strategies.createFirst'), onClick: () => setShowCreate(true) }} />
          ) : (
            <>
              <div className="space-y-3">
                {strategies.map((s) => <StrategyCard key={s.id} strategy={s} />)}
              </div>
              {total > PAGE_SIZE && (
                <div className="flex items-center justify-center gap-2 mt-4">
                  <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>{t('common.previous')}</Button>
                  <span className="text-sm text-gray-500">{page} / {Math.ceil(total / PAGE_SIZE)}</span>
                  <Button variant="outline" size="sm" disabled={page >= Math.ceil(total / PAGE_SIZE)} onClick={() => setPage(p => p + 1)}>{t('common.next')}</Button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <Modal isOpen={showCreate} onClose={() => setShowCreate(false)} fullViewport>
        <ModalHeader>{t('strategies.create')}</ModalHeader>
        <ModalBody>
          <div className="space-y-4">
            <p className="text-sm text-gray-500">{t('strategies.createHint')}</p>
            <Textarea value={description} onChange={(e: any) => setDescription(e.target.value)} placeholder={t('strategies.createPlaceholder')} rows={5} className="w-full" />
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={() => setShowCreate(false)}>{t('common.cancel')}</Button>
          <Button onClick={() => {
            if (!description.trim()) return;
            createMut.mutate({ description: description.trim() }, {
              onSuccess: () => { setDescription(''); setShowCreate(false); toast({ title: t('strategies.created') }); },
              onError: () => toast({ title: t('strategies.createFailed'), variant: 'error' }),
            });
          }} disabled={!description.trim() || createMut.isPending}>
            {createMut.isPending ? t('common.saving') : t('common.create')}
          </Button>
        </ModalFooter>
      </Modal>
    </PageShell>
  );
}
