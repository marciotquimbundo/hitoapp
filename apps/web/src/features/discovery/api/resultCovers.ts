import type { Schema } from "../../../shared/schema";

export type ResultCover = (recording: string) => string;

export function resultCovers(
  installation: Schema<"PluginInstallation">,
): ResultCover | undefined {
  if (!installation.manifest.capabilities.includes("artwork")) return undefined;
  const base = `/api/v1/plugins/${encodeURIComponent(installation.id)}/recording-artwork?revision=${installation.revision}`;
  return (recording) => `${base}&recording=${encodeURIComponent(recording)}`;
}
