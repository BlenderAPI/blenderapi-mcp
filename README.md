# BlenderAPI: Remote GPU Cycles MCP & Browser 3D Tools

Built at [Arcmira](https://arcmira.com) for [BlenderAPI](https://blenderapi.com).

Open-source MIT companion repository for **BlenderAPI** (Remote GPU Cycles rendering over Streamable HTTP MCP): one-line MCP configs, a hardened agent `SKILL.md` workflow, a headless `bpy` camera and Cycles preflight script, a chunked multipart upload helper for `.blend` files up to `5 GiB`, the official MCP Registry `server.json` manifest, and links to **50 zero-login interactive browser 3D labs** in the **50-Guide Render Glossary** (with MIT TypeScript kernels in [`BlenderAPI/render-labs`](https://github.com/BlenderAPI/render-labs)).

- **Remote MCP Endpoint:** `https://blenderapi.com/mcp` (dedicated host: `https://mcp.blenderapi.com`)
- **Live Discovery & Compatibility:** [`/.well-known/mcp.json`](https://blenderapi.com/.well-known/mcp.json) | [`/v1/compatibility`](https://blenderapi.com/v1/compatibility) | [`/llms.txt`](https://blenderapi.com/llms.txt)
- **Live Interactive Labs & 50-Guide Glossary:** https://blenderapi.com/render-glossary
- **Pricing & Benchmarks:** https://blenderapi.com/pricing | https://blenderapi.com/benchmarks

---

## Repository Contents

| Path | Description |
| --- | --- |
| [`SKILL.md`](./SKILL.md) | Hardened portable agent skill for preflighting, quoting, cap-locking, rendering, and SHA-256 verifying headless Blender Cycles jobs (including `> 50 MiB` multipart uploads and atomic `set -C` FD-backed downloads). |
| [`server.json`](./server.json) | Official MCP Registry `2025-12-11` schema manifest for `com.blenderapi/mcp`. |
| [`examples/claude-code-setup.sh`](./examples/claude-code-setup.sh) | Env-safe Claude Code setup helper with `--dry-run` and live MCP `initialize` verification. |
| [`examples/cursor-mcp.json`](./examples/cursor-mcp.json) | Drop-in `.cursor/mcp.json` Remote Streamable HTTP configuration. |
| [`examples/vscode-mcp.json`](./examples/vscode-mcp.json) | Drop-in `.vscode/mcp.json` configuration using VS Code `${input:blenderapi-key}` secret prompting. |
| [`examples/codex-mcp.toml`](./examples/codex-mcp.toml) | Drop-in `~/.codex/config.toml` entry reading `BLENDERAPI_API_KEY` from the environment. |
| [`examples/multipart_upload.sh`](./examples/multipart_upload.sh) | Hardened `> 50 MiB` (up to `5 GiB`) chunked `.blend` uploader using a private `0600` bearer header file, strict HTTP `2xx` checks, and abort-on-failure cleanup. |
| [`examples/verify_camera_and_cycles.py`](./examples/verify_camera_and_cycles.py) | Standalone `bpy` preflight script that inspects camera sensor/DOF math, unpacked textures (incl. UDIM), Python drivers, and Cycles settings, then outputs a ready-to-use `RenderSpec` JSON + SHA-256 digest (`--output` writes clean JSON). |
| [`plugins/blenderapi/`](./plugins/blenderapi) | Codex plugin bundle (`.codex-plugin/plugin.json`, `.mcp.json`, official SVG icon, `SECURITY.md`, `README.md`, MIT `LICENSE`). |
| [`.github/workflows/ci.yml`](./.github/workflows/ci.yml) | Automated validation workflow (shell syntax, JSON/TOML parsing, `verify_camera_and_cycles.py --self-test`, and manifest checks). |
| [`LICENSE`](./LICENSE) | MIT License (`Copyright (c) 2026 Arcmira Inc. (BlenderAPI)`). |

---

## 1. Five Free Browser Tools (Zero Login, Zero File Upload)

All five browser utilities run 100% locally in your browser with zero account requirement and zero file upload, paired with 50 technical guides in the [BlenderAPI Render Glossary](https://blenderapi.com/render-glossary).

| Tool | What It Computes | Live URL |
| --- | --- | --- |
| **DOF & Camera Sensor Size Simulator** | Thin-lens DOF, hyperfocal distance, 7 camera sensors (Full Frame to ARRI Alexa 35 & Medium Format), Blender `sensor_fit` (`AUTO`/`HORIZONTAL`/`VERTICAL`) overflow, and 1-click `bpy` camera export. | [Open Simulator](https://blenderapi.com/render-glossary/engines/depth-of-field-camera-sensor) |
| **Color Temperature Kelvin Chart** | 1000K to 15000K Planck integration (CIE 1931 2-deg observer), CIE chromaticity locus, SVG white-balance room preview, Linear Rec.709 / ACEScg triplets, and `ShaderNodeBlackbody` `bpy` export. | [Open Chart](https://blenderapi.com/render-glossary/color/color-temperature-kelvin) |
| **WebGL2 Normal Map Generator** | Local PNG/JPG to Normal, Height, horizon AO, Curvature, and Roughness (PNG or ZIP), OpenGL (+Y) vs. DirectX (-Y) 12-degree grazing diagnostic, Sobel/Scharr 3x3, pre-smooth noise filter, and `Non-Color` `bpy` setup. | [Open Generator](https://blenderapi.com/render-glossary/shaders/normal-map-generator) |
| **3D File Formats & 3DGS PLY Inspector** | PLY, OBJ, FBX, glTF/GLB, OpenUSD, Alembic, STL matrix, 6-destination export picker, RNA-verified Blender flags, and local magic-byte header inspector (including 3D Gaussian Splatting SH degree & truncation checks). | [Open Inspector](https://blenderapi.com/render-glossary/geometry/3d-file-formats) |
| **BVH SAH & Ray Traversal Visualizer** | Side-by-side Binned SAH vs. Midpoint 576-ray Inferno heatmaps, step-by-step `IntersectBVH` stack debugger, and 32-byte node / 64-byte cache-line packing inspector. | [Open Visualizer](https://blenderapi.com/render-glossary/engines/bounding-volume-hierarchy) |

---

## 2. Remote Streamable HTTP MCP Setup (Zero Local Blender Install)

Connect Claude Code, Cursor, VS Code Copilot, Codex, or Antigravity directly to `https://blenderapi.com/mcp` using `Authorization: Bearer <your-blenderapi-key>`. No desktop Blender install, no local stdio bridge, and no Rust/Cargo build required. Get a scoped `bapi_...` API key at [blenderapi.com/mcp](https://blenderapi.com/mcp) (or via `POST https://blenderapi.com/v1/auth/register`).

### Claude Code

```bash
export BLENDERAPI_API_KEY="<your-blenderapi-key>"
./examples/claude-code-setup.sh
```

Or run the command directly:

```bash
claude mcp add --transport http blenderapi https://blenderapi.com/mcp \
  --header "Authorization: Bearer <your-blenderapi-key>"
```

### Cursor (`.cursor/mcp.json`)

Copy [`examples/cursor-mcp.json`](./examples/cursor-mcp.json) to `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "blenderapi": {
      "url": "https://blenderapi.com/mcp",
      "headers": {
        "Authorization": "Bearer <your-blenderapi-key>"
      }
    }
  }
}
```

### VS Code Copilot (`.vscode/mcp.json`)

Copy [`examples/vscode-mcp.json`](./examples/vscode-mcp.json) to `.vscode/mcp.json` so VS Code prompts for and stores your key instead of saving it in plaintext:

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

### Codex (`~/.codex/config.toml`)

See [`examples/codex-mcp.toml`](./examples/codex-mcp.toml):

```toml
[mcp_servers.blenderapi]
url = "https://blenderapi.com/mcp"
bearer_token_env_var = "BLENDERAPI_API_KEY"
```

### Antigravity (`mcp_config.json`)

```json
{
  "mcpServers": {
    "blenderapi": {
      "serverUrl": "https://blenderapi.com/mcp",
      "headers": {
        "Authorization": "Bearer <your-blenderapi-key>"
      }
    }
  }
}
```

---

## 3. Local Preflight & Large `.blend` Upload Helpers

Before uploading a `.blend` file to BlenderAPI, catch missing textures, Python drivers, and unsupported frame ranges locally:

```bash
# Inspect camera sensor/DOF, Cycles settings, packed images, and print a RenderSpec JSON:
blender -b scene.blend --python examples/verify_camera_and_cycles.py -- --mode fast --json

# Run built-in pure-Python math and compatibility self-test (no Blender install needed):
python3 examples/verify_camera_and_cycles.py --self-test
```

For scenes larger than `50 MiB` (up to `5 GiB`), upload in `16 MiB` chunks with private `0600` bearer-header handling and automatic abort on error:

```bash
export BLENDERAPI_API_KEY="<your-blenderapi-key>"
./examples/multipart_upload.sh "$PROJECT_ID" scene.blend
```

---

## 4. Live MCP Tool Reference (12 Tools)

Verified against `POST https://blenderapi.com/mcp` (`protocolVersion: "2025-06-18"`):

| Tool | Stage | Purpose |
| --- | --- | --- |
| `blenderapi_describe` | Understand | Returns workflow, pricing formula, deposit status, active project, and supported Blender runtimes. |
| `blenderapi_upload_url` | Prepare | Mints a short-lived signed PUT URL checked by SHA-256 for `.blend` uploads up to `50 MiB`. |
| `blenderapi_multipart_upload` | Prepare | Begins, polls, completes, or aborts a chunked multipart upload for `.blend` scenes `> 50 MiB` up to `5 GiB`. |
| `blenderapi_preflight` | Prepare | Validates scene input, render spec, runtime compatibility, and deposit gate at `$0`. |
| `blenderapi_estimate` | Prepare | Issues a 15-minute integer-cent per-frame / per-second (@ 24 FPS) quote and hard cap. Reserves nothing. |
| `blenderapi_checkout` | Prepare | Generates a `$5+` prepaid credit Stripe Checkout URL (`confirm: true` required). |
| `blenderapi_render` | Render | Submits a confirmed Cycles OptiX or EEVEE Next GPU job (`confirm: true`, `quote_id`, `budget_cap`, `idempotency_key`). |
| `blenderapi_render_status` | Render | Reports ordered lifecycle state and settlement (`min(retail_estimated_cents, max_charge_cents)`). |
| `blenderapi_render_result` | Render | Returns verified SHA-256 output hash and time-limited signed download URL (`output.png` or `output.zip`). |
| `blenderapi_notifications` | Notify | Lists, creates (`confirm: true`), or replays signed webhook and email notifications. |
| `blenderapi_asset_share_update` | Notify | Opts a verified render into a public share page (`lab.blenderapi.com` / `/s/:id`) or revokes it (`confirm: true`). |
| `blenderapi_feedback` | Notify | Rates a finished run `1` to `5` with an optional note. |

---

## 5. Runtimes, Limits, Safety, and Billing Guarantees

- **Supported Blender runtimes:** `4.3.2` (default), `4.5.9` (LTS), `5.0.1`, `5.2.6` (LTS), and `5.3.1`.
- **Render engines & limits:** `CYCLES` (NVIDIA OptiX + OIDN-GPU) and `BLENDER_EEVEE_NEXT`; `1` to `60` frames per run, `64x64` to `3840x2160` resolution, `1` to `4096` samples, and `.blend` uploads up to `5 GiB`.
- **Hard spend cap:** Every paid run locks an upfront budget cap bound to the approved quote; final settlement is strictly `min(retail_estimated_cents, max_charge_cents)` (capped at the approved `budget_cap`), and failed worker runs settle at `$0`.
- **Transparent per-frame pricing:** `$5` prepaid minimum, `$0` monthly fees, `$0` egress forever, upfront integer-cent quotes per frame / per second (@ 24 FPS) from `blenderapi_estimate`, and `40%` off in Batch mode (typical 1-2h turnaround, 24h SLA). See [blenderapi.com/pricing](https://blenderapi.com/pricing) for the live calculator.
- **Sandboxed execution:** Every `.blend` runs in an isolated rootless container with network disabled and Python auto-execution turned off (`--factory-startup --disable-autoexec`).
- **Verified delivery:** Uploads and rendered outputs (`PNG` or multi-frame `ZIP`) are verified by SHA-256.

---

## 6. Agent Skill & Official MCP Registry Manifest

- **Agent Skill:** Install or copy [`SKILL.md`](./SKILL.md) into your coding agent's skills directory for the full hardened quote-and-verify workflow.
- **MCP Registry Manifest:** [`server.json`](./server.json) conforms to the official `2025-12-11` MCP Registry schema for `com.blenderapi/mcp`.

---

## 7. License

MIT License. Copyright (c) 2026 [Arcmira Inc.](https://arcmira.com) ([BlenderAPI](https://blenderapi.com)). See [`LICENSE`](./LICENSE).
