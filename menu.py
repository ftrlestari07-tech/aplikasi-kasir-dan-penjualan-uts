"""Modul menu utama Aplikasi Kasir dan Penjualan.

Berisi fungsi tampilan Dashboard/Beranda, form Tambah/Input Data, proses Simpan
Data ke database (Supabase atau MySQL), tampilan Lihat Data, dan fitur Logout.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Callable

import pandas as pd
from mysql.connector import Error as MySQLError
import streamlit as st


DbProvider = Callable[[], Any]

MENU_LABELS: dict[str, str] = {
    "Dashboard": "Dashboard / Beranda",
    "Tambah Data": "Tambah / Input Data",
    "Lihat Data": "Lihat Data",
}

KOLOM_PENJUALAN = [
    "id",
    "kode_transaksi",
    "nama_barang",
    "jumlah",
    "harga",
    "total",
    "tanggal",
]


def format_rupiah(nominal: int | float) -> str:
    """Format nilai angka menjadi string mata uang Rupiah yang rapi."""
    nilai = int(round(float(nominal)))
    return f"Rp {nilai:,}".replace(",", ".")


def generate_kode_transaksi() -> str:
    """Buat kode transaksi unik berbasis stempel waktu."""
    return datetime.now().strftime("TR%Y%m%d%H%M%S%f")[:22]


def _pindah_menu(target: str) -> None:
    """Callback untuk berpindah menu sebelum widget sidebar dirender."""
    if target in MENU_LABELS:
        st.session_state["active_menu"] = target
        st.session_state["last_saved_tx"] = None


def _proses_logout() -> None:
    """Callback untuk menghapus sesi pengguna dan kembali ke halaman Login."""
    st.session_state["logged_in"] = False
    st.session_state["user_id"] = None
    st.session_state["nama"] = ""
    st.session_state["username"] = ""
    st.session_state["active_menu"] = "Dashboard"
    st.session_state["last_saved_tx"] = None
    st.session_state["reset_input_form"] = False
    st.session_state["flash_message"] = (
        "info",
        "Anda telah logout. Silakan login kembali untuk mengakses aplikasi.",
    )


def _trigger_reset_form() -> None:
    """Callback untuk mereset input form penjualan pada rerun berikutnya."""
    st.session_state["reset_input_form"] = True
    st.session_state["last_saved_tx"] = None


def _isi_dari_riwayat(riwayat_barang: dict[str, int]) -> None:
    """Callback untuk mengisi nama barang dan harga saat memilih template riwayat."""
    pilihan = st.session_state.get("input_template_barang", "Input barang baru")
    if pilihan == "Input barang baru":
        st.session_state["input_nama_barang"] = ""
        st.session_state["input_harga"] = 0
    elif pilihan in riwayat_barang:
        st.session_state["input_nama_barang"] = pilihan
        st.session_state["input_harga"] = int(riwayat_barang[pilihan])


def _dataframe_kosong() -> pd.DataFrame:
    """Kembalikan DataFrame penjualan kosong dengan tipe kolom eksplisit."""
    return pd.DataFrame(
        {
            "id": pd.Series(dtype="int64"),
            "kode_transaksi": pd.Series(dtype="string"),
            "nama_barang": pd.Series(dtype="string"),
            "jumlah": pd.Series(dtype="int64"),
            "harga": pd.Series(dtype="float64"),
            "total": pd.Series(dtype="float64"),
            "tanggal": pd.Series(dtype="object"),
        }
    )


def _normalisasi_dataframe(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Konversi list hasil query menjadi DataFrame dengan tipe kolom konsisten."""
    if not rows:
        return _dataframe_kosong()

    df = pd.DataFrame(rows, columns=KOLOM_PENJUALAN)
    df["id"] = pd.to_numeric(df["id"], errors="coerce").fillna(0).astype("int64")
    df["kode_transaksi"] = df["kode_transaksi"].astype("string")
    df["nama_barang"] = df["nama_barang"].astype("string")
    df["jumlah"] = pd.to_numeric(df["jumlah"], errors="coerce").fillna(0).astype("int64")
    df["harga"] = pd.to_numeric(df["harga"], errors="coerce").fillna(0.0).astype("float64")
    df["total"] = pd.to_numeric(df["total"], errors="coerce").fillna(0.0).astype("float64")
    df["tanggal"] = pd.to_datetime(df["tanggal"], errors="coerce").dt.date
    return df


