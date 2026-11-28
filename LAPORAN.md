# Laporan Singkat Proyek UTS
## Aplikasi Kasir dan Penjualan (**KasirKita**)

---

### 1. Identitas Aplikasi
- **Nama Aplikasi**: KasirKita — Aplikasi Kasir dan Penjualan
- **Subtema**: Pencatatan Transaksi Kasir dan Penjualan Barang
- **Teknologi**: Python, Streamlit, MySQL (Laragon), `mysql-connector-python`, dan `pandas`
- **Berkas Program**: `login.py`, `menu.py`, `requirements.txt`, `database.sql`

---

### 2. Tujuan Aplikasi
1. Menyediakan sistem autentikasi pengguna (**Register** dan **Login**) dengan penyimpanan password terenkripsi (*hash* PBKDF2-SHA256 dengan *salt*).
2. Membatasi akses fitur utama aplikasi menggunakan `st.session_state` sehingga menu kasir hanya dapat diakses setelah pengguna berhasil login dan data transaksi terisolasi per akun kasir.
3. Memudahkan kasir dalam mencatat transaksi penjualan barang (kode transaksi, nama barang, jumlah, harga satuan, total bayar otomatis, dan tanggal) lalu menyimpannya secara persisten ke database MySQL menggunakan perintah `INSERT INTO` berparameter (`%s`).
4. Menyajikan ringkasan statistik penjualan di **Dashboard** serta menampilkan daftar transaksi dari database MySQL melalui perintah `SELECT` di halaman **Lihat Data**.

---

### 3. Rancangan Basis Data (`db_kasir`)

Database menggunakan **MySQL** melalui Laragon dengan nama **`db_kasir`** dan terdiri dari dua tabel utama yang saling berelasi.

#### A. Tabel `users`
Menyimpan data akun kasir/pengguna untuk keperluan registrasi dan login.

| Kolom | Tipe Data | Keterangan & Fungsi |
|---|---|---|
| `id` | `INT AUTO_INCREMENT` | **Primary Key**; pengidentifikasi unik setiap pengguna. |
| `nama` | `VARCHAR(100)` | Nama lengkap pengguna/kasir untuk ditampilkan pada sapaan di Dashboard dan profil sidebar. |
| `username` | `VARCHAR(50)` | **Unique Key**; nama akun unik yang digunakan saat proses Register dan Login. |
| `password` | `VARCHAR(255)` | Menyimpan hash password (`pbkdf2_sha256$<iterasi>$<salt>$<hash>`) agar password asli tidak tersimpan dalam teks biasa. |

#### B. Tabel `penjualan`
Menyimpan seluruh data transaksi penjualan yang diinput oleh pengguna melalui menu kasir.

| Kolom | Tipe Data | Keterangan & Fungsi |
|---|---|---|
| `id` | `INT AUTO_INCREMENT` | **Primary Key**; pengidentifikasi unik setiap baris transaksi penjualan. |
| `kode_transaksi` | `VARCHAR(30)` | Kode unik transaksi (dibuat otomatis dengan format `TRYYYYMMDDHHMMSS...`, dapat disesuaikan). |
| `nama_barang` | `VARCHAR(100)` | Nama barang atau produk yang terjual. |
| `jumlah` | `INT` | Kuantitas/jumlah unit barang yang dibeli pada transaksi tersebut. |
| `harga` | `DECIMAL(12,2)` | Harga satuan barang dalam Rupiah. |
| `total` | `DECIMAL(12,2)` | Total nominal transaksi (`jumlah × harga`) yang dihitung otomatis sebelum disimpan. |
| `tanggal` | `DATE` | Tanggal terjadinya transaksi penjualan. |
| `user_id` | `INT` | **Foreign Key** yang mereferensikan `users(id)` untuk menandai akun kasir pencatat sekaligus membatasi akses data per pengguna. |

