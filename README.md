# KasirKita — Aplikasi Kasir dan Penjualan

Aplikasi web **Kasir dan Penjualan** berbasis **Python** dan **Streamlit** yang mendukung **Supabase** (untuk online / Streamlit Community Cloud) maupun **MySQL Laragon** (untuk lokal).

## Struktur Proyek

```text
aplikasi_kasir_fitri_lestari/
├── .streamlit/
│   ├── config.toml              # Konfigurasi tema tampilan Streamlit
│   └── secrets.toml.example     # Contoh konfigurasi kredensial Supabase
├── login.py                     # Titik masuk utama: koneksi DB, Login/Register, session, dan pemanggilan menu
├── menu.py                      # Modul menu: Dashboard, Tambah/Input Data, Simpan Data, Lihat Data, Logout
├── database.sql                 # Skrip SQL DDL untuk MySQL (Laragon)
├── database_supabase.sql        # Skrip SQL DDL untuk Supabase (PostgreSQL)
├── requirements.txt             # Daftar pustaka Python yang digunakan
├── LAPORAN.md                   # Laporan singkat proyek UTS
└── README.md                    # Panduan instalasi dan penggunaan
```

## Opsi 1: Menjalankan dengan Supabase (Lokal atau Streamlit Community Cloud)

1. Buat proyek baru di [Supabase](https://supabase.com/).
2. Buka **SQL Editor** di dashboard Supabase, lalu jalankan seluruh isi file `database_supabase.sql` untuk membuat tabel `users` dan `penjualan`.
3. Ambil **Project URL** dan **API Key** (`anon` atau `service_role`) dari **Project Settings → API**.
4. Konfigurasikan kredensial:
   - **Untuk lokal**: salin `.streamlit/secrets.toml.example` menjadi `.streamlit/secrets.toml` dan isi `url` serta `key` Supabase Anda.
   - **Untuk Streamlit Community Cloud**: tempel isi berikut di menu **App Settings → Secrets**:
     ```toml
     [supabase]
     url = "https://PROJECT_ID.supabase.co"
     key = "YOUR_SUPABASE_KEY"
     ```
   - Atau gunakan environment variable `SUPABASE_URL` dan `SUPABASE_KEY`.
5. Instal pustaka dan jalankan aplikasi:
   ```bash
   pip install -r requirements.txt
   streamlit run login.py
   ```

## Opsi 2: Menjalankan secara Lokal dengan MySQL (Laragon)

Jika `SUPABASE_URL` dan `SUPABASE_KEY` tidak diatur, aplikasi otomatis menggunakan MySQL Laragon lokal (`127.0.0.1:3306`, user `root`, password kosong, database `db_kasir`).

1. Jalankan **Laragon** dan pastikan service **MySQL** aktif.
2. (Opsional) Impor `database.sql` ke MySQL. Aplikasi juga otomatis membuat `db_kasir` beserta tabel `users` dan `penjualan` bila belum ada.
3. Jalankan:
   ```bash
   streamlit run login.py
   ```
