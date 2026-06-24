import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import { Menu } from 'lucide-react';
import type { ReactNode } from 'react';
import { LogoStageMobile } from '@/components/brand/LogoStage';

interface WorkPanelProps {
  className?: string;
  isMobile?: boolean;
  onMobileMenuOpen?: () => void;
  /** Nested route outlet (pass `<Outlet />` from the layout route). */
  children: ReactNode;
}

const WorkPanel = ({ className, isMobile = false, onMobileMenuOpen, children }: WorkPanelProps) => {
  const { t } = useTranslation();
  const location = useLocation();
  const isHome = location.pathname === '/home' || location.pathname === '/';
  /** IDE-like pages: scroll inside panels (e.g. code, flow canvas) instead of the WorkPanel shell. */
  const isWorkflowFlowEditor =
    location.pathname === '/workflows/new' ||
    (location.pathname.startsWith('/workflows/') && !location.pathname.endsWith('/executions'));
  const isOutletScrollOwner =
    isHome ||
    location.pathname === '/coding-projects' ||
    location.pathname.startsWith('/coding-projects/') ||
    isWorkflowFlowEditor;
  return (
    <main
      className={cn(
        'relative flex-1 flex flex-col min-h-0 min-w-0 overflow-hidden',
        'bg-background',
        className
      )}
    >
      {/* Mobile header bar */}
      {isMobile && (
        <div className="flex items-center gap-3 h-14 px-4 border-b border-border flex-shrink-0">
          <button
            type="button"
            onClick={onMobileMenuOpen}
            className="p-1.5 rounded-lg text-muted-foreground hover:bg-surface-sunken transition-colors"
            aria-label={t('nav.openMobileMenu')}
          >
            <Menu className="w-5 h-5" />
          </button>
          <LogoStageMobile />
        </div>
      )}
      {/*
        Single scroll container for every non-home page.
        - `overflow-y-auto` on THIS element (not on <main>) gives us exactly one
          vertical scrollbar that respects the shell layout — no more "page can't
          scroll when content overflows" bugs.
        - `overscroll-contain` prevents scroll chaining into the AppShell, which
          kept producing rubber-band bounce on iOS Safari.
        - Home still uses `overflow-hidden` so the ChatView owns its own scroll.
      */}
      <div
        className={cn(
          'min-h-0 flex-1',
          isOutletScrollOwner
            ? /* flex flex-col is load-bearing: the inner ChatView relies on
                 `flex-1 + min-h-0` to propagate a bounded height down to its
                 scroll container. Without flex here, the inner div becomes a
                 plain block, `flex-1` no-ops, ChatView grows to content height,
                 and the surrounding `overflow-hidden` silently clips instead of
                 letting `.chat-messages-scroll` overflow — manifesting as
                 "the chat messages won't scroll with my mouse". */
              'flex flex-col overflow-hidden'
            : /* Reserve gutter when scrollbars toggle (e.g. PetSpace tabs) so layout does not shift sideways. */
              'overflow-x-hidden overflow-y-auto overscroll-contain [scrollbar-gutter:stable]'
        )}
      >
        <div
          className={cn(
            /* flex-1 + min-h-0: percentage h-full here often fails inside nested flex; this keeps the main/chat column scroll chain valid */
            isOutletScrollOwner
              ? isHome
                ? 'flex min-h-0 min-w-0 flex-1 flex-col'
                : isWorkflowFlowEditor
                  ? /* Flow editor: full-bleed like an IDE canvas; background matches WorkPanel. */
                    'flex min-h-0 min-w-0 flex-1 flex-col'
                  : /* Same bounded-height chain as home; padding matches standard pages. */
                    'flex min-h-0 min-w-0 flex-1 flex-col p-6 sm:p-8'
              : /* p-8 (32px) + responsive; flex + min-h-full so PageShell flex-1 fills the scrollport. */
                'flex min-h-0 min-h-full flex-col p-6 sm:p-8'
          )}
        >
          {/*
            Do not use key={location.pathname} here: it forced a full remount of <Outlet /> on every
            navigation, re-triggering React.lazy Suspense fallbacks and could leave the UI
            stuck if remount timing interacted badly with code-split chunks.
            <Outlet /> already swaps route elements when the URL changes.
          */}
          {children}
        </div>
      </div>

    </main>
  );
};

export { WorkPanel };
