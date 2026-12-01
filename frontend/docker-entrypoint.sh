#!/bin/sh
set -eu
cd "$(dirname "$0")"
node scripts/deployment-health.cjs prepare
exec "$@"
