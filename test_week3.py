"""
PolyGen - Week 3 Test Suite: QEM Decimation, Mesh Optimization & PBR Material System
Tests:
1. Generate a 3D model using the Week 1 pipeline & verify original polygon count.
2. Apply Garland & Heckbert QEM decimation to reduce polygons while preserving shape & original file.
3. Benchmark QEM decimation on a dense ~500,000-polygon mesh down to ~10,000 polygons.
4. Generate Albedo, Normal, Roughness, and Metalness PBR texture maps & verify PNG files.
5. Test Week 3 FastAPI endpoints (/api/optimize-mesh, /api/generate-pbr-maps, /api/generate-full-asset, /api/optimized/*).
6. Test error handling for missing files and invalid target polygon counts.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import trimesh
from PIL import Image
from fastapi import HTTPException

from generate_3d import generate_3d_model
from texture_generator import generate_texture, generate_pbr_maps
from mesh_optimizer import optimize_mesh_file, decimate_mesh_qem, OPTIMIZED_DIR
from main import (
    api_optimize_mesh,
    api_generate_pbr_maps,
    api_generate_full_asset,
    get_optimized_mesh_file,
    health_check,
    OptimizeMeshRequest,
    GeneratePBRRequest,
    FullAssetRequest,
)


def run_week3_tests():
    print("===================================================================")
    print("   PolyGen Week 3 Test Suite: QEM Optimization & PBR Materials")
    print("===================================================================\n")

    prompt = "A rusty medieval broadsword with a glowing blue sapphire in the hilt."

    # Test 1: Generate base 3D model & inspect original polygon count
    print("[TEST 1/6] Generating Base 3D Model & Checking Original Polygon Count...")
    gen_res = generate_3d_model(prompt, style="realistic")
    assert gen_res["success"] is True
    orig_path = Path(gen_res["file_path"])
    assert orig_path.exists()
    orig_faces = gen_res["metadata"]["face_count"]
    orig_mtime = orig_path.stat().st_mtime
    orig_mesh = trimesh.load(str(orig_path), file_type="obj", force="mesh", process=False)
    print(f" -> Generated: {gen_res['filename']} ({orig_faces} polygons, {gen_res['metadata']['vertex_count']} vertices)")
    print(" [PASS] Base 3D model generated.\n")

    # Test 2: QEM Mesh Decimation on generated model + original preservation
    print("[TEST 2/6] Running QEM Mesh Decimation on Generated Model...")
    opt_res = optimize_mesh_file(
        input_obj_path=str(orig_path),
        target_reduction=0.5,
        reunwrap_uvs=True,
    )
    assert opt_res["success"] is True
    opt_faces = opt_res["stats"]["optimized_polygons"]
    assert opt_faces < orig_faces, f"Expected optimized faces ({opt_faces}) < original ({orig_faces})"
    assert opt_res["stats"]["reduction_percentage"] > 0.0
    assert Path(opt_res["optimized_mesh_path"]).exists()
    assert orig_path.stat().st_mtime == orig_mtime, "Original mesh file should not be modified!"
    assert opt_res["has_uvs"] is True

    opt_mesh = trimesh.load(opt_res["optimized_mesh_path"], file_type="obj", force="mesh", process=False)
    orig_extents = orig_mesh.bounds[1] - orig_mesh.bounds[0]
    opt_extents = opt_mesh.bounds[1] - opt_mesh.bounds[0]
    extent_diff = float(np.max(np.abs(orig_extents - opt_extents)))
    assert extent_diff < 0.15, f"Shape bounds drifted too much: {extent_diff}"
    print(f" -> Optimized: {opt_res['optimized_filename']} ({orig_faces} -> {opt_faces} polygons, -{opt_res['stats']['reduction_percentage']}%)")
    print(f" -> Shape bounds preserved (max extent diff: {extent_diff:.4f}), UV atlas preserved: {opt_res['has_uvs']}")
    print(" [PASS] QEM optimization verified.\n")

    # Test 3: Dense ~500,000-polygon mesh -> ~10,000 polygons QEM benchmark
    print("[TEST 3/6] Testing Dense Mesh Decimation (~500,000 -> ~10,000 Polygons)...")
    dense_sphere = trimesh.creation.uv_sphere(radius=1.0, count=[355, 355])
    dense_faces = len(dense_sphere.faces)
    assert dense_faces >= 500000
    decimated_sphere, qem_method = decimate_mesh_qem(dense_sphere, target_faces=10000)
    dec_faces = len(decimated_sphere.faces)
    red_pct = round((1.0 - dec_faces / dense_faces) * 100.0, 2)
    vol_ratio = decimated_sphere.volume / dense_sphere.volume
    assert 9500 <= dec_faces <= 10500, f"Expected ~10000 faces, got {dec_faces}"
    assert 0.98 <= vol_ratio <= 1.02, f"Expected shape volume preservation, ratio={vol_ratio}"
    print(f" -> Dense mesh simplified: {dense_faces:,} -> {dec_faces:,} polygons (-{red_pct}%) via {qem_method}")
    print(f" -> Volume preservation ratio: {vol_ratio:.4f}")
    print(" [PASS] 500k -> 10k QEM simplification verified.\n")

    # Test 4: PBR Material Map Generation (Albedo, Normal, Roughness, Metalness)
    print("[TEST 4/6] Generating & Validating PBR Maps (Normal, Roughness, Metalness)...")
    tex_res = generate_texture(
        prompt=prompt,
        model_id=f"w3_{gen_res['model_id']}",
        mesh_path=str(orig_path),
        resolution=1024,
        include_pbr=True,
    )
    assert tex_res["success"] is True
    assert tex_res["pbr_maps_generated"] is True
    for key in ["texture_filename", "normal_filename", "roughness_filename", "metalness_filename"]:
        fname = tex_res[key]
        assert fname is not None, f"Missing {key}"
        fpath = Path(tex_res["texture_path"]).parent / fname
        assert fpath.exists(), f"File missing on disk: {fpath}"
        im = Image.open(fpath)
        assert im.size == (1024, 1024)
    print(f" -> Albedo:    {tex_res['texture_filename']} (1024x1024 RGB)")
    print(f" -> Normal:    {tex_res['normal_filename']} (1024x1024 Tangent RGB)")
    print(f" -> Roughness: {tex_res['roughness_filename']} (1024x1024 Grayscale)")
    print(f" -> Metalness: {tex_res['metalness_filename']} (1024x1024 Grayscale)")
    print(" [PASS] Real PBR texture maps verified on disk.\n")

    # Test 5: Week 3 FastAPI Endpoints Integration
    print("[TEST 5/6] Testing Week 3 FastAPI Endpoints...")
    h = health_check()
    assert h["providers"]["mesh_optimizer"]["qem_decimation"].startswith("active")

    full_res = api_generate_full_asset(FullAssetRequest(prompt=prompt, style="realistic"))
    assert full_res["success"] is True
    assert full_res["final_asset"]["normal_url"] is not None
    assert full_res["final_asset"]["roughness_url"] is not None
    assert full_res["final_asset"]["metalness_url"] is not None

    api_opt = api_optimize_mesh(
        OptimizeMeshRequest(
            mesh_filename=full_res["final_asset"]["obj_filename"],
            target_faces=120,
            reunwrap_uvs=True,
            texture_filename=full_res["final_asset"]["texture_filename"],
        )
    )
    assert api_opt["success"] is True
    assert api_opt["stats"]["optimized_polygons"] <= 120

    f_opt = get_optimized_mesh_file(api_opt["optimized_filename"])
    assert Path(f_opt.path).exists()

    pbr_only = api_generate_pbr_maps(
        GeneratePBRRequest(texture_filename=full_res["final_asset"]["texture_filename"], prompt=prompt)
    )
    assert pbr_only["success"] is True
    print(f" -> Full Asset -> Optimized via API: {api_opt['optimized_filename']} ({api_opt['stats']['original_polygons']} -> {api_opt['stats']['optimized_polygons']} polygons)")
    print(" [PASS] FastAPI Week 3 endpoints verified.\n")

    # Test 6: Error Handling
    print("[TEST 6/6] Testing Week 3 Error Handling...")
    try:
        api_optimize_mesh(OptimizeMeshRequest(mesh_filename="does_not_exist_999.obj", target_faces=100))
        assert False, "Should have raised 404"
    except HTTPException as e:
        assert e.status_code == 404
        print(" -> Missing mesh correctly returned HTTP 404.")

    try:
        optimize_mesh_file(str(orig_path), target_faces=0)
        assert False, "Should have raised ValueError"
    except ValueError:
        print(" -> Invalid target_faces=0 correctly raised ValueError.")

    print(" [PASS] Error handling verified.\n")

    print("===================================================================")
    print("  >>> ALL WEEK 3 TESTS PASSED SUCCESSFULLY (6/6)! <<<")
    print("===================================================================")


if __name__ == "__main__":
    run_week3_tests()











"""
PolyGen - Week 3 Test Suite
Tests QEM Mesh Optimization and PBR Materials.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import trimesh
from PIL import Image
from fastapi import HTTPException

