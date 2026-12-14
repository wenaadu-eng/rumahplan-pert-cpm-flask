# RUMAHPLAN — Sistem Manajemen Proyek Pembangunan Rumah

Aplikasi web UAS Teknik Pemodelan & Simulasi berbasis Python Flask dan SQLite.

## Fitur
- Dashboard ringkasan proyek
- Manajemen informasi proyek
- Data aktivitas dan predecessor (CRUD tambah/hapus)
- Import data aktivitas dari Excel (.xlsx/.xls) + unduh template Excel
- Perhitungan CPM: ES, EF, LS, LF, slack, jalur kritis
- Perhitungan PERT: TE, varians, standar deviasi, Z, probabilitas target
- Jaringan proyek AON untuk CPM dan PERT (ES, EF, LS, LF, slack, jalur kritis), tampil di bawah Data Aktivitas dan di menu Jaringan Proyek
- Analisis PERT dilengkapi tabel jadwal (ES/EF/LS/LF/slack) dan jalur kritis PERT
- 4 Gantt Chart: CPM (ES-EF dan LS-LF) dan PERT (ES-EF dan LS-LF)
- Simulasi keterlambatan mulai aktivitas (durasi tetap): kritis, non-kritis dalam slack, non-kritis melebihi slack, beserta penjelasan dan Gantt sebelum/sesudah
- Laporan, ekspor CSV, dan cetak/simpan PDF melalui browser

## Cara menjalankan di Windows
1. Instal Python 3.10 atau lebih baru.
2. Ekstrak ZIP ini.
3. Buka folder `proyek_rumah_flask` di VS Code.
4. Buka Terminal di VS Code, jalankan:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

5. Buka browser ke `http://127.0.0.1:5000`.

Database `proyek_rumah.db` dan 15 data aktivitas contoh dibuat otomatis saat aplikasi pertama kali dijalankan.

## Catatan akademik
Data aktivitas, durasi CPM, dan estimasi PERT yang disediakan adalah data ilustrasi awal. Sesuaikan dengan asumsi kelompok, hitung manual, lalu validasi hasil aplikasi. Probabilitas PERT memakai pendekatan distribusi normal dan varians pada jalur kritis berdasarkan expected time.