#### C. Hubungan Antartabel
- Relasi antara `users` dan `penjualan` adalah **One-to-Many (1 : N)**:
  - Satu akun kasir (`users.id`) dapat mencatat banyak transaksi penjualan di tabel `penjualan` (`penjualan.user_id`).
  - Setiap baris transaksi di `penjualan` terhubung tepat ke satu pengguna di `users` melalui constraint `FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE RESTRICT`.
  - Pada sisi aplikasi, seluruh perintah `INSERT INTO penjualan` menyertakan `user_id` dari `st.session_state["user_id"]`, dan seluruh perintah `SELECT ... FROM penjualan WHERE user_id = %s` hanya mengambil data milik pengguna yang sedang login.

---

### 4. Penjelasan Fitur dan Alur Program

#### A. `login.py` (Autentikasi & Manajemen Session)
1. **Inisialisasi Koneksi & Struktur Tabel**: Mengelola koneksi ke MySQL Laragon dan memastikan database `db_kasir` beserta tabel `users` dan `penjualan` tersedia.
2. **Halaman Awal Login / Register**: Menggunakan `st.segmented_control` agar pengguna dapat berpindah antara form **Login** dan **Register**.
3. **Register Akun**: Memvalidasi input (nama lengkap, username unik tanpa spasi, panjang password minimal 6 karakter, dan kecocokan konfirmasi password), mengenkripsi password dengan `hashlib.pbkdf2_hmac`, lalu menjalankan query berparameter `INSERT INTO users (nama, username, password) VALUES (%s, %s, %s)`.
4. **Login & Session**: Memeriksa username dengan `SELECT id, nama, username, password FROM users WHERE username = %s` dan memverifikasi hash password dengan `hmac.compare_digest`. Jika valid, `st.session_state["logged_in"]` diset `True`, data user disimpan ke session, halaman Login/Register disembunyikan, dan `menu.tampilkan_menu(get_connection)` dipanggil.

#### B. `menu.py` (Menu Utama Aplikasi)
1. **Dashboard / Beranda**: Menampilkan judul aplikasi, informasi singkat sistem kasir, sapaan personal untuk pengguna yang sedang login, ringkasan metrik KPI (Total Transaksi, Total Barang Terjual, Total Pendapatan, Transaksi Hari Ini), grafik pendapatan per barang, dan 5 transaksi terbaru dari MySQL.
2. **Tambah / Input Data & Simpan Data**: Menyediakan komponen input sesuai tipe data:
   - `st.selectbox`: Pilihan cepat dari riwayat barang milik pengguna (atau mode input barang baru).
   - `st.text_input`: Kode transaksi dan nama barang.
   - `st.number_input`: Jumlah beli dan harga satuan.
   - `st.date_input`: Tanggal transaksi.
   Dilengkapi ringkasan kalkulasi total bayar otomatis dan tombol **Simpan data** yang menjalankan query berparameter `INSERT INTO penjualan (...) VALUES (%s, %s, %s, %s, %s, %s, %s)`.
3. **Lihat Data**: Mengambil data langsung dari MySQL (`SELECT ... FROM penjualan WHERE user_id = %s ORDER BY tanggal DESC, id DESC`), menyediakan fitur pencarian (`st.text_input`), filter barang & pengurutan (`st.selectbox`), ringkasan omzet, tampilan tabel `st.dataframe` terformat, serta tombol unduh CSV.
4. **Logout**: Menghapus seluruh status sesi login di `st.session_state` dan mengembalikan pengguna ke halaman Login.

---

### 5. Checklist Pengujian Fungsional
- [x] Aplikasi dijalankan melalui `login.py` (`streamlit run login.py`).
- [x] Pengguna baru dapat melakukan **Register** dan akun tersimpan ke tabel `users` dengan password ter-hash.
- [x] Pengguna dapat **Login** menggunakan akun terdaftar dan menerima pesan status berhasil/gagal.
- [x] Menu utama tidak tampil sebelum pengguna login.
- [x] Pengguna dapat mengisi form pada menu **Tambah / Input Data**.
- [x] Tombol **Simpan data** menyimpan transaksi ke tabel `penjualan` MySQL (`INSERT INTO`).
- [x] Data tersimpan tampil pada halaman **Lihat Data** (`SELECT`) dan terisolasi sesuai akun yang login.
- [x] Data tetap tersedia setelah aplikasi dijalankan ulang karena tersimpan permanen di MySQL.
- [x] Tombol **Logout** mengakhiri sesi dan mengembalikan tampilan ke halaman Login.
