"""
PolyGen - Week 4 Test Suite: GLB / GLTF / OBJ Export, Material Preservation & Upload Validation
Tests:
1. Full pipeline text-to-3D + texture + PBR maps generation.
2. QEM mesh optimization followed by GLB export with embedded PBR textures & materials.
3. Self-contained GLTF export verification (JSON structure, PBR factors, embedded images).
4. OBJ export verification (OBJ + companion MTL material properties).
5. FastAPI endpoint integration (/api/export, /api/exports/{filename}, /api/validate-upload, /api/health).
6. Error handling for invalid formats, missing files, and malformed uploads.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import trimesh
from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import (
    app,
    api_generate_full_asset,
    api_optimize_mesh,
    api_export_model,
    get_exported_model_file,
    health_check,
    list_history,
    FullAssetRequest,
    OptimizeMeshRequest,
    ExportModelRequest,
)
from model_exporter import export_model


def run_week4_tests():
    print("===================================================================")
    print("  PolyGen Week 4 Test Suite: GLB/GLTF Export, PBR & Validation")
    print("===================================================================\n")

    prompt = "A rusty medieval broadsword with a glowing blue sapphire in the hilt."

    # Test 1: Full asset generation + QEM optimization
    print("[TEST 1/6] Generating & Optimizing 3D Asset for Export...")
    full_res = api_generate_full_asset(FullAssetRequest(prompt=prompt, style="realistic"))
    assert full_res["success"] is True

    opt_res = api_optimize_mesh(
        OptimizeMeshRequest(
            mesh_filename=full_res["final_asset"]["obj_filename"],
            target_faces=140,
            reunwrap_uvs=True,
            texture_filename=full_res["final_asset"]["texture_filename"],
        )
    )
    assert opt_res["success"] is True
    opt_filename = opt_res["optimized_filename"]
    print(f" -> Base + Optimized mesh ready: {opt_filename} ({opt_res['stats']['optimized_polygons']} polygons)")
    print(" [PASS] Generation & optimization verified.\n")

    # Test 2: GLB Export with PBR textures & material factors
    print("[TEST 2/6] Exporting to Binary GLB with Embedded PBR Textures...")
    glb_res = api_export_model(
        ExportModelRequest(
            mesh_filename=opt_filename,
            format="glb",
            texture_filename=full_res["final_asset"]["texture_filename"],
            normal_filename=full_res["final_asset"]["normal_filename"],
            roughness_filename=full_res["final_asset"]["roughness_filename"],
            metalness_filename=full_res["final_asset"]["metalness_filename"],
            roughness=0.42,
            metalness=0.78,
        )
    )
    assert glb_res["success"] is True
    assert glb_res["format"] == "GLB"
    glb_path = Path(glb_res["export_path"])
    assert glb_path.exists() and glb_path.stat().st_size > 0
    assert set(glb_res["embedded_textures"]) == {"albedo", "normal", "roughness", "metalness"}

    reloaded_glb = trimesh.load(str(glb_path), force="mesh")
    assert len(reloaded_glb.vertices) > 0 and len(reloaded_glb.faces) > 0
    print(f" -> Exported GLB: {glb_res['export_filename']} ({glb_res['file_size']} bytes, textures={glb_res['embedded_textures']})")
    print(" [PASS] Binary GLB export & reload verified.\n")

    # Test 3: Self-Contained GLTF Export & Material JSON Check
    print("[TEST 3/6] Exporting to Self-Contained GLTF & Inspecting PBR Schema...")
    gltf_res = api_export_model(
        ExportModelRequest(
            mesh_filename=opt_filename,
            format="gltf",
            texture_filename=full_res["final_asset"]["texture_filename"],
            normal_filename=full_res["final_asset"]["normal_filename"],
            roughness_filename=full_res["final_asset"]["roughness_filename"],
            metalness_filename=full_res["final_asset"]["metalness_filename"],
            roughness=0.35,
            metalness=0.85,
        )
    )
    assert gltf_res["success"] is True
    assert gltf_res["format"] == "GLTF"
    gltf_path = Path(gltf_res["export_path"])
    assert gltf_path.exists()
    doc = json.loads(gltf_path.read_text(encoding="utf-8"))
    assert len(doc.get("images", [])) == 3  # baseColor, normal, metallicRoughness
    pbr_mat = doc["materials"][0]["pbrMetallicRoughness"]
    assert abs(pbr_mat["roughnessFactor"] - 0.35) < 1e-4
    assert abs(pbr_mat["metallicFactor"] - 0.85) < 1e-4
    assert "baseColorTexture" in pbr_mat and "metallicRoughnessTexture" in pbr_mat
    assert "normalTexture" in doc["materials"][0]
    print(f" -> Exported GLTF: {gltf_res['export_filename']} ({gltf_res['file_size']} bytes, 3 embedded PBR images)")
    print(" [PASS] Self-contained GLTF PBR schema verified.\n")

    # Test 4: OBJ Export with Companion MTL
    print("[TEST 4/6] Exporting to OBJ + MTL with Material Properties...")
    obj_res = api_export_model(
        ExportModelRequest(
            mesh_filename=opt_filename,
            format="obj",
            texture_filename=full_res["final_asset"]["texture_filename"],
            normal_filename=full_res["final_asset"]["normal_filename"],
            roughness_filename=full_res["final_asset"]["roughness_filename"],
            metalness_filename=full_res["final_asset"]["metalness_filename"],
            roughness=0.6,
            metalness=0.5,
        )
    )
    assert obj_res["success"] is True
    assert obj_res["format"] == "OBJ"
    obj_path = Path(obj_res["export_path"])
    mtl_path = obj_path.with_suffix(".mtl")
    assert obj_path.exists() and mtl_path.exists()
    mtl_text = mtl_path.read_text(encoding="utf-8")
    assert "map_Kd" in mtl_text and "map_Bump" in mtl_text and "map_Pr" in mtl_text and "map_Pm" in mtl_text
    print(f" -> Exported OBJ + MTL: {obj_res['export_filename']} ({obj_res['file_size']} bytes)")
    print(" [PASS] OBJ + PBR MTL export verified.\n")

    # Test 5: Download Endpoint, Health & Upload Validation API
    print("[TEST 5/6] Testing Download Serving, Health & Upload Validation...")
    dl_resp = get_exported_model_file(glb_res["export_filename"], download=True)
    assert Path(dl_resp.path).exists()
    assert dl_resp.media_type == "model/gltf-binary"
    assert "attachment" in dl_resp.headers.get("Content-Disposition", "")

    h = health_check()
    assert h["version"] == "4.0.0"
    assert "GLB" in h["providers"]["model_exporter"]["formats"]

    hist = list_history(limit=10)
    assert any(m["filename"] == glb_res["export_filename"] for m in hist["models"])

    # Use Starlette/FastAPI TestClient with httpx for upload endpoint check
    with TestClient(app) as client:
        with open(glb_path, "rb") as f:
            up_ok = client.post(
                "/api/validate-upload",
                files={"file": ("test_upload.glb", f, "model/gltf-binary")},
            )
        assert up_ok.status_code == 200, up_ok.text
        up_data = up_ok.json()
        assert up_data["success"] is True and up_data["face_count"] > 0

        up_bad_ext = client.post(
            "/api/validate-upload",
            files={"file": ("bad.txt", b"not a mesh", "text/plain")},
        )
        assert up_bad_ext.status_code == 400

        up_corrupt = client.post(
            "/api/validate-upload",
            files={"file": ("corrupt.glb", b"corrupt-bytes", "model/gltf-binary")},
        )
        assert up_corrupt.status_code == 400

    print(" -> Export download, health check, history, and upload validation verified.")
    print(" [PASS] API integration verified.\n")

    # Test 6: Error Handling for Invalid Export Requests
    print("[TEST 6/6] Testing Export Error Handling...")
    try:
        export_model(mesh_filename=opt_filename, export_format="fbx")
        assert False, "Should reject unsupported format"
    except ValueError:
        print(" -> Unsupported format 'fbx' correctly raised ValueError.")

    try:
        api_export_model(ExportModelRequest(mesh_filename="missing_999.obj", format="glb"))
        assert False, "Should raise HTTP 404"
    except HTTPException as e:
        assert e.status_code == 404
        print(" -> Missing source mesh correctly returned HTTP 404.")

    print(" [PASS] Error handling verified.\n")
    print("===================================================================")
    print("  >>> ALL WEEK 4 TESTS PASSED SUCCESSFULLY (6/6)! <<<")
    print("===================================================================")


if __name__ == "__main__":
    run_week4_tests()
