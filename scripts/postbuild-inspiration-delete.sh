#!/usr/bin/env bash
# Wait for the running deploy to finish, then verify services, remove the two
# failed inspiration projects through the new API, and prune build cache.
set -u
cd /www/wwwroot/clipper/clipforge || exit 1
DEPLOY_LOG=reports/deploy-20270102-inspiration-delete.log
OUT=reports/deploy-20270102-postbuild.log
: > "$OUT"
log() { echo "[$(date '+%F %T')] $*" >> "$OUT"; }

log "waiting for deploy to finish"
while ! grep -q '^EXIT:' "$DEPLOY_LOG" 2>/dev/null; do sleep 30; done
EXIT_LINE=$(grep '^EXIT:' "$DEPLOY_LOG" | tail -1)
log "deploy finished: $EXIT_LINE"
if [ "$EXIT_LINE" != "EXIT:0" ]; then
  log "deploy failed; skipping verification"
  echo "POSTBUILD_FAILED"
  exit 1
fi

log "waiting for backend health"
ok=0
for i in $(seq 1 60); do
  if curl -fsS --max-time 5 http://127.0.0.1:8010/api/health >/dev/null 2>&1; then ok=1; break; fi
  sleep 10
done
log "backend health ok=$ok"
docker ps --format '{{.Names}}\t{{.Status}}' >> "$OUT" 2>&1

front_code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:3000/)
log "frontend http $front_code"

if [ "$ok" = "1" ]; then
  for id in 6133f874afaa49ae9e3f3c1221a61f58 c18480cf13d442238ee194b92faf5dc3; do
    code=$(curl -s -o /tmp/del-body.json -w '%{http_code}' -X DELETE --max-time 30 \
      "http://127.0.0.1:8010/api/inspiration/projects/$id")
    log "DELETE $id -> $code $(cat /tmp/del-body.json 2>/dev/null)"
  done
  log "remaining projects:"
  curl -fsS --max-time 15 http://127.0.0.1:8010/api/inspiration/projects >> "$OUT" 2>&1
  echo >> "$OUT"
fi

log "pruning build data"
docker builder prune -f >> "$OUT" 2>&1
docker buildx prune --all -f >> "$OUT" 2>&1
docker image prune -f >> "$OUT" 2>&1
log "usage after prune"
docker buildx du >> "$OUT" 2>&1
df -h . >> "$OUT" 2>&1
du -sh .build-cache 2>> "$OUT"
log "done"
echo "POSTBUILD_DONE"
