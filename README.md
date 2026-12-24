# Museum Virtual Wireframe: Viewing, Kamera, Proyeksi, dan Clipping 3D

## Deskripsi
Aplikasi 3D wireframe berupa ruang museum (dinding, kolom, patung, bingkai lukisan)
yang dapat dijelajahi dengan kamera orang pertama. Seluruh pipeline grafika 3D
dihitung sendiri tanpa library 3D; Pygame hanya dipakai untuk membuka jendela
dan menggambar garis 2D.

## Konsep yang Diterapkan
1. Viewing (kamera): matriks view dari posisi, yaw, dan pitch
2. Proyeksi: perspektif dan ortografik (matriks 4x4)
3. Clipping 3D: Liang-Barsky terhadap 6 bidang frustum di ruang clip
4. Pembagian w dan transformasi viewport ke piksel layar
5. Tabrakan sederhana (AABB) dan denah (minimap) dengan visualisasi frustum

## Kontrol
| Tombol | Fungsi |
|---|---|
| W A S D | Maju / geser kiri / mundur / geser kanan |
| Panah | Menoleh dan mendongak |
| P | Ganti proyeksi perspektif / ortografik |
| C | Clipping aktif / mati |
| X | Tabrakan aktif / mati |
| - dan = | Kurangi / tambah FOV |
| [ dan ] | Kurangi / tambah near plane |
| M, H, R, ESC | Denah, bantuan, reset, keluar |

## Cara Menjalankan
```bash
pip install -r requirements.txt
python main.py
```
Catatan: untuk Python 3.14 ke atas gunakan `pip install pygame-ce`.

## Anggota Kelompok
- Nama 1 (NIM)
- Nama 2 (NIM)
