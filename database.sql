-- ============================================================
-- Basis Data: Aplikasi Kasir dan Penjualan (db_kasir)
-- DBMS     : MySQL (Laragon)
-- ============================================================

CREATE DATABASE IF NOT EXISTS db_kasir
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

USE db_kasir;

-- ------------------------------------------------------------
-- Tabel 1: users
-- Menyimpan data akun pengguna/kasir untuk autentikasi Login
-- dan Register serta pembatasan akses data penjualan.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
  id INT NOT NULL AUTO_INCREMENT COMMENT 'Primary key unik untuk setiap akun pengguna',
  nama VARCHAR(100) NOT NULL COMMENT 'Nama lengkap pengguna/kasir yang ditampilkan pada sapaan',
  username VARCHAR(50) NOT NULL COMMENT 'Username unik untuk proses Login dan Register',
  password VARCHAR(255) NOT NULL COMMENT 'Hash password (PBKDF2-SHA256 + salt) untuk keamanan',
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ------------------------------------------------------------
-- Tabel 2: penjualan
-- Menyimpan catatan transaksi penjualan barang yang diinput
-- oleh kasir/pengguna melalui halaman Tambah / Input Data.
-- Relasi: penjualan.user_id -> users.id (Many-to-One)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS penjualan (
  id INT NOT NULL AUTO_INCREMENT COMMENT 'Primary key unik untuk setiap baris transaksi penjualan',
  kode_transaksi VARCHAR(30) NOT NULL COMMENT 'Kode identifikasi transaksi penjualan',
  nama_barang VARCHAR(100) NOT NULL COMMENT 'Nama produk atau barang yang terjual',
  jumlah INT NOT NULL COMMENT 'Kuantitas/jumlah unit barang yang dibeli',
  harga DECIMAL(12,2) NOT NULL COMMENT 'Harga satuan barang dalam Rupiah',
  total DECIMAL(12,2) NOT NULL COMMENT 'Total nominal transaksi (jumlah * harga)',
  tanggal DATE NOT NULL COMMENT 'Tanggal transaksi penjualan berlangsung',
  user_id INT NOT NULL COMMENT 'Foreign key ke tabel users(id) sebagai pencatat transaksi',
  PRIMARY KEY (id),
  KEY idx_penjualan_user_id (user_id),
  CONSTRAINT fk_penjualan_user
    FOREIGN KEY (user_id) REFERENCES users (id)
    ON UPDATE CASCADE
    ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