def ambil_data_penjualan(
    db_provider: DbProvider,
    user_id: int,
    backend_mode: str = "mysql",
) -> tuple[pd.DataFrame, str | None]:
    """Ambil seluruh data penjualan milik user yang sedang login dari database."""
    if backend_mode == "supabase":
        try:
            client = db_provider()
            res = (
                client.table("penjualan")
                .select("id,kode_transaksi,nama_barang,jumlah,harga,total,tanggal")
                .eq("user_id", user_id)
                .order("tanggal", desc=True)
                .order("id", desc=True)
                .execute()
            )
            return _normalisasi_dataframe(res.data or []), None
        except Exception as err:
            return _dataframe_kosong(), f"Gagal membaca data dari Supabase: {err}"

    conn = None
    cursor = None
    try:
        conn = db_provider()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, kode_transaksi, nama_barang, jumlah, harga, total, tanggal
            FROM penjualan
            WHERE user_id = %s
            ORDER BY tanggal DESC, id DESC
            """,
            (user_id,),
        )
        rows = cursor.fetchall()
        return _normalisasi_dataframe(rows), None
    except MySQLError as err:
        return _dataframe_kosong(), f"Gagal membaca data dari MySQL: {err}"
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def ambil_daftar_barang_terakhir(
    db_provider: DbProvider,
    user_id: int,
    backend_mode: str = "mysql",
) -> dict[str, int]:
    """Ambil daftar barang beserta harga terakhir milik pengguna untuk pilihan cepat."""
    if backend_mode == "supabase":
        try:
            client = db_provider()
            res = (
                client.table("penjualan")
                .select("nama_barang,harga")
                .eq("user_id", user_id)
                .order("id", desc=True)
                .limit(50)
                .execute()
            )
            hasil: dict[str, int] = {}
            for row in res.data or []:
                nama_clean = str(row.get("nama_barang") or "").strip()
                if nama_clean and nama_clean not in hasil:
                    hasil[nama_clean] = int(round(float(row.get("harga") or 0)))
            return hasil
        except Exception:
            return {}

    conn = None
    cursor = None
    try:
        conn = db_provider()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT nama_barang, harga
            FROM penjualan
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT 50
            """,
            (user_id,),
        )
        hasil = {}
        for nama_barang, harga in cursor.fetchall():
            nama_clean = str(nama_barang or "").strip()
            if nama_clean and nama_clean not in hasil:
                hasil[nama_clean] = int(round(float(harga or 0)))
        return hasil
    except MySQLError:
        return {}
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def simpan_penjualan(
    db_provider: DbProvider,
    user_id: int,
    kode_transaksi: str,
    nama_barang: str,
    jumlah: int,
    harga: float,
    tanggal: date,
    backend_mode: str = "mysql",
) -> tuple[bool, str, dict[str, Any] | None]:
    """Validasi input transaksi dan simpan ke tabel penjualan (Supabase atau MySQL)."""
    kode_clean = kode_transaksi.strip() or generate_kode_transaksi()
    nama_clean = nama_barang.strip()

    if len(kode_clean) > 30:
        return False, "Kode transaksi maksimal 30 karakter.", None
    if not nama_clean:
        return False, "Nama barang wajib diisi.", None
    if len(nama_clean) > 100:
        return False, "Nama barang maksimal 100 karakter.", None
    if int(jumlah) < 1:
        return False, "Jumlah barang minimal 1 unit.", None
    if float(harga) <= 0:
        return False, "Harga satuan harus lebih besar dari Rp 0.", None
    if not isinstance(tanggal, date):
        return False, "Tanggal transaksi tidak valid.", None

    jumlah_int = int(jumlah)
    harga_float = round(float(harga), 2)
    total_float = round(jumlah_int * harga_float, 2)

    if backend_mode == "supabase":
        try:
            client = db_provider()
            res = (
                client.table("penjualan")
                .insert(
                    {
                        "kode_transaksi": kode_clean,
                        "nama_barang": nama_clean,
                        "jumlah": jumlah_int,
                        "harga": harga_float,
                        "total": total_float,
                        "tanggal": tanggal.isoformat(),
                        "user_id": user_id,
                    }
                )
                .execute()
            )
            inserted = (res.data or [{}])[0]
            saved = {
                "id": inserted.get("id"),
                "kode_transaksi": kode_clean,
                "nama_barang": nama_clean,
                "jumlah": jumlah_int,
                "harga": harga_float,
                "total": total_float,
                "tanggal": tanggal,
            }
            return True, "Data transaksi berhasil disimpan ke Supabase.", saved
        except Exception as err:
            return False, f"Gagal menyimpan data ke Supabase: {err}", None

    conn = None
    cursor = None
    try:
        conn = db_provider()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO penjualan (
                kode_transaksi, nama_barang, jumlah, harga, total, tanggal, user_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (kode_clean, nama_clean, jumlah_int, harga_float, total_float, tanggal, user_id),
        )
        conn.commit()
        saved = {
            "id": cursor.lastrowid,
            "kode_transaksi": kode_clean,
            "nama_barang": nama_clean,
            "jumlah": jumlah_int,
            "harga": harga_float,
            "total": total_float,
            "tanggal": tanggal,
        }
        return True, "Data transaksi berhasil disimpan ke database MySQL.", saved
    except MySQLError as err:
        return False, f"Gagal menyimpan data ke MySQL: {err}", None
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def _tampilkan_flash_menu() -> None:
    """Tampilkan pesan sambutan atau status yang diteruskan dari proses login."""
    flash = st.session_state.pop("flash_message", None)
    if not flash:
        return
    level, text = flash
    if level == "success":
        st.success(text, icon=":material/check_circle:")
    elif level == "info":
        st.info(text, icon=":material/info:")
    else:
        st.warning(text, icon=":material/warning:")


