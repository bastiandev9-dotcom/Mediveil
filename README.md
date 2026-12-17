# MediVeil

**Menyembunyikan pesan terenkripsi di dalam citra medis dengan differential DCT-QIM dan Reed-Solomon, lengkap dengan uji ketahanan.**

## Studi Kasus

Citra medis dan data pasien sering dikirim antar rumah sakit, laboratorium, atau layanan telemedicine melalui jaringan publik. Dua risiko utamanya:

- **Kerahasiaan dan integritas**: data bisa disadap atau dimodifikasi.
- **Ketidaksesuaian identitas**: citra bisa tertukar dengan pasien lain bila terpisah dari datanya.

MediVeil menyisipkan pesan ke dalam piksel citra medis itu sendiri. Pesan dienkripsi bila password diisi, dan integritasnya diverifikasi dengan SHA-256 saat diekstrak.

> Prototipe akademik. Gunakan **data pasien fiktif** dan citra medis berlisensi terbuka. Bukan pengganti standar keamanan klinis.

## Fitur

| Modul | Kemampuan |
| --- | --- |
| **Sisipkan** | Data rekam medis (nama, no. RM, usia, jenis kelamin, diagnosis, hasil lab, catatan) ke citra medis grayscale atau berwarna dengan DCT-QIM robust. Output PNG lossless, mode mengikuti input. |
| **Ekstrak** | Pulihkan data rekam medis dan verifikasi SHA-256. |
| **Keamanan** | AES-256-GCM + PBKDF2-HMAC-SHA256 (200.000 iterasi) bila password diisi. |
| **Ketahanan** | Bandingkan citra stego asli dengan hasil kompresi manual: status ekstraksi, hash, BER, PSNR/MSE, dan diff heatmap. |
| **ROI masking** | Auto (Otsu per blok 8x8) atau mask manual. Area ROI tidak dipakai untuk menyisipkan data. |
| **Perbandingan** | LSB, PVD, Hybrid PVD-LSB, dan DCT-QIM pada satu citra: PSNR, SSIM, kapasitas, BER, waktu; ekspor CSV. |
| **Antarmuka** | React + Vite + Tailwind, empat tab: Sisipkan, Ekstrak, Ketahanan, Perbandingan. |

## Metode

### Alur singkat

1. Data rekam medis (JSON) diubah ke UTF-8, dihitung SHA-256-nya, lalu dienkripsi **AES-256-GCM** dengan kunci turunan **PBKDF2-HMAC-SHA256** (200.000 iterasi) bila password diisi.
2. Paket dibentuk: header berulang + salt + nonce + hash + payload.
3. Body paket diberi **Reed-Solomon**, lalu bit-nya diinterleave.
4. Pasangan blok 8x8 diurutkan dari pusat keluar; tiap pasangan membawa bit lewat **selisih koefisien DCT** (DC, (0,1), (1,0)) dengan **QIM**.
5. Paket yang sama direplikasi di beberapa **cincin konsentris**; ekstraksi mencoba tiap cincin.
6. Ekstraksi membalik urutan: baca header, ambil body, deinterleave, koreksi ECC, dekripsi, lalu cocokkan SHA-256.

Metode yang dapat dipilih: **LSB**, **PVD**, **Hybrid PVD-LSB** (pair engine), dan **differential DCT-QIM**. Bila ROI diaktifkan, pasangan piksel/blok yang menyentuh area ROI dilewati.

### Format paket

Header diulang 3 kali per bit dan dipilih dengan majority vote, sehingga beberapa bit error tidak langsung menggagalkan ekstraksi.

| Bagian | Ukuran | Isi |
| --- | --- | --- |
| Magic | 4 | `VCM1` |
| Version | 1 | versi format |
| Flags | 1 | bit0 = terenkripsi |
| ECC | 1 | 0 = none, 1 = Reed-Solomon |
| Parity | 1 | jumlah byte parity RS |
| Body length | 4 | panjang body (little-endian) |
| CRC-8 | 1 | checksum field header |
| Salt / Nonce | 16 + 12 | hanya bila terenkripsi |
| SHA-256 | 32 | hash dari plaintext asli |
| Sealed payload | variabel | ciphertext + tag GCM (atau plaintext) |

