import { describe, expect, it } from 'vitest';
import { DAILY_CHAT_GREETINGS_STORAGE_KEY } from '@/hooks/useDailyChatGreetings';

describe('daily chat greetings cache', () => {
  it('uses the v2 storage key so old v1 greetings are ignored', () => {
    expect(DAILY_CHAT_GREETINGS_STORAGE_KEY).toBe('bitgetagent.chatDailyGreetings.v2');
  });
});