def tampilkan_dashboard(db_provider: DbProvider, backend_mode: str = "mysql") -> None:
    """Tampilkan Dashboard / Beranda dengan sapaan, info aplikasi, dan ringkasan database."""
    _tampilkan_flash_menu()

    nama = str(st.session_state.get("nama", "Pengguna"))
    username = str(st.session_state.get("username", ""))
    user_id = int(st.session_state["user_id"])
    nama_db = "Supabase" if backend_mode == "supabase" else "MySQL"

    st.title(
        "Aplikasi Kasir dan Penjualan",
        anchor=False,
        icon=":material/point_of_sale:",
    )

    with st.container(border=True):
        st.subheader(
            f"Selamat datang, {nama}",
            anchor=False,
            icon=":material/person:",
        )
        st.write(
            f"Anda masuk sebagai kasir **@{username}**. Gunakan aplikasi ini untuk "
            f"mencatat transaksi penjualan barang ke database **{nama_db}** serta memantau "
            "riwayat penjualan Anda secara langsung."
        )
        with st.container(horizontal=True):
            st.button(
                "Tambah transaksi baru",
                key="dash_btn_tambah",
                type="primary",
                icon=":material/add_shopping_cart:",
                on_click=_pindah_menu,
                args=("Tambah Data",),
            )
            st.button(
                "Lihat semua data",
                key="dash_btn_lihat",
                icon=":material/table_view:",
                on_click=_pindah_menu,
                args=("Lihat Data",),
            )

    df, err = ambil_data_penjualan(db_provider, user_id, backend_mode=backend_mode)
    if err:
        st.error(err, icon=":material/error:")
        return

    total_transaksi = len(df)
    total_unit = int(df["jumlah"].sum()) if not df.empty else 0
    total_pendapatan = float(df["total"].sum()) if not df.empty else 0.0
    hari_ini = date.today()
    transaksi_hari_ini = int((df["tanggal"] == hari_ini).sum()) if not df.empty else 0

    with st.grid(4, gap="medium"):
        st.metric(
            "Total transaksi",
            f"{total_transaksi:,}".replace(",", "."),
            icon=":material/receipt_long:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Total barang terjual",
            f"{total_unit:,} unit".replace(",", "."),
            icon=":material/inventory_2:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Total pendapatan",
            format_rupiah(total_pendapatan),
            icon=":material/payments:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Transaksi hari ini",
            f"{transaksi_hari_ini:,}".replace(",", "."),
            icon=":material/today:",
            border=True,
            height="stretch",
        )

    if df.empty:
        st.info(
            "Belum ada transaksi tersimpan untuk akun ini. Klik tombol "
            "'Tambah transaksi baru' di atas untuk mencatat penjualan pertama Anda.",
            icon=":material/info:",
        )
        return

    col_chart, col_recent = st.columns([1.15, 1], gap="medium")
    with col_chart:
        with st.container(border=True, height="stretch"):
            st.subheader(
                "Pendapatan per barang",
                anchor=False,
                icon=":material/bar_chart:",
            )
            ringkasan_barang = (
                df.groupby("nama_barang", as_index=False)["total"]
                .sum()
                .sort_values("total", ascending=False)
                .head(10)
            )
            st.bar_chart(
                ringkasan_barang,
                x="nama_barang",
                y="total",
                x_label="Nama barang",
                y_label="Total penjualan (Rp)",
                alt="Grafik batang total pendapatan penjualan per barang",
            )

    with col_recent:
        with st.container(border=True, height="stretch"):
            st.subheader(
                "Transaksi terbaru",
                anchor=False,
                icon=":material/history:",
            )
            recent_df = df[["kode_transaksi", "nama_barang", "jumlah", "total", "tanggal"]].head(5)
            st.dataframe(
                recent_df,
                hide_index=True,
                column_config={
                    "kode_transaksi": st.column_config.TextColumn("Kode"),
                    "nama_barang": st.column_config.TextColumn("Barang"),
                    "jumlah": st.column_config.NumberColumn("Qty", format="%d"),
                    "total": st.column_config.NumberColumn("Total", format="Rp %,d"),
                    "tanggal": st.column_config.DateColumn("Tanggal", format="YYYY-MM-DD"),
                },
                alt="Tabel lima transaksi penjualan terbaru milik kasir",
            )


