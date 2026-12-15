from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st


WIB = timezone(timedelta(hours=7))

TANGGAL_OPSI = ["Semua", "Hari ini", "7 hari terakhir", "Bulan ini", "Pilih tanggal…"]


def urut_kelas(kelas):

    v = str(kelas).upper().replace(" ", "")

    if v.startswith("VIII") or v.startswith("8"):
        urutan = 1
    elif v.startswith("VII") or v.startswith("7"):
        urutan = 0
    elif v.startswith("IX") or v.startswith("9"):
        urutan = 2
    else:
        urutan = 3

    return (urutan, v)


def _pilihan_valid(key, opsi):

    if st.session_state.get(key, "Semua") not in opsi:
        st.session_state[key] = "Semua"


def _rentang_tanggal(pilihan, prefix):
    """Kembalikan (dari, sampai) sesuai pilihan filter tanggal, atau (None, None)."""
    hari_ini = datetime.now(WIB).date()

    if pilihan == "Hari ini":
        return hari_ini, hari_ini
    if pilihan == "7 hari terakhir":
        return hari_ini - timedelta(days=6), hari_ini
    if pilihan == "Bulan ini":
        return hari_ini.replace(day=1), hari_ini
    if pilihan == "Pilih tanggal…":
        rentang = st.date_input(
            "Rentang tanggal (klik tanggal awal lalu tanggal akhir)",
            value=(hari_ini - timedelta(days=6), hari_ini),
            max_value=hari_ini,
            format="DD/MM/YYYY",
            key=f"{prefix}_rentang",
        )
        # Saat baru klik tanggal pertama, Streamlit hanya mengembalikan 1 tanggal
        if isinstance(rentang, (list, tuple)):
            if not rentang:
                return None, None
            return rentang[0], rentang[-1]
        return rentang, rentang

    return None, None


def filter_absensi(df, prefix):

    kelas_opsi = ["Semua"] + sorted(
        df["Kelas"].dropna().astype(str).unique().tolist(),
        key=urut_kelas
    )
    mapel_opsi = ["Semua"] + sorted(
        df["Mata Pelajaran"].dropna().astype(str).unique().tolist()
    )

    _pilihan_valid(f"{prefix}_kelas", kelas_opsi)
    _pilihan_valid(f"{prefix}_mapel", mapel_opsi)
    _pilihan_valid(f"{prefix}_tanggal", TANGGAL_OPSI)

    c1, c2, c3, c4 = st.columns([1, 1, 0.8, 1.2])

    kelas = c1.selectbox("Filter kelas", kelas_opsi, key=f"{prefix}_kelas")
    mapel = c2.selectbox("Filter mata pelajaran", mapel_opsi, key=f"{prefix}_mapel")
    tanggal = c3.selectbox("Filter tanggal", TANGGAL_OPSI, key=f"{prefix}_tanggal")
    nama = c4.text_input(
        "Cari nama siswa",
        placeholder="Ketik nama siswa",
        key=f"{prefix}_nama"
    )

    # Kalender muncul di bawah baris filter jika memilih "Pilih tanggal…"
    dari, sampai = _rentang_tanggal(tanggal, prefix)

    hasil = df

    if kelas != "Semua":
        hasil = hasil[hasil["Kelas"].astype(str) == kelas]

    if mapel != "Semua":
        hasil = hasil[hasil["Mata Pelajaran"].astype(str) == mapel]

    if dari is not None:
        tgl = pd.to_datetime(
            hasil["Tanggal"].astype(str).str[:10],
            format="%Y-%m-%d", errors="coerce"
        ).dt.date
        hasil = hasil[(tgl >= dari) & (tgl <= sampai)]

    nama = nama.strip()
    if nama:
        hasil = hasil[
            hasil["Nama Siswa"].astype(str).str.contains(
                nama, case=False, regex=False, na=False
            )
        ]

    return hasil