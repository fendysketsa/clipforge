#!/bin/sh

# Chromium can probe secure DNS providers even when all web requests use the proxy.
# Keep the launcher's other disabled features when adding the local-only policy.
disabled_features=AsyncDns,DnsOverHttpsUpgrade,UseDnsHttpsSvcbAlpn
for argument do
  case "$argument" in
    --disable-features=*) disabled_features="$disabled_features,${argument#*=}" ;;
  esac
done

exec "$CLIPFORGE_LOCAL_CHROME" "$@" \
  --disable-background-networking --disable-component-update --disable-sync \
  --disable-quic --disable-domain-reliability --safebrowsing-disable-auto-update \
  --disable-breakpad --disable-crash-reporter --no-first-run \
  "--disable-features=$disabled_features" \
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1, EXCLUDE [::1]' \
  '--proxy-server=http://127.0.0.1:1' '--proxy-bypass-list=localhost;127.0.0.1;[::1]'
