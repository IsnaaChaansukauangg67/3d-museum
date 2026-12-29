"""Pemuat aset .png dan .glb untuk 3D Museum."""
from pathlib import Path
import numpy as np
import pygame
import trimesh
from PIL import Image

DIR = Path(__file__).parent / "assets"

VS = """#version 330
in vec3 in_position;
in vec2 in_uv;
uniform mat4 mvp;
out vec2 v_uv;
void main(){ v_uv=in_uv; gl_Position=mvp*vec4(in_position,1.0); }
"""
FS = """#version 330
in vec2 v_uv;
uniform sampler2D tex;
out vec4 fragColor;
void main(){ fragColor=texture(tex,v_uv); }
"""

def make_vao(ctx, prog, data):
    vbo = ctx.buffer(np.asarray(data, dtype="f4").tobytes())
    return ctx.vertex_array(prog, [(vbo, "3f 2f", "in_position", "in_uv")])

def quad(bl, br, tr, tl):
    a, b, c, d = (*bl, 0, 0), (*br, 1, 0), (*tr, 1, 1), (*tl, 0, 1)
    return [a, b, c, a, c, d]

def surface_texture(ctx, surf):
    return ctx.texture(surf.get_size(), 4, pygame.image.tostring(surf, "RGBA", True))

def load_painting(ctx, prog, filename, side, z):
    """side: 1 = dinding di X positif, -1 = dinding di X negatif."""
    path = DIR / filename
    if not path.exists():
        print(f"Aset tidak ditemukan: {path}")
        return []
    x = side * 7.65
    z0, z1 = z + side * 0.86, z - side * 0.86
    verts = quad((x, 1.725, z0), (x, 1.725, z1), (x, 2.975, z1), (x, 2.975, z0))
    tex = surface_texture(ctx, pygame.image.load(str(path)))
    return [(make_vao(ctx, prog, verts), tex)]

def load_glb(ctx, prog, filename, position, height, rot_y=0.0):
    path = DIR / filename
    if not path.exists():
        print(f"Aset tidak ditemukan: {path}")
        return []
    scene = trimesh.load(path, force="scene")
    low, high = scene.bounds
    scale = height / (high[1] - low[1])
    pivot = np.array([(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2])
    c, s = np.cos(rot_y), np.sin(rot_y)
    rot = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    parts = []
    for mesh in scene.dump():
        pos = ((mesh.vertices - pivot) * scale) @ rot.T + position
        uv = getattr(mesh.visual, "uv", None)
        mat = getattr(mesh.visual, "material", None)
        img = getattr(mat, "baseColorTexture", None) or getattr(mat, "image", None)
        if uv is None or img is None:
            color = getattr(mat, "main_color", (180, 160, 130, 255))
            img = Image.new("RGBA", (1, 1), tuple(int(c) for c in color))
            uv = np.zeros((len(pos), 2))
        img = img.convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        tex = ctx.texture(img.size, 4, img.tobytes())
        data = np.hstack([pos, uv])[mesh.faces.reshape(-1)]
        parts.append((make_vao(ctx, prog, data), tex))
    return parts