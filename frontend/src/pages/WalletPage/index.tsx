import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Wallet, RefreshCw, Coins } from 'lucide-react';
import { PageShell } from '@/components/layout/PageShell';
import { PageLoader } from '@/components/common/PageLoader';
import { EmptyState } from '@/components/common/EmptyState';
import { Button, Card, CardContent } from '@/components/ui';
import { useToast } from '@/components/ui/Toaster';
import {
  useAccountAssets,
  useBalanceSummary,
  type AssetItem,
} from '@/hooks/useWallet';
import { cn } from '@/lib/utils';

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const ACCOUNT_TABS = [
  { key: 'all', labelKey: 'wallet.tabAll' },
  { key: 'spot', labelKey: 'wallet.tabSpot' },
  { key: 'futures', labelKey: 'wallet.tabFutures' },
] as const;

type AccountTab = (typeof ACCOUNT_TABS)[number]['key'];

function formatUSD(value: string | number | undefined): string {
  const n = typeof value === 'string' ? parseFloat(value) : value;
  if (n === undefined || n === null || Number.isNaN(n)) return '$0.00';
  if (Math.abs(n) >= 1_000_000) return `$${(n / 1_000_000).toFixed(2)}M`;
  if (Math.abs(n) >= 1_000) return `$${(n / 1_000).toFixed(2)}K`;
  return `$${n.toFixed(2)}`;
}

function formatCrypto(value: string | number | undefined): string {
  const n = typeof value === 'string' ? parseFloat(value) : value;
  if (n === undefined || n === null || Number.isNaN(n)) return '0';
  if (n < 0.001 && n > 0) return n.toFixed(8);
  if (n < 1) return n.toFixed(6);
  return n.toLocaleString();
}

// ---------------------------------------------------------------------------
// Asset row
// ---------------------------------------------------------------------------

function AssetRow({ asset }: { asset: AssetItem }) {
  const coin = asset.coin || '—';
  const available = parseFloat(asset.available || '0');
  const frozen = parseFloat(asset.frozen || '0');
  const usdtValue = parseFloat(asset.usdt_value || '0');

  return (
    <div
      className={cn(
        'flex items-center gap-4 rounded-lg px-4 py-3',
        'border border-gray-100 dark:border-gray-800',
        'hover:bg-gray-50 dark:hover:bg-gray-900/50 transition-colors',
      )}
    >
      {/* Coin icon placeholder */}
      <div
        className={cn(
          'flex h-10 w-10 shrink-0 items-center justify-center rounded-full',
          'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300',
          'text-sm font-bold',
        )}
      >
        {coin.slice(0, 2).toUpperCase()}
      </div>

      {/* Name + sub-info */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-gray-900 dark:text-white">
            {coin}
          </span>
          {asset.account_group && (
            <span className="rounded bg-gray-100 px-1.5 py-0.5 text-[10px] text-gray-500 dark:bg-gray-800 dark:text-gray-400">
              {asset.account_group}
            </span>
          )}
        </div>
        <div className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          {frozen > 0 ? (
            <>
              {formatCrypto(available)} available · {formatCrypto(frozen)} frozen
            </>
          ) : (
            <>{formatCrypto(available + frozen)} available</>
          )}
        </div>
      </div>

      {/* USDT value */}
      <div className="text-right">
        <div className="text-sm font-medium text-gray-900 dark:text-white">
          {formatCrypto(available + frozen)}
        </div>
        <div className="text-xs text-gray-500 dark:text-gray-400">
          ≈ {formatUSD(usdtValue)}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function WalletPage() {
  const { t } = useTranslation();
  const { toast } = useToast();
  const [activeTab, setActiveTab] = useState<AccountTab>('all');

  const {
    data: assetsData,
    isFetching: assetsFetching,
    isError: assetsError,
    error: assetsErrorObj,
    refetch: refetchAssets,
  } = useAccountAssets(activeTab);

  const {
    data: balanceData,
    isFetching: balanceFetching,
  } = useBalanceSummary();

  const isLoading = activeTab === 'all' ? balanceFetching : assetsFetching;
  const isUnavailable =
    activeTab !== 'all' && assetsData?.unavailable === true;
  const isError = activeTab === 'all' ? false : (!isUnavailable && assetsError);

  const coins: AssetItem[] =
    activeTab === 'all'
      ? balanceData?.coins ?? []
      : assetsData?.coins ?? [];

  const totalUSDT =
    activeTab === 'all'
      ? balanceData?.total_usdt_value
      : coins
          .reduce((sum, c) => sum + parseFloat(c.usdt_value || '0'), 0)
          .toString();

  const handleRefresh = async () => {
    try {
      await refetchAssets();
      toast({ title: t('wallet.refreshSuccess') });
    } catch {
      toast({ title: t('wallet.refreshError'), variant: 'error' });
    }
  };

  return (
    <PageShell
      title={t('wallet.title')}
      description={t('wallet.description')}
      actions={
        <Button variant="outline" size="sm" onClick={handleRefresh}>
          <RefreshCw className="mr-1 h-4 w-4" />
          {t('wallet.refresh')}
        </Button>
      }
    >
      {/* ── Account type tabs ── */}
      <div className="mb-6 flex gap-1 rounded-lg bg-gray-100 p-1 dark:bg-gray-800">
        {ACCOUNT_TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={cn(
              'flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
              activeTab === tab.key
                ? 'bg-white text-gray-900 shadow-sm dark:bg-gray-700 dark:text-white'
                : 'text-gray-600 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white',
            )}
          >
            {t(tab.labelKey)}
          </button>
        ))}
      </div>

      {/* ── Total USDT value ── */}
      {totalUSDT && (
        <div className="mb-4 flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
          <Coins className="h-4 w-4" />
          <span>{t('wallet.totalValue')}:</span>
          <span className="font-semibold text-gray-900 dark:text-white">
            {formatUSD(totalUSDT)}
          </span>
        </div>
      )}

      {/* ── Content ── */}
      {isLoading ? (
        <PageLoader message={t('wallet.loadingAssets')} />
      ) : isUnavailable ? (
        <EmptyState
          icon={<Wallet className="h-12 w-12" />}
          title={t('wallet.unavailable')}
          description={t('wallet.unavailableHint')}
        />
      ) : isError ? (
        <EmptyState
          icon={<Wallet className="h-12 w-12" />}
          title={t('wallet.loadError')}
          description={
            assetsErrorObj instanceof Error
              ? assetsErrorObj.message
              : t('wallet.loadErrorHint')
          }
          action={{ label: t('wallet.retry'), onClick: handleRefresh }}
        />
      ) : coins.length === 0 ? (
        <EmptyState
          icon={<Wallet className="h-12 w-12" />}
          title={t('wallet.empty')}
          description={t('wallet.emptyHint')}
        />
      ) : (
        <Card>
          <CardContent className="divide-y divide-gray-100 dark:divide-gray-800 p-2">
            {coins.map((asset, idx) => (
              <AssetRow key={`${asset.coin}-${asset.account_group ?? idx}`} asset={asset} />
            ))}
          </CardContent>
        </Card>
      )}
    </PageShell>
  );
}
