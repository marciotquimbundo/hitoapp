import { useState } from "react";
import type { CoverIdentity } from "../../artwork/components/Artwork";
import FallbackCover from "../../../shared/ui/FallbackCover";
import { useArtworkRetry } from "../../../shared/hooks/useArtworkRetry";

const COVER_RETRY_MS = [1000];

export default function ProviderCover({
  url,
  fallback,
}: {
  url: string;
  fallback: CoverIdentity;
}) {
  const retry = useArtworkRetry(COVER_RETRY_MS, url);
  const [loadedUrl, setLoadedUrl] = useState<string>();
  const loaded = loadedUrl === url;
  return (
    <div
      className="artwork has-image"
      data-loaded={loaded ? "" : undefined}
      aria-hidden="true"
    >
      {!loaded && <FallbackCover kind="track" {...fallback} inline={false} />}
      {!retry.exhausted && !retry.waiting && (
        <img
          key={retry.attempt}
          src={url}
          alt=""
          loading="lazy"
          onLoad={() => setLoadedUrl(url)}
          onError={retry.miss}
        />
      )}
    </div>
  );
}