def tampilkan_tambah_data(db_provider: DbProvider, backend_mode: str = "mysql") -> None:
    """Tampilkan form Tambah / Input Data dan jalankan proses Simpan Data."""
    user_id = int(st.session_state["user_id"])
    nama_kasir = str(st.session_state.get("nama", ""))
    nama_db = "Supabase" if backend_mode == "supabase" else "MySQL"

    if st.session_state.pop("reset_input_form", False):
        st.session_state["input_template_barang"] = "Input barang baru"
        st.session_state["input_kode_transaksi"] = generate_kode_transaksi()
        st.session_state["input_nama_barang"] = ""
        st.session_state["input_jumlah"] = 1
        st.session_state["input_harga"] = 0
        st.session_state["input_tanggal"] = date.today()

    st.session_state.setdefault("input_kode_transaksi", generate_kode_transaksi())
    st.session_state.setdefault("input_nama_barang", "")
    st.session_state.setdefault("input_jumlah", 1)
    st.session_state.setdefault("input_harga", 0)
    st.session_state.setdefault("input_tanggal", date.today())

    st.title(
        "Tambah data penjualan",
        anchor=False,
        icon=":material/add_shopping_cart:",
    )
    st.caption(
        f"Masukkan detail transaksi penjualan di bawah ini, lalu tekan Simpan data "
        f"untuk menyimpannya ke database {nama_db}."
    )

    last_saved = st.session_state.get("last_saved_tx")
    if last_saved:
        st.success(
            f"Transaksi **{last_saved['kode_transaksi']}** ({last_saved['nama_barang']} × "
            f"{last_saved['jumlah']} = **{format_rupiah(last_saved['total'])}**) "
            f"berhasil disimpan ke {nama_db}.",
            icon=":material/check_circle:",
        )

    riwayat_barang = ambil_daftar_barang_terakhir(db_provider, user_id, backend_mode=backend_mode)
    opsi_template = ["Input barang baru", *riwayat_barang.keys()]

    col_form, col_ringkasan = st.columns([1.35, 1], gap="medium")

    with col_form:
        with st.container(border=True):
            st.subheader(
                "Form input transaksi",
                anchor=False,
                icon=":material/edit_note:",
            )
            st.selectbox(
                "Pilihan cepat barang (dari riwayat Anda)",
                options=opsi_template,
                key="input_template_barang",
                on_change=_isi_dari_riwayat,
                args=(riwayat_barang,),
            )
            kode_transaksi = st.text_input(
                "Kode transaksi",
                key="input_kode_transaksi",
                max_chars=30,
                help="Kode transaksi dibuat otomatis dan dapat disesuaikan bila diperlukan.",
            )
            nama_barang = st.text_input(
                "Nama barang",
                key="input_nama_barang",
                max_chars=100,
                placeholder="Contoh: Baju Kemeja, Celana Panjang, Kopi Susu",
            )
            c_qty, c_harga = st.columns(2)
            with c_qty:
                jumlah = st.number_input(
                    "Jumlah beli",
                    min_value=1,
                    step=1,
                    key="input_jumlah",
                )
            with c_harga:
                harga = st.number_input(
                    "Harga satuan (Rp)",
                    min_value=0,
                    step=1000,
                    key="input_harga",
                )
            tanggal = st.date_input(
                "Tanggal transaksi",
                key="input_tanggal",
            )

            with st.container(horizontal=True):
                simpan_ditekan = st.button(
                    "Simpan data",
                    key="btn_simpan_data",
                    type="primary",
                    icon=":material/save:",
                    width="stretch",
                )
                st.button(
                    "Reset form",
                    key="btn_reset_form",
                    icon=":material/refresh:",
                    on_click=_trigger_reset_form,
                )

    total_bayar = int(jumlah) * int(harga)
    with col_ringkasan:
        with st.container(border=True):
            st.subheader(
                "Ringkasan transaksi",
                anchor=False,
                icon=":material/receipt:",
            )
            st.metric(
                "Total bayar otomatis",
                format_rupiah(total_bayar),
                border=True,
            )
            st.table(
                {
                    "Kode transaksi": kode_transaksi.strip() or "-",
                    "Nama barang": nama_barang.strip() or "-",
                    "Jumlah": f"{int(jumlah)} unit",
                    "Harga satuan": format_rupiah(harga),
                    "Tanggal": str(tanggal),
                    "Kasir": nama_kasir,
                },
                border="horizontal",
                alt="Ringkasan transaksi yang akan disimpan ke database",
            )
            st.button(
                "Buka halaman Lihat Data",
                key="add_btn_ke_lihat",
                icon=":material/table_view:",
                width="stretch",
                on_click=_pindah_menu,
                args=("Lihat Data",),
            )

    if simpan_ditekan:
        ok, pesan, saved_tx = simpan_penjualan(
            db_provider=db_provider,
            user_id=user_id,
            kode_transaksi=kode_transaksi,
            nama_barang=nama_barang,
            jumlah=int(jumlah),
            harga=float(harga),
            tanggal=tanggal,
            backend_mode=backend_mode,
        )
        if ok and saved_tx is not None:
            st.session_state["last_saved_tx"] = saved_tx
            st.session_state["reset_input_form"] = True
            st.rerun()
        else:
            st.error(pesan, icon=":material/error:")


