from datetime import datetime, timedelta, timezone

import streamlit as st


WIB = timezone(timedelta(hours=7))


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


def filter_absensi(df, prefix):

    kelas_opsi = ["Semua"] + sorted(
        df["Kelas"].dropna().astype(str).unique().tolist(),
        key=urut_kelas
    )
    mapel_opsi = ["Semua"] + sorted(
        df["Mata Pelajaran"].dropna().astype(str).unique().tolist()
    )
    tanggal_opsi = ["Semua", "Hari ini"]

    _pilihan_valid(f"{prefix}_kelas", kelas_opsi)
    _pilihan_valid(f"{prefix}_mapel", mapel_opsi)
    _pilihan_valid(f"{prefix}_tanggal", tanggal_opsi)

    c1, c2, c3, c4 = st.columns([1, 1, 0.8, 1.2])

    kelas = c1.selectbox("Filter kelas", kelas_opsi, key=f"{prefix}_kelas")
    mapel = c2.selectbox("Filter mata pelajaran", mapel_opsi, key=f"{prefix}_mapel")
    tanggal = c3.selectbox("Filter tanggal", tanggal_opsi, key=f"{prefix}_tanggal")
    nama = c4.text_input(
        "Cari nama siswa",
        placeholder="Ketik nama siswa",
        key=f"{prefix}_nama"
    )

    hasil = df

    if kelas != "Semua":
        hasil = hasil[hasil["Kelas"].astype(str) == kelas]

    if mapel != "Semua":
        hasil = hasil[hasil["Mata Pelajaran"].astype(str) == mapel]

    if tanggal == "Hari ini":
        hari_ini = datetime.now(WIB).strftime("%Y-%m-%d")
        hasil = hasil[hasil["Tanggal"].astype(str).str[:10] == hari_ini]

    nama = nama.strip()
    if nama:
        hasil = hasil[
            hasil["Nama Siswa"].astype(str).str.contains(
                nama, case=False, regex=False, na=False
            )
        ]

    return hasil