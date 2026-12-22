#!/usr/bin/env python3
"""Preflight a local .blend scene for BlenderAPI headless Cycles/EEVEE rendering.

Inspects camera sensor & thin-lens DOF geometry, unpacked image textures (pink renders),
Python drivers and auto-run scripts (disabled on headless workers), Blender runtime version
mapping, and render limits, then prints a ready-to-use RenderSpec JSON and SHA-256 hash.

Usage inside Blender:
    blender -b scene.blend --python examples/verify_camera_and_cycles.py -- --mode fast --json

Run pure-Python math and compatibility checks without Blender installed:
    python3 examples/verify_camera_and_cycles.py --self-test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

SUPPORTED_RUNTIMES = ("4.3.2", "4.5.9", "5.0.1", "5.2.6", "5.3.1")
DEFAULT_RUNTIME = "4.3.2"
SUPPORTED_ENGINES = ("CYCLES", "BLENDER_EEVEE_NEXT")
MIN_WIDTH = 64
MIN_HEIGHT = 64
MAX_WIDTH = 3840
MAX_HEIGHT = 2160
MAX_SAMPLES = 4096
MIN_FRAME = 1
MAX_FRAMES_PER_RUN = 60
SINGLE_PUT_MAX_BYTES = 50 * 1024 * 1024
MULTIPART_MAX_BYTES = 5 * 1024 * 1024 * 1024


def map_blender_runtime(version_tuple: tuple[int, int, int]) -> tuple[str, str]:
    """Map a local Blender (major, minor, patch) version to the live BlenderAPI worker runtime."""
    major, minor, patch = version_tuple
    exact = f"{major}.{minor}.{patch}"
    if exact in SUPPORTED_RUNTIMES:
        return exact, "exact"
    if major == 4:
        if minor <= 3:
            return "4.3.2", "fallback"
        return "4.5.9", "fallback"
    if major == 5:
        if minor == 0:
            return "5.0.1", "fallback"
        if minor <= 2:
            return "5.2.6", "fallback"
        return "5.3.1", "fallback"
    return DEFAULT_RUNTIME, "unsupported_major"


def compute_thin_lens_dof(
    focal_length_mm: float,
    fstop: float,
    focus_distance_m: float,
    sensor_width_mm: float,
    sensor_height_mm: float,
    coc_divisor: float = 1500.0,
) -> dict[str, Any]:
    """Compute circle of confusion, hyperfocal distance, and near/far DOF bounds (meters)."""
    diag_mm = math.hypot(sensor_width_mm, sensor_height_mm)
    coc_mm = diag_mm / coc_divisor
    f_m = focal_length_mm / 1000.0
    c_m = coc_mm / 1000.0
    hyperfocal_m = (f_m * f_m) / (max(fstop, 0.1) * max(c_m, 1e-9)) + f_m
    s = max(focus_distance_m, f_m + 1e-4)
    near_m = (hyperfocal_m * s) / (hyperfocal_m + (s - f_m))
    if s >= hyperfocal_m:
        far_m = None
    else:
        far_m = (hyperfocal_m * s) / (hyperfocal_m - (s - f_m))
    return {
        "circle_of_confusion_mm": round(coc_mm, 5),
        "hyperfocal_distance_m": round(hyperfocal_m, 3),
        "near_limit_m": round(near_m, 3),
        "far_limit_m": round(far_m, 3) if far_m is not None else "infinity",
    }


def sha256_file(path: Path) -> str:
    """Stream SHA-256 digest of a .blend file without loading it all into RAM."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_blender_scene(mode: str) -> dict[str, Any]:
    """Inspect the currently open Blender scene via bpy and emit a preflight report."""
    import bpy  # type: ignore[import-not-found]

    scene = bpy.context.scene
    render = scene.render
    blend_path_str = bpy.data.filepath
    warnings: list[str] = []
    errors: list[str] = []

    width = int(round(render.resolution_x * (render.resolution_percentage / 100.0)))
    height = int(round(render.resolution_y * (render.resolution_percentage / 100.0)))
    first_frame = int(scene.frame_start)
    last_frame = int(scene.frame_end)
    frame_count = last_frame - first_frame + 1

    raw_engine = str(render.engine)
    if raw_engine == "CYCLES":
        engine = "CYCLES"
        samples = int(scene.cycles.samples)
    elif raw_engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        engine = "BLENDER_EEVEE_NEXT"
        samples = int(getattr(scene.eevee, "taa_render_samples", 64))
        if raw_engine == "BLENDER_EEVEE":
            warnings.append("Mapped scene engine BLENDER_EEVEE to API engine ID BLENDER_EEVEE_NEXT.")
    else:
        engine = "CYCLES"
        samples = 64
        warnings.append(f"Unsupported engine '{raw_engine}'; defaulting RenderSpec engine to CYCLES.")

    runtime, match_kind = map_blender_runtime(tuple(bpy.app.version))
    if match_kind != "exact":
        warnings.append(
            f"Local Blender {bpy.app.version_string.strip()} maps to worker runtime {runtime} ({match_kind})."
        )

    if width < MIN_WIDTH or height < MIN_HEIGHT or width > MAX_WIDTH or height > MAX_HEIGHT:
        errors.append(f"Resolution {width}x{height} outside supported {MIN_WIDTH}x{MIN_HEIGHT}..{MAX_WIDTH}x{MAX_HEIGHT} range.")
    if samples < 1 or samples > MAX_SAMPLES:
        errors.append(f"Samples {samples} outside supported 1..{MAX_SAMPLES} range.")
    if first_frame < MIN_FRAME or last_frame < first_frame:
        errors.append(f"Frame range {first_frame}..{last_frame} is invalid (requires first >= {MIN_FRAME} and last >= first).")
    elif frame_count > MAX_FRAMES_PER_RUN:
        errors.append(
            f"Frame range {first_frame}..{last_frame} ({frame_count} frames) exceeds {MAX_FRAMES_PER_RUN} frames/run; split into parallel chunks."
        )
    frame_step = int(getattr(scene, "frame_step", 1))
    if frame_step != 1:
        warnings.append(f"Scene frame_step is {frame_step}; remote range rendering renders every frame (step=1).")

    cam_report: dict[str, Any] = {"present": False}
    cam_obj = scene.camera
    if cam_obj is None or cam_obj.type != "CAMERA":
        errors.append("Scene has no active camera (scene.camera is None).")
    else:
        cam = cam_obj.data
        cam_report = {
            "present": True,
            "name": cam_obj.name,
            "lens_mm": round(float(cam.lens), 2),
            "sensor_fit": str(cam.sensor_fit),
            "sensor_width_mm": round(float(cam.sensor_width), 2),
            "sensor_height_mm": round(float(cam.sensor_height), 2),
            "dof_enabled": bool(cam.dof.use_dof),
        }
        if cam.dof.use_dof:
            focus_dist = float(cam.dof.focus_distance)
            if cam.dof.focus_object is not None:
                focus_dist = float((cam.dof.focus_object.matrix_world.translation - cam_obj.matrix_world.translation).length)
            cam_report["dof_focus_distance_m"] = round(focus_dist, 3)
            cam_report["dof_fstop"] = round(float(cam.dof.aperture_fstop), 2)
            cam_report["dof_thin_lens"] = compute_thin_lens_dof(
                focal_length_mm=float(cam.lens),
                fstop=float(cam.dof.aperture_fstop),
                focus_distance_m=focus_dist,
                sensor_width_mm=float(cam.sensor_width),
                sensor_height_mm=float(cam.sensor_height),
            )

    unpacked_images: list[str] = []
    for img in bpy.data.images:
        if img.source in ("FILE", "TILED") and img.packed_file is None:
            unpacked_images.append(img.filepath or img.name)
    if unpacked_images:
        warnings.append(
            f"{len(unpacked_images)} unpacked external image(s) detected (may render pink). Run File > External Data > Pack Resources and save."
        )

    driver_count = 0
    for collection_name in ("objects", "meshes", "materials", "cameras", "lights", "node_groups", "worlds"):
        for datablock in getattr(bpy.data, collection_name, ()):
            anim = getattr(datablock, "animation_data", None)
            if anim and anim.drivers:
                driver_count += len(anim.drivers)
    auto_scripts = [t.name for t in bpy.data.texts if getattr(t, "use_module", False)]
    if driver_count:
        warnings.append(
            f"{driver_count} animation driver(s) found; Python driver expressions do not execute on workers. Bake animations before upload."
        )
    if auto_scripts:
        warnings.append(
            f"Auto-run text script(s) {auto_scripts} will not execute (--disable-autoexec is enforced on workers)."
        )

    file_size_bytes: int | None = None
    digest_hex: str | None = None
    upload_path = "save_file_first"
    if blend_path_str and Path(blend_path_str).is_file():
        p = Path(blend_path_str)
        file_size_bytes = p.stat().st_size
        digest_hex = sha256_file(p)
        if file_size_bytes > MULTIPART_MAX_BYTES:
            errors.append(f"File size {file_size_bytes} bytes exceeds 5 GiB limit.")
            upload_path = "too_large"
        elif file_size_bytes > SINGLE_PUT_MAX_BYTES:
            upload_path = "multipart_rest_api"
        else:
            upload_path = "mcp_blenderapi_upload_url"
    else:
        warnings.append("Scene is unsaved; save .blend to disk before hashing and uploading.")

    render_spec = {
        "input_manifest_hash": f"sha256:{digest_hex}" if digest_hex else "sha256:<save_and_hash_blend_first>",
        "blender_version": runtime,
        "engine": engine,
        "resolution": {"width": width, "height": height},
        "samples": samples,
        "frames": {"first": first_frame, "last": last_frame},
        "mode": mode,
    }

    return {
        "ok": len(errors) == 0,
        "blend_file": os.path.basename(blend_path_str) if blend_path_str else None,
        "file_size_bytes": file_size_bytes,
        "upload_strategy": upload_path,
        "camera": cam_report,
        "unpacked_image_count": len(unpacked_images),
        "driver_count": driver_count,
        "auto_script_count": len(auto_scripts),
        "errors": errors,
        "warnings": warnings,
        "render_spec": render_spec,
    }


