set -euo pipefail
p=18080; for v in $VARIANTS; do start $v $p; echo "== $v"; for a in app.js app.css; do curl -s -o /dev/null -H 'Accept-Encoding: gzip, br' -D- localhost:$p/assets/$a | grep -iE 'HTTP/|content-(length|encoding)|cache-control'; done; p=$((p+1)); done
