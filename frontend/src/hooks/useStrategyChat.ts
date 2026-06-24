import { useMutation } from '@tanstack/react-query';
import { apiClient } from '@/api/client';
import { queryClient } from '@/lib/queryClient';

export interface StrategyChatSessionResponse {
  strategy_id: string;
  chat_session_id: string;
  created: boolean;
}

export interface StrategyCodeProposalResponse {
  id: string;
  strategy_id: string;
  chat_session_id: string | null;
  title: string | null;
  summary: string | null;
  proposed_code: string;
  status: string;
}

export interface StrategyCodeProposalApplyResponse {
  strategy: {
    id: string;
    title: string;
    description: string | null;
    strategy_code: string | null;
    updated_at: string;
  };
  proposal: StrategyCodeProposalResponse;
}

export function useOpenStrategyChat() {
  return useMutation({
    mutationFn: (strategyId: string) =>
      apiClient.post<StrategyChatSessionResponse>(`/strategies/${strategyId}/chat-session`),
  });
}

export function useApplyStrategyCodeProposal() {
  return useMutation({
    mutationFn: ({
      strategyId,
      proposalId,
    }: {
      strategyId: string;
      proposalId: string;
    }) =>
      apiClient.post<StrategyCodeProposalApplyResponse>(
        `/strategies/${strategyId}/code-proposals/${proposalId}/apply`,
      ),
    onSuccess: (_data, vars) => {
      void queryClient.invalidateQueries({ queryKey: ['strategies'] });
      void queryClient.invalidateQueries({ queryKey: ['strategies', vars.strategyId] });
    },
  });
}
