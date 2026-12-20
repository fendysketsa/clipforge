#!/usr/bin/env bash
# Ensure the ClipForge containers are running after boot.
#
# Docker's restart manager can give up when its first start attempt races a
# dead containerd shim left by the previous boot (logs show "cleaning up dead
# shim" followed by "ttrpc: closed"). A second attempt succeeds, so this unit
# retries, waits for readiness and only then starts the telegram bot, which
# requires both the backend and the frontend to be healthy.
set -u

CONTAINERS=(fendy-clipper-backend fendy-clipper-frontend fendy-clipper-telegram-bot)

start_with_retry() {
    local name="$1" attempt
    for attempt in 1 2 3 4 5 6; do
        if docker start "$name" >/dev/null 2>&1; then
            return 0
        fi
        sleep 5
    done
    echo "ClipForge boot recovery: gagal memulai ${name}" >&2
    return 1
}

wait_ready() {
    local name="$1" deadline=$((SECONDS + 300)) state
    while (( SECONDS < deadline )); do
        state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$name" 2>/dev/null || true)"
        case "$state" in
            healthy|running) return 0 ;;
        esac
        sleep 5
    done
    echo "ClipForge boot recovery: ${name} belum siap setelah 5 menit" >&2
    return 1
}

start_with_retry "${CONTAINERS[0]}" || exit 1
wait_ready "${CONTAINERS[0]}" || exit 1
start_with_retry "${CONTAINERS[1]}" || exit 1
wait_ready "${CONTAINERS[1]}" || exit 1
start_with_retry "${CONTAINERS[2]}" || exit 1
