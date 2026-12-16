# Panduan Menjalankan MediVeil

Panduan singkat untuk menyisipkan data rekam medis, mengekstraknya, dan menguji ketahanan citra stego.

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

1. Pilih **Citra medis (carrier)** berformat PNG/BMP/TIFF/JPEG. Grayscale (X-ray/CT/MRI) atau berwarna (mis. citra kulit). Untuk record penuh, gunakan 1024x1024 atau lebih besar; 1917x1078 sudah diuji.
2. Isi form data pasien fiktif: **nama pasien, no. rekam medis, usia, jenis kelamin, diagnosis, hasil laboratorium, catatan**.
3. Isi **Password** bila ingin enkripsi AES-256-GCM. Password juga menentukan urutan pasangan piksel.
4. Klik **Sisipkan Data Rekam Medis**.
5. Setelah berhasil, lihat jumlah bit terpakai/kapasitas lalu klik **Unduh stego_medis.png**.

Output selalu PNG lossless. Mode mengikuti input: grayscale tetap grayscale, berwarna tetap berwarna (alpha dibuang).

## 5. Alur Ekstrak

1. Unggah **Citra stego medis** hasil langkah sebelumnya.
2. Masukkan **Password** yang sama (kosongkan jika saat sisip tidak memakai password).
3. Klik **Ekstrak Data Rekam Medis**.
4. Periksa:
   - Data terekstrak / gagal
   - SHA-256 valid / tidak cocok
   - Terenkripsi / plain
   - Field pasien: nama, no. RM, usia, jenis kelamin, diagnosis, hasil lab, catatan

Jika hash tidak cocok: password salah, data rusak, atau citra dimodifikasi/dikompresi.

## 6. Alur Ketahanan

1. Siapkan **citra stego asli** (hasil tab Sisipkan).
2. Kompres atau modifikasi file itu **di luar aplikasi**, misalnya simpan ulang sebagai JPEG atau PNG kualitas lebih rendah.
3. Unggah kedua file: **Citra stego asli** dan **Citra setelah dikompresi/dimodifikasi**.
4. Isi password bila ada.
5. Klik **Bandingkan Ketahanan**.
6. Baca hasil:
   - **Verdict**: `utuh`, `pesan_sama`, `berbeda`, `tidak_terverifikasi`, `gagal_ekstraksi`, atau `original_invalid`.
   - **Citra asli**: ekstraksi berhasil/gagal dan SHA-256 valid.
   - **Citra termodifikasi**: ekstraksi, SHA-256, dan BER bila pesan masih bisa dipulihkan.
   - **Perbedaan citra**: PSNR, MSE, persentase piksel berubah, dan diff heatmap.

DCT-QIM tahan terhadap JPEG dan noise ringan; resize berat atau noise besar masih bisa merusak payload. Hash gagal atau header tidak terbaca adalah hasil yang mungkin terjadi.

## 7. Troubleshooting

| Masalah | Solusi |
| --- | --- |
| `ModuleNotFoundError: No module named 'app'` | Jalankan dari folder `backend` atau pakai `npm run backend`. |
| Kapasitas tidak cukup | Gunakan citra lebih besar, ringkas catatan/hasil lab, atau pilih citra dengan lebih banyak area bertekstur. |
| Ekstraksi gagal padahal data ada | Pastikan password sama dan mode citra tidak berubah (grayscale jangan disimpan ulang sebagai RGB). |
| Hash tidak cocok | Password salah atau citra dimodifikasi/dikompresi. |
| Port 8000/5173 dipakai | Hentikan proses lain atau ganti port; sesuaikan proxy di `frontend/vite.config.ts` bila port backend berubah. |

## 8. Batasan dan Etika

- Metode utama differential DCT-QIM dengan Reed-Solomon; tidak ada ROI masking atau perbandingan metode.
- Gaussian berat (sigma 10) dan resize 50% masih bisa gagal.
- Belum mendukung DICOM; input PNG/BMP/TIFF/JPEG, output PNG.
- Gunakan data pasien fiktif.
- Jangan menyimpan password di citra atau log.
- Simpan citra asli untuk diagnosis; citra stego adalah salinan transmisi.
