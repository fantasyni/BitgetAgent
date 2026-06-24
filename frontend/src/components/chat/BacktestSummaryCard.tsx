import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { BacktestSummaryState } from '@/types/chat';

interface BacktestSummaryCardProps {
  summary: BacktestSummaryState;
  className?: string;
}

export default function BacktestSummaryCard({ summary, className = '' }: BacktestSummaryCardProps) {
  const { t } = useTranslation();
  const [showParams, setShowParams] = useState(false);
  const ret = summary.returnPct ?? 0;
  const dd = summary.maxDrawdownPct ?? 0;
  const sharpe = summary.sharpeRatio ?? 0;
  const trades = summary.totalTrades ?? 0;
  const wins = summary.winningTrades ?? 0;
  const losses = summary.losingTrades ?? 0;
  const initial = summary.initialCapital ?? 0;
  const final = summary.finalEquity ?? 0;
  const isSuccess = summary.status === 'completed' && trades > 0;
  const statusLabel = isSuccess
    ? t('chat.strategyCode.status.validated', { defaultValue: 'Validated' })
    : trades === 0
      ? t('chat.strategyCode.status.noTrades', { defaultValue: 'No Trades' })
      : summary.error
        ? t('chat.strategyCode.status.failed', { defaultValue: 'Failed' })
        : summary.status;

  return (
    <div className={`space-y-3 ${className}`}>
      {/* 4-column metric grid — matches StrategyCard backtest result */}
      <div className="grid grid-cols-4 gap-3">
        <div className="bg-green-50 dark:bg-green-900/20 rounded-lg p-3 text-center">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.return', { defaultValue: 'Return' })}</div>
          <div className={`text-xl font-bold font-mono ${ret >= 0 ? 'text-green-600' : 'text-red-600'}`}>
            {ret >= 0 ? '+' : ''}{ret.toFixed(2)}%
          </div>
        </div>
        <div className="bg-red-50 dark:bg-red-900/20 rounded-lg p-3 text-center">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.maxDrawdown', { defaultValue: 'Max DD' })}</div>
          <div className="text-xl font-bold font-mono text-red-600">{dd.toFixed(2)}%</div>
        </div>
        <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-3 text-center">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.sharpe', { defaultValue: 'Sharpe' })}</div>
          <div className="text-xl font-bold font-mono">{sharpe.toFixed(2)}</div>
        </div>
        <div className="bg-purple-50 dark:bg-purple-900/20 rounded-lg p-3 text-center">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.winRate', { defaultValue: 'Win Rate' })}</div>
          <div className="text-xl font-bold font-mono">{summary.winRatePct?.toFixed(0) ?? '-'}%</div>
        </div>
      </div>

      {/* 3-column details */}
      <div className="grid grid-cols-3 gap-3">
        <div className="rounded-lg border p-3">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.profitFactor', { defaultValue: 'Profit Factor' })}</div>
          <div className="font-mono font-semibold">{summary.profitFactor ?? '-'}</div>
        </div>
        <div className="rounded-lg border p-3">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.trades', { defaultValue: 'Trades' })}</div>
          <div className="font-mono font-semibold">{trades} ({wins}W / {losses}L)</div>
        </div>
        <div className="rounded-lg border p-3">
          <div className="text-xs text-muted-foreground">{t('chat.backtestSummary.equity', { defaultValue: 'Equity' })}</div>
          <div className="font-mono font-semibold">${initial.toLocaleString()} → ${final.toLocaleString()}</div>
        </div>
      </div>

      {/* Error message */}
      {summary.error && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 dark:border-amber-700 dark:bg-amber-900/20">
          <div className="mb-1 text-xs font-semibold text-amber-800 dark:text-amber-300">
            {t('chat.backtestSummary.issue', { defaultValue: 'Backtest Issue' })}
          </div>
          <div className="text-xs text-amber-700 dark:text-amber-200 font-mono">{summary.error}</div>
        </div>
      )}

      {/* Status badge */}
      <div className="text-xs text-muted-foreground">
        {t('chat.backtestSummary.status', { defaultValue: 'Status' })}: <span className={`font-semibold ${isSuccess ? 'text-green-600' : 'text-amber-600'}`}>
          {statusLabel}
        </span>
      </div>

      {/* Collapsible parameters */}
      {(summary.symbol || summary.timeframe || summary.strategyConfig) && (
        <div>
          <button
            type="button"
            className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
            onClick={() => setShowParams(!showParams)}
          >
            {showParams ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
            {t('chat.backtestSummary.parameters', { defaultValue: 'Parameters' })}
          </button>
          {showParams && (
            <div className="mt-2 space-y-2 text-xs text-muted-foreground">
              {/* Backtest config */}
              <div className="grid grid-cols-3 gap-2">
                {summary.symbol && <div>{t('chat.backtestSummary.symbol', { defaultValue: 'Symbol' })}: <span className="font-mono font-medium">{summary.symbol}</span></div>}
                {summary.timeframe && <div>{t('chat.backtestSummary.timeframe', { defaultValue: 'TF' })}: <span className="font-mono font-medium">{summary.timeframe}</span></div>}
                {summary.tradeSize && <div>{t('chat.backtestSummary.tradeSize', { defaultValue: 'Trade Size' })}: <span className="font-mono font-medium">{summary.tradeSize}</span></div>}
                {summary.startDate && <div>{t('chat.backtestSummary.start', { defaultValue: 'Start' })}: <span className="font-mono font-medium">{summary.startDate.slice(0, 10)}</span></div>}
                {summary.endDate && <div>{t('chat.backtestSummary.end', { defaultValue: 'End' })}: <span className="font-mono font-medium">{summary.endDate.slice(0, 10)}</span></div>}
                {summary.initialCapital != null && <div>{t('chat.backtestSummary.capital', { defaultValue: 'Capital' })}: <span className="font-mono font-medium">${summary.initialCapital.toLocaleString()}</span></div>}
              </div>
              {/* Strategy config */}
              {summary.strategyConfig && Object.keys(summary.strategyConfig).length > 0 && (
                <div className="border-t pt-2 grid grid-cols-3 gap-1">
                  {Object.entries(summary.strategyConfig as Record<string, unknown>)
                    .filter(([, v]) => v != null)
                    .map(([k, v]) => (
                      <div key={k}>
                        <span className="text-[10px] opacity-60">{k}:</span>{' '}
                        <span className="font-mono font-medium">{String(v)}</span>
                      </div>
                    ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
