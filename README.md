# MediVeil

**Pengamanan data rekam medis pada citra medis menggunakan steganografi hybrid PVD-LSB, enkripsi AES-256-GCM, verifikasi integritas SHA-256, dan koreksi kesalahan Reed-Solomon.**

## Studi Kasus

Rumah sakit, klinik, laboratorium, dan layanan telemedicine saling bertukar citra medis (X-ray, CT, MRI) beserta data pasien. Dua masalah utama:

- **Kerahasiaan & integritas**: citra dan data pasien melewati jaringan publik, email, atau aplikasi pesan yang bisa disadap atau dimodifikasi.
- **Ketidaksesuaian identitas**: bila citra dipisahkan dari data identitasnya, citra bisa tertukar dengan pasien lain dan berakibat fatal pada diagnosis.

MediVeil menyisipkan data rekam medis terenkripsi **ke dalam piksel citra medis itu sendiri**, hanya di area **non-ROI** (bukan area diagnostik), sehingga data menempel pada citra pemeriksaannya. Keberadaan data juga tidak terlihat mencolok seperti file terenkripsi terpisah.

Konteks regulasi yang mendasari kasus ini: Permenkes No. 24 Tahun 2022 tentang Rekam Medis, UU No. 27 Tahun 2022 tentang Pelindungan Data Pribadi, dan UU No. 17 Tahun 2023 tentang Kesehatan.

> Prototipe akademik. Bukan pengganti standar keamanan klinis. Selalu gunakan **data pasien fiktif** untuk pengujian dan pertahankan citra asli untuk diagnosis.

## Fitur

| Modul | Kemampuan |
| --- | --- |
| **Sisipkan** | Data rekam medis (nama, no. RM, usia, jenis kelamin, diagnosis, hasil lab, catatan) ke citra medis grayscale atau berwarna. Output mengikuti mode input dan selalu PNG lossless. |
| **Ekstrak** | Pulihkan data, dengan verifikasi hash dan peringatan bila password salah atau data dimanipulasi. |
| **Metode** | LSB murni, PVD murni, Hybrid PVD-LSB adaptif, masing-masing bisa ditambah Reed-Solomon. |
| **ROI masking** | Otomatis (Otsu per blok 8x8) atau manual (upload mask PNG). Area ROI tidak diubah. |
| **Analisis** | PSNR, MSE, SSIM, kapasitas (bit/bpp), diff heatmap, status integritas. |
| **Ketahanan** | JPEG (q90/70/50), Gaussian noise, salt & pepper, resize, crop; laporan header, hash, dan BER. |
| **Perbandingan** | Bandingkan LSB, PVD, Hybrid, dan Hybrid+RS pada satu citra: kapasitas, PSNR, SSIM, waktu. |
| **Eksperimen** | CLI untuk menjalankan uji massal pada MedMNIST dan menghasilkan CSV, ringkasan Markdown, dan laporan HTML. |

## Metode

### Alur singkat

1. Data pasien diubah menjadi JSON, dihitung SHA-256-nya, lalu dienkripsi **AES-256-GCM** dengan kunci turunan **PBKDF2-HMAC-SHA256** (200.000 iterasi).
2. Paket dibentuk: header berulang + salt + nonce + hash + payload. Bila dipilih, seluruh body diberi **Reed-Solomon**.
3. Mode citra dipertahankan: grayscale tetap grayscale, RGB tetap RGB (alpha dibuang). ROI mask menentukan piksel yang tidak boleh diubah.
4. Pasangan piksel horizontal diacak deterministik dari password, lalu payload disisipkan dengan **LSB**, **PVD**, atau **Hybrid PVD-LSB**.
5. Ekstraksi membalik urutan: baca header, ambil body sesuai panjang yang dideklarasikan, koreksi ECC, dekripsi, lalu cocokkan SHA-256.

### Format paket

Header diulang 3 kali per bit dan dipilih dengan majority vote, sehingga beberapa bit error tidak langsung menggagalkan ekstraksi.

| Bagian | Ukuran | Isi |
| --- | --- | --- |
| Magic | 4 | `VCM1` |
| Version | 1 | versi format |
| Flags | 1 | bit0 = terenkripsi |
| Method | 1 | 0 = LSB, 1 = PVD, 2 = Hybrid |
| ECC | 1 | 0 = none, 1 = Reed-Solomon |
| Parity | 1 | jumlah byte parity RS |
| Body length | 4 | panjang body setelah ECC (little-endian) |
| CRC-8 | 1 | checksum field header |
| Salt / Nonce | 16 + 12 | hanya bila terenkripsi |
| SHA-256 | 32 | hash dari plaintext asli |
| Sealed payload | variabel | ciphertext + tag GCM (atau plaintext) |

### PVD (Pixel Value Differencing)

