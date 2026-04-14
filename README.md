# TikTok Video Dataset Tool

Alat berbasis GUI untuk mempermudah pembuatan dataset audio dari video TikTok. Memungkinkan pengunduhan video, pemotongan audio via waveform secara presisi, pelabelan, dan ekspor ke format .wav untuk training model AI/Machine Learning.

![UI Screenshot](image.png)

## Fitur Utama

- TikTok Downloader: Download video otomatis dari URL.
- Visual Waveform: Navigasi dan pemotongan audio yang presisi.
- Precise Nudging: Penyesuaian potongan menggunakan keyboard (Arrow keys, A, D).
- Batch Export: Ekspor banyak potongan audio sekaligus.
- Auto-labeling: Penamaan file otomatis berdasarkan label.

## Persyaratan Sistem

1. Python 3.8+
2. FFmpeg (Wajib ada di PATH sistem untuk pemrosesan audio).

## Instalasi

1. Clone atau unduh repository ini.
2. Buat Virtual Environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate  # Windows
   ```
3. Instal Dependensi:
   ```bash
   pip install -r requirements.txt
   ```

## Cara Menjalankan

Jalankan perintah berikut:
```bash
python app.py
```

### Panduan Penggunaan:
1. Tempel URL TikTok di kolom input, lalu klik DOWNLOAD.
2. Navigasi waveform menggunakan mouse atau tombol PLAY/PAUSE.
3. Geser handle biru untuk memilih area audio:
   - Panah Kiri/Kanan: Menggeser awal potongan.
   - Tombol A/D: Menggeser akhir potongan.
4. Tentukan Label, lalu klik + ADD CLIP AREA.
5. Klik SAVE ALL TO WAV untuk mengekspor hasil ke folder output.

## Struktur Folder

- app.py: Aplikasi GUI Utama.
- downloader.py: Logika download dan FFmpeg.
- worker.py: Multithreading UI.
- downloads/: Folder video TikTok mentah.
- output/: Folder hasil ekspor potongan audio.
