# 3D Museum Enhanced — OpenGL Edition

## Setup (Windows / VS Code)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```
If activation is blocked:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Run
```powershell
python main.py
```
or `python main_gl.py`.

## Controls
- W/S: move forward/back
- A/D: strafe left/right
- Arrow keys: look around
- Hold left mouse button and drag: look around
- +/-: adjust field of view
- M: toggle minimap
- R: reset camera
- Dekati objek atau klik objek: tampilkan judul & keterangan karya
- ESC: exit

## Requirements
- Python 3.10+
- GPU / driver supporting OpenGL 3.3 Core
- No Numba required

This is a clean enhanced OpenGL implementation scaffold. To preserve all unique original museum exhibits and project assets, merge the original project's scene-specific models and textures into `build_scene()` and `assets/` after checking the original source.
