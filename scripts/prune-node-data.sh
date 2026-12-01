#!/usr/bin/env bash
# Delete old Hyperliquid node output so the disk does not fill up.
# Usage: prune-node-data.sh [--dry-run]
# Env:   HL_DATA   data root           (default: $HOME/hl/data)
#        KEEP_HOURS  keep files newer than this many hours (default: 6)
# Only touches regular files under the known high-volume output folders, and
# only removes files whose mtime is older than KEEP_HOURS; then empty dirs.
set -euo pipefail

HL_DATA="${HL_DATA:-$HOME/hl/data}"
KEEP_HOURS="${KEEP_HOURS:-6}"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

case "$KEEP_HOURS" in ''|*[!0-9]*) echo "KEEP_HOURS must be an integer" >&2; exit 1 ;; esac
[ -d "$HL_DATA" ] || { echo "no such dir: $HL_DATA" >&2; exit 1; }

DIRS=(node_fills_by_block node_fills_streaming node_fills node_order_statuses
  node_order_statuses_by_block node_raw_book_diffs node_raw_book_diffs_by_block
  node_trades replica_cmds periodic_abci_states visor_child_stderr)
MINUTES=$((KEEP_HOURS * 60))

for d in "${DIRS[@]}"; do
  p="$HL_DATA/$d"
  [ -d "$p" ] || continue
  if [ "$DRY" -eq 1 ]; then
    find "$p" -type f -mmin "+$MINUTES" -print
  else
    find "$p" -type f -mmin "+$MINUTES" -delete
    find "$p" -mindepth 1 -type d -empty -delete
  fi
done
echo "done (keep=${KEEP_HOURS}h dry_run=$DRY)"
