#!/usr/bin/env bash
# Hardened multipart .blend uploader for BlenderAPI (files > 50 MiB up to 5 GiB).
# Keeps BLENDERAPI_API_KEY out of process arguments via a 0600 header file in a 0700 temp dir,
# enforces strict HTTP 2xx checks (no redirects), verifies every part ETag, and aborts on failure.
#
# Usage:
#   export BLENDERAPI_API_KEY="<your-blenderapi-key>"
#   ./examples/multipart_upload.sh <project_id> <path/to/scene.blend>

set -euo pipefail

if [ $# -ne 2 ]; then
  echo "Usage: BLENDERAPI_API_KEY=<your-blenderapi-key> $0 <project_id> <scene.blend>" >&2
  exit 2
fi

PROJECT_ID="$1"
SCENE_FILE="$2"
API_BASE="${BLENDERAPI_API_BASE:-https://blenderapi.com/v1}"

case "$PROJECT_ID" in
  '' | *[!A-Za-z0-9_-]*) echo "Invalid project_id: $PROJECT_ID" >&2; exit 2 ;;
esac

[ -f "$SCENE_FILE" ] || { echo "File not found: $SCENE_FILE" >&2; exit 1; }
[ -n "${BLENDERAPI_API_KEY:-}" ] || { echo "Set BLENDERAPI_API_KEY first." >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "curl is required." >&2; exit 1; }
command -v jq >/dev/null 2>&1 || { echo "jq is required." >&2; exit 1; }

if command -v shasum >/dev/null 2>&1; then
  SHA256="$(shasum -a 256 "$SCENE_FILE" | awk '{print $1}')"
elif command -v sha256sum >/dev/null 2>&1; then
  SHA256="$(sha256sum "$SCENE_FILE" | awk '{print $1}')"
else
  echo "shasum or sha256sum is required." >&2
  exit 1
fi

TOTAL_BYTES="$(wc -c < "$SCENE_FILE" | tr -d '[:space:]')"
FILENAME="$(basename "$SCENE_FILE")"

if [ "$TOTAL_BYTES" -gt 5368709120 ]; then
  echo "File exceeds 5 GiB limit ($TOTAL_BYTES bytes)." >&2
  exit 1
fi

(
umask 077
work_dir="$(mktemp -d)" || exit 1
chmod 700 "$work_dir"
UPLOAD_ID=""
INIT_URL="$API_BASE/projects/$PROJECT_ID/uploads/multipart"
AUTH="@$work_dir/auth.hdr"

cleanup_abort() {
  if [ -n "$UPLOAD_ID" ] && [ -f "$work_dir/auth.hdr" ]; then
    curl -sS -o /dev/null -X DELETE -H "$AUTH" "$INIT_URL/$UPLOAD_ID" || true
  fi
  rm -rf "$work_dir"
}
# Always delete temp dir (including auth.hdr) on ANY exit: normal, set -e error, or signal
trap 'cleanup_abort' EXIT
trap 'exit 1' HUP INT TERM

# printf is a shell builtin so BLENDERAPI_API_KEY stays out of process arguments.
printf 'Authorization: Bearer %s\n' "$BLENDERAPI_API_KEY" > "$work_dir/auth.hdr"
chmod 600 "$work_dir/auth.hdr"

# Request 16 MiB chunks explicitly so Worker proxy uploads work up to the full 5 GiB limit (proxy max = 16 MiB).
jq -n --arg fn "$FILENAME" --arg sha "$SHA256" --argjson bytes "$TOTAL_BYTES" --argjson part_size 16777216 \
  '{filename: $fn, sha256: $sha, total_bytes: $bytes, part_size_bytes: $part_size}' > "$work_dir/init.json"

code="$(curl -sS -X POST -H "$AUTH" -H "Content-Type: application/json" \
  --data-binary "@$work_dir/init.json" -o "$work_dir/init.out" \
  -w '%{http_code}' "$INIT_URL")" || code=000
case "$code" in
  2??) ;;
  *) echo "Multipart init failed (HTTP $code): $(cat "$work_dir/init.out")" >&2
     rm -rf "$work_dir"
     exit 1 ;;
esac

if [ "$(jq -r '.already_uploaded // false' "$work_dir/init.out")" = "true" ]; then
  echo "Scene already uploaded: input_manifest_hash=sha256:$SHA256"
  cat "$work_dir/init.out"
  rm -rf "$work_dir"
  exit 0
fi

UPLOAD_ID="$(jq -r '.upload_id // empty' "$work_dir/init.out")"
PART_SIZE_BYTES="$(jq -r '.part_size_bytes // empty' "$work_dir/init.out")"
if [ -z "$UPLOAD_ID" ] || [ -z "$PART_SIZE_BYTES" ]; then
  echo "Multipart init missing upload_id or part_size_bytes." >&2
  rm -rf "$work_dir"
  exit 1
fi

BASE="$INIT_URL/$UPLOAD_ID"
mkdir -p "$work_dir/chunks" "$work_dir/responses"
split -b "$PART_SIZE_BYTES" -a 4 "$SCENE_FILE" "$work_dir/chunks/part_"

ok=1
n=1
for f in "$work_dir"/chunks/part_*; do
  resp="$work_dir/responses/part_$n.json"
  code="$(curl -sS -X PUT -H "$AUTH" --data-binary "@$f" -o "$resp" \
    -w '%{http_code}' "$BASE/parts/$n")" || code=000
  case "$code" in
    2??) ;;
    *) echo "Part $n upload failed (HTTP $code)." >&2; ok=0; break ;;
  esac
  if [ -z "$(jq -r '.etag // empty' "$resp")" ]; then
    echo "Part $n response missing etag." >&2
    ok=0
    break
  fi
  n=$((n + 1))
done

if [ "$ok" -eq 1 ]; then
  i=1
  while [ "$i" -lt "$n" ]; do
    cat "$work_dir/responses/part_$i.json"
    i=$((i + 1))
  done |
    jq -s --arg sha "$SHA256" \
      '{sha256: $sha, parts: [to_entries[] | {part_number: (.key + 1), etag: .value.etag}]}' \
      > "$work_dir/complete.json" || ok=0
fi

if [ "$ok" -eq 1 ]; then
  complete_code="$(curl -sS -X POST -H "$AUTH" -H "Content-Type: application/json" \
    --data-binary "@$work_dir/complete.json" -o "$work_dir/complete.out" \
    -w '%{http_code}' "$BASE/complete")" || complete_code=000
  case "$complete_code" in
    2??) ;;
    *) echo "Multipart complete failed (HTTP $complete_code): $(cat "$work_dir/complete.out")" >&2; ok=0 ;;
  esac
fi

if [ "$ok" -ne 1 ]; then
  echo "Multipart upload aborted cleanly." >&2
  exit 1
fi

UPLOAD_ID=""
if [ "${complete_code:-200}" = "202" ]; then
  echo "Upload complete; server SHA-256 verification in progress: input_manifest_hash=sha256:$SHA256"
else
  echo "Upload verified: input_manifest_hash=sha256:$SHA256"
fi
cat "$work_dir/complete.out"
)