def tampilkan_lihat_data(db_provider: DbProvider, backend_mode: str = "mysql") -> None:
    """Tampilkan seluruh data transaksi tersimpan dari database dalam tabel."""
    user_id = int(st.session_state["user_id"])
    nama_db = "Supabase" if backend_mode == "supabase" else "MySQL"

    st.title(
        "Lihat data penjualan",
        anchor=False,
        icon=":material/table_view:",
    )
    st.caption(
        f"Seluruh data di bawah diambil langsung dari tabel `penjualan` di {nama_db} "
        "dan dibatasi hanya untuk akun yang sedang login."
    )

    df, err = ambil_data_penjualan(db_provider, user_id, backend_mode=backend_mode)
    if err:
        st.error(err, icon=":material/error:")
        return

    if df.empty:
        st.info(
            "Belum ada data transaksi penjualan di database untuk akun Anda.",
            icon=":material/info:",
        )
        st.button(
            "Tambah data penjualan",
            key="empty_to_add",
            type="primary",
            icon=":material/add_shopping_cart:",
            on_click=_pindah_menu,
            args=("Tambah Data",),
        )
        return

    daftar_barang = sorted(df["nama_barang"].dropna().unique().tolist())

    with st.container(horizontal=True, vertical_alignment="bottom"):
        kata_kunci = st.text_input(
            "Cari barang atau kode transaksi",
            key="filter_kata_kunci",
            type="search",
            placeholder="Ketik nama barang atau kode...",
        )
        filter_barang = st.selectbox(
            "Filter nama barang",
            options=["Semua barang", *daftar_barang],
            key="filter_nama_barang",
        )
        urutan = st.selectbox(
            "Urutkan berdasarkan",
            options=["Terbaru", "Terlama", "Total tertinggi", "Total terendah"],
            key="filter_urutan",
        )

    filtered = df.copy()
    if kata_kunci.strip():
        pattern = kata_kunci.strip().lower()
        mask = (
            filtered["nama_barang"].str.lower().str.contains(pattern, regex=False, na=False)
            | filtered["kode_transaksi"].str.lower().str.contains(pattern, regex=False, na=False)
        )
        filtered = filtered[mask]

    if filter_barang != "Semua barang":
        filtered = filtered[filtered["nama_barang"] == filter_barang]

    if urutan == "Terbaru":
        filtered = filtered.sort_values(["tanggal", "id"], ascending=[False, False])
    elif urutan == "Terlama":
        filtered = filtered.sort_values(["tanggal", "id"], ascending=[True, True])
    elif urutan == "Total tertinggi":
        filtered = filtered.sort_values("total", ascending=False)
    else:
        filtered = filtered.sort_values("total", ascending=True)

    with st.grid(3, gap="medium"):
        st.metric(
            "Jumlah baris ditampilkan",
            f"{len(filtered):,}".replace(",", "."),
            icon=":material/list_alt:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Total unit terjual",
            f"{int(filtered['jumlah'].sum()):,} unit".replace(",", "."),
            icon=":material/inventory_2:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Total omzet",
            format_rupiah(filtered["total"].sum()),
            icon=":material/payments:",
            border=True,
            height="stretch",
        )

    st.dataframe(
        filtered,
        hide_index=True,
        column_config={
            "id": st.column_config.NumberColumn("ID", format="%d", width="small"),
            "kode_transaksi": st.column_config.TextColumn("Kode Transaksi"),
            "nama_barang": st.column_config.TextColumn("Nama Barang"),
            "jumlah": st.column_config.NumberColumn("Jumlah", format="%d"),
            "harga": st.column_config.NumberColumn("Harga Satuan", format="Rp %,d"),
            "total": st.column_config.NumberColumn("Total Harga", format="Rp %,d"),
            "tanggal": st.column_config.DateColumn("Tanggal", format="YYYY-MM-DD"),
        },
        alt="Tabel daftar transaksi penjualan dari database",
    )

    csv_data = filtered.to_csv(index=False).encode("utf-8")
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.download_button(
            "Unduh CSV",
            data=csv_data,
            file_name="data_penjualan.csv",
            mime="text/csv",
            icon=":material/download:",
        )


