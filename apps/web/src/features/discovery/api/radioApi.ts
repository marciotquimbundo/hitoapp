import type { Schema } from "../../../shared/schema";
import { requestJson } from "../../../shared/http";

export const radioApi = {
  start(
    account: string,
    group: string,
    signal: AbortSignal,
  ): Promise<Schema<"ArtistRadio">> {
    return requestJson<Schema<"ArtistRadio">>(
      `/artist-identity-groups/${encodeURIComponent(group)}/radio`,
      { action: "artist_radio.start", method: "POST", account, signal },
    );
  },
  similar(
    account: string,
    recording: string,
    heard: string[],
    signal: AbortSignal,
  ): Promise<Schema<"RecordingRadio">> {
    return requestJson<Schema<"RecordingRadio">>(
      `/recordings/${encodeURIComponent(recording)}/radio`,
      {
        action: "recording_radio.start",
        method: "POST",
        account,
        body: { heard } satisfies Schema<"StartRecordingRadio">,
        signal,
      },
    );
  },
};