from generate_3d import generate_3d_model
from texture_generator import generate_texture, generate_pbr_maps
from mesh_optimizer import (
    optimize_mesh_file,
    decimate_mesh_qem,
    OPTIMIZED_DIR
)
from main import (
    api_optimize_mesh,
    api_generate_pbr_maps,
    api_generate_full_asset,
    get_optimized_mesh_file,
    health_check,
    OptimizeMeshRequest,
    GeneratePBRRequest,
    FullAssetRequest,
)


def run_week3_tests():

    print("PolyGen Week 3 Test Suite")
    prompt = "A rusty medieval broadsword with a glowing blue sapphire in the hilt."

    # Test 1: Generate a base 3D model
    print("\n[TEST 1] Generating 3D Model...")

    gen_res = generate_3d_model(prompt, style="realistic")

    assert gen_res["success"] is True

    orig_path = Path(gen_res["file_path"])
    assert orig_path.exists()

    orig_faces = gen_res["metadata"]["face_count"]
    orig_mtime = orig_path.stat().st_mtime

    orig_mesh = trimesh.load(
        str(orig_path),
        file_type="obj",
        force="mesh",
        process=False
    )

    print("Base model generated successfully.")

    # Test 2: Optimize the generated mesh
    print("\n[TEST 2] Testing QEM Mesh Optimization...")

    opt_res = optimize_mesh_file(
        input_obj_path=str(orig_path),
        target_reduction=0.5,
        reunwrap_uvs=True,
    )

    assert opt_res["success"] is True

    opt_faces = opt_res["stats"]["optimized_polygons"]

    assert opt_faces < orig_faces
    assert opt_res["stats"]["reduction_percentage"] > 0
    assert Path(opt_res["optimized_mesh_path"]).exists()

    # Original model should remain unchanged
    assert orig_path.stat().st_mtime == orig_mtime

    opt_mesh = trimesh.load(
        opt_res["optimized_mesh_path"],
        file_type="obj",
        force="mesh",
        process=False
    )

    orig_extents = orig_mesh.bounds[1] - orig_mesh.bounds[0]
    opt_extents = opt_mesh.bounds[1] - opt_mesh.bounds[0]

    extent_diff = float(
        np.max(np.abs(orig_extents - opt_extents))
    )

    assert extent_diff < 0.15

    print("Mesh optimization successful.")

    # Test 3: Test dense mesh reduction
    print("\n[TEST 3] Testing Dense Mesh Optimization...")

    dense_sphere = trimesh.creation.uv_sphere(
        radius=1.0,
        count=[355, 355]
    )

    dense_faces = len(dense_sphere.faces)

    assert dense_faces >= 500000

    decimated_sphere, qem_method = decimate_mesh_qem(
        dense_sphere,
        target_faces=10000
    )

    dec_faces = len(decimated_sphere.faces)

    assert 9500 <= dec_faces <= 10500

    vol_ratio = (
        decimated_sphere.volume / dense_sphere.volume
    )

    assert 0.98 <= vol_ratio <= 1.02

    print("Dense mesh optimization successful.")

    # Test 4: Generate PBR texture maps
    print("\n[TEST 4] Testing PBR Texture Generation...")

    tex_res = generate_texture(
        prompt=prompt,
        model_id=f"w3_{gen_res['model_id']}",
        mesh_path=str(orig_path),
        resolution=1024,
        include_pbr=True,
    )

    assert tex_res["success"] is True
    assert tex_res["pbr_maps_generated"] is True

    texture_folder = Path(tex_res["texture_path"]).parent

    for key in [
        "texture_filename",
        "normal_filename",
        "roughness_filename",
        "metalness_filename"
    ]:

        filename = tex_res[key]
        assert filename is not None

        image_path = texture_folder / filename

        assert image_path.exists()

        image = Image.open(image_path)
        assert image.size == (1024, 1024)

    print("PBR texture maps generated successfully.")

    # Test 5: Test FastAPI integration
    print("\n[TEST 5] Testing FastAPI Endpoints...")

    health = health_check()

    assert health["providers"]["mesh_optimizer"][
        "qem_decimation"
    ].startswith("active")

    full_res = api_generate_full_asset(
        FullAssetRequest(
            prompt=prompt,
            style="realistic"
        )
    )

    assert full_res["success"] is True

    api_opt = api_optimize_mesh(
        OptimizeMeshRequest(
            mesh_filename=full_res["final_asset"]["obj_filename"],
            target_faces=120,
            reunwrap_uvs=True,
            texture_filename=full_res["final_asset"]["texture_filename"],
        )
    )

    assert api_opt["success"] is True
    assert api_opt["stats"]["optimized_polygons"] <= 120

    optimized_file = get_optimized_mesh_file(
        api_opt["optimized_filename"]
    )

    assert Path(optimized_file.path).exists()

    pbr_result = api_generate_pbr_maps(
        GeneratePBRRequest(
            texture_filename=full_res["final_asset"]["texture_filename"],
            prompt=prompt
        )
    )

    assert pbr_result["success"] is True

    print("FastAPI endpoints working successfully.")

    # Test 6: Error handling
    print("\n[TEST 6] Testing Error Handling...")

    try:
        api_optimize_mesh(
            OptimizeMeshRequest(
                mesh_filename="does_not_exist_999.obj",
                target_faces=100
            )
        )
        assert False, "Expected HTTP 404 error"

    except HTTPException as error:
        assert error.status_code == 404

    try:
        optimize_mesh_file(
            str(orig_path),
            target_faces=0
        )
        assert False, "Expected ValueError"

    except ValueError:
        pass

    print("Error handling tests passed.")

    print("\nALL WEEK 3 TESTS COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    run_week3_tests()




# =====================================================================
# Week 2 Endpoints: Texture Generation & Mesh Processing
# =====================================================================

@app.post("/api/generate-texture")
def api_generate_texture(req: GenerateTextureRequest):
    """
    Generate a texture image from a prompt (and optional mesh depth map guidance).
    Saves in outputs/textures/ and returns metadata.
    """
    clean_prompt = req.prompt.strip()
    if not clean_prompt:
        raise HTTPException(status_code=400, detail="Texture prompt cannot be empty.")

    mesh_path = None
    if req.mesh_filename:
        safe_name = Path(req.mesh_filename).name
        candidates = [MODELS_DIR / safe_name, OUTPUTS_DIR / safe_name, PROCESSED_DIR / safe_name]
        mesh_path = next((str(p) for p in candidates if p.exists()), None)

    try:
        logger.info(f"Generating texture for prompt: '{clean_prompt}'")
        res = generate_texture(
            prompt=clean_prompt,
            model_id=req.model_id,
            mesh_path=mesh_path,
            resolution=req.resolution or 1024
        )
        return res
    except Exception as e:
        logger.exception(f"Texture generation error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate texture: {str(e)}")


@app.post("/api/process-mesh")
def api_process_mesh(req: ProcessMeshRequest):
    """
    Loads an existing OBJ mesh, validates topology, generates automatic UVs via xatlas,
    links texture map into companion MTL, and saves processed asset in outputs/processed/.
    """
    safe_mesh_name = Path(req.mesh_filename).name
    candidates = [
        MODELS_DIR / safe_mesh_name,
        OUTPUTS_DIR / safe_mesh_name,
        BACKEND_MODELS_DIR / safe_mesh_name
    ]
    mesh_path = next((p for p in candidates if p.exists() and p.is_file()), None)

    if not mesh_path:
        raise HTTPException(status_code=404, detail=f"Mesh file '{safe_mesh_name}' not found.")

    texture_rel = None
    if req.texture_filename:
        safe_tex = Path(req.texture_filename).name
        texture_rel = f"../textures/{safe_tex}"

    try:
        logger.info(f"Processing mesh and generating UVs for: {safe_mesh_name}")
        res = process_and_unwrap_mesh(
            input_obj_path=str(mesh_path),
            texture_relative_path=texture_rel,
            material_name=req.material_name or "PolyGenMaterial"
        )
        res["processed_model_url"] = f"/api/processed/{res['filename']}"
        res["download_url"] = f"/api/processed/{res['filename']}?download=true"
        return res
    except Exception as e:
        logger.exception(f"Mesh processing error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process mesh: {str(e)}")


@app.post("/api/generate-full-asset")
def api_generate_full_asset(req: FullAssetRequest):
    """
    Complete Week 2 End-to-End Pipeline:
    1. Generates 3D model from prompt.
    2. Renders depth map from mesh for ControlNet guidance.
    3. Generates high-res texture using prompt and depth guidance.
    4. Automatically UV-unwraps mesh, binds texture, and saves final textured asset.
    """
    clean_prompt = req.prompt.strip()
    if not clean_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    try:
        start_time = time.time()
        logger.info(f"=== Starting Full Asset Pipeline for: '{clean_prompt}' ===")

        # Step 1: Generate 3D Model
        model_res = generate_3d_model(prompt=clean_prompt, style=req.style or "realistic", provider=req.provider or "auto")
        model_id = model_res["model_id"]
        raw_mesh_path = model_res["file_path"]

        # Step 2: Generate Texture (with depth guidance from generated mesh)
        tex_res = generate_texture(
            prompt=clean_prompt,
            model_id=model_id,
            mesh_path=raw_mesh_path,
            resolution=1024
        )

        # Step 3: UV Unwrap & Bind Texture + PBR maps in Processed Mesh
        texture_relative = f"../textures/{tex_res['texture_filename']}"
        pbr_rel_maps = {
            "normal": f"../textures/{tex_res['normal_filename']}" if tex_res.get("normal_filename") else None,
            "roughness": f"../textures/{tex_res['roughness_filename']}" if tex_res.get("roughness_filename") else None,
            "metalness": f"../textures/{tex_res['metalness_filename']}" if tex_res.get("metalness_filename") else None,
        }
        proc_res = process_and_unwrap_mesh(
            input_obj_path=raw_mesh_path,
            texture_relative_path=texture_relative,
            material_name="PolyGenPBRMaterial",
            pbr_maps=pbr_rel_maps
        )

        total_time_ms = round((time.time() - start_time) * 1000, 2)

        return {
            "success": True,
            "model_id": model_id,
            "prompt": clean_prompt,
            "pipeline_stages": {
                "3d_generation": {
                    "filename": model_res["filename"],
                    "url": model_res["model_url"],
                    "vertex_count": model_res["metadata"]["vertex_count"],
                    "face_count": model_res["metadata"]["face_count"],
                    "provider": model_res["metadata"]["provider"]
                },
                "texture_generation": {
                    "filename": tex_res["texture_filename"],
                    "url": tex_res["texture_url"],
                    "normal_url": tex_res.get("normal_url"),
                    "roughness_url": tex_res.get("roughness_url"),
                    "metalness_url": tex_res.get("metalness_url"),
                    "pbr_maps_generated": tex_res.get("pbr_maps_generated", False),
                    "provider": tex_res["provider"],
                    "is_ai_fallback": tex_res["is_ai_fallback"],
                    "status_message": tex_res["status_message"],
                    "depth_guidance_used": tex_res["depth_guidance_used"],
                },
                "mesh_processing": {
                    "filename": proc_res["filename"],
                    "url": f"/api/processed/{proc_res['filename']}",
                    "download_url": f"/api/processed/{proc_res['filename']}?download=true",
                    "unwrapping_method": proc_res["unwrapping_method"],
                    "processed_vertices": proc_res["processed_stats"]["vertex_count"],
                    "processed_faces": proc_res["processed_stats"]["face_count"],
                    "processed_uvs": proc_res["processed_stats"]["uv_count"]
                }
            },
            "final_asset": {
                "obj_filename": proc_res["filename"],
                "obj_url": f"/api/processed/{proc_res['filename']}",
                "obj_download_url": f"/api/processed/{proc_res['filename']}?download=true",
                "texture_filename": tex_res["texture_filename"],
                "texture_url": tex_res["texture_url"],
                "normal_filename": tex_res.get("normal_filename"),
                "normal_url": tex_res.get("normal_url"),
                "roughness_filename": tex_res.get("roughness_filename"),
                "roughness_url": tex_res.get("roughness_url"),
                "metalness_filename": tex_res.get("metalness_filename"),
                "metalness_url": tex_res.get("metalness_url"),
                "mtl_filename": proc_res["mtl_filename"],
                "mtl_url": f"/api/processed/{proc_res['mtl_filename']}",
            },
            "total_pipeline_time_ms": total_time_ms
        }

    except Exception as e:
        logger.exception(f"Full asset pipeline error: {e}")
        raise HTTPException(status_code=500, detail=f"Pipeline error: {str(e)}")


@app.get("/api/textures/{filename}")
def get_texture_file(filename: str, download: bool = Query(False)):
    """Serves generated PNG texture maps from outputs/textures/."""
    safe_filename = Path(filename).name
    if not safe_filename.endswith(".png"):
        raise HTTPException(status_code=400, detail="Only PNG textures are accessible.")

    file_path = TEXTURES_DIR / safe_filename
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"Texture '{safe_filename}' not found.")

    headers = {"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=3600"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{safe_filename}"'

    return