### Differential DCT-QIM

Citra dibagi menjadi blok 8x8. Untuk setiap pasangan blok bertetangga, satu bit disisipkan ke **selisih koefisien DCT** (DC, (0,1), dan (1,0)) menggunakan Quantization Index Modulation. Karena yang dimodifikasi adalah selisih, metode ini jauh lebih tahan terhadap blur, perubahan kecerahan, noise, dan kompresi dibanding LSB.

Urutan pasangan blok diacak deterministik dari password, lalu dibagi menjadi cincin konsentris. Setiap cincin memuat salinan paket yang sama: crop tepi menghancurkan cincin luar, tetapi cincin dalam tetap utuh.

### Reed-Solomon

Body paket dilindungi Reed-Solomon (parity 192) lalu diinterleave. ECC mengoreksi byte yang rusak akibat noise/kompresi; interleaving menyebar burst error. Header memakai repetition 3x + CRC-8 agar bisa dibaca sebelum panjang body diketahui.

### Uji ketahanan

Uji dilakukan **manual**: Anda mengompres atau memodifikasi file stego di luar aplikasi (misalnya simpan ulang sebagai JPEG atau PNG kualitas lebih rendah), lalu mengunggah dua file:

1. citra stego asli,
2. citra hasil kompresi/modifikasi.

Aplikasi membandingkan keduanya dan melaporkan:

- **Original**: ekstraksi berhasil/gagal dan SHA-256 valid.
- **Modified**: ekstraksi berhasil/gagal, SHA-256 valid, dan BER terhadap pesan asli bila pesan masih bisa dipulihkan.
- **Perbedaan citra**: ukuran sama, PSNR, MSE, persentase piksel berubah, dan diff heatmap.
- **Verdict**: `utuh`, `pesan_sama`, `berbeda`, `tidak_terverifikasi`, `gagal_ekstraksi`, atau `original_invalid`.

Hasil pada citra uji 1917x1078 (record penuh, PSNR sekitar 43 dB): JPEG q90-q50, Gaussian sigma 5, salt-pepper 1% (dengan median filter), resize 80-70%, dan crop 5-20% berhasil utuh. Gaussian sigma 10 dan resize 50% masih gagal.

## Struktur Proyek

```
backend/
  app/
    main.py                 # FastAPI app
    schemas.py              # model request/response
    temp.py                 # penyimpanan file sementara
    core/
      bits.py               # konversi bit/byte
      crypto.py             # AES-256-GCM, PBKDF2, SHA-256, seed PRNG
      packet.py             # format paket + verifikasi
      prng.py               # urutan pasangan blok
      lsb.py                # primitif LSB per pasangan
      pvd.py                # tabel & primitif PVD
      pair_engine.py        # engine LSB / PVD / Hybrid
      stego.py              # engine LSB (baseline)
      dct.py  qim.py        # DCT 8x8 dan Quantization Index Modulation
      interleave.py         # interleaving bit
      ecc.py                # Reed-Solomon
      pipeline.py           # framing payload bersama
      robust.py             # pipeline differential DCT-QIM
      roi.py                # Otsu, mask manual, overlay
      methods.py            # dispatcher empat metode
      metrics.py            # BER, MSE, PSNR, SSIM, diff heatmap
      medical.py            # orkestrasi kasus medis
    routes/
      medical.py            # endpoint /api/medical/*
  tools/
    benchmark.py            # benchmark multi-citra
  tests/
frontend/
  src/
    api.ts  App.tsx  Dropzone.tsx
    components/  hooks/  pages/
```

## Prasyarat

- Python 3.10+
- Node.js 18+ dan npm

## Setup & Menjalankan

