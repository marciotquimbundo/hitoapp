import type { Schema } from "../../../shared/schema";
import { HttpError } from "../../../shared/http";
import { log } from "../../../shared/log";
import { pluginsApi } from "../../plugins/api/pluginsApi";
import type { Player, QueueSupply, Track } from "../../playback/model";
import { pause, QueueStop } from "../../playback/QueueFeed";
import { upcomingBelow } from "../../playback/upcomingBelow";
import { radioApi } from "../api/radioApi";

const LOOKAHEAD = 3;
const MAX_FAILURES_IN_A_ROW = 3;
const REMEMBERED = 400;
const BUSY_WAIT_MS = 3000;
const MAX_BUSY_WAITS = 10;
const SERVICES_FAILING =
  "Your services are not answering right now. Hito stopped adding similar songs.";

export type SimilarPlayer = Pick<
  Player,
  "queueSnapshot" | "snapshot" | "subscribe"
>;

export function similarSupply(
  account: string,
  seed: Track,
  player: SimilarPlayer,
  enabled: () => boolean,
): QueueSupply {
  let heard: string[] = [seed.id];
  let services: Schema<"ServiceRadioTrack">[] = [];
  let started = false;
  let finished = false;

  const finish = (): Track[] => {
    finished = true;
    return [];
  };
  const keep = (tracks: Track[]) => {
    heard = [...heard, ...tracks.map((track) => track.id)].slice(-REMEMBERED);
    return tracks;
  };

  async function fromServices(signal: AbortSignal): Promise<Track[]> {
    let busy = 0;
    for (let failures = 0; services.length > 0; ) {
      const [next, ...rest] = services;
      try {
        const recording = await pluginsApi.adopt(
          account,
          next.installation_id,
          {
            installation_revision: next.installation_revision,
            provider_recording_id: next.provider_recording_id,
          },
          signal,
        );
        services = rest;
        failures = 0;
        if (recording.available && !heard.includes(recording.id))
          return keep([recording]);
      } catch (error) {
        if (signal.aborted) throw error;
        if (
          error instanceof HttpError &&
          error.code === "provider_busy" &&
          busy < MAX_BUSY_WAITS
        ) {
          busy++;
          await pause(BUSY_WAIT_MS, signal);
          continue;
        }
        services = rest;
        failures++;
        log.debug("similar_songs.service_track_failed", { count: failures });
        if (failures >= MAX_FAILURES_IN_A_ROW)
          throw new QueueStop(SERVICES_FAILING);
      }
    }
    return [];
  }

  return {
    endless: true,
    remaining: () => (finished ? 0 : 1),
    async next(signal) {
      await upcomingBelow(
        player,
        LOOKAHEAD,
        signal,
        () => !started || player.snapshot().repeat === "off",
      );
      if (!enabled()) return finish();
      const saved = await fromServices(signal);
      if (saved.length) return saved;
      const radio = await radioApi.similar(account, seed.id, heard, signal);
      started = true;
      services = radio.service_tracks;
      log.debug("similar_songs.loaded", {
        count: radio.tracks.length + services.length,
      });
      if (radio.tracks.length) return keep(radio.tracks);
      const found = await fromServices(signal);
      return found.length ? found : finish();
    },
  };
}