def tampilkan_menu(db_provider: DbProvider, backend_mode: str = "mysql") -> None:
    """Tampilkan sidebar navigasi dan jalankan menu terpilih setelah pengguna login."""
    if not st.session_state.get("logged_in") or not st.session_state.get("user_id"):
        st.warning("Silakan login terlebih dahulu untuk mengakses menu utama.")
        return

    nama = str(st.session_state.get("nama", "Pengguna"))
    username = str(st.session_state.get("username", ""))
    nama_db = "Supabase" if backend_mode == "supabase" else "MySQL"

    with st.sidebar:
        st.markdown("### :material/point_of_sale: KasirKita")
        st.caption(f"Aplikasi Kasir & Penjualan ({nama_db})")

        with st.container(border=True):
            st.markdown(f"**{nama}**")
            st.caption(f"@{username}")
            st.badge("Kasir aktif", icon=":material/verified_user:", color="green")

        st.radio(
            "Menu navigasi",
            options=list(MENU_LABELS.keys()),
            format_func=lambda key: MENU_LABELS[key],
            key="active_menu",
        )

        st.space("small")
        st.button(
            "Logout",
            key="btn_logout",
            icon=":material/logout:",
            width="stretch",
            on_click=_proses_logout,
        )

    active = st.session_state.get("active_menu", "Dashboard")
    if active == "Dashboard":
        tampilkan_dashboard(db_provider, backend_mode=backend_mode)
    elif active == "Tambah Data":
        tampilkan_tambah_data(db_provider, backend_mode=backend_mode)
    else:
        tampilkan_lihat_data(db_provider, backend_mode=backend_mode)
