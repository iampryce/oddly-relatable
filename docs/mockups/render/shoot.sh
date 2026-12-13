#!/bin/sh
# Screenshots /work/html/*.html into /shots with headless Chrome (zenika/alpine-chrome:124, run with --network none).
set -e
while read -r name w h; do
  [ -n "$name" ] || continue
  chromium-browser --headless --no-sandbox --disable-gpu --hide-scrollbars --force-device-scale-factor=1 \
    --window-size="$w,$h" --screenshot="/shots/$name.png" "file:///work/html/$name.html" >/dev/null 2>&1
  echo "shot $name ${w}x${h}"
done < /work/html/sizes.txt
