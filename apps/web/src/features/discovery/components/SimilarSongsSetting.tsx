import Switch from "../../../shared/ui/Switch";
import { useAccountSwitch } from "../../../shared/hooks/useAccountSwitch";
import { SIMILAR_SONGS } from "../hooks/useSimilarSongs";

export default function SimilarSongsSetting({ account }: { account: string }) {
  const [enabled, setEnabled] = useAccountSwitch(SIMILAR_SONGS, account);
  return (
    <Switch
      id="similar-songs"
      label="Keep playing similar songs"
      hint="After a song you play from Search, Hito plays random songs of the same genre, similar artists and the same artist."
      checked={enabled}
      onChange={setEnabled}
    />
  );
}
