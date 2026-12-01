#!/usr/bin/env bash
# Set up a Hyperliquid mainnet non-validator node (hl-visor) as an unprivileged user.
# Usage: setup-node.sh [PEER_IP]
#   PEER_IP  optional public peer to pin (see README, "Peers"). Omit to use the default gossip set.
# Run as a normal user (not root). The only sudo-free assumptions: ~/hl is writable and
# the machine's firewall / security group already allows inbound TCP 4001-4010 (see README).
set -euo pipefail

if [ "$(id -u)" -eq 0 ]; then
  echo "Run as a normal user, not root." >&2
  exit 1
fi

HL_HOME="${HL_HOME:-$HOME/hl}"
PEER_IP="${1:-}"
BIN_URL="https://binaries.hyperliquid.xyz/Mainnet/hl-visor"

mkdir -p "$HL_HOME/data"
cd "$HL_HOME"

echo "Downloading hl-visor ..."
curl -fsSL "$BIN_URL" -o hl-visor.tmp
chmod +x hl-visor.tmp
mv hl-visor.tmp hl-visor

echo '{"chain": "Mainnet"}' > "$HOME/visor.json"

if [ -n "$PEER_IP" ]; then
  # Basic sanity check: dotted IPv4 only, so a typo cannot inject JSON.
  if ! [[ "$PEER_IP" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
    echo "PEER_IP must be an IPv4 address" >&2
    exit 1
  fi
  printf '{"root_node_ips": [{"Ip": "%s"}], "try_new_peers": false, "chain": "Mainnet"}\n' \
    "$PEER_IP" > "$HL_HOME/override_gossip_config.json"
  echo "Pinned peer written to $HL_HOME/override_gossip_config.json"
fi

cat <<MSG

Installed to $HL_HOME. Start the node (see README for the two modes):

  cd $HL_HOME
  # batched default:
  ./hl-visor run-non-validator --write-trades --write-fills --write-order-statuses --write-raw-book-diffs --replica-cmds-style actions-and-responses --batch-by-block
  # streaming:
  ./hl-visor run-non-validator --write-trades --write-fills --write-order-statuses --write-raw-book-diffs --replica-cmds-style actions-and-responses \\
      --stream-with-block-info --disable-output-file-buffering

Keep it alive with tmux/screen or a systemd user service.
MSG
