#!/bin/sh
# Wait up to 5 seconds for /dev/input/cpz-merged-kbd to appear before APPLaunch starts.
i=0
while [ "$i" -lt 50 ]; do
    if [ -e /dev/input/cpz-merged-kbd ]; then
        exit 0
    fi
    sleep 0.1
    i=$((i + 1))
done
exit 0