Untuk pasangan piksel dengan selisih `d = |p1 - p2|`, jumlah bit yang disisipkan mengikuti tabel Wu-Tsai. Nilai baru `d'` selalu dipilih di rentang yang sama, sehingga ekstraksi hanya perlu melihat pasangan stego.

| Rentang d | Bit |
| --- | --- |
| 0-7 | 3 |
| 8-15 | 3 |
| 16-31 | 4 |
| 32-63 | 5 |
| 64-127 | 6 |
| 128-255 | 7 |

Penyesuaian piksel memakai pergeseran bersama agar tetap `0..255` tanpa mengubah selisih target.

### Hybrid PVD-LSB

Hybrid memakai tabel adaptif: area halus mendapat 2 bit per pasangan (distorsi setara LSB), area bertekstur mendapat kapasitas PVD penuh.

| Rentang d | Bit |
| --- | --- |
| 0-7 | 2 |
| 8-15 | 2 |
| 16-31 | 4 |
| 32-63 | 5 |
| 64-127 | 6 |
| 128-255 | 7 |

Karena jumlah bit ditentukan dari `d'` hasil stego, tidak ada "mode map" yang harus ditebak saat ekstraksi.

### Citra berwarna

Citra RGB diproses per kanal: satu aliran bit kontinu disebar ke pasangan piksel R, G, dan B dalam urutan acak deterministik. Tidak ada konversi ruang warna, sehingga nilai kanal yang disisipkan tersimpan apa adanya di PNG dan ekstraksi bersifat exact. Kapasitas sekitar tiga kali grayscale, dan distorsi tersebar antar kanal sehingga pergeseran warna lebih kecil. Mask ROI 2D berlaku untuk semua kanal. Input RGBA dikonversi ke RGB (alpha dibuang).

### ROI masking

- `auto`: citra dibagi blok 8x8, rata-rata blok di-threshold dengan Otsu, blok gelap dianggap ROI. Saat ekstraksi dicoba beberapa threshold di sekitar nilai Otsu karena histogram stego bisa bergeser sedikit.
- `manual`: mask PNG hitam/putih (putih = ROI), harus berukuran sama dengan citra.
- `none`: seluruh citra dipakai (untuk eksperimen pembanding).

Ini adalah heuristik, bukan segmentasi anatomi. Untuk evaluasi klinis, gunakan mask manual.

### ECC

Reed-Solomon menambah `parity` byte (1-64). Semakin besar parity, semakin tahan terhadap bit error, tetapi kapasitas efektif berkurang. Header tidak memakai RS, hanya repetition + CRC, agar bisa dibaca sebelum parameter ECC diketahui.

### Catatan keamanan

- AES-256-GCM memberi kerahasiaan sekaligus autentikasi ciphertext. SHA-256 memverifikasi plaintext setelah dekripsi.
- Password juga menentukan urutan pasangan piksel. Tanpa password yang benar, ekstraksi tidak akan menemukan urutan yang tepat.
- Header hanya dilindungi CRC-8, bukan tanda tangan kriptografis; penyerang masih bisa melakukan denial-of-service atau korupsi. Ini dibahas sebagai keterbatasan.
- Kekuatan keamanan bergantung pada kualitas password.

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
      packet.py             # format paket, header repetition, lenient decode
      ecc.py                # Reed-Solomon (+ fallback GF(256))
      prng.py               # urutan pasangan piksel
      lsb.py  pvd.py  hybrid.py
      roi.py                # Otsu, mask manual, overlay
      metrics.py            # PSNR, MSE, SSIM, BER, bpp
      attacks.py            # simulasi serangan
      medical.py            # orkestrasi kasus medis
    routes/
      medical.py            # endpoint /api/medical/*
    cli/
      dataset.py            # unduh & muat MedMNIST
      experiment.py         # runner eksperimen
  tests/
frontend/
  src/
    api.ts  App.tsx  Dropzone.tsx
    components/  pages/
data/                       # dataset (gitignored)
results/                    # hasil eksperimen (gitignored)
```

## Prasyarat

- Python 3.10+
- Node.js 18+ dan npm
- Tidak perlu FFmpeg lagi (fitur audio/video sudah dihapus)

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
| `POST /api/medical/capacity` | kapasitas dan overlay ROI untuk sebuah citra |
| `POST /api/medical/embed` | sisipkan data rekam medis, hasilkan PNG stego |
| `POST /api/medical/extract` | ekstrak dan verifikasi data |
| `POST /api/medical/analyze` | metrik kualitas + diff heatmap + status ekstraksi |
| `POST /api/medical/robustness` | uji serangan pada citra stego |
| `POST /api/medical/compare` | bandingkan beberapa varian metode |
| `GET /api/medical/attacks` | daftar serangan yang tersedia |
| `GET /api/medical/download/{name}` | unduh file hasil |

Contoh:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/medical/embed `
  -F "file=@citra.png" `
  -F 'patient_json={"name":"Pasien Fiktif","medical_record_id":"RM-001","age":45,"sex":"L","diagnosis":"Observasi","lab_results":"-","notes":"-"}' `
  -F "password=rahasia" -F "method=hybrid" -F "roi_mode=auto"

