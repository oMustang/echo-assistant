#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$(dirname "$0")"
./scripts/start
read -r -p 'Press Return to close this window.'
