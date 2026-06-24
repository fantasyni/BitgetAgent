import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { changeAppLanguage } from '@/i18n';
import StrategyCodeBlock from './StrategyCodeBlock';
import type { StrategyCodeBlockState } from '@/types/chat';

const block: StrategyCodeBlockState = {
  strategyCode: 'from nautilus_trader.trading.strategy import Strategy\n\nclass DemoStrategy(Strategy):\n    pass',
  codeStatus: 'validated',
  backtestSummary: {
    status: 'completed',
    totalTrades: 2,
    returnPct: 1.2,
  },
};

describe('StrategyCodeBlock', () => {
  it('opens generated strategy code from the header icon instead of a text button', async () => {
    await changeAppLanguage('zh-CN');

    render(<StrategyCodeBlock block={block} />);

    expect(screen.queryByText(/class DemoStrategy/)).not.toBeInTheDocument();
    expect(screen.queryByText('查看策略代码')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '打开策略代码弹窗' }));

    expect(screen.getAllByText('策略代码')).toHaveLength(2);
    expect(document.body.textContent).toContain('DemoStrategy');
  });

  it('renders strategy labels from the active locale', async () => {
    await changeAppLanguage('zh-CN');

    render(<StrategyCodeBlock block={block} />);

    expect(screen.getByText('策略代码')).toBeInTheDocument();
    expect(screen.getAllByText('已验证')).toHaveLength(2);
    expect(screen.queryByText('Strategy Code')).not.toBeInTheDocument();
    expect(screen.queryByText('Validated')).not.toBeInTheDocument();
  });
});
