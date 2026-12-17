# Panduan Menjalankan MediVeil

Panduan singkat untuk menyisipkan data rekam medis, mengekstraknya, menguji ketahanan, dan membandingkan metode.

> Gunakan **data pasien fiktif** dan citra medis berlisensi terbuka. Ini prototipe akademik, bukan sistem klinis.

## 1. Prasyarat

- Python 3.10+
- Node.js 18+ dan npm

## 2. Setup awal

Dari root repo:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
cd ..
```

## 3. Menjalankan aplikasi

Buka dua terminal, keduanya dari root repo.

Terminal 1:

```powershell
npm run backend
```

Terminal 2:

```powershell
npm run frontend
```

Buka:

- UI: <http://127.0.0.1:5173>
- API docs: <http://127.0.0.1:8000/docs>

## 4. Alur Sisipkan

1. Pilih **jenis pemeriksaan**:
   - **Dalam tubuh (X-ray)** - default; hanya menerima citra grayscale.
   - **Luar tubuh (warna)** - hanya menerima citra berwarna (RGB).
   Jika mode tidak cocok, unggahan ditolak (422).
2. Pilih **Citra medis (carrier)** PNG/BMP/TIFF/JPEG. Untuk record penuh, gunakan 1024x1024 atau lebih besar.
3. Isi form pasien fiktif: nama, no. rekam medis, usia, jenis kelamin, diagnosis, hasil laboratorium, catatan.
4. Pilih **Metode**: DCT-QIM (default), Hybrid PVD-LSB, PVD, atau LSB.
5. Isi **Parity Reed-Solomon** (0 = tanpa ECC) dan **Password** bila ingin enkripsi AES-256-GCM.
6. Atur **ROI**:
   - `Auto (Otsu)` - area gelap dianggap ROI.
   - `Manual (mask)` - unggah mask PNG hitam/putih (putih = dilindungi).
   - `Tanpa ROI`.
7. Setelah citra dipilih, preview menampilkan kapasitas, persentase ROI, dan overlay.
8. Klik **Sisipkan Data Rekam Medis**, lalu unduh `stego_medis.png`.

Output PNG lossless; mode mengikuti input (alpha dibuang).

## 5. Alur Ekstrak

1. Unggah **Citra stego medis**.
2. Pilih **Metode** (`Auto` disarankan) dan masukkan **Password**.
3. Pilih **ROI** yang sama seperti saat menyisipkan. Untuk mode manual, unggah mask yang sama.
4. Klik **Ekstrak Data Rekam Medis**.
5. Periksa badge: data terekstrak, SHA-256, terenkripsi/plain, metode, dan mode citra (`Grayscale (dalam tubuh)` / `Warna (luar tubuh)`), lalu field pasien.

## 6. Alur Ketahanan

1. Siapkan **citra stego asli** (hasil tab Sisipkan).
2. Kompres atau modifikasi file itu **di luar aplikasi** (mis. simpan ulang sebagai JPEG/PNG kualitas lebih rendah, resize, crop, atau tambah noise).
3. Unggah **Citra stego asli** dan **Citra setelah dikompresi/dimodifikasi**.
4. Isi password, pilih **Metode** (Auto atau spesifik), dan ROI bila perlu.
5. Klik **Bandingkan Ketahanan**.
6. Baca verdict, status hash kedua file, BER, PSNR/MSE, dan diff heatmap.

DCT-QIM jauh lebih tahan JPEG daripada LSB, tetapi serangan berat tetap bisa merusak payload.

## 7. Alur Perbandingan

1. Unggah satu **Citra medis (carrier)**.
2. Isi form pasien, password, parity RS, dan ROI.
3. Centang metode yang dibandingkan: LSB, PVD, Hybrid PVD-LSB, DCT-QIM.
4. Klik **Jalankan Perbandingan**.
5. Bandingkan tabel: kapasitas, bpp, PSNR, SSIM, BER, waktu embed/extract, dan status.
6. Klik **Ekspor CSV** bila ingin menyimpan hasilnya.

## 8. Benchmark CLI (opsional)

```powershell
& .\.venv\Scripts\python.exe backend\tools\benchmark.py `
  --dir docs --size 1024 --images 1 `
  --methods lsb,pvd,hybrid,dct-qim --attacks none,jpeg70,resize80,crop10
```

Atau dari MedMNIST lokal:

```powershell
& .\.venv\Scripts\python.exe backend\tools\benchmark.py `
  --npz data\pneumoniamnist_128.npz --size 1024 --images 3
```

Output di `results/benchmark/<timestamp>/`: `benchmark.csv` dan `summary.md`.

## 9. Troubleshooting

| Masalah | Solusi |
| --- | --- |
| `ModuleNotFoundError: No module named 'app'` | Jalankan dari folder `backend` atau pakai `npm run backend`. |
| "Mode X-ray hanya menerima citra grayscale" | Konversi citra ke grayscale, atau pilih Luar tubuh (warna). |
| "Mode luar tubuh membutuhkan citra berwarna" | Pakai citra RGB, atau pilih X-ray untuk citra grayscale. |
| Kapasitas tidak cukup | Gunakan citra lebih besar, kurangi area ROI, ringkas catatan/hasil lab, atau pilih metode lain. |
| Mode ROI manual menolak request | Unggah mask PNG yang ukurannya sama dengan citra. |
| Ekstraksi gagal padahal data ada | Pastikan password, metode, mode ROI, dan mask sama seperti saat menyisipkan; coba metode `Auto`. |
| Hash tidak cocok | Password salah atau citra dimodifikasi/dikompresi. |
| Port 8000/5173 dipakai | Hentikan proses lain atau ganti port; sesuaikan proxy di `frontend/vite.config.ts` bila port backend berubah. |

## 10. Batasan dan Etika

- Metode default DCT-QIM dengan Reed-Solomon; LSB/PVD/Hybrid tersedia untuk pembanding.
- ROI memakai heuristik Otsu, bukan segmentasi organ.
- Gaussian berat, salt-pepper berat, dan resize/crop ekstrem masih bisa merusak payload.
- Belum mendukung DICOM; input PNG/BMP/TIFF/JPEG, output PNG.
- Gunakan data pasien fiktif.
- Jangan menyimpan password di citra atau log.
- Simpan citra asli untuk diagnosis; citra stego adalah salinan transmisi.
