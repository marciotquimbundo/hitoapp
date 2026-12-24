set -euo pipefail
sudo -E env PATH="$PATH" VARIANTS="$VARIANTS" python3 -u measure/playlist_scan.py
sudo chown -R "$(id -u)" results
