#!/bin/bash
set -u
scenario=$1 repeats=$2
udid=$(xcrun simctl list devices available -j | python3 -c "import json,sys; d=json.load(sys.stdin)['devices']; print([x['udid'] for k,v in sorted(d.items()) if 'iOS' in k for x in v if x['name'].startswith('iPhone')][-1])")
xcrun simctl boot "$udid"; xcrun simctl bootstatus "$udid" -b >/dev/null
python3 server.py > "server-$scenario.log" 2>&1 & server=$!
sleep 2
for i in $(seq "$repeats"); do for ref in base head; do
  xcrun simctl install "$udid" "apps/$ref/Hito.app"
  out=$(SIMCTL_CHILD_HITO_LAB=$scenario xcrun simctl launch --console-pty "$udid" "$(plutil -extract CFBundleIdentifier raw "apps/$ref/Hito.app/Info.plist")" 2>&1 | grep -a "LAB " | tr -d '\r')
  echo "$ref $i ${out:-no answer}" | tee -a "result-$scenario.txt"
done; done
kill $server
