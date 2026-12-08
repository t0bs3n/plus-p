#!/bin/sh
# Tests of the PHP backend (php -S on the built upload folder dist/allinkl; PHP 8.1+ and Node 22 needed).
# Builds first, because the tests run the real upload folder. The UI smoke test needs Playwright,
# apache.ts needs apache2 with mod_php (skipped otherwise).
cd "$(dirname "$0")/../.." || exit 1
sh web/build.sh >/dev/null || exit 1
rc=0
for t in e2e security concurrency automatic flows mail apache ui_smoke; do
  echo "== $t"; node php/test/$t.ts || rc=1
done
exit $rc
