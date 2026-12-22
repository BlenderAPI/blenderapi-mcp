---
name: blenderapi-remote-mcp
description: Render Blender .blend scenes with Cycles or EEVEE Next on remote NVIDIA GPUs through the BlenderAPI Streamable HTTP MCP server. Covers hashing, <=50 MiB signed PUT and >50 MiB multipart uploads, preflight, upfront per-frame quotes with hard spend caps, polling, and atomic SHA-256 verified downloads. Not for modeling, scene editing, or driving a local Blender session.
---

# BlenderAPI Remote MCP Skill

Render `.blend` files with Cycles (OptiX + OIDN-GPU) or `BLENDER_EEVEE_NEXT` on cloud NVIDIA GPUs through the BlenderAPI Remote Streamable HTTP MCP server (`https://blenderapi.com/mcp`, dedicated host `https://mcp.blenderapi.com`). Every paid call is quoted first and cap-locked so the agent never spends more than the ceiling the user approved.

## When to Use This Skill

- The user asks to render a `.blend` file, a frame range, or a turntable without a local GPU or local Blender install.
- The user wants an upfront integer-cent cost quote and hard spend cap before committing to GPU compute.
- The user wants SHA-256 verified PNG frames or multi-frame ZIP sequences with `$0` egress.

## Prerequisites

