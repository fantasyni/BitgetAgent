import { describe, expect, it } from 'vitest';
import { shouldFollowStreamingScroll } from './chatScroll';

describe('shouldFollowStreamingScroll', () => {
  it('follows streaming output only while the user is near the bottom', () => {
    expect(shouldFollowStreamingScroll(true, true)).toBe(true);
    expect(shouldFollowStreamingScroll(true, false)).toBe(false);
  });

  it('does not scroll when the stream is idle', () => {
    expect(shouldFollowStreamingScroll(false, true)).toBe(false);
    expect(shouldFollowStreamingScroll(false, false)).toBe(false);
  });
});