Dari root repo:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
cd ..
```

Jalankan di dua terminal:

```powershell
npm run backend    # http://127.0.0.1:8000  (docs: /docs)
npm run frontend   # http://127.0.0.1:5173
```

Command lain:

```powershell
npm run test       # pytest backend
npm run build      # build frontend
```

## API

Semua endpoint medis menerima `multipart/form-data`.

| Endpoint | Fungsi |
| --- | --- |
| `GET /api/health` | status server |
| `POST /api/medical/preview` | kapasitas, rasio ROI, mask & overlay |
| `POST /api/medical/embed` | sisipkan data rekam medis, hasilkan PNG stego |
| `POST /api/medical/extract` | ekstrak dan verifikasi data rekam medis |
| `POST /api/medical/robustness` | bandingkan stego asli dengan hasil kompresi manual |
| `POST /api/medical/compare-methods` | bandingkan beberapa metode pada satu citra |
| `GET /api/medical/download/{name}` | unduh file hasil |

Contoh:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/medical/embed `
  -F "file=@citra.png" `
  -F 'patient_json={"name":"Pasien Fiktif","medical_record_id":"RM-001","age":45,"sex":"L","diagnosis":"Observasi","lab_results":"-","notes":"-"}' `
  -F "password=rahasia" -F "method=dct-qim" -F "parity=128" -F "exam_type=internal"

curl.exe -X POST http://127.0.0.1:8000/api/medical/extract `
  -F "file=@stego_medis.png" -F "password=rahasia"

curl.exe -X POST http://127.0.0.1:8000/api/medical/robustness `
  -F "file=@stego_medis.png" -F "modified=@stego_terkompresi.png"

curl.exe -X POST http://127.0.0.1:8000/api/medical/compare-methods `
  -F "file=@citra.png" `
  -F 'patient_json={"name":"Pasien Fiktif","medical_record_id":"RM-001","age":45,"sex":"L","diagnosis":"Observasi","lab_results":"-","notes":"-"}' `
  -F "methods=lsb,pvd,hybrid,dct-qim" -F "parity=128"
```

Form interaktif tersedia di <http://127.0.0.1:8000/docs>.

## Benchmark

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

Output: `results/benchmark/<timestamp>/benchmark.csv` dan `summary.md` (rata-rata PSNR, SSIM, hash OK, BER per metode x serangan).

## Pengujian

```powershell
npm run test
```

Mencakup crypto, packet, pipeline, engine LSB/PVD/Hybrid, differential DCT-QIM, Reed-Solomon, ROI, metrik BER/PSNR/MSE/SSIM, perbandingan metode, ketahanan manual, API, dan end-to-end kasus medis.

## Batasan

- DCT-QIM tahan terhadap JPEG dan noise ringan, tetapi Gaussian berat dan resize/crop ekstrem masih bisa merusak payload.
- LSB/PVD/Hybrid tersedia untuk perbandingan; DCT-QIM adalah metode default.
- ROI masking memakai heuristik Otsu (bukan segmentasi organ); mask manual lebih akurat.
- Record penuh membutuhkan citra besar (sekitar 1024x1024 ke atas); 1917x1078 sudah diuji.
- Belum mendukung DICOM; input PNG/BMP/TIFF/JPEG, output PNG.
- Header hanya dilindungi CRC-8, bukan tanda tangan kriptografis.
- Steganalisis (deteksi keberadaan payload) tidak dibahas.
- Mode citra (grayscale/RGB) harus sama saat ekstraksi; alpha dibuang.
- Bukan sistem produksi rumah sakit.

## Etika

- Gunakan data pasien fiktif dan citra medis berlisensi terbuka.
- Password tidak disimpan di citra maupun log.
- Citra asli untuk diagnosis tetap disimpan utuh; citra stego adalah salinan transmisi.

## Referensi

- Peraturan Menteri Kesehatan No. 24 Tahun 2022 tentang Rekam Medis.
- Undang-Undang No. 27 Tahun 2022 tentang Pelindungan Data Pribadi.
- Undang-Undang No. 17 Tahun 2023 tentang Kesehatan.
- NIST. FIPS 197: Advanced Encryption Standard (AES).
- NIST. FIPS 180-4: Secure Hash Standard (SHS).
