# MediVeil

**Menyembunyikan pesan terenkripsi di dalam citra medis dengan steganografi LSB, lengkap dengan uji ketahanan.**

## Studi Kasus

Citra medis dan data pasien sering dikirim antar rumah sakit, laboratorium, atau layanan telemedicine melalui jaringan publik. Dua risiko utamanya:

- **Kerahasiaan dan integritas**: data bisa disadap atau dimodifikasi.
- **Ketidaksesuaian identitas**: citra bisa tertukar dengan pasien lain bila terpisah dari datanya.

MediVeil menyisipkan pesan ke dalam piksel citra medis itu sendiri. Pesan dienkripsi bila password diisi, dan integritasnya diverifikasi dengan SHA-256 saat diekstrak.

> Prototipe akademik. Gunakan **data pasien fiktif** dan citra medis berlisensi terbuka. Bukan pengganti standar keamanan klinis.

## Fitur

| Modul | Kemampuan |
| --- | --- |
| **Sisipkan** | Data rekam medis (nama, no. RM, usia, jenis kelamin, diagnosis, hasil lab, catatan) ke citra medis grayscale atau berwarna dengan LSB. Output PNG lossless, mode mengikuti input. |
| **Ekstrak** | Pulihkan data rekam medis dan verifikasi SHA-256. |
| **Keamanan** | AES-256-GCM + PBKDF2-HMAC-SHA256 (200.000 iterasi) bila password diisi. |
| **Ketahanan** | Bandingkan citra stego asli dengan hasil kompresi manual: status ekstraksi, hash, BER, PSNR/MSE, dan diff heatmap. |
| **Antarmuka** | React + Vite + Tailwind, tiga tab: Sisipkan, Ekstrak, Ketahanan. |

## Metode

### Alur singkat

1. Data rekam medis (JSON) diubah ke UTF-8, dihitung SHA-256-nya, lalu dienkripsi **AES-256-GCM** dengan kunci turunan **PBKDF2-HMAC-SHA256** (200.000 iterasi) bila password diisi.
2. Paket dibentuk: header berulang + salt + nonce + hash + payload.
3. Pasangan piksel horizontal diacak deterministik dari password, lalu 2 bit payload disisipkan per pasangan dengan **LSB** (1 bit di tiap piksel).
4. Citra RGB diproses per kanal dengan satu aliran bit kontinu.
5. Ekstraksi membalik urutan: baca header, ambil body, dekripsi, lalu cocokkan SHA-256.

### Format paket

Header diulang 3 kali per bit dan dipilih dengan majority vote, sehingga beberapa bit error tidak langsung menggagalkan ekstraksi.

| Bagian | Ukuran | Isi |
| --- | --- | --- |
| Magic | 4 | `VCM1` |
| Version | 1 | versi format |
| Flags | 1 | bit0 = terenkripsi |
| Body length | 4 | panjang body (little-endian) |
| CRC-8 | 1 | checksum field header |
| Salt / Nonce | 16 + 12 | hanya bila terenkripsi |
| SHA-256 | 32 | hash dari plaintext asli |
| Sealed payload | variabel | ciphertext + tag GCM (atau plaintext) |

### LSB

LSB mengganti bit paling kanan setiap piksel. Perubahan maksimum 1 tingkat keabuan, sehingga hampir tidak terlihat. Kapasitas besar, tetapi rapuh terhadap kompresi lossy, resize, dan noise.

### Uji ketahanan

Uji dilakukan **manual**: Anda mengompres atau memodifikasi file stego di luar aplikasi (misalnya simpan ulang sebagai JPEG atau PNG kualitas lebih rendah), lalu mengunggah dua file:

1. citra stego asli,
2. citra hasil kompresi/modifikasi.

Aplikasi membandingkan keduanya dan melaporkan:

- **Original**: ekstraksi berhasil/gagal dan SHA-256 valid.
- **Modified**: ekstraksi berhasil/gagal, SHA-256 valid, dan BER terhadap pesan asli bila pesan masih bisa dipulihkan.
- **Perbedaan citra**: ukuran sama, PSNR, MSE, persentase piksel berubah, dan diff heatmap.
- **Verdict**: `utuh`, `pesan_sama`, `berbeda`, `tidak_terverifikasi`, `gagal_ekstraksi`, atau `original_invalid`.

LSB memang rapuh. Header gagal atau hash tidak cocok setelah kompresi adalah hasil yang wajar, bukan bug.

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
      prng.py               # urutan pasangan piksel
      lsb.py                # primitif LSB per pasangan
      stego.py              # engine embed/extract LSB
      metrics.py            # BER, MSE, PSNR, diff heatmap
      medical.py            # orkestrasi kasus medis
    routes/
      medical.py            # endpoint /api/medical/*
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
| `POST /api/medical/embed` | sisipkan data rekam medis, hasilkan PNG stego |
| `POST /api/medical/extract` | ekstrak dan verifikasi data rekam medis |
| `POST /api/medical/robustness` | bandingkan stego asli dengan hasil kompresi manual |
| `GET /api/medical/download/{name}` | unduh file hasil |

Contoh:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/medical/embed `
  -F "file=@citra.png" `
  -F 'patient_json={"name":"Pasien Fiktif","medical_record_id":"RM-001","age":45,"sex":"L","diagnosis":"Observasi","lab_results":"-","notes":"-"}' `
  -F "password=rahasia"

curl.exe -X POST http://127.0.0.1:8000/api/medical/extract `
  -F "file=@stego_medis.png" -F "password=rahasia"

curl.exe -X POST http://127.0.0.1:8000/api/medical/robustness `
  -F "file=@stego_medis.png" -F "modified=@stego_terkompresi.png"
```

Form interaktif tersedia di <http://127.0.0.1:8000/docs>.

## Pengujian

```powershell
npm run test
```

Mencakup crypto, packet, engine LSB (grayscale & warna), metrik BER/PSNR/MSE, perbandingan ketahanan, API, dan end-to-end kasus medis.

## Batasan

- LSB rapuh terhadap kompresi lossy dan resize; tidak ada ECC pada versi ini.
- Satu metode saja (LSB), tanpa perbandingan metode.
- Tidak ada ROI masking; seluruh area citra dapat terpakai.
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
