
import os
import json

def export_model_info(model_name, vertices, faces):
    os.makedirs("exports", exist_ok=True)

    model_info = {
        "model_name": model_name,
        "vertices": vertices,
        "faces": faces,
        "format": "OBJ",
        "status": "Exported successfully"
    }

    file_path = os.path.join("exports", model_name + ".json")

    with open(file_path, "w") as file:
        json.dump(model_info, file, indent=4)

    print("Model information exported successfully")
    return file_path


def read_model_info(file_path):
    with open(file_path, "r") as file:
        return json.load(file)


if __name__ == "__main__":
    path = export_model_info("sample_model", 1200, 800)
    print(read_model_info(path))
