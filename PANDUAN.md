# Panduan Menjalankan MediVeil

Panduan ini mencakup setup, menjalankan aplikasi, dan alur penggunaan dari **Sisipkan** sampai **Perbandingan**.

> MediVeil adalah prototipe akademik. Gunakan **data pasien fiktif** dan citra medis berlisensi terbuka. Jangan memakai data pasien asli.

## 1. Prasyarat

- Python 3.10+
- Node.js 18+ dan npm
- Git (opsional)

Tidak perlu FFmpeg; fitur audio/video sudah dihapus.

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

Terminal 1 - backend:

```powershell
npm run backend
```

Terminal 2 - frontend:

```powershell
npm run frontend
```

Akses:

- UI: <http://127.0.0.1:5173>
- API docs: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/api/health>

Command lain:

```powershell
npm run test     # test backend
npm run build    # build frontend
```

## 4. Alur Sisipkan

1. Pilih **Citra medis (carrier)** berformat PNG/BMP/TIFF/JPEG. Grayscale (X-ray/CT/MRI) atau berwarna (mis. citra kulit); ukuran 128x128 atau lebih besar disarankan. Output mengikuti mode input: grayscale tetap grayscale, berwarna tetap berwarna (alpha dibuang).
2. Opsional: unggah **Mask ROI** (wajib jika memilih mode ROI manual).
3. Isi data pasien fiktif: nama, no. rekam medis, usia, jenis kelamin, diagnosis, hasil lab, dan catatan.
4. Pilih **Metode**:
   - `Hybrid PVD-LSB` (default)
   - `PVD`
   - `LSB`
5. Pilih **ROI**:
   - `Auto (Otsu)` - area gelap dianggap ROI.
   - `Manual (mask)` - putih pada mask berarti ROI.
   - `Tanpa ROI` - seluruh citra dipakai.
6. Pilih **ECC**:
   - `Tanpa ECC`
   - `Reed-Solomon` lalu isi **Parity RS** (1-64).
7. Isi **Password** bila ingin enkripsi AES-256-GCM. Password juga menentukan urutan pasangan piksel.
8. Tunggu preview kapasitas: jumlah bit, persentase ROI, dan overlay area yang dilindungi.
9. Klik **Sisipkan Data Rekam Medis**.
10. Periksa PSNR/MSE/SSIM/bpp, lalu klik **Unduh stego_medis.png**.

Output selalu PNG lossless.

## 5. Alur Ekstrak

1. Unggah **Citra stego medis**.
2. Jika saat sisip memakai ROI manual, unggah **mask yang sama**.
3. Pilih **Metode**:
   - `Auto (coba semua)` - disarankan.
   - Atau pilih metode spesifik.
4. Pilih **ROI** yang sama seperti saat sisip.
5. Masukkan **Password** yang sama.
6. Klik **Ekstrak Data Rekam Medis**.
7. Periksa badge:
   - Data terekstrak / gagal
   - SHA-256 valid / tidak cocok
   - Terenkripsi / plain
   - Metode yang terdeteksi

Jika hash tidak cocok, data rusak, password salah, atau citra telah dimodifikasi.

## 6. Alur Analisis

1. Unggah **Citra asli** dan **Citra stego**.
2. Opsional: unggah mask ROI, isi password, pilih metode/ROI.
3. Klik **Analisis Kualitas**.
4. Baca:
   - PSNR, MSE, SSIM, bpp
   - Status payload dan SHA-256
   - Diff heatmap (perubahan diperbesar)
   - Daftar warning

Interpretasi singkat: PSNR di atas 40 dB baik, di atas 50 dB sangat baik; SSIM mendekati 1 berarti sangat mirip.

## 7. Alur Ketahanan

1. Unggah **Citra stego medis** yang memang bisa diekstrak.
2. Isi password, pilih **Metode** (tidak tersedia mode auto), dan ROI.
3. Centang serangan:
   - JPEG q90 / q70 / q50
   - Gaussian noise (0.001 / 0.01)
   - Salt & pepper (1% / 5%)
   - Resize 50%
   - Crop 10%
