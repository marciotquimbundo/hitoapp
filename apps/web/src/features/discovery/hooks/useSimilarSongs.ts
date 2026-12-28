import { readAccountSwitch } from "../../../shared/hooks/useAccountSwitch";
import type { QueueSupply, Track } from "../../playback/model";
import { similarSupply, type SimilarPlayer } from "../model/similarSongs";

export const SIMILAR_SONGS = "similar-songs";

export type SimilarSongs = (track: Track) => QueueSupply | undefined;

export function useSimilarSongs(
  account: string,
  player: SimilarPlayer,
): SimilarSongs {
  const enabled = () => readAccountSwitch(SIMILAR_SONGS, account);
  return (track) =>
    enabled() ? similarSupply(account, track, player, enabled) : undefined;
}
