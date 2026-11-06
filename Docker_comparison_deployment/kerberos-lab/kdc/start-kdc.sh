#!/usr/bin/env bash
set -euo pipefail

if [ ! -f /var/lib/krb5kdc/principal ]; then
  echo >&2 "Base Kerberos absente. Executer: docker compose run --rm kdc kdb5_util create -s"
  exit 1
fi

krb5kdc -n &
kdc_pid=$!
kadmind -nofork &
admin_pid=$!
trap 'kill "$kdc_pid" "$admin_pid" 2>/dev/null || true' EXIT INT TERM
wait -n "$kdc_pid" "$admin_pid"
