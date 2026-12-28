import type { Player } from "./model";

export function upcomingBelow(
  player: Pick<Player, "queueSnapshot" | "subscribe">,
  limit: number,
  signal: AbortSignal,
  allowed: () => boolean = () => true,
) {
  return new Promise<void>((resolve, reject) => {
    const wanted = () => {
      const queue = player.queueSnapshot();
      return (
        allowed() &&
        (queue.currentIndex === null ||
          queue.total - 1 - queue.currentIndex < limit)
      );
    };
    if (signal.aborted) return reject(signal.reason);
    if (wanted()) return resolve();
    const stop = () => {
      unsubscribe();
      signal.removeEventListener("abort", abort);
    };
    const abort = () => {
      stop();
      reject(signal.reason);
    };
    const unsubscribe = player.subscribe(() => {
      if (!wanted()) return;
      stop();
      resolve();
    });
    signal.addEventListener("abort", abort, { once: true });
  });
}
