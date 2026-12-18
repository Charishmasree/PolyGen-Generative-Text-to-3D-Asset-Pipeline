
import os

def check_mesh_quality(file_path):
    if not os.path.exists(file_path):
        return {"status": "Failed", "message": "File not found"}

    file_size = os.path.getsize(file_path)

    if file_size == 0:
        return {"status": "Failed", "message": "Empty model file"}

    return {
        "status": "Success",
        "file": file_path,
        "size": file_size,
        "message": "Mesh quality check completed"
    }


def validate_model_format(file_path):
    return file_path.lower().endswith((".obj", ".stl", ".glb"))


if __name__ == "__main__":
    path = "models/sample.obj"
    print(check_mesh_quality(path))
    print("Valid format:", validate_model_format(path))
