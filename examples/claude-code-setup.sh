#!/usr/bin/env bash
# Register BlenderAPI Remote Streamable HTTP MCP in Claude Code and verify live connectivity.
# Usage:
#   export BLENDERAPI_API_KEY="bapi_YOUR_KEY"
#   ./examples/claude-code-setup.sh [--scope user|project|local] [--dry-run] [--skip-probe]

set -euo pipefail

ENDPOINT="${BLENDERAPI_MCP_URL:-https://blenderapi.com/mcp}"
SCOPE="user"
DRY_RUN=0
SKIP_PROBE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --scope)
      [ $# -ge 2 ] || { echo "Missing value for --scope" >&2; exit 2; }
      SCOPE="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --skip-probe)
      SKIP_PROBE=1
      shift
      ;;
    -h|--help)
      sed -n '2,6p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

case "$SCOPE" in
  user|project|local) ;;
  *) echo "Invalid --scope '$SCOPE' (expected user, project, or local)." >&2; exit 2 ;;
esac

if [ "$SKIP_PROBE" -eq 0 ]; then
  echo "Probing live MCP endpoint: $ENDPOINT"
  probe_body='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"blenderapi-setup-check","version":"1.0.0"}}}'
  code="$(curl -sS -o /dev/null -w '%{http_code}' \
    -X POST "$ENDPOINT" \
    -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    --data "$probe_body")" || code=000
  case "$code" in
    2??) echo "Live MCP initialize succeeded (HTTP $code)." ;;
    *) echo "Live MCP initialize failed (HTTP $code)." >&2; exit 1 ;;
  esac
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo "[dry-run] Would run:"
  echo "  claude mcp add --transport http --scope $SCOPE blenderapi $ENDPOINT --header \"Authorization: Bearer \$BLENDERAPI_API_KEY\""
  exit 0
fi

if ! command -v claude >/dev/null 2>&1; then
  echo "claude CLI not found in PATH. Install Claude Code first, then re-run this script." >&2
  exit 1
fi

if [ -z "${BLENDERAPI_API_KEY:-}" ]; then
  echo "BLENDERAPI_API_KEY is not set." >&2
  echo "Get a scoped bapi_... key at https://blenderapi.com/mcp, export BLENDERAPI_API_KEY, and re-run." >&2
  exit 1
fi

claude mcp add --transport http --scope "$SCOPE" blenderapi "$ENDPOINT" \
  --header "Authorization: Bearer ${BLENDERAPI_API_KEY}"

echo "Added BlenderAPI MCP server to Claude Code (scope: $SCOPE)."
echo "Next: open Claude Code and ask it to call blenderapi_describe."
