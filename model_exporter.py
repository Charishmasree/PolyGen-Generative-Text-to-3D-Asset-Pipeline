"""
PolyGen - Week 4: Multi-Format 3D Model Export Module (GLB, GLTF, OBJ)
Exports generated, UV-processed, and QEM-optimized 3D assets to industry-standard
GLB (Binary glTF 2.0), self-contained GLTF (embedded JSON), and OBJ+MTL formats
while preserving geometry, UVs, PBR materials, textures, and colors.
"""

import time
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List

import numpy as np
import trimesh
from PIL import Image
from trimesh.exchange import gltf as trimesh_gltf

from mesh_processor import (
    validate_mesh,
    unwrap_mesh_with_xatlas,
    unwrap_mesh_procedural_fallback,
    XATLAS_AVAILABLE,
    MODELS_DIR,
    TEXTURES_DIR,
    PROCESSED_DIR,
    OUTPUTS_DIR,
    MeshValidationError,
)
from mesh_optimizer import OPTIMIZED_DIR

logger = logging.getLogger("polygen.model_exporter")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Dedicated directory for Week 4 exports
EXPORTS_DIR = OUTPUTS_DIR / "exports"
UPLOADS_DIR = OUTPUTS_DIR / "uploads"
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

SUPPORTED_EXPORT_FORMATS = {"glb", "gltf", "obj"}
SUPPORTED_INPUT_FORMATS = {".obj", ".glb", ".gltf"}


def resolve_mesh_path(mesh_filename: str) -> Optional[Path]:
    """Safely locates a mesh file across PolyGen output folders."""
    safe_name = Path(mesh_filename).name
    candidates = [
        OPTIMIZED_DIR / safe_name,
        PROCESSED_DIR / safe_name,
        MODELS_DIR / safe_name,
        OUTPUTS_DIR / safe_name,
        EXPORTS_DIR / safe_name,
        UPLOADS_DIR / safe_name,
    ]
    return next((p for p in candidates if p.exists() and p.is_file()), None)


def load_and_validate_mesh(mesh_path: Path) -> trimesh.Trimesh:
    """
    Loads an OBJ, GLB, or GLTF file via Trimesh and validates its geometry.
    Raises ValueError or MeshValidationError for invalid or empty meshes.
    """
    if not mesh_path.exists() or not mesh_path.is_file():
        raise FileNotFoundError(f"Mesh file not found: {mesh_path}")

    ext = mesh_path.suffix.lower()
    if ext not in SUPPORTED_INPUT_FORMATS:
        raise ValueError(
            f"Unsupported input format '{ext}'. Supported formats: {', '.join(sorted(SUPPORTED_INPUT_FORMATS))}"
        )

    try:
        loaded = trimesh.load(str(mesh_path), force="mesh", process=False)
        if isinstance(loaded, trimesh.Scene):
            if len(loaded.geometry) == 0:
                raise MeshValidationError("Uploaded or loaded 3D scene contains zero geometries.")
            mesh = trimesh.util.concatenate(list(loaded.geometry.values()))
        else:
            mesh = loaded
    except MeshValidationError:
        raise
    except Exception as e:
        raise MeshValidationError(f"Failed to parse 3D model '{mesh_path.name}': {e}")

    validate_mesh(mesh)
    return mesh


def _ensure_uvs(mesh: trimesh.Trimesh) -> tuple[trimesh.Trimesh, bool]:
    """Ensures the mesh has valid UV coordinates for texture mapping."""
    has_uv = (
        hasattr(mesh.visual, "uv")
        and mesh.visual.uv is not None
        and len(mesh.visual.uv) == len(mesh.vertices)
    )
    if has_uv:
        return mesh.copy(), True

    if XATLAS_AVAILABLE:
        try:
            new_v, new_f, new_uv = unwrap_mesh_with_xatlas(mesh)
            unwrapped = trimesh.Trimesh(
                vertices=new_v,
                faces=new_f,
                visual=trimesh.visual.TextureVisuals(uv=new_uv),
                process=False,
            )
            _ = unwrapped.vertex_normals
            return unwrapped, True
        except Exception as e:
            logger.warning(f"xatlas unwrap fallback during export: {e}")

    uvs = unwrap_mesh_procedural_fallback(mesh)
    copy_mesh = mesh.copy()
    copy_mesh.visual = trimesh.visual.TextureVisuals(uv=uvs)
    return copy_mesh, True


