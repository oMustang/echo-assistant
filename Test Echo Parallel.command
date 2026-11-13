#!/bin/bash
cd "$(dirname "$0")"
./scripts/test-echo --prepare --search-provider parallel
result=$?
if [ "$result" -ne 0 ]; then
  echo 'Read the setup message above. Press Return to close.'
  read -r
fi
exit "$result"
