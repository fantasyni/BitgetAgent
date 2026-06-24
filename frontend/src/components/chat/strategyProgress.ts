import type { TaskProgressStep } from '@/types/chat';

const STRATEGY_CHAT_FIRST_PREFIX = 'strategy-chat-first-';

type Translate = (key: string, options?: Record<string, unknown>) => string;

const STRATEGY_STEP_KEY_BY_TASK_ID: Record<string, string> = {
  'strategy-chat-first-brief': 'brief',
  'strategy-chat-first-build': 'build',
  'strategy-chat-first-validate': 'validate',
  'strategy-chat-first-backtest': 'backtest',
  'strategy-chat-first-ready': 'ready',
};

export function isStrategyChatFirstProgress(steps: TaskProgressStep[]): boolean {
  return steps.some((step) => step.taskId.startsWith(STRATEGY_CHAT_FIRST_PREFIX));
}

export function shouldPlaceThinkingAfterProgress(steps: TaskProgressStep[]): boolean {
  return isStrategyChatFirstProgress(steps);
}

export function splitProgressLabel(label: string): { title: string; detail: string } {
  const fullWidthColon = label.indexOf('：');
  const asciiColon = label.indexOf(':');
  const splitAt =
    fullWidthColon >= 0
      ? fullWidthColon
      : asciiColon >= 0
        ? asciiColon
        : -1;
  if (splitAt < 0) {
    return { title: label.trim(), detail: '' };
  }
  return {
    title: label.slice(0, splitAt).trim(),
    detail: label.slice(splitAt + 1).trim(),
  };
}

export function getStrategyChatFirstProgressMeta(
  steps: TaskProgressStep[],
  t?: Translate,
): { title: string; subtitle: string } {
  const failed = steps.find((step) => step.status === 'failed');
  if (failed) {
    const { title } = splitProgressLabel(failed.label);
    const currentStep = t?.('chat.strategyProgress.currentStep', {
      defaultValue: '当前步骤',
    }) ?? '当前步骤';
    const failedStep = title || currentStep;
    return {
      title: t?.('chat.strategyProgress.failedTitle', {
        defaultValue: '策略创建遇到问题',
      }) ?? '策略创建遇到问题',
      subtitle: t?.('chat.strategyProgress.failedSubtitle', {
        step: failedStep,
        defaultValue: `${title || '当前步骤'}失败`,
      }) ?? `${title || '当前步骤'}失败`,
    };
  }

  const active = steps.find((step) => step.status === 'in_progress');
  if (active) {
    const progress =
      typeof active.progress === 'number' && Number.isFinite(active.progress)
        ? Math.round(active.progress)
        : null;
    return {
      title: t?.('chat.strategyProgress.creatingTitle', {
        defaultValue: '正在创建策略',
      }) ?? '正在创建策略',
      subtitle: progress === null
        ? t?.('chat.strategyProgress.inProgress', { defaultValue: '进行中' }) ?? '进行中'
        : t?.('chat.strategyProgress.inProgressWithPercent', {
          progress,
          defaultValue: `进行中 · ${progress}%`,
        }) ?? `进行中 · ${progress}%`,
    };
  }

  const completed = steps.filter((step) => step.status === 'completed').length;
  return {
    title: t?.('chat.strategyProgress.completedTitle', {
      defaultValue: '策略创建完成',
    }) ?? '策略创建完成',
    subtitle: t?.('chat.strategyProgress.completedSubtitle', {
      count: completed,
      defaultValue: `已完成 · ${completed} 步`,
    }) ?? `已完成 · ${completed} 步`,
  };
}

export function getStrategyChatFirstStepLabel(
  step: TaskProgressStep,
  t?: Translate,
): { title: string; detail: string } {
  const fallback = splitProgressLabel(step.label);
  const key = STRATEGY_STEP_KEY_BY_TASK_ID[step.taskId];
  if (!key || !t) {
    return fallback;
  }

  return {
    title: t(`chat.strategyProgress.steps.${key}.title`, {
      defaultValue: fallback.title,
    }),
    detail: t(`chat.strategyProgress.steps.${key}.detail`, {
      defaultValue: fallback.detail,
    }),
  };
}
