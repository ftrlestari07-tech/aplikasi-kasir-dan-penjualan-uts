"""Program utama Aplikasi Kasir dan Penjualan.

Menangani koneksi database (Supabase atau MySQL Laragon), autentikasi Login & Register,
manajemen session Streamlit, serta pemanggilan menu utama dari menu.py.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Any

import mysql.connector
from mysql.connector import Error as MySQLError
import streamlit as st

try:
    from supabase import create_client
except ImportError:
    create_client = None

import menu


PBKDF2_ITERATIONS = 200_000


def _local_secrets_file_exists() -> bool:
    """Periksa apakah file secrets.toml ada di folder proyek."""
    candidates = [
        Path(__file__).resolve().parent / ".streamlit" / "secrets.toml",
        Path.cwd() / ".streamlit" / "secrets.toml",
    ]
    return any(path.is_file() for path in candidates)


def _read_st_secrets_safe() -> dict[str, Any]:
    """Baca st.secrets secara aman tanpa error saat file secrets lokal tidak tersedia."""
    if not _local_secrets_file_exists() and not os.getenv("STREAMLIT_CLOUD") and not os.getenv("HOSTNAME"):
        return {}
    try:
        return dict(st.secrets)
    except Exception:
        return {}


def get_supabase_config() -> tuple[str, str] | None:
    """Ambil URL dan API Key Supabase dari environment variable atau st.secrets."""
    env_url = os.getenv("SUPABASE_URL", "").strip()
    env_key = os.getenv("SUPABASE_KEY", "").strip()
    if env_url and env_key:
        return env_url, env_key

    # Coba baca langsung dari st.secrets (mendukung Streamlit Cloud Secrets & lokal)
    try:
        sec_supabase = st.secrets.get("supabase")
        if sec_supabase:
            url = str(sec_supabase.get("url") or sec_supabase.get("SUPABASE_URL") or "").strip()
            key = str(sec_supabase.get("key") or sec_supabase.get("SUPABASE_KEY") or "").strip()
            if url and key:
                return url, key

        top_url = str(st.secrets.get("SUPABASE_URL") or "").strip()
        top_key = str(st.secrets.get("SUPABASE_KEY") or "").strip()
        if top_url and top_key:
            return top_url, top_key
    except Exception:
        pass

    return None


def get_backend_mode() -> str:
    """Tentukan backend database aktif: 'supabase' jika terkonfigurasi, selainnya 'mysql'."""
    if get_supabase_config() is not None:
        return "supabase"
    return "mysql"


@st.cache_resource(max_entries=2)
def _cached_supabase_client(url: str, key: str) -> Any:
    """Buat dan cache instance client Supabase."""
    if create_client is None:
        raise RuntimeError(
            "Pustaka 'supabase' belum terpasang. Jalankan: pip install supabase"
        )
    return create_client(url, key)


def get_supabase_client() -> Any:
    """Kembalikan client Supabase aktif berdasarkan konfigurasi."""
    cfg = get_supabase_config()
    if cfg is None:
        raise RuntimeError("Konfigurasi SUPABASE_URL dan SUPABASE_KEY belum diatur.")
    return _cached_supabase_client(cfg[0], cfg[1])


def get_db_config() -> dict[str, Any]:
    """Ambil konfigurasi koneksi MySQL dari environment, st.secrets, atau default Laragon."""
    config: dict[str, Any] = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DATABASE", "db_kasir"),
    }

    secrets_data = _read_st_secrets_safe()
    mysql_secrets = secrets_data.get("mysql")
    if isinstance(mysql_secrets, dict):
        for key in ("host", "port", "user", "password", "database"):
            if key in mysql_secrets:
                config[key] = mysql_secrets[key]
        config["port"] = int(config["port"])

    return config


def get_connection(use_database: bool = True) -> mysql.connector.MySQLConnection:
    """Buat koneksi baru ke server MySQL Laragon."""
    cfg = get_db_config()
    params: dict[str, Any] = {
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "password": cfg["password"],
        "connection_timeout": 5,
    }
    if use_database:
        params["database"] = cfg["database"]
    return mysql.connector.connect(**params)


def ensure_database() -> tuple[bool, str | None]:
    """Pastikan backend database (Supabase atau MySQL) siap digunakan."""
    backend = get_backend_mode()
    if st.session_state.get("db_initialized") and st.session_state.get("db_backend") == backend:
        return True, None

    if backend == "supabase":
        try:
            client = get_supabase_client()
            client.table("users").select("id").limit(1).execute()
            client.table("penjualan").select("id").limit(1).execute()
            st.session_state["db_initialized"] = True
            st.session_state["db_backend"] = "supabase"
            return True, None
        except Exception as err:
            return (
                False,
                f"Gagal terhubung ke Supabase atau tabel belum dibuat ({err}). "
                "Jalankan skrip `database_supabase.sql` pada Supabase SQL Editor.",
            )

    cfg = get_db_config()
    db_name = str(cfg["database"]).replace("`", "")
    conn = None
    cursor = None
    try:
        conn = get_connection(use_database=False)
        cursor = conn.cursor()
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
        )
        cursor.execute(f"USE `{db_name}`")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INT NOT NULL AUTO_INCREMENT,
                nama VARCHAR(100) NOT NULL,
                username VARCHAR(50) NOT NULL,
                password VARCHAR(255) NOT NULL,
                PRIMARY KEY (id),
                UNIQUE KEY uq_users_username (username)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS penjualan (
                id INT NOT NULL AUTO_INCREMENT,
                kode_transaksi VARCHAR(30) NOT NULL,
                nama_barang VARCHAR(100) NOT NULL,
                jumlah INT NOT NULL,
                harga DECIMAL(12,2) NOT NULL,
                total DECIMAL(12,2) NOT NULL,
                tanggal DATE NOT NULL,
                user_id INT NOT NULL,
                PRIMARY KEY (id),
                KEY idx_penjualan_user_id (user_id),
                CONSTRAINT fk_penjualan_user
                    FOREIGN KEY (user_id) REFERENCES users (id)
                    ON UPDATE CASCADE
                    ON DELETE RESTRICT
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
            """
        )
        conn.commit()
        st.session_state["db_initialized"] = True
        st.session_state["db_backend"] = "mysql"
        return True, None
    except MySQLError as err:
        return False, f"Gagal terhubung ke MySQL ({err}). Pastikan service MySQL di Laragon aktif."
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def hash_password(password: str) -> str:
    """Hasilkan hash password PBKDF2-SHA256 dengan salt acak 16-byte."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifikasi password input terhadap hash yang tersimpan di database."""
    if not stored_hash or "$" not in stored_hash:
        return False

    parts = stored_hash.split("$")
    if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
        try:
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected_digest = bytes.fromhex(parts[3])
        except ValueError:
            return False
        actual_digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations,
        )
        return hmac.compare_digest(actual_digest, expected_digest)

    # Dukungan verifikasi hash legacy format "<salt_hex>$<sha256_hex>" jika sudah ada di DB.
    if len(parts) == 2:
        salt_text, digest_hex = parts
        candidates = [
            hashlib.sha256((salt_text + password).encode("utf-8")).hexdigest(),
            hashlib.sha256((password + salt_text).encode("utf-8")).hexdigest(),
            hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt_text.encode("utf-8"), 100_000
            ).hex(),
        ]
        try:
            salt_bytes = bytes.fromhex(salt_text)
            candidates.append(
                hashlib.pbkdf2_hmac(
                    "sha256", password.encode("utf-8"), salt_bytes, 100_000
                ).hex()
            )
            candidates.append(
                hashlib.pbkdf2_hmac(
                    "sha256", password.encode("utf-8"), salt_bytes, 200_000
                ).hex()
            )
        except ValueError:
            pass
        return any(hmac.compare_digest(cand, digest_hex) for cand in candidates)

    return False