def _hex_to_rgba_factor(hex_color: Optional[str]) -> List[float]:
    """Converts a CSS hex color like '#e2e8f0' to normalized [r, g, b, 1.0]."""
    if not hex_color or not isinstance(hex_color, str):
        return [1.0, 1.0, 1.0, 1.0]
    c = hex_color.strip().lstrip("#")
    if len(c) == 6:
        try:
            r = int(c[0:2], 16) / 255.0
            g = int(c[2:4], 16) / 255.0
            b = int(c[4:6], 16) / 255.0
            return [round(r, 4), round(g, 4), round(b, 4), 1.0]
        except ValueError:
            pass
    return [1.0, 1.0, 1.0, 1.0]


def _pack_metallic_roughness_texture(
    roughness_path: Optional[Path],
    metalness_path: Optional[Path],
    fallback_size: tuple[int, int] = (512, 512),
) -> Optional[Image.Image]:
    """
    Packs grayscale Roughness and Metalness maps into a single glTF 2.0
    metallicRoughnessTexture (Green channel = Roughness, Blue channel = Metalness).
    """
    if not roughness_path and not metalness_path:
        return None

    size = fallback_size
    if roughness_path and roughness_path.exists():
        r_img = Image.open(roughness_path).convert("L")
        size = r_img.size
        g_channel = np.asarray(r_img, dtype=np.uint8)
    else:
        g_channel = np.full((size[1], size[0]), 255, dtype=np.uint8)

    if metalness_path and metalness_path.exists():
        m_img = Image.open(metalness_path).convert("L")
        if m_img.size != size:
            m_img = m_img.resize(size, Image.Resampling.BILINEAR)
        b_channel = np.asarray(m_img, dtype=np.uint8)
    else:
        b_channel = np.full((size[1], size[0]), 255, dtype=np.uint8)

    r_channel = np.zeros_like(g_channel, dtype=np.uint8)
    packed = np.stack([r_channel, g_channel, b_channel], axis=-1)
    return Image.fromarray(packed, mode="RGB")