def run_self_test() -> int:
    """Verify runtime mapping and thin-lens DOF math without requiring bpy."""
    assert map_blender_runtime((4, 3, 2)) == ("4.3.2", "exact")
    assert map_blender_runtime((4, 4, 0)) == ("4.5.9", "fallback")
    assert map_blender_runtime((5, 0, 1)) == ("5.0.1", "exact")
    assert map_blender_runtime((5, 1, 2)) == ("5.2.6", "fallback")
    assert map_blender_runtime((5, 3, 1)) == ("5.3.1", "exact")

    dof = compute_thin_lens_dof(
        focal_length_mm=50.0,
        fstop=2.8,
        focus_distance_m=3.0,
        sensor_width_mm=36.0,
        sensor_height_mm=24.0,
    )
    assert 0.028 < dof["circle_of_confusion_mm"] < 0.030, dof
    assert 30.0 < dof["hyperfocal_distance_m"] < 32.0, dof
    assert 2.7 < dof["near_limit_m"] < 2.8, dof
    assert isinstance(dof["far_limit_m"], float) and 3.3 < dof["far_limit_m"] < 3.4, dof

    print(json.dumps({"self_test": "passed", "sample_50mm_f2_8_at_3m": dof}, indent=2))
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    parser = argparse.ArgumentParser(description="Preflight a .blend scene for BlenderAPI MCP.")
    parser.add_argument("--mode", choices=("fast", "realtime", "batch"), default="fast")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output.")
    parser.add_argument("--output", type=str, default=None, help="Optional file path to write clean JSON output without Blender stdout banner.")
    parser.add_argument("--self-test", action="store_true", help="Run offline math/runtime self-test without bpy.")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv)
    if args.self_test:
        return run_self_test()
    try:
        report = inspect_blender_scene(mode=args.mode)
    except ModuleNotFoundError:
        print(
            "bpy module not available. Run inside Blender:\n"
            "  blender -b scene.blend --python examples/verify_camera_and_cycles.py -- --mode fast --json\n"
            "Or run offline verification:\n"
            "  python3 examples/verify_camera_and_cycles.py --self-test",
            file=sys.stderr,
        )
        return 2

    if args.output:
        Path(args.output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["ok"] else "FAIL"
        print(f"BlenderAPI Preflight: {status}")
        print(f"Upload strategy: {report['upload_strategy']}")
        print(f"RenderSpec: {json.dumps(report['render_spec'])}")
        for err in report["errors"]:
            print(f"ERROR: {err}")
        for warn in report["warnings"]:
            print(f"WARN:  {warn}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