def proses_register(
    nama: str,
    username: str,
    password: str,
    konfirmasi: str,
) -> tuple[bool, str]:
    """Validasi input dan simpan akun baru ke tabel users (Supabase atau MySQL)."""
    nama_clean = nama.strip()
    username_clean = username.strip()

    if not nama_clean or not username_clean or not password or not konfirmasi:
        return False, "Semua kolom registrasi wajib diisi."
    if len(nama_clean) < 2:
        return False, "Nama lengkap minimal terdiri dari 2 karakter."
    if len(username_clean) < 3:
        return False, "Username minimal terdiri dari 3 karakter."
    if " " in username_clean or not username_clean.replace("_", "").replace(".", "").isalnum():
        return False, "Username hanya boleh berisi huruf, angka, titik, atau garis bawah tanpa spasi."
    if len(password) < 6:
        return False, "Password minimal terdiri dari 6 karakter."
    if password != konfirmasi:
        return False, "Konfirmasi password tidak cocok dengan password."

    password_hash = hash_password(password)

    if get_backend_mode() == "supabase":
        try:
            client = get_supabase_client()
            existing = (
                client.table("users")
                .select("id")
                .eq("username", username_clean)
                .limit(1)
                .execute()
            )
            if existing.data:
                return False, f"Username '{username_clean}' sudah terdaftar. Gunakan username lain."

            client.table("users").insert(
                {
                    "nama": nama_clean,
                    "username": username_clean,
                    "password": password_hash,
                }
            ).execute()
            return True, "Registrasi berhasil! Akun Anda telah tersimpan. Silakan login."
        except Exception as err:
            return False, f"Gagal menyimpan akun ke Supabase: {err}"

    conn = None
    cursor = None
    try:
        conn = get_connection(use_database=True)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id FROM users WHERE username = %s",
            (username_clean,),
        )
        if cursor.fetchone() is not None:
            return False, f"Username '{username_clean}' sudah terdaftar. Gunakan username lain."

        cursor.execute(
            "INSERT INTO users (nama, username, password) VALUES (%s, %s, %s)",
            (nama_clean, username_clean, password_hash),
        )
        conn.commit()
        return True, "Registrasi berhasil! Akun Anda telah tersimpan. Silakan login."
    except MySQLError as err:
        return False, f"Gagal menyimpan akun ke database: {err}"
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def proses_login(username: str, password: str) -> tuple[bool, str, dict[str, Any] | None]:
    """Periksa kredensial username dan password terhadap tabel users."""
    username_clean = username.strip()
    if not username_clean or not password:
        return False, "Username dan password wajib diisi.", None

    if get_backend_mode() == "supabase":
        try:
            client = get_supabase_client()
            res = (
                client.table("users")
                .select("id,nama,username,password")
                .eq("username", username_clean)
                .limit(1)
                .execute()
            )
            rows = res.data or []
            user = rows[0] if rows else None
            if not user or not verify_password(password, str(user.get("password", ""))):
                return False, "Login gagal. Username atau password tidak sesuai.", None

            user_info = {
                "id": int(user["id"]),
                "nama": str(user["nama"]),
                "username": str(user["username"]),
            }
            return True, f"Login berhasil! Selamat datang, {user_info['nama']}.", user_info
        except Exception as err:
            return False, f"Terjadi kesalahan saat memeriksa akun di Supabase: {err}", None

    conn = None
    cursor = None
    try:
        conn = get_connection(use_database=True)
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, nama, username, password FROM users WHERE username = %s",
            (username_clean,),
        )
        user = cursor.fetchone()
        if not user or not verify_password(password, str(user.get("password", ""))):
            return False, "Login gagal. Username atau password tidak sesuai.", None

        user_info = {
            "id": int(user["id"]),
            "nama": str(user["nama"]),
            "username": str(user["username"]),
        }
        return True, f"Login berhasil! Selamat datang, {user_info['nama']}.", user_info
    except MySQLError as err:
        return False, f"Terjadi kesalahan saat memeriksa akun: {err}", None
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def init_session_state() -> None:
    """Inisialisasi seluruh kunci session_state secara terpusat."""
    defaults: dict[str, Any] = {
        "logged_in": False,
        "user_id": None,
        "nama": "",
        "username": "",
        "active_menu": "Dashboard",
        "flash_message": None,
        "last_saved_tx": None,
        "db_initialized": False,
        "db_backend": "",
        "dark_mode": False,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def tampilkan_theme_control() -> None:
    """Tampilkan kontrol tema dan terapkan palet warna dengan transisi halus."""
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.toggle(
            "🌙 Mode gelap",
            key="dark_mode",
            help="Aktifkan untuk mengganti tampilan antara tema terang dan gelap.",
        )

    if st.session_state.get("dark_mode", False):
        colors = {
            "background": "#101114",
            "surface": "#1b1d22",
            "surface_hover": "#252830",
            "text": "#f3f4f6",
            "muted": "#b3b8c2",
            "border": "#343842",
            "input": "#20232a",
        }
        color_scheme = "dark"
    else:
        colors = {
            "background": "#f7f8fa",
            "surface": "#ffffff",
            "surface_hover": "#f1f3f6",
            "text": "#20232b",
            "muted": "#626875",
            "border": "#e2e5ea",
            "input": "#ffffff",
        }
        color_scheme = "light"

    st.markdown(
        f"""
        <style>
        :root {{ color-scheme: {color_scheme}; }}
        html, body, [data-testid="stAppViewContainer"],
        [data-testid="stHeader"], [data-testid="stSidebar"],
        [data-testid="stBottom"] {{
            background-color: {colors['background']} !important;
            color: {colors['text']} !important;
            transition: background-color 420ms ease, color 320ms ease;
        }}
        [data-testid="stAppViewContainer"] *, [data-testid="stSidebar"] * {{
            transition-property: background-color, border-color, color, box-shadow;
            transition-duration: 320ms;
            transition-timing-function: ease;
        }}
        [data-testid="stVerticalBlockBorderWrapper"],
        [data-testid="stMetric"], [data-testid="stForm"],
        [data-testid="stExpander"], [data-testid="stDataFrame"],
        [data-testid="stTable"] {{
            background-color: {colors['surface']} !important;
            border-color: {colors['border']} !important;
        }}
        [data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"],
        [data-testid="stWidgetLabel"], [data-testid="stSidebar"] {{
            color: {colors['text']} !important;
        }}
        [data-testid="stCaptionContainer"] {{ color: {colors['muted']} !important; }}
        input, textarea, [data-baseweb="select"] > div,
        [data-baseweb="input"] > div {{
            background-color: {colors['input']} !important;
            color: {colors['text']} !important;
            border-color: {colors['border']} !important;
        }}
        button, [data-testid="stDownloadButton"] button {{
            transition: transform 180ms ease, background-color 320ms ease,
                        color 320ms ease, border-color 320ms ease !important;
        }}
        button:hover {{ transform: translateY(-1px); }}
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{ transition-duration: 0.01ms !important; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def tampilkan_flash_message() -> None:
    """Tampilkan pesan status sementara dari aksi sebelumnya (login/logout)."""
    flash = st.session_state.pop("flash_message", None)
    if not flash:
        return
    level, text = flash
    if level == "success":
        st.success(text, icon=":material/check_circle:")
    elif level == "info":
        st.info(text, icon=":material/info:")
    elif level == "warning":
        st.warning(text, icon=":material/warning:")
    else:
        st.error(text, icon=":material/error:")


def tampilkan_auth() -> None:
    """Tampilkan halaman awal berisi pilihan Login dan Register."""
    backend_label = "Supabase" if get_backend_mode() == "supabase" else "MySQL (Laragon)"
    _, center_col, _ = st.columns([1, 1.35, 1])
    with center_col:
        st.title(
            "Aplikasi Kasir dan Penjualan",
            anchor=False,
            icon=":material/point_of_sale:",
        )
        st.caption(
            "Masuk dengan akun kasir terdaftar atau buat akun baru untuk mencatat "
            f"dan memantau transaksi penjualan ({backend_label})."
        )

        tampilkan_flash_message()

        mode = st.segmented_control(
            "Pilih akses akun",
            ["Login", "Register"],
            default="Login",
            key="auth_mode",
            required=True,
            label_visibility="collapsed",
            width="stretch",
        )
        if mode is None:
            mode = "Login"

        if mode == "Login":
            with st.form("form_login", border=True):
                st.subheader("Login akun", anchor=False, icon=":material/login:")
                username = st.text_input(
                    "Username",
                    key="login_username",
                    placeholder="Masukkan username Anda",
                )
                password = st.text_input(
                    "Password",
                    type="password",
                    key="login_password",
                    placeholder="Masukkan password Anda",
                )
                submitted = st.form_submit_button(
                    "Login",
                    type="primary",
                    icon=":material/login:",
                    width="stretch",
                )

            if submitted:
                ok, pesan, user_info = proses_login(username, password)
                if ok and user_info is not None:
                    st.session_state["logged_in"] = True
                    st.session_state["user_id"] = user_info["id"]
                    st.session_state["nama"] = user_info["nama"]
                    st.session_state["username"] = user_info["username"]
                    st.session_state["active_menu"] = "Dashboard"
                    st.session_state["last_saved_tx"] = None
                    st.session_state["flash_message"] = ("success", pesan)
                    st.rerun()
                else:
                    st.error(pesan, icon=":material/error:")
        else:
            with st.form("form_register", border=True):
                st.subheader("Daftar akun baru", anchor=False, icon=":material/person_add:")
                nama = st.text_input(
                    "Nama lengkap",
                    key="reg_nama",
                    placeholder="Contoh: Fitri Lestari",
                )
                username = st.text_input(
                    "Username",
                    key="reg_username",
                    placeholder="Minimal 3 karakter, tanpa spasi",
                )
                password = st.text_input(
                    "Password",
                    type="password",
                    key="reg_password",
                    placeholder="Minimal 6 karakter",
                )
                konfirmasi = st.text_input(
                    "Konfirmasi password",
                    type="password",
                    key="reg_konfirmasi",
                    placeholder="Ulangi password",
                )
                submitted = st.form_submit_button(
                    "Daftar akun",
                    type="primary",
                    icon=":material/person_add:",
                    width="stretch",
                )

            if submitted:
                ok, pesan = proses_register(nama, username, password, konfirmasi)
                if ok:
                    st.success(pesan, icon=":material/check_circle:")
                    st.caption("Pilih tab Login di atas untuk masuk ke aplikasi.")
                else:
                    st.error(pesan, icon=":material/error:")


def main() -> None:
    """Titik masuk utama aplikasi Streamlit."""
    st.set_page_config(
        page_title="KasirKita — Aplikasi Kasir dan Penjualan",
        page_icon=":material/point_of_sale:",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    init_session_state()
    tampilkan_theme_control()

    db_ok, db_err = ensure_database()
    if not db_ok:
        st.title(
            "Aplikasi Kasir dan Penjualan",
            anchor=False,
            icon=":material/point_of_sale:",
        )
        st.error(db_err or "Koneksi ke database gagal.", icon=":material/database:")
        if get_backend_mode() == "supabase":
            st.info(
                "Pastikan `SUPABASE_URL` dan `SUPABASE_KEY` valid serta tabel `users` dan "
                "`penjualan` sudah dibuat menggunakan `database_supabase.sql`.",
                icon=":material/info:",
            )
        else:
            st.info(
                "Pastikan Laragon sudah berjalan dan service MySQL aktif pada host "
                "`127.0.0.1:3306` dengan database `db_kasir`, atau atur `[supabase]` "
                "pada `.streamlit/secrets.toml`.",
                icon=":material/info:",
            )
        if st.button("Coba hubungkan ulang", icon=":material/refresh:", type="primary"):
            st.session_state["db_initialized"] = False
            st.rerun()
        return

    if st.session_state["logged_in"]:
        backend = get_backend_mode()
        provider = get_supabase_client if backend == "supabase" else get_connection
        menu.tampilkan_menu(provider, backend_mode=backend)
    else:
        tampilkan_auth()


main()