- A scoped `bapi_...` API key from [blenderapi.com/mcp](https://blenderapi.com/mcp) (or self-serve `POST https://blenderapi.com/v1/auth/register`). Preflight and quotes are `$0`; paid renders draw on prepaid credit (`$5` minimum, `$0` monthly fees).
- Configure your MCP client (never commit plaintext API keys into git):
  - **Claude Code:**
    ```bash
    claude mcp add --transport http blenderapi https://blenderapi.com/mcp \
      --header "Authorization: Bearer YOUR_BAPI_KEY"
    ```
  - **VS Code Copilot (`.vscode/mcp.json`):**
    ```json
    {
      "inputs": [
        {
          "type": "promptString",
          "id": "blenderapi-key",
          "description": "BlenderAPI API key",
          "password": true
        }
      ],
      "servers": {
        "blenderapi": {
          "type": "http",
          "url": "https://blenderapi.com/mcp",
          "headers": {
            "Authorization": "Bearer ${input:blenderapi-key}"
          }
        }
      }
    }
    ```
  - **Cursor (`.cursor/mcp.json`) / Codex (`~/.codex/config.toml`) / Antigravity:** see `examples/` in this repository.
- For scenes over `50 MiB`, the multipart upload runs over plain HTTPS. Export the same key in the shell as `BLENDERAPI_API_KEY` and pass it only via a private `0600` header file. Never paste the key into commands, scripts, or committed files.

## Limitations

- Supported Blender runtimes: `4.3.2` (default), `4.5.9`, `5.0.1`, `5.2.6`, and `5.3.1`.
- Render limits: `1` to `60` frames per run, up to `3840x2160` resolution, and up to `4096` samples.
- Upload limits: up to `5 GiB` per `.blend` file (`<= 50 MiB` via single signed `PUT`, `> 50 MiB` via chunked multipart upload in Step 2).
- Sandbox isolation: Python scripts and Python drivers do not execute on render workers (`--factory-startup --disable-autoexec`, network disabled).

## Hardened Workflow

1. **Check the account.** Call `blenderapi_describe` for supported Blender versions, live pricing, `project_id`, and deposit status. If no deposit has cleared yet, call `blenderapi_checkout` (`confirm: true`) and give the user the checkout URL. Never pay on the user's behalf.

2. **Hash and upload.** Tell the user the `.blend` file will be uploaded to BlenderAPI (`blenderapi.com`) and confirm permission first unless they already asked you to upload and render it. Compute the exact SHA-256 hex digest with `shasum -a 256 scene.blend` (macOS) or `sha256sum scene.blend` (Linux).
   - **Up to `50 MiB`:** call `blenderapi_upload_url` with `filename` and `sha256`, then `PUT` the exact file bytes to `upload_url` with `Content-Type: application/octet-stream` and `x-amz-content-sha256: <hex>`. If the response has `already_uploaded: true`, skip the `PUT` and proceed to Step 3.
   - **Over `50 MiB` (up to `5 GiB`):** call the native **`blenderapi_multipart_upload`** MCP tool to begin, verify, complete, or abort a chunked upload (5-64 MiB direct R2 parts, 16 MiB proxy cap), OR stream chunks via the hardened REST helper below (`Authorization: Bearer $BLENDERAPI_API_KEY` passed to `curl` from a private `0600` header file inside a `0700` temp directory so the key never appears in process arguments). Use `project_id` from `blenderapi_describe`. Base path: `https://blenderapi.com/v1/projects/{project_id}/uploads/multipart`.
     1. `POST` to that path with `{"filename": "scene.blend", "sha256": "<hex>", "total_bytes": <size>, "part_size_bytes": 16777216}` (requesting `16 MiB` chunks explicitly so proxy uploads succeed up to the full `5 GiB` limit; omitting `part_size_bytes` defaults to `32-64 MiB` for direct R2 URLs, which the Worker proxy rejects with HTTP `413`). Receive `upload_id`, `part_size_bytes`, and `part_count`. If `already_uploaded: true` is returned, skip to Step 3.
     2. Split the file into `part_size_bytes` chunks and `PUT` each chunk's raw bytes to `/{upload_id}/parts/{n}` for `n` from `1` to `part_count`. Record the non-empty `etag` from each JSON response.
     3. `POST` to `/{upload_id}/complete` with `{"sha256": "<hex>", "parts": [{"part_number": 1, "etag": "..."}, ...]}` in part order. The server verifies the full-file SHA-256.

     Every part `PUT` and the `complete` `POST` must return HTTP `2xx` before continuing. Check the status with `curl -w '%{http_code}'` and treat every non-`2xx` code (including `3xx` redirects; do not pass `-L`) or missing `etag` as a failure. On any failure, `DELETE /{upload_id}` and remove the temp directory.

   ```bash
   # Over 50 MiB. Needs curl and jq. PROJECT_ID, UPLOAD_ID, and PART_SIZE_BYTES
   # come from multipart init; SHA256 is the lowercase hex digest of scene.blend.
   (
   umask 077
   [ -n "$BLENDERAPI_API_KEY" ] || { echo "Set BLENDERAPI_API_KEY first." >&2; exit 1; }
   BASE="https://blenderapi.com/v1/projects/$PROJECT_ID/uploads/multipart/$UPLOAD_ID"
   work_dir="$(mktemp -d)" || exit 1
   chmod 700 "$work_dir"
   trap 'rm -rf "$work_dir"' EXIT
   trap 'exit 1' HUP INT TERM
   # printf is a shell builtin, so the key never appears in process arguments
   printf 'Authorization: Bearer %s\n' "$BLENDERAPI_API_KEY" > "$work_dir/auth.hdr"
   chmod 600 "$work_dir/auth.hdr"
   AUTH="@$work_dir/auth.hdr"
   mkdir -p "$work_dir/chunks" "$work_dir/responses"
   split -b "$PART_SIZE_BYTES" -a 4 scene.blend "$work_dir/chunks/part_"
   ok=1; n=1
   for f in "$work_dir"/chunks/part_*; do
     resp="$work_dir/responses/part_$n.json"
     code="$(curl -sS -X PUT -H "$AUTH" --data-binary "@$f" -o "$resp" \
       -w '%{http_code}' "$BASE/parts/$n")" || code=000
     case "$code" in 2??) ;; *) ok=0; break ;; esac
     [ -n "$(jq -r '.etag // empty' "$resp")" ] || { ok=0; break; }
     n=$((n + 1))
   done
   if [ "$ok" -eq 1 ]; then
     i=1
     while [ "$i" -lt "$n" ]; do
       cat "$work_dir/responses/part_$i.json"; i=$((i + 1))
     done |
       jq -s --arg sha "$SHA256" \
         '{sha256: $sha, parts: [to_entries[] | {part_number: (.key + 1), etag: .value.etag}]}' \
         > "$work_dir/complete.json" || ok=0
   fi
   if [ "$ok" -eq 1 ]; then
     code="$(curl -sS -X POST -H "$AUTH" -H "Content-Type: application/json" \
       --data-binary "@$work_dir/complete.json" -o "$work_dir/complete.out" \
       -w '%{http_code}' "$BASE/complete")" || code=000
     case "$code" in 2??) ;; *) ok=0 ;; esac
   fi
   if [ "$ok" -ne 1 ]; then
     curl -sS -o /dev/null -X DELETE -H "$AUTH" "$BASE"
     echo "Multipart upload failed; aborted. Start again from multipart init." >&2
   fi
   rm -rf "$work_dir"
   [ "$ok" -eq 1 ]
   )
   ```

   You can also run `./examples/multipart_upload.sh "$PROJECT_ID" scene.blend` directly. Once uploaded, the scene is indexed by its SHA-256 hash (`input_manifest_hash`), so no public scene URL is required.

3. **Build the spec.** Set `input_manifest_hash` to `"sha256:<hex>"`. If a local Blender binary or metadata reader is available, run `blender -b scene.blend --python examples/verify_camera_and_cycles.py -- --json` to read `blender_version`, `engine`, `resolution`, `samples`, and `frames`. Otherwise ask the user for those values and never guess them. Choose `mode: "fast"` (on-demand) or `mode: "batch"` (`40%` off, typical 1-2h turnaround, 24h SLA).

4. **Preflight (`$0`).** Call `blenderapi_preflight` with the spec. Confirm input readiness and runtime compatibility, and resolve every reported warning or error before requesting a quote.

5. **Quote (`$0`, reserves nothing).** Call `blenderapi_estimate`. Show the user both the estimated charge and the maximum charge (`max_charge.cents`) as exact dollar amounts, and wait for an explicit yes to that maximum. The approved amount is the spend ceiling for this render. The server rejects a `budget_cap` below the quote's `max_charge`, so if the user wants a lower ceiling, reduce frames, samples, or resolution and quote again. Quotes expire after 15 minutes.

6. **Render (cap-locked & idempotent).** Call `blenderapi_render` with `confirm: true`, the `quote_id`, `budget_cap` (`{"currency": "USD", "cents": N}`) where `N` is strictly equal to the cent amount the user approved, the exact same spec, and an `idempotency_key`. Never send a larger `budget_cap`. If you re-quote for any reason and the new `max_charge` differs from the approved amount, present it and get a fresh yes before rendering. Generate `idempotency_key` (for example a UUID) once per logical render and reuse it unchanged on retries after a timeout or transient error; a new key creates a separate billable request. Final settlement is strictly `min(retail_estimated_cents, max_charge_cents)` (capped at the approved `budget_cap`), and failed worker runs settle at `$0`.

7. **Poll and verify.** Poll `blenderapi_render_status` until the run settles, then call `blenderapi_render_result`. Download the signed `download_url` to a new file named for the run (`render-<run_id>.png` for a single frame or `render-<run_id>.zip` for a multi-frame range). If anything already exists at that path, ask the user before replacing it. Verify the local SHA-256 digest matches `output_sha256`. Optional post-render tools: `blenderapi_asset_share_update` (opt-in verified share page), `blenderapi_notifications` (webhook/email alerts), and `blenderapi_feedback`.

## Atomic Download & Final Verification

```bash
# RUN_ID and DOWNLOAD_URL come from blenderapi_render_result.
(
case "$RUN_ID" in
  '' | *[!A-Za-z0-9_-]*) echo "Unexpected run_id: $RUN_ID" >&2; exit 1 ;;
esac
OUTPUT_FILE="render-$RUN_ID.png"   # "render-$RUN_ID.zip" for a frame range
set -C
if [ -e "$OUTPUT_FILE" ] || [ -L "$OUTPUT_FILE" ] ||
   ! { exec 3>"$OUTPUT_FILE"; } 2>/dev/null || [ ! -f /dev/fd/3 ]; then
  echo "$OUTPUT_FILE already exists; ask the user before replacing it." >&2
  exit 1
fi
code="$(curl -sS -o /dev/fd/3 -w '%{http_code}' "$DOWNLOAD_URL")" || code=000
exec 3>&-
case "$code" in
  2??) shasum -a 256 "$OUTPUT_FILE" ;;   # raw 64-hex digest must match output_sha256 after stripping any "sha256:" prefix (use sha256sum on Linux)
  *) rm -f -- "$OUTPUT_FILE"
     echo "Download failed (HTTP $code); removed $OUTPUT_FILE." >&2
     exit 1 ;;
esac
)
```

The `-e` and `-L` checks stop early if anything (including a dangling symlink) already exists at the destination path. `set -C` (noclobber) ensures the open fails if a regular file or symlink appears after the check, and `-f /dev/fd/3` rejects non-regular targets. `curl` writes directly to `/dev/fd/3` without re-resolving `$OUTPUT_FILE`, accepts only HTTP `2xx`, and deletes `$OUTPUT_FILE` only when it created the file itself.

Report the run ID, the settled charge, the verified SHA-256 digest, and the local output path to the user.

## Free Browser Diagnostics

- Depth of Field & Camera Sensor Simulator: https://blenderapi.com/render-glossary/engines/depth-of-field-camera-sensor
- Color Temperature Kelvin Chart: https://blenderapi.com/render-glossary/color/color-temperature-kelvin
- WebGL2 Normal Map Generator: https://blenderapi.com/render-glossary/shaders/normal-map-generator
- 3D File Formats & 3DGS PLY Inspector: https://blenderapi.com/render-glossary/geometry/3d-file-formats
- BVH SAH & Ray Traversal Visualizer: https://blenderapi.com/render-glossary/engines/bounding-volume-hierarchy

## Gotchas

- **Pink or missing textures:** external images reference local machine paths. Run `File > External Data > Pack Resources` and save before hashing.
- **Hash mismatch on upload:** saving the `.blend` file after hashing changes the digest. Hash the exact bytes you upload.
- **Expired quote:** quotes expire after 15 minutes. Request a new estimate instead of reusing an expired `quote_id`; if `max_charge` changes, ask the user to approve the new ceiling.
- **Python-driven scenes render differently:** scripts and Python drivers do not run on workers. Bake drivers and simulations before upload.
- **Cost surprise on long sequences:** render cost scales with `pixels x samples x frames`. Quote and render one representative frame first before submitting a full range.

---

Copyright (c) 2026 [Arcmira Inc.](https://arcmira.com) ([BlenderAPI](https://blenderapi.com)).
