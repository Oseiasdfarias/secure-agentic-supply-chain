#!/usr/bin/env bash
# Containers on the private network have no route out, but packets to the HOST's own addresses still arrive:
# any host service listening on 0.0.0.0 (another project's port, a desktop daemon) is reachable from them.
# This drops new connections from the private bridge to the host, keeping replies (published ports work).
# usage: sudo scripts/host-firewall.sh [--remove]      (idempotent; not persistent across reboots)
set -euo pipefail
IF=sasc-private
rules=(
  "INPUT -i $IF -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT"
  "INPUT -i $IF -j DROP"
)
for cmd in iptables ip6tables; do
  if [[ ${1:-} == --remove ]]; then
    for r in "${rules[@]}"; do while $cmd -C $r 2>/dev/null; do $cmd -D $r; done; done
  else
    $cmd -C ${rules[1]} 2>/dev/null || $cmd -I ${rules[1]}
    $cmd -C ${rules[0]} 2>/dev/null || $cmd -I ${rules[0]}  # inserted last, so it sits above the DROP
  fi
done
echo "host firewall for $IF: ${1:-applied}"
