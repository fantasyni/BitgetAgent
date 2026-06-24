import { useQuery } from '@tanstack/react-query';
import { apiClient } from '@/api/client';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface AssetItem {
  coin: string;
  available: string;
  frozen: string;
  usdt_value: string;
  account_group?: string;
}

export interface AccountAssetsResponse {
  ok: boolean;
  endpoint?: string;
  requestTime?: string;
  data?: unknown;
  unavailable?: boolean;
  // Normalised (via /wallet/balance)
  coins?: AssetItem[];
  total_usdt_value?: string;
  count?: number;
  errors?: string[] | null;
}

// ---------------------------------------------------------------------------
// Hooks
// ---------------------------------------------------------------------------

/**
 * Fetch account assets for a given account type.
 * Mirrors bitget-core ``get_account_assets`` parameters.
 */
export function useAccountAssets(
  accountType: string = 'all',
  coin?: string,
) {
  return useQuery<AccountAssetsResponse>({
    queryKey: ['wallet', 'assets', accountType, coin],
    queryFn: async () => {
      const params = new URLSearchParams();
      params.set('account_type', accountType);
      if (coin) params.set('coin', coin);
      return apiClient.get<AccountAssetsResponse>(
        `/wallet/assets?${params.toString()}`,
      );
    },
    staleTime: 10_000,
    refetchOnWindowFocus: false,
  });
}

/**
 * Fetch aggregated balance summary across all account types.
 */
export function useBalanceSummary() {
  return useQuery<AccountAssetsResponse>({
    queryKey: ['wallet', 'balance'],
    queryFn: () => apiClient.get<AccountAssetsResponse>('/wallet/balance'),
    staleTime: 10_000,
    refetchOnWindowFocus: false,
  });
}
