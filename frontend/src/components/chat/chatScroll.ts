export function shouldFollowStreamingScroll(
  isStreaming: boolean,
  isNearBottom: boolean,
): boolean {
  return isStreaming && isNearBottom;
}
