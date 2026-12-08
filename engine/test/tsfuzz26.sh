#!/bin/sh
# differential fuzzing Python <-> TypeScript under rule set 2026: games with _plusp.json {"rules": 2026}
set -e
D=$(mktemp -d)
cp -r "$1" $D/g && echo '{"rules": 2026}' > $D/g/_plusp.json
python3 -I "$(dirname $0)/tsfuzz.py" $2 $3 $4 $D/g