4. Klik **Uji Ketahanan**.
5. Baca tabel:
   - **Header**: paket masih bisa dibaca atau tidak.
   - **Hash**: SHA-256 masih cocok atau tidak.
   - **BER**: persentase bit payload yang berubah.
   - **Catatan**: penyebab kegagalan.

LSB/PVD memang rapuh terhadap kompresi lossy. Bandingkan hasil sebelum dan sesudah Reed-Solomon.

## 8. Alur Perbandingan

1. Unggah **Citra medis (carrier)** dan opsional mask ROI.
2. Isi data pasien yang sama seperti saat sisip.
3. Isi password, pilih ROI, dan parity RS.
4. Centang varian yang dibandingkan:
   - `LSB murni`
   - `PVD murni`
   - `Hybrid PVD-LSB`
   - `Hybrid + Reed-Solomon`
5. Klik **Jalankan Perbandingan**.
6. Bandingkan tabel:
   - Kapasitas (bit) dan bpp
   - PSNR dan SSIM
   - Waktu embed dan extract
   - Status ekstraksi

## 9. Eksperimen massal via CLI (opsional)

Unduh dataset MedMNIST:

```powershell
npm run dataset -- list
npm run dataset -- download --name pneumoniamnist_128
npm run dataset -- info --name pneumoniamnist_128

# citra kulit berwarna
npm run dataset -- download --name dermamnist_128
npm run dataset -- info --name dermamnist_128
```

Jalankan eksperimen:

```powershell
npm run experiment -- --images 10 --sizes 100,500,1000,max `
  --methods lsb,pvd,hybrid,hybrid-ecc --attacks jpeg90,jpeg70,resize50

# DermaMNIST berwarna
npm run experiment -- --dataset dermamnist_128 --images 10 `
  --sizes 100,500 --methods lsb,pvd,hybrid,hybrid-ecc --roi auto
```

Output di `results/<timestamp>/`:

- `experiment.csv`
- `summary.md`
- `summary.csv`
- `report.html`
- `diffs/`

Dataset disimpan di `data/`. Kedua folder di-gitignore.

## 10. Catatan dan Troubleshooting

| Masalah | Solusi |
| --- | --- |
| `ModuleNotFoundError: No module named 'app'` | Jalankan dari folder `backend` atau pakai `npm run backend`. |
| Kapasitas tidak cukup | Kurangi ukuran data, pilih metode lain, atau kurangi area ROI. |
| Ekstraksi gagal padahal data ada | Pastikan password, metode, mode ROI, dan mask sama seperti saat sisip. Coba metode `Auto`. Pastikan mode citra tidak berubah (grayscale jangan disimpan ulang sebagai RGB). |
| Hash tidak cocok | Password salah atau citra dimodifikasi/dikompresi. |
| Mask manual ditolak | Ukuran mask harus sama dengan citra dan mode ROI harus `Manual`. |
| Port 8000/5173 dipakai | Hentikan proses lain atau ganti port; jika port backend berubah, sesuaikan proxy di `frontend/vite.config.ts`. |
| Dataset tidak ditemukan | Jalankan `npm run dataset -- download --name pneumoniamnist_128`. |
| Unduhan dataset lambat | Ulangi perintah; file diverifikasi MD5. Alternatif: unduh manual dari Zenodo ke `data/`. |

### Batasan penting

- LSB/PVD rapuh terhadap kompresi lossy, resize, dan noise.
- Auto-ROI adalah heuristik Otsu, bukan segmentasi organ.
- Belum mendukung DICOM; input PNG/BMP/TIFF/JPEG, output PNG.
- Citra berwarna: alpha dibuang; mode citra (grayscale/RGB) harus sama saat ekstraksi.
- Header hanya dilindungi CRC-8, bukan tanda tangan kriptografis.
- Steganalisis tidak dibahas.
- Bukan sistem produksi rumah sakit.

### Etika

- Gunakan data pasien fiktif.
- Jangan menyimpan password di citra atau log.
- Simpan citra asli untuk diagnosis; citra stego adalah salinan transmisi.