curl.exe -X POST http://127.0.0.1:8000/api/medical/extract `
  -F "file=@stego_medis.png" -F "password=rahasia" -F "method=auto" -F "roi_mode=auto"
```

Form interaktif tersedia di <http://127.0.0.1:8000/docs>.

## Eksperimen

Unduh dataset MedMNIST (disimpan di `data/`, diverifikasi MD5):

```powershell
npm run dataset -- list
npm run dataset -- download --name pneumoniamnist_128
npm run dataset -- info --name pneumoniamnist_128

# citra kulit berwarna (HAM10000)
npm run dataset -- download --name dermamnist_128
npm run dataset -- info --name dermamnist_128
```

Jalankan eksperimen:

```powershell
# MedMNIST grayscale 128x128, 10 citra, semua varian, dengan serangan
npm run experiment -- --images 10 --sizes 100,500,1000,max `
  --methods lsb,pvd,hybrid,hybrid-ecc --attacks jpeg90,jpeg70,resize50

# DermaMNIST berwarna
npm run experiment -- --dataset dermamnist_128 --images 10 `
  --sizes 100,500 --methods lsb,pvd,hybrid,hybrid-ecc --roi auto

# Cepat tanpa dataset
npm run experiment -- --source synthetic --images 2 --sizes 100,500 --roi none
npm run experiment -- --source synthetic-color --images 2 --sizes 100,500 --roi none
```

Output di `results/<timestamp>/`:

- `experiment.csv` - satu baris per citra x varian x ukuran x serangan
- `summary.md` dan `summary.csv` - agregat rata-rata
- `report.html` - laporan tabel + diff image
- `diffs/` - visual selisih citra asli vs stego

MedMNIST 28x28 terlalu kecil untuk paket rekam medis (overhead header + hash saja sudah melebihi kapasitas LSB), jadi gunakan ukuran 128 atau lebih. `dermamnist_128` cocok untuk menguji jalur warna (kulit), sedangkan `pneumoniamnist_128` untuk grayscale (chest X-ray).

## Pengujian

```powershell
npm run test
```

Mencakup crypto, packet, ECC, PVD/LSB, hybrid, ROI, metrik, serangan, API, end-to-end kasus medis, loader dataset, dan smoke test runner eksperimen.

## Batasan

- LSB/PVD rapuh terhadap kompresi lossy dan resize; hasil serangan dilaporkan apa adanya. Reed-Solomon hanya membantu sampai batas koreksinya.
- Auto-ROI adalah heuristik Otsu, bukan segmentasi organ. Mask manual lebih tepat untuk evaluasi.
- Belum mendukung DICOM; input PNG/BMP/TIFF/JPEG, output PNG.
- Citra berwarna: alpha dibuang, `bpp` dihitung per piksel (bisa >1), dan mode citra harus sama saat ekstraksi (jangan simpan ulang grayscale sebagai RGB).
- Header tidak diautentikasi secara kriptografis (hanya CRC-8).
- Steganalisis (deteksi keberadaan payload) tidak dibahas.
- Bukan sistem produksi rumah sakit dan tidak menggantikan standar keamanan klinis.

## Etika

- Gunakan data pasien fiktif dan citra medis berlisensi terbuka.
- Password tidak disimpan di citra maupun log.
- Citra asli untuk diagnosis tetap disimpan utuh; citra stego diperlakukan sebagai salinan transmisi.
- Kunci diturunkan dengan PBKDF2 bersalt dan beriterasi tinggi, bukan dipakai langsung dari teks password.

## Referensi

- Peraturan Menteri Kesehatan No. 24 Tahun 2022 tentang Rekam Medis.
- Undang-Undang No. 27 Tahun 2022 tentang Pelindungan Data Pribadi.
- Undang-Undang No. 17 Tahun 2023 tentang Kesehatan.
- Wu, D.-C., & Tsai, W.-H. (2003). A steganographic method for images by pixel-value differencing. *Pattern Recognition Letters*, 24(9).
- NIST. FIPS 197: Advanced Encryption Standard (AES).
- NIST. FIPS 180-4: Secure Hash Standard (SHS).
- Yang, J., Shi, R., Wei, D., Liu, Z., Zhao, L., Ke, B., Pfister, H., & Ni, B. (2024). MedMNIST+ (Version 3.0) [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.10519652
