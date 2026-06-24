import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { apiClient } from '@/api/client';

export const DAILY_CHAT_GREETINGS_STORAGE_KEY = 'bitgetagent.chatDailyGreetings.v2';

interface StoredPayload {
  date: string;
  locale: string;
  greetings: string[];
}

function utcToday(): string {
  return new Date().toISOString().slice(0, 10);
}

function readCache(locale: string): string[] | null {
  try {
    const raw = localStorage.getItem(DAILY_CHAT_GREETINGS_STORAGE_KEY);
    if (!raw) return null;
    const o = JSON.parse(raw) as StoredPayload;
    if (o.locale !== locale) return null;
    if (o.date !== utcToday()) return null;
    if (!Array.isArray(o.greetings) || o.greetings.length === 0) return null;
    return o.greetings;
  } catch {
    return null;
  }
}

function writeCache(locale: string, date: string, greetings: string[]) {
  try {
    const payload: StoredPayload = { locale, date, greetings };
    localStorage.setItem(DAILY_CHAT_GREETINGS_STORAGE_KEY, JSON.stringify(payload));
  } catch {
    /* quota / private mode */
  }
}

/** Server + localStorage cache: ten welcome lines for the empty chat hero (refreshed daily, UTC). */
export function useDailyChatGreetings() {
  const { i18n, t } = useTranslation();
  const locale = i18n.resolvedLanguage || i18n.language || 'en-US';
  const fallbackLine = t('chat.greeting');
  const fallbackLines = useMemo(() => [fallbackLine], [fallbackLine]);

  const [lines, setLines] = useState<string[]>(fallbackLines);

  useEffect(() => {
    const cached = readCache(locale);
    if (cached) {
      setLines(cached);
      return;
    }

    setLines(fallbackLines);

    let cancelled = false;
    void (async () => {
      try {
        const res = await apiClient.get<{
          date: string;
          greetings: string[];
        }>('/chat/daily-greetings', { locale }, { timeoutMs: 12_000 });
        if (cancelled) return;
        const g =
          Array.isArray(res.greetings) && res.greetings.length > 0 ? res.greetings : fallbackLines;
        setLines(g);
        writeCache(locale, res.date, g);
      } catch {
        if (!cancelled) {
          setLines(readCache(locale) ?? fallbackLines);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [locale, fallbackLines]);

  return lines;
}
