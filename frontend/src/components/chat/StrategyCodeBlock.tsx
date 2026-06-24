import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChevronDown, ChevronRight, Code, Sparkles, Bug, Play } from 'lucide-react';
import type { StrategyCodeBlockState, StrategyCodeStatus } from '@/types/chat';
import BacktestSummaryCard from './BacktestSummaryCard';
import { CodeBlock } from '@/components/common/CodeBlock';
import { Modal, ModalBody, ModalHeader } from '@/components/ui';

interface StrategyCodeBlockProps {
  block: StrategyCodeBlockState;
  hideCode?: boolean;
}

const STATUS_CONFIG: Record<StrategyCodeStatus, { labelKey: string; defaultLabel: string; color: string; icon: typeof Code }> = {
  draft: { labelKey: 'chat.strategyCode.status.draft', defaultLabel: 'Draft', color: 'bg-muted text-muted-foreground', icon: Code },
  saved: { labelKey: 'chat.strategyCode.status.saved', defaultLabel: 'Saved', color: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400', icon: Code },
  backtest_failed: { labelKey: 'chat.strategyCode.status.backtestFailed', defaultLabel: 'Backtest Failed', color: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400', icon: Bug },
  backtested_no_trades: { labelKey: 'chat.strategyCode.status.noTrades', defaultLabel: 'No Trades', color: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400', icon: Play },
  validated: { labelKey: 'chat.strategyCode.status.validated', defaultLabel: 'Validated', color: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400', icon: Sparkles },
  autofixed_validated: { labelKey: 'chat.strategyCode.status.autoFixed', defaultLabel: 'Auto-Fixed', color: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400', icon: Sparkles },
};

export default function StrategyCodeBlock({ block, hideCode = true }: StrategyCodeBlockProps) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(true);
  const [codeModalOpen, setCodeModalOpen] = useState(false);
  const status = STATUS_CONFIG[block.codeStatus] ?? STATUS_CONFIG.draft;
  const statusLabel = t(status.labelKey, { defaultValue: status.defaultLabel });
  const StatusIcon = status.icon;

  const needsFix = block.codeStatus === 'backtest_failed' || block.codeStatus === 'backtested_no_trades';

  return (
    <div className="my-3 rounded-lg border bg-card text-card-foreground overflow-hidden">
      {/* Header */}
      <div className="flex w-full items-center gap-1.5 px-3 py-2">
        <button
          type="button"
          className="inline-flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          onClick={() => setExpanded(!expanded)}
          aria-label={
            expanded
              ? t('chat.strategyCode.collapseAria', { defaultValue: '收起策略结果' })
              : t('chat.strategyCode.expandAria', { defaultValue: '展开策略结果' })
          }
        >
          {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </button>
        <button
          type="button"
          className="inline-flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          onClick={() => setCodeModalOpen(true)}
          aria-label={t('chat.strategyCode.openModalAria', { defaultValue: '打开策略代码弹窗' })}
          title={t('chat.strategyCode.viewCodeTitle', { defaultValue: '查看策略代码' })}
        >
          <Code className="h-3.5 w-3.5" />
        </button>
        <span className="text-xs font-medium">
          {t('chat.strategyCode.title', { defaultValue: 'Strategy Code' })}
        </span>
        <span className={`ml-auto inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${status.color}`}>
          <StatusIcon className="h-3 w-3" />
          {statusLabel}
        </span>
      </div>

      {/* Body */}
      {expanded && (
        <div className="border-t">
          {/* Backtest summary (shown before code for quick feedback) */}
          {block.backtestSummary && (
            <div className="px-3 pt-2 pb-1">
              <BacktestSummaryCard summary={block.backtestSummary} />
            </div>
          )}

          {/* Code — hidden when already in message content (Chat-First) */}
          {!hideCode && (
            <div className="p-2">
              <CodeBlock
                code={block.strategyCode}
                language="python"
                maxHeight={400}
              />
            </div>
          )}

          {/* Action hints */}
          {needsFix && (
            <div className="px-3 pb-2">
              <p className="text-[11px] text-muted-foreground">
                {block.codeStatus === 'backtest_failed'
                  ? t('chat.strategyCode.fixHint.backtestFailed', {
                    defaultValue: 'Backtest failed. Reply with instructions to fix the code, or ask "自动修正直到有交易".',
                  })
                  : t('chat.strategyCode.fixHint.noTrades', {
                    defaultValue: 'Backtest completed with 0 trades. Reply with adjustments, or ask "自动优化到至少一笔交易".',
                  })}
              </p>
            </div>
          )}
        </div>
      )}

      <Modal
        isOpen={codeModalOpen}
        onClose={() => setCodeModalOpen(false)}
        size="2xl"
        fullViewport
      >
        <ModalHeader onClose={() => setCodeModalOpen(false)}>
          {t('chat.strategyCode.modalTitle', { defaultValue: '策略代码' })}
        </ModalHeader>
        <ModalBody>
          <CodeBlock
            code={block.strategyCode}
            language="python"
            showLineNumbers
            showCopyButton
            maxHeight="70vh"
          />
        </ModalBody>
      </Modal>
    </div>
  );
}
