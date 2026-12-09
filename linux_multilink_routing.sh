#!/usr/bin/env bash
# Gives every connected interface its own routing table so traffic that Ezy Internet
# binds to an interface's IP really leaves through that interface (source routing).
# Run once with sudo after connecting your networks; re-run when they change.
set -e
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
table=100
ip -4 route show default | while read -r _ _ gw _ dev rest; do
  ip4=$(ip -4 -o addr show dev "$dev" | awk '{print $4}' | cut -d/ -f1 | head -n1)
  [ -z "$ip4" ] && continue
  net=$(ip -4 route show dev "$dev" scope link | awk '{print $1}' | head -n1)
  ip route replace default via "$gw" dev "$dev" table $table
  [ -n "$net" ] && ip route replace "$net" dev "$dev" src "$ip4" table $table
  ip rule del from "$ip4" table $table 2>/dev/null || true
  ip rule add from "$ip4" table $table priority $table
  echo "$dev  $ip4  via $gw  -> table $table"
  table=$((table+1))
done
ip route flush cache
echo "Multi-link routing ready."
