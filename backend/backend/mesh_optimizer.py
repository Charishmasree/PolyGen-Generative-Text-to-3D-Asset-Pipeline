
import trimesh

def optimize_mesh(input_file, output_file):
    mesh = trimesh.load(input_file)

    if mesh.is_empty:
        print("Mesh is empty")
        return False

    mesh.remove_duplicate_faces()
    mesh.remove_degenerate_faces()
    mesh.remove_unreferenced_vertices()

    mesh.export(output_file)

    print("Mesh optimization completed")
    return True


def get_mesh_details(file_path):
    mesh = trimesh.load(file_path)
    return {
        "vertices": len(mesh.vertices),
        "faces": len(mesh.faces),
        "is_watertight": mesh.is_watertight
    }