def export_model(
    mesh_filename: str,
    export_format: str = "glb",
    texture_filename: Optional[str] = None,
    normal_filename: Optional[str] = None,
    roughness_filename: Optional[str] = None,
    metalness_filename: Optional[str] = None,
    roughness_factor: float = 0.55,
    metalness_factor: float = 0.35,
    base_color: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Exports a 3D mesh (from models, processed, optimized, or uploads) into GLB, GLTF, or OBJ
    with full PBR material properties and embedded/linked textures.

    Args:
        mesh_filename: Source mesh filename.
        export_format: 'glb', 'gltf', or 'obj'.
        texture_filename: Optional albedo texture PNG filename in outputs/textures/.
        normal_filename: Optional normal map PNG filename in outputs/textures/.
        roughness_filename: Optional roughness map PNG filename in outputs/textures/.
        metalness_filename: Optional metalness map PNG filename in outputs/textures/.
        roughness_factor: Scalar roughness multiplier [0.0, 1.0].
        metalness_factor: Scalar metalness multiplier [0.0, 1.0].
        base_color: Optional hex base color tint (applied when no albedo texture or as factor).

    Returns:
        Dict with exported file path, URLs, format, file size, geometry counts, and preserved maps.
    """
    start_time = time.time()
    fmt = (export_format or "").strip().lower().lstrip(".")
    if fmt not in SUPPORTED_EXPORT_FORMATS:
        raise ValueError(
            f"Unsupported export format '{export_format}'. Allowed formats: GLB, GLTF, OBJ."
        )

    src_path = resolve_mesh_path(mesh_filename)
    if not src_path:
        raise FileNotFoundError(f"Source mesh '{mesh_filename}' not found.")

    mesh = load_and_validate_mesh(src_path)

    # Resolve real texture files on disk (never fake missing maps)
    def resolve_tex(fname: Optional[str]) -> Optional[Path]:
        if not fname:
            return None
        p = TEXTURES_DIR / Path(fname).name
        return p if p.exists() and p.is_file() else None

    albedo_path = resolve_tex(texture_filename)
    normal_path = resolve_tex(normal_filename)
    rough_path = resolve_tex(roughness_filename)
    metal_path = resolve_tex(metalness_filename)

    has_any_texture = any([albedo_path, normal_path, rough_path, metal_path])
    if has_any_texture:
        export_mesh, has_uvs = _ensure_uvs(mesh)
    else:
        has_uvs = bool(
            hasattr(mesh.visual, "uv")
            and mesh.visual.uv is not None
            and len(mesh.visual.uv) == len(mesh.vertices)
        )
        export_mesh = mesh.copy()

    _ = export_mesh.vertex_normals

    roughness_val = float(np.clip(roughness_factor, 0.0, 1.0))
    metalness_val = float(np.clip(metalness_factor, 0.0, 1.0))
    color_factor = [1.0, 1.0, 1.0, 1.0] if albedo_path else _hex_to_rgba_factor(base_color or "#e2e8f0")

    base_stem = src_path.stem
    out_filename = f"{base_stem}.{fmt}"
    out_path = EXPORTS_DIR / out_filename

    embedded_textures: List[str] = []

    if fmt in {"glb", "gltf"}:
        albedo_img = Image.open(albedo_path).convert("RGBA") if albedo_path else None
        normal_img = Image.open(normal_path).convert("RGB") if normal_path else None
        mr_img = _pack_metallic_roughness_texture(
            rough_path,
            metal_path,
            fallback_size=albedo_img.size if albedo_img else (512, 512),
        )

        if albedo_img:
            embedded_textures.append("albedo")
        if normal_img:
            embedded_textures.append("normal")
        if mr_img:
            if rough_path:
                embedded_textures.append("roughness")
            if metal_path:
                embedded_textures.append("metalness")

        pbr_material = trimesh.visual.material.PBRMaterial(
            name="PolyGenPBRMaterial",
            baseColorTexture=albedo_img,
            normalTexture=normal_img,
            metallicRoughnessTexture=mr_img,
            metallicFactor=metalness_val,
            roughnessFactor=roughness_val,
            baseColorFactor=color_factor,
            doubleSided=False,
        )

        uv_data = (
            export_mesh.visual.uv
            if hasattr(export_mesh.visual, "uv") and export_mesh.visual.uv is not None
            else np.zeros((len(export_mesh.vertices), 2), dtype=np.float32)
        )
        export_mesh.visual = trimesh.visual.TextureVisuals(uv=uv_data, material=pbr_material)
        scene = trimesh.Scene({base_stem: export_mesh})

        if fmt == "glb":
            glb_bytes = trimesh_gltf.export_glb(scene, include_normals=True)
            with open(out_path, "wb") as f:
                f.write(glb_bytes)
        else:
            # Self-contained GLTF with embedded base64 buffers and textures
            gltf_files = trimesh_gltf.export_gltf(scene, include_normals=True, embed_buffers=True)
            gltf_content = gltf_files.get("model.gltf")
            if gltf_content is None:
                raise RuntimeError("Trimesh failed to produce model.gltf payload.")
            if isinstance(gltf_content, bytes):
                with open(out_path, "wb") as f:
                    f.write(gltf_content)
            else:
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(gltf_content)

    else:
        # OBJ export with companion MTL preserving colors, roughness/metalness, and relative texture maps
        mtl_filename = f"{base_stem}.mtl"
        mtl_path = EXPORTS_DIR / mtl_filename
        with open(mtl_path, "w", encoding="utf-8") as fm:
            fm.write("# PolyGen Week 4 Exported Material\n")
            fm.write(f"newmtl PolyGenPBRMaterial\n")
            fm.write(f"Ka 0.2000 0.2000 0.2000\n")
            fm.write(f"Kd {color_factor[0]:.4f} {color_factor[1]:.4f} {color_factor[2]:.4f}\n")
            fm.write(f"Ks {metalness_val:.4f} {metalness_val:.4f} {metalness_val:.4f}\n")
            fm.write(f"Ns {max(1.0, (1.0 - roughness_val) * 128.0):.2f}\n")
            fm.write(f"Pr {roughness_val:.4f}\n")
            fm.write(f"Pm {metalness_val:.4f}\n")
            fm.write("d 1.0000\n")
            fm.write("illum 2\n")
            if albedo_path:
                fm.write(f"map_Kd ../textures/{albedo_path.name}\n")
                embedded_textures.append("albedo")
            if normal_path:
                fm.write(f"map_Bump ../textures/{normal_path.name}\n")
                embedded_textures.append("normal")
            if rough_path:
                fm.write(f"map_Pr ../textures/{rough_path.name}\n")
                embedded_textures.append("roughness")
            if metal_path:
                fm.write(f"map_Pm ../textures/{metal_path.name}\n")
                embedded_textures.append("metalness")

        uvs = export_mesh.visual.uv if has_uvs else None
        normals = export_mesh.vertex_normals
        has_vn = normals is not None and len(normals) == len(export_mesh.vertices)

        with open(out_path, "w", encoding="utf-8") as f:
            f.write("# PolyGen Week 4 Exported OBJ Asset\n")
            f.write(f"# Source: {src_path.name}\n")
            f.write(f"# Vertices: {len(export_mesh.vertices)}, Faces: {len(export_mesh.faces)}\n\n")
            f.write(f"mtllib {mtl_filename}\n")
            f.write(f"o {base_stem}\n")
            f.write("usemtl PolyGenPBRMaterial\n\n")

            for v in export_mesh.vertices:
                f.write(f"v {v[0]:.5f} {v[1]:.5f} {v[2]:.5f}\n")
            f.write("\n")

            if uvs is not None:
                for uv in uvs:
                    f.write(f"vt {uv[0]:.5f} {uv[1]:.5f}\n")
                f.write("\n")

            if has_vn:
                for vn in normals:
                    f.write(f"vn {vn[0]:.4f} {vn[1]:.4f} {vn[2]:.4f}\n")
                f.write("\n")

            for face in export_mesh.faces:
                v1, v2, v3 = int(face[0]) + 1, int(face[1]) + 1, int(face[2]) + 1
                if uvs is not None and has_vn:
                    f.write(f"f {v1}/{v1}/{v1} {v2}/{v2}/{v2} {v3}/{v3}/{v3}\n")
                elif uvs is not None:
                    f.write(f"f {v1}/{v1} {v2}/{v2} {v3}/{v3}\n")
                elif has_vn:
                    f.write(f"f {v1}//{v1} {v2}//{v2} {v3}//{v3}\n")
                else:
                    f.write(f"f {v1} {v2} {v3}\n")

    elapsed_ms = round((time.time() - start_time) * 1000, 2)
    file_size = out_path.stat().st_size if out_path.exists() else 0

    logger.info(
        f"Exported '{src_path.name}' -> '{out_filename}' ({fmt.upper()}, "
        f"{file_size} bytes, textures={embedded_textures}) in {elapsed_ms}ms"
    )

    return {
        "success": True,
        "source_filename": src_path.name,
        "export_filename": out_filename,
        "export_path": str(out_path),
        "format": fmt.upper(),
        "export_url": f"/api/exports/{out_filename}",
        "download_url": f"/api/exports/{out_filename}?download=true",
        "file_size": file_size,
        "vertex_count": int(len(export_mesh.vertices)),
        "face_count": int(len(export_mesh.faces)),
        "has_uvs": has_uvs,
        "embedded_textures": embedded_textures,
        "material": {
            "roughness": roughness_val,
            "metalness": metalness_val,
            "base_color_factor": color_factor,
        },
        "export_time_ms": elapsed_ms,
    }
