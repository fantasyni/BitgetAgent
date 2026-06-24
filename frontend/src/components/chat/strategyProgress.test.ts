import { describe, expect, it } from 'vitest';
import {
  getStrategyChatFirstProgressMeta,
  getStrategyChatFirstStepLabel,
  isStrategyChatFirstProgress,
  shouldPlaceThinkingAfterProgress,
  splitProgressLabel,
} from './strategyProgress';

describe('strategy chat-first progress helpers', () => {
  it('detects strategy chat-first progress steps by task id', () => {
    expect(isStrategyChatFirstProgress([
      {
        taskId: 'strategy-chat-first-build',
        label: '构建：生成 NautilusTrader 策略代码',
        status: 'in_progress',
      },
    ])).toBe(true);

    expect(isStrategyChatFirstProgress([
      {
        taskId: 'regular-task',
        label: 'Regular task',
        status: 'in_progress',
      },
    ])).toBe(false);
  });

  it('splits Chinese full-width colon labels into title and detail', () => {
    expect(splitProgressLabel('构建：生成 NautilusTrader 策略代码')).toEqual({
      title: '构建',
      detail: '生成 NautilusTrader 策略代码',
    });
  });

  it('places reasoning after the strategy creation progress card only', () => {
    expect(shouldPlaceThinkingAfterProgress([
      {
        taskId: 'strategy-chat-first-build',
        label: '构建：生成 NautilusTrader 策略代码',
        status: 'in_progress',
      },
    ])).toBe(true);

    expect(shouldPlaceThinkingAfterProgress([
      {
        taskId: 'regular-task',
        label: 'Regular task',
        status: 'in_progress',
      },
    ])).toBe(false);
  });

  it('summarizes active and completed strategy progress for the card header', () => {
    expect(getStrategyChatFirstProgressMeta([
      {
        taskId: 'strategy-chat-first-brief',
        label: '简报：理解策略需求，准备生成上下文',
        status: 'completed',
      },
      {
        taskId: 'strategy-chat-first-build',
        label: '构建：生成 NautilusTrader 策略代码',
        status: 'in_progress',
        progress: 40,
      },
    ])).toEqual({
      title: '正在创建策略',
      subtitle: '进行中 · 40%',
    });

    expect(getStrategyChatFirstProgressMeta([
      {
        taskId: 'strategy-chat-first-ready',
        label: '就绪：保存策略并展示结果',
        status: 'completed',
        progress: 100,
      },
    ])).toEqual({
      title: '策略创建完成',
      subtitle: '已完成 · 1 步',
    });
  });

  it('uses translated progress meta labels when a translator is provided', () => {
    const t = (key: string, options?: Record<string, unknown>) => {
      const translations: Record<string, string> = {
        'chat.strategyProgress.creatingTitle': 'Creating strategy',
        'chat.strategyProgress.inProgress': 'In progress',
        'chat.strategyProgress.inProgressWithPercent': `In progress · ${options?.progress}%`,
        'chat.strategyProgress.completedTitle': 'Strategy created',
        'chat.strategyProgress.completedSubtitle': `Completed · ${options?.count} steps`,
      };
      return translations[key] ?? String(options?.defaultValue ?? key);
    };

    expect(getStrategyChatFirstProgressMeta([
      {
        taskId: 'strategy-chat-first-build',
        label: 'Build: Generate NautilusTrader strategy code',
        status: 'in_progress',
        progress: 40,
      },
    ], t)).toEqual({
      title: 'Creating strategy',
      subtitle: 'In progress · 40%',
    });

    expect(getStrategyChatFirstProgressMeta([
      {
        taskId: 'strategy-chat-first-ready',
        label: 'Ready: Save strategy and show results',
        status: 'completed',
      },
    ], t)).toEqual({
      title: 'Strategy created',
      subtitle: 'Completed · 1 steps',
    });
  });

  it('uses translated known strategy step labels when a translator is provided', () => {
    const t = (key: string, options?: Record<string, unknown>) => {
      const translations: Record<string, string> = {
        'chat.strategyProgress.steps.build.title': 'Build',
        'chat.strategyProgress.steps.build.detail': 'Generate NautilusTrader strategy code',
      };
      return translations[key] ?? String(options?.defaultValue ?? key);
    };

    expect(getStrategyChatFirstStepLabel({
      taskId: 'strategy-chat-first-build',
      label: '构建：生成 NautilusTrader 策略代码',
      status: 'completed',
    }, t)).toEqual({
      title: 'Build',
      detail: 'Generate NautilusTrader strategy code',
    });
  });
});
