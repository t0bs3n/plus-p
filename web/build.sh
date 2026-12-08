#!/bin/sh
# Build the single-file web prototype: assets -> bundle -> plusp.html (artifact body) and plusp_full.html (standalone),
# and the upload folder for PHP webspace (all-inkl): ../dist/allinkl (see ../php/PHP.md, ../php/INSTALL.md)
set -e
cd "$(dirname "$0")"
python3 -I mkassets.py
[ -f ../decoded/H.txt ] && python3 -I mkhelp.py   # help.ts is committed; regenerate only with the decoded help of the original
npx --yes esbuild@0.23.1 ui.ts --bundle --format=iife --minify --target=es2020 --outfile=app.js --log-level=warning --define:__SOLO_ONLY__=false
npx --yes esbuild@0.23.1 ui.ts --bundle --format=iife --minify --target=es2020 --outfile=app_solo.js --log-level=warning --define:__SOLO_ONLY__=true
python3 - <<'PY'
s = open('shell.html').read(); a = open('app.js').read().replace('</script', '<\\/script')
solo = open('app_solo.js').read().replace('</script', '<\\/script')
open('plusp.html', 'w').write(s.replace('/*APP*/', solo))   # artifact body: solo only (no server reachable)
head = '<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
full = head + '</head><body>' + s.replace('/*APP*/', a) + '</body></html>'
open('plusp_full.html', 'w').write(full)
# PHP webspace: the same app, told that api.php next to it is the backend
import os, shutil
D = '../dist/allinkl'
shutil.rmtree(D, ignore_errors=True); os.makedirs(D + '/data')
open(D + '/index.html', 'w').write(head + '<script>window.PLUSP_BACKEND="php"</script></head><body>' + s.replace('/*APP*/', a) + '</body></html>')
for f in ['api.php', 'lib.php', 'config.sample.php', 'INSTALL.md']: shutil.copy('../php/' + f, D + '/' + f)
shutil.copy('../php/htaccess.root', D + '/.htaccess'); shutil.copy('../php/htaccess.data', D + '/data/.htaccess')
open(D + '/data/index.html', 'w').write('')
PY
ls -la plusp.html ../dist/allinkl
