#!/bin/sh
# Run all server tests (the UI smoke test needs web/plusp_full.html from web/build.sh and Playwright)
cd "$(dirname "$0")/../.." || exit 1
rc=0
for t in e2e security automatic restart ui_smoke ui_guided; do
  echo "== $t"; node server/test/$t.ts || rc=1
done
exit $rc
