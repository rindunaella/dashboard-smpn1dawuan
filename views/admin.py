import streamlit as st
import pandas as pd
from io import BytesIO
from utils.excel_jadwal_kbm import buat_excel_jadwal_kbm
from utils.filter_absensi import filter_absensi, urut_kelas
from services.gas_client import simpan_jadwal, simpan_data



try:
    import plotly.express as px
    PLOTLY_OK = True
except ImportError:
    PLOTLY_OK = False


# PENGATURAN GRAFIK

STATUS_ABSENSI = ["Hadir", "Izin", "Sakit", "Alpa"]
WARNA_ABSENSI = {
    "Hadir": "#1F63DB",   
    "Izin": "#7FC0FF",    
    "Sakit": "#F5B942",   
    "Alpa": "#E5484D",    
}

TINGKAT = ["VII", "VIII", "IX"]
WARNA_TINGKAT = {
    "VII": "#5AAEFF",
    "VIII": "#1F63DB",
    "IX": "#0B2559",
}


def _rapikan_grafik(fig, tinggi=360):
    fig.update_layout(
        height=tinggi,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Manrope, sans-serif", size=12, color="#13294D"),
        margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(
            title=None, orientation="h",
            yanchor="bottom", y=1.02, xanchor="left", x=0
        ),
        bargap=0.35,
    )
    fig.update_xaxes(gridcolor="#E3ECF8", title_font=dict(size=12))
    fig.update_yaxes(gridcolor="#E3ECF8", title_font=dict(size=12))
    return fig


def _kode_str(value):
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return str(value).strip()


def _tingkat(kelas):
    v = str(kelas).upper().replace(" ", "")


    if v.startswith("VIII") or v.startswith("8"):
        return "VIII"
    if v.startswith("VII") or v.startswith("7"):
        return "VII"
    if v.startswith("IX") or v.startswith("9"):
        return "IX"

    return "Lainnya"



def ringkasan_admin():
    data = st.session_state.data
    jadwal = data.get("jadwal", [])
    guru = data.get("guru", [])
    siswa = data.get("siswa", [])
    master = data.get("master", {})

    total_guru = len(guru)
    total_siswa = len(siswa)

   
    kelas_dari_jadwal = {
        str(r.get("kelas", "")).replace(" ", "").upper() for r in jadwal
    }
    mapel_dari_jadwal = {str(r.get("mapel", "")) for r in jadwal}

    total_kelas = len(master.get("kelas") or kelas_dari_jadwal)
    total_mapel = len(master.get("mapel_jp") or mapel_dari_jadwal)


    total_jp = len(jadwal)
    rata_jp = round(total_jp / total_guru, 1) if total_guru else 0

    baris1 = st.columns(3)
    baris1[0].metric("Total Guru", total_guru)
    baris1[1].metric("Total Siswa", total_siswa)
    baris1[2].metric("Total Kelas", total_kelas)

    baris2 = st.columns(3)
    baris2[0].metric("Total Mata Pelajaran", total_mapel)
    baris2[1].metric("Total Jam Mengajar / Minggu", f"{total_jp} JP")
    baris2[2].metric("Rata-rata Jam per Guru", f"{rata_jp} JP")




def grafik_absensi_per_kelas(df):
    data = (
        df.assign(Kelas=df["Kelas"].astype(str))
        .groupby(["Kelas", "Status Kehadiran"])
        .size()
        .reset_index(name="Jumlah")
    )

    urutan_kelas = sorted(data["Kelas"].unique().tolist())

    if PLOTLY_OK:
        fig = px.bar(
            data,
            x="Kelas",
            y="Jumlah",
            color="Status Kehadiran",
            color_discrete_map=WARNA_ABSENSI,
            category_orders={
                "Kelas": urutan_kelas,
                "Status Kehadiran": STATUS_ABSENSI,
            },
            barmode="stack",
        )

        tertinggi = data.groupby("Kelas")["Jumlah"].sum().max()
        if tertinggi <= 10:
            fig.update_yaxes(dtick=1)

        fig.update_traces(
            hovertemplate="Kelas %{x}<br>%{fullData.name}: %{y} siswa<extra></extra>"
        )
        st.plotly_chart(
            _rapikan_grafik(fig),
            use_container_width=True,
            config={"displayModeBar": False}
        )

    else:
        tabel = (
            data.pivot(
                index="Kelas",
                columns="Status Kehadiran",
                values="Jumlah"
            )
            .reindex(columns=STATUS_ABSENSI)
            .fillna(0)
        )
        st.bar_chart(
            tabel,
            color=[WARNA_ABSENSI[s] for s in STATUS_ABSENSI]
        )




def _data_beban_guru():
    jadwal = st.session_state.data["jadwal"]
    guru_list = st.session_state.data["guru"]

    hitung = {}
    for r in jadwal:
        kunci = (_kode_str(r.get("kode")), _tingkat(r.get("kelas", "")))
        hitung[kunci] = hitung.get(kunci, 0) + 1

    baris = []
    for g in guru_list:
        kode = _kode_str(g.get("kode"))
        nama = str(g.get("nama", kode))

        for tingkat in TINGKAT:
            baris.append({
                "Guru": nama,
                "Tingkat": tingkat,
                "Jam": hitung.get((kode, tingkat), 0),
            })

    return pd.DataFrame(baris)


def grafik_beban_guru():
    
    df = _data_beban_guru()

    if df.empty:
        st.info("Belum ada data guru.")
        return


    urutan = (
        df.groupby("Guru")["Jam"].sum().sort_values().index.tolist()
    )

    if PLOTLY_OK:
        fig = px.bar(
            df,
            x="Jam",
            y="Guru",
            color="Tingkat",
            orientation="h",
            color_discrete_map=WARNA_TINGKAT,
            category_orders={"Guru": urutan, "Tingkat": TINGKAT},
            barmode="stack",
        )

        fig.update_xaxes(title="Jam mengajar per minggu (JP)")
        fig.update_yaxes(title=None)
        fig.update_traces(
            hovertemplate="%{y}<br>Kelas %{fullData.name}: %{x} JP<extra></extra>"
        )

        tinggi = max(300, 42 * len(urutan) + 90)
        st.plotly_chart(
            _rapikan_grafik(fig, tinggi),
            use_container_width=True,
            config={"displayModeBar": False}
        )

    else:
        tabel = (
            df.pivot(index="Guru", columns="Tingkat", values="Jam")
            .reindex(columns=TINGKAT)
            .fillna(0)
        )
        st.bar_chart(
            tabel,
            color=[WARNA_TINGKAT[t] for t in TINGKAT]
        )



HARI_URUT = ["Senin", "Selasa", "Rabu", "Kamis", "Jum'at", "Sabtu"]


def _norm_hari(hari):
    return "".join(ch for ch in str(hari).lower() if ch.isalpha())


def _norm_kelas(kelas):
    v = str(kelas).upper().replace(" ", "")
    for romawi, angka in (("VIII", "8"), ("VII", "7"), ("IX", "9")):
        if v.startswith(romawi):
            return angka + v[len(romawi):]
    return v


def _cek_bentrok_jadwal(rows):
    """Cari kelas atau guru yang punya 2 jadwal di hari dan jam yang sama."""
    pesan, kelas_isi, guru_isi = [], {}, {}
    for r in rows:
        try:
            jam = int(r.get("jam_ke"))
        except (TypeError, ValueError):
            continue
        hari = r.get("hari", "")
        k_kelas = (_norm_hari(hari), jam, _norm_kelas(r.get("kelas", "")))
        k_guru = (_norm_hari(hari), jam, _kode_str(r.get("kode")))
        if k_kelas in kelas_isi:
            lama = kelas_isi[k_kelas]
            pesan.append(
                f"Kelas {r.get('kelas')} sudah ada pelajaran {lama.get('mapel')} "
                f"({lama.get('guru')}) pada {hari} jam ke-{jam}."
            )
        else:
            kelas_isi[k_kelas] = r
        if k_guru in guru_isi:
            lama = guru_isi[k_guru]
            pesan.append(
                f"{r.get('guru')} sudah mengajar {lama.get('mapel')} di kelas "
                f"{lama.get('kelas')} pada {hari} jam ke-{jam}."
            )
        else:
            guru_isi[k_guru] = r
    return pesan


def _edit_jadwal(rows, idx_tampil):
    """Tabel jadwal yang bisa diubah per baris, dengan kolom Hapus."""
    data = st.session_state.data
    master = data.get("master", {})
    st.session_state.setdefault("ver_edit_jadwal", 0)

    if not idx_tampil:
        st.info("Tidak ada jadwal yang cocok dengan filter.")
        return

    # Slot per hari: nama hari resmi -> {jam_ke: waktu}
    slots = master.get("slots", {}) or {}
    slot_hari = {}
    for nama, daftar in slots.items():
        slot_hari[_norm_hari(nama)] = (
            nama, {int(x["jam_ke"]): x["waktu"] for x in daftar}
        )
    urut = {_norm_hari(h): i for i, h in enumerate(HARI_URUT)}
    hari_opsi = [v[0] for k, v in sorted(slot_hari.items(), key=lambda kv: urut.get(kv[0], 99))]
    jam_opsi = sorted({j for _, peta in slot_hari.values() for j in peta})

    kelas_opsi = list(master.get("kelas") or sorted({str(r.get("kelas", "")) for r in rows}))
    kelas_resmi = {_norm_kelas(k): k for k in kelas_opsi}
    guru_map = {
        f'{g.get("nama", "")} ({g.get("kode", "")})': g
        for g in data.get("guru", []) if str(g.get("nama", "")).strip()
    }
    label_per_kode = {_kode_str(g.get("kode")): lab for lab, g in guru_map.items()}
    mapel_opsi = list((master.get("mapel_jp") or {}).keys()) or sorted(
        {str(r.get("mapel", "")) for r in rows if r.get("mapel")}
    )

    def _baris(r):
        hk = _norm_hari(r.get("hari", ""))
        return {
            "Hapus": False,
            "Hari": slot_hari.get(hk, (r.get("hari", ""), {}))[0],
            "Jam ke": int(r.get("jam_ke", 0) or 0),
            "Waktu": r.get("waktu", ""),
            "Kelas": kelas_resmi.get(_norm_kelas(r.get("kelas", "")), r.get("kelas", "")),
            "Guru": label_per_kode.get(_kode_str(r.get("kode")), r.get("guru", "")),
            "Mapel": r.get("mapel", ""),
        }

    awal = pd.DataFrame([_baris(rows[i]) for i in idx_tampil], index=idx_tampil)

    edited = st.data_editor(
        awal,
        key=f"editor_jadwal_{st.session_state['ver_edit_jadwal']}_{hash(tuple(idx_tampil))}",
        hide_index=True,
        use_container_width=True,
        num_rows="fixed",
        disabled=["Waktu"],
        column_config={
            "Hapus": st.column_config.CheckboxColumn("Hapus", default=False, width="small"),
            "Hari": st.column_config.SelectboxColumn("Hari", options=hari_opsi, required=True),
            "Jam ke": st.column_config.SelectboxColumn("Jam ke", options=jam_opsi, required=True),
            "Waktu": st.column_config.TextColumn("Waktu (otomatis)"),
            "Kelas": st.column_config.SelectboxColumn("Kelas", options=kelas_opsi, required=True),
            "Guru": st.column_config.SelectboxColumn("Guru", options=list(guru_map), required=True),
            "Mapel": st.column_config.SelectboxColumn("Mapel", options=mapel_opsi, required=True),
        },
    )

    kolom = ["Hari", "Jam ke", "Kelas", "Guru", "Mapel"]
    hapus = edited["Hapus"].fillna(False).astype(bool)
    diubah = [
        i for i in edited.index
        if not hapus[i] and any(
            str(edited.at[i, k]) != str(awal.at[i, k]) for k in kolom
        )
    ]
    n_hapus = int(hapus.sum())
    st.caption(f"{len(diubah)} baris diubah, {n_hapus} baris akan dihapus.")

    b1, b2, _ = st.columns([1.3, 1, 3])
    simpan = b1.button(
        "Simpan", type="primary", use_container_width=True,
        disabled=not (diubah or n_hapus), key="simpan_edit_jadwal"
    )
    if b2.button("Batal", use_container_width=True, key="batal_edit_jadwal"):
        st.session_state["mode_edit_jadwal"] = False
        st.session_state["ver_edit_jadwal"] += 1
        st.rerun()

    if not simpan:
        return

    err, baru, hasil_ubah = [], [], []
    for i, r in enumerate(rows):
        if i not in edited.index:
            baru.append(r)
            continue
        if hapus[i]:
            continue
        e = edited.loc[i]
        if i not in diubah:
            baru.append(r)
            continue
        hk = _norm_hari(e["Hari"])
        try:
            jam = int(e["Jam ke"])
        except (TypeError, ValueError):
            jam = None
        waktu = slot_hari.get(hk, ("", {}))[1].get(jam)
        g = guru_map.get(e["Guru"])
        if waktu is None:
            err.append(f"{e['Hari']} jam ke-{e['Jam ke']} tidak ada di data slot.")
            continue
        if g is None:
            err.append(f"Guru {e['Guru']} tidak ditemukan di Data Guru.")
            continue
        baris_baru = {
            "hari": e["Hari"], "waktu": waktu, "kelas": e["Kelas"],
            "nip": g.get("nip", ""), "guru": g.get("nama", ""),
            "mapel": e["Mapel"], "jam_ke": jam, "kode": int(g["kode"]),
        }
        baru.append(baris_baru)
        hasil_ubah.append(baris_baru)

    # Baris yang diubah dicek terakhir, supaya pesan bentrok menyebut baris itu
    id_ubah = {id(r) for r in hasil_ubah}
    err += _cek_bentrok_jadwal(
        [r for r in baru if id(r) not in id_ubah] + hasil_ubah
    )
    if err:
        st.error(
            "⚠️ Perubahan tidak disimpan:\n\n"
            + "\n".join(f"- {x}" for x in err[:10])
            + (f"\n- ...dan {len(err) - 10} masalah lain." if len(err) > 10 else "")
        )
        return

    try:
        with st.spinner("Menyimpan jadwal..."):
            simpan_jadwal(baru)
    except Exception as ex:
        st.error(f"Gagal menyimpan ke server: {ex}")
        return

    data["jadwal"] = baru
    st.session_state["mode_edit_jadwal"] = False
    st.session_state["ver_edit_jadwal"] += 1
    st.toast(f"Jadwal disimpan: {len(diubah)} diubah, {n_hapus} dihapus.")
    st.rerun()


def manajemen_jadwal():

    st.caption(
        ""
        ""
    )

    rows = st.session_state.data["jadwal"]

    ringkasan_admin()

    if rows:
        with st.container(border=True, key="card_grafik_beban_guru"):
            st.markdown("### Beban Jam Mengajar per Guru")
            grafik_beban_guru()

    

    with st.container(border=True, key="card_daftar_jadwal"):

        st.session_state.setdefault("mode_edit_jadwal", False)
        mode_edit = st.session_state["mode_edit_jadwal"]
        judul_col, edit_col = st.columns([4, 1])
        judul_col.markdown("### Daftar Jadwal")
        if edit_col.button(
            "✖ Tutup edit" if mode_edit else "Edit",
            key="toggle_edit_jadwal", use_container_width=True,
            disabled=not rows
        ):
            st.session_state["mode_edit_jadwal"] = not mode_edit
            st.rerun()

        if not rows:
            st.info("Belum ada jadwal.")
        else:

           
            guru_opsi = ["Semua"] + sorted(
                {str(r.get("guru", "")) for r in rows if r.get("guru")}
            )
            kelas_opsi = ["Semua"] + sorted(
                {str(r.get("kelas", "")) for r in rows if r.get("kelas")},
                key=urut_kelas
            )

            
            if st.session_state.get("filter_guru_manajemen", "Semua") not in guru_opsi:
                st.session_state["filter_guru_manajemen"] = "Semua"
            if st.session_state.get("filter_kelas_manajemen", "Semua") not in kelas_opsi:
                st.session_state["filter_kelas_manajemen"] = "Semua"

            urut_h = {_norm_hari(h): i for i, h in enumerate(HARI_URUT)}
            hari_opsi = ["Semua"] + sorted(
                {str(r.get("hari", "")) for r in rows if r.get("hari")},
                key=lambda h: urut_h.get(_norm_hari(h), 99)
            )
            if st.session_state.get("filter_hari_manajemen", "Semua") not in hari_opsi:
                st.session_state["filter_hari_manajemen"] = "Semua"

            f1, f2, f4, f3 = st.columns([2, 1, 1, 1])

            pilih_guru = f1.selectbox(
                "Filter nama guru",
                guru_opsi,
                key="filter_guru_manajemen"
            )
            pilih_kelas = f2.selectbox(
                "Filter kelas",
                kelas_opsi,
                key="filter_kelas_manajemen"
            )
            pilih_hari = f4.selectbox(
                "Filter hari",
                hari_opsi,
                key="filter_hari_manajemen"
            )

            
            hasil = [
                (idx, row) for idx, row in enumerate(rows)
                if (pilih_guru == "Semua" or str(row.get("guru", "")) == pilih_guru)
                and (pilih_kelas == "Semua" or str(row.get("kelas", "")) == pilih_kelas)
                and (pilih_hari == "Semua" or str(row.get("hari", "")) == pilih_hari)
            ]

            if mode_edit:
                _edit_jadwal(rows, [idx for idx, _ in hasil])

        if rows and not mode_edit:
            per_halaman = 10
            jumlah_halaman = max(1, -(-len(hasil) // per_halaman))

           
            tanda = (pilih_guru, pilih_kelas, pilih_hari)
            if st.session_state.get("_tanda_filter_manajemen") != tanda:
                st.session_state["_tanda_filter_manajemen"] = tanda
                st.session_state["halaman_manajemen"] = 1

            if st.session_state.get("halaman_manajemen", 1) > jumlah_halaman:
                st.session_state["halaman_manajemen"] = jumlah_halaman

            halaman = f3.number_input(
                "Halaman",
                min_value=1,
                max_value=jumlah_halaman,
                step=1,
                key="halaman_manajemen"
            )

            awal = (int(halaman) - 1) * per_halaman
            tampil = hasil[awal:awal + per_halaman]

            st.caption(
                f"Menampilkan {len(tampil)} dari {len(hasil)} jadwal "
                f"(total {len(rows)} jadwal), halaman {int(halaman)} "
                f"dari {jumlah_halaman}."
            )

            if not hasil:
                st.info("Tidak ada jadwal yang cocok dengan filter.")
            else:

              
                header = st.columns(
                    [0.8, 1.1, 0.7, 1.4, 1.1, 1.1, 0.7, 0.6, 1.0],
                    gap="small"
                )

                headers = [
                    "Hari", "Waktu", "Kelas", "NIP",
                    "Guru", "Mapel", "Jam ke", "Kode", "Aksi"
                ]

                for col, title in zip(header, headers):
                    col.markdown(f"**{title}**")

                st.divider()

                
                for idx, row in tampil:

                    cols = st.columns(
                        [0.8, 1.1, 0.7, 1.4, 1.1, 1.1, 0.7, 0.6, 1.0],
                        gap="small"
                    )

                 
                    values = [
                        row.get("hari", "-"),
                        row.get("waktu", "-"),
                        row.get("kelas", "-"),
                        row.get("nip", "-"),
                        row.get("guru", "-"),
                        row.get("mapel", "-"),
                        row.get("jam_ke", "-"),
                        row.get("kode", "-")
                    ]

                    for col, value in zip(cols[:8], values):
                        col.write(value)

                    
                    if cols[8].button(
                        "Hapus",
                        key=f"hapus_jadwal_{idx}",
                        help="Hapus jadwal pada baris ini",
                        use_container_width=True
                    ):

                        deleted = rows.pop(idx)

                        try:
                            with st.spinner("Menghapus jadwal..."):
                                simpan_jadwal(rows)
                        except Exception as e:
                        
                            rows.insert(idx, deleted)
                            st.error(f"Gagal menghapus di server: {e}")
                        else:
                            st.toast(
                                f"Jadwal {deleted['kelas']} - "
                                f"{deleted['mapel']} berhasil dihapus."
                            )
                            st.rerun()

                    st.divider()

    _tombol_unduh()



def monitoring_absensi():

    df = pd.DataFrame(st.session_state.data["absensi"])

    if df.empty:
        st.info("Belum ada data absensi.")
        return

    st.caption(
        ""
        ""
    )


    with st.container(border=True, key="card_grafik_absensi"):
        st.markdown("### Kehadiran per Kelas")
        grafik_absensi_per_kelas(df)

 
    df = filter_absensi(df, "filter_absensi_admin")

    if df.empty:
        st.info("Tidak ada data absensi yang cocok dengan filter.")
        return

    st.caption(f"Menampilkan {len(df)} catatan absensi.")

    cols = st.columns(4)

    for col, status in zip(cols, STATUS_ABSENSI):

        col.metric(
            status,
            int((df["Status Kehadiran"] == status).sum())
        )

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True
    )





def export_jadwal(user=None, role="Admin"):

   
    rows = st.session_state.data["jadwal"]

 
    if role == "Guru" and user:

        rows = [
            r for r in rows
            if str(r["kode"]) == str(user["kode"])
        ]


    elif role == "Siswa" and user:

        rows = [
            r for r in rows
            if r["kelas"].replace(" ", "")
            == user["kelas"].replace(" ", "")
        ]

    df = pd.DataFrame(rows)

    if df.empty:
        st.info("Tidak ada jadwal untuk diekspor.")
        return

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True
    )

    output = BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:

        df.to_excel(
            writer,
            index=False,
            sheet_name="Jadwal"
        )

    st.download_button(
        label="Unduh Excel",
        data=output.getvalue(),
        file_name="jadwal_smpn1_dawuan.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )



def _tombol_unduh():
    df_all = pd.DataFrame(st.session_state.data["jadwal"])

    if df_all.empty:
        return

    st.divider()
    excel_kbm = buat_excel_jadwal_kbm(
        jadwal=st.session_state.data["jadwal"],
        guru=st.session_state.data["guru"],
        tahun_mulai=2026,
        semester="GANJIL",
        logo_kiri="assets/logo_kiri.png",
        logo_kanan="assets/logo_kanan.png",
    )

    st.download_button(
        label="Unduh Seluruh Jadwal Sesuai Template (Excel)",
        data=excel_kbm,
        file_name="Jadwal_KBM_SMPN_1_Dawuan.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )


# ---------- Manajemen Data ----------
KONFIG_DATA = {
    "siswa": {
        "judul": "Data Siswa",
        "kolom": {"kelas": "Kelas", "nisn": "NISN", "nama": "Nama"},
        "wajib": ["kelas", "nisn", "nama"],
        "angka": ["nisn"],
        "unik": ["nisn"],
        "sheet": "Siswa",
        "file": "Template_Data_Siswa.xlsx",
    },
    "guru": {
        "judul": "Data Guru",
        "kolom": {"nip": "NIP", "nama": "Nama", "kode": "Kode"},
        "wajib": ["kode", "nama"],
        "angka": ["kode", "nip"],
        "unik": ["kode", "nip"],
        "sheet": "Guru",
        "file": "Template_Data_Guru.xlsx",
    },
}

DATA_PER_HALAMAN = 10
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _buat_template(kolom, nama_sheet):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(columns=kolom).to_excel(
            writer, index=False, sheet_name=nama_sheet
        )
        ws = writer.sheets[nama_sheet]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 26
    return output.getvalue()


def _ganti_halaman(key, delta):
    st.session_state[key] = st.session_state.get(key, 1) + delta


def _baca_import(file, jenis):
    cfg = KONFIG_DATA[jenis]

    try:
        df = pd.read_excel(file, dtype=str)
    except Exception as e:
        return None, [f"File tidak dapat dibaca: {e}"]

    df.columns = [str(c).strip() for c in df.columns]
    peta = {c.lower(): c for c in df.columns}
    label = list(cfg["kolom"].values())

    hilang = [l for l in label if l.lower() not in peta]
    if hilang:
        return None, [
            f"Kolom tidak ditemukan: {', '.join(hilang)}. "
            "Gunakan template yang disediakan."
        ]

    df = df[[peta[l.lower()] for l in label]]
    df.columns = list(cfg["kolom"].keys())
    df = df.fillna("").astype(str).apply(lambda s: s.str.strip())

    for k in cfg["angka"]:
        df[k] = df[k].str.replace(r"\.0$", "", regex=True)

    df = df[(df != "").any(axis=1)]
    if df.empty:
        return None, ["File tidak berisi data."]

    err = []
    for i, r in df.iterrows():
        baris = i + 2  
        for k in cfg["wajib"]:
            if not r[k]:
                err.append(f"Baris {baris}: kolom {cfg['kolom'][k]} kosong.")
        for k in cfg["angka"]:
            if r[k] and not r[k].isdigit():
                err.append(f"Baris {baris}: {cfg['kolom'][k]} harus berupa angka.")

    for k in cfg["unik"]:
        isi = df[k][df[k] != ""]
        dobel = isi[isi.duplicated()].unique()
        if len(dobel):
            err.append(
                f"{cfg['kolom'][k]} ganda: {', '.join(list(dobel)[:5])}"
            )

    if err:
        return None, err

    rows = df.to_dict("records")
    if jenis == "guru":
        for r in rows:
            r["kode"] = int(r["kode"])
    return rows, []


def _validasi_data(df, jenis):
    """Cek kolom wajib, angka, dan data ganda. Kembalikan daftar error."""
    cfg = KONFIG_DATA[jenis]
    err = []
    for no, (_, r) in enumerate(df.iterrows(), start=1):
        nama = r.get("nama", "") or f"baris {no}"
        for k in cfg["wajib"]:
            if not str(r[k]).strip():
                err.append(f"{nama}: kolom {cfg['kolom'][k]} kosong.")
        for k in cfg["angka"]:
            v = str(r[k]).strip()
            if v and not v.isdigit():
                err.append(f"{nama}: {cfg['kolom'][k]} harus berupa angka.")
    for k in cfg["unik"]:
        isi = df[k][df[k].astype(str).str.strip() != ""].astype(str)
        dobel = isi[isi.duplicated()].unique()
        if len(dobel):
            err.append(f"{cfg['kolom'][k]} ganda: {', '.join(list(dobel)[:5])}")
    return err


def _kode_guru_dipakai():
    """Kode guru yang masih dipakai di jadwal atau penugasan."""
    data = st.session_state.data
    dipakai = {_kode_str(r.get("kode")) for r in data.get("jadwal", [])}
    dipakai |= {
        _kode_str(p.get("kode"))
        for p in (data.get("master", {}).get("penugasan") or [])
    }
    return dipakai


def _filter_data(df, jenis):
    """Tampilkan filter dan kembalikan data yang sudah difilter."""
    if jenis == "siswa":
        c1, c2 = st.columns([1, 2])
        kelas_opsi = ["Semua"] + sorted(
            {k for k in df["kelas"] if str(k).strip()}, key=urut_kelas
        )
        key_kelas = "filter_kelas_data_siswa"
        if st.session_state.get(key_kelas, "Semua") not in kelas_opsi:
            st.session_state[key_kelas] = "Semua"
        pilih_kelas = c1.selectbox("Filter kelas", kelas_opsi, key=key_kelas)
        if pilih_kelas != "Semua":
            df = df[df["kelas"] == pilih_kelas]
        cari = c2.text_input(
            "Cari nama atau NISN", placeholder="Ketik nama atau NISN",
            key="cari_data_siswa"
        )
        kolom_cari = ["nama", "nisn"]
    else:
        cari = st.text_input(
            "Cari nama, NIP, atau kode guru",
            placeholder="Ketik nama, NIP, atau kode", key="cari_data_guru"
        )
        kolom_cari = ["nama", "nip", "kode"]

    cari = cari.strip().lower()
    if cari:
        cocok = pd.Series(False, index=df.index)
        for k in kolom_cari:
            cocok |= df[k].astype(str).str.lower().str.contains(cari, regex=False)
        df = df[cocok]
    return df


def _mode_edit(df_all, df_f, jenis):
    """Tabel yang bisa diubah per baris, dengan kolom Hapus."""
    cfg = KONFIG_DATA[jenis]
    key_edit = f"mode_edit_{jenis}"
    key_ver_edit = f"ver_edit_{jenis}"
    st.session_state.setdefault(key_ver_edit, 0)

    kolom_kunci = "NISN" if jenis == "siswa" else "Kode"
    st.caption(
        ""
    )

    if df_f.empty:
        st.info("Tidak ada data yang cocok dengan filter.")
        return

    tabel = df_f.rename(columns=cfg["kolom"]).copy()
    tabel.insert(0, "Hapus", False)

    column_config = {
        "Hapus": st.column_config.CheckboxColumn("Hapus", default=False, width="small"),
    }
    if jenis == "siswa":
        kelas_master = list(st.session_state.data.get("master", {}).get("kelas") or [])
        if kelas_master:
            column_config["Kelas"] = st.column_config.SelectboxColumn(
                "Kelas", options=kelas_master, required=True
            )

    edited = st.data_editor(
        tabel,
 
        key=f"editor_{jenis}_{st.session_state[key_ver_edit]}_{hash(tuple(df_f.index))}",
        hide_index=True,
        use_container_width=True,
        num_rows="fixed",
        disabled=[kolom_kunci],
        column_config=column_config,
    )

    hapus = edited["Hapus"].fillna(False).astype(bool)
    diubah = []
    for idx, r in edited.iterrows():
        if hapus[idx]:
            continue
        for k, lab in cfg["kolom"].items():
            nilai = "" if pd.isna(r[lab]) else str(r[lab]).strip()
            if nilai != str(df_all.at[idx, k]):
                diubah.append(idx)
                break
    n_hapus = int(hapus.sum())

    st.caption(f"{len(diubah)} baris diubah, {n_hapus} baris akan dihapus.")

    b1, b2, _ = st.columns([1.3, 1, 3])
    simpan = b1.button(
        "Simpan", type="primary", use_container_width=True,
        disabled=not (diubah or n_hapus), key=f"simpan_edit_{jenis}"
    )
    batal = b2.button("Batal", use_container_width=True, key=f"batal_edit_{jenis}")

    if batal:
        st.session_state[key_edit] = False
        st.session_state[key_ver_edit] += 1
        st.rerun()

    if not simpan:
        return

    baru = df_all.copy()
    for idx, r in edited.iterrows():
        for k, lab in cfg["kolom"].items():
            baru.at[idx, k] = "" if pd.isna(r[lab]) else str(r[lab]).strip()
    idx_hapus = edited.index[hapus.values]
    dihapus = baru.loc[idx_hapus]
    baru = baru.drop(index=idx_hapus)

    err = _validasi_data(baru, jenis)

    if jenis == "guru" and n_hapus:
        dipakai = _kode_guru_dipakai()
        masih = [
            f"{r['nama']} (kode {r['kode']})"
            for _, r in dihapus.iterrows() if _kode_str(r["kode"]) in dipakai
        ]
        if masih:
            err.append(
                "Guru berikut masih punya jadwal atau penugasan, hapus dulu di menu "
                "Penugasan/Manajemen Jadwal: " + ", ".join(masih)
            )

    if err:
        st.error(
            "Perubahan tidak disimpan:\n\n"
            + "\n".join(f"- {e}" for e in err[:10])
        )
        return

    rows = baru.to_dict("records")
    if jenis == "guru":
        for r in rows:
            r["kode"] = int(r["kode"])

    try:
        with st.spinner(f"Menyimpan {cfg['judul']}..."):
            simpan_data(jenis, rows)
    except Exception as e:
        st.error(f"Gagal menyimpan ke server: {e}")
        return

    if jenis == "guru":
        st.session_state.pop("data", None)   
    else:
        st.session_state.data[jenis] = rows
    st.session_state[key_edit] = False
    st.session_state[key_ver_edit] += 1
    st.toast(f"{cfg['judul']} disimpan: {len(diubah)} diubah, {n_hapus} dihapus.")
    st.rerun()


def _bagian_data(jenis):
    cfg = KONFIG_DATA[jenis]
    kunci = list(cfg["kolom"].keys())
    label = list(cfg["kolom"].values())

    key_hal = f"hal_data_{jenis}"
    key_ver = f"ver_upload_{jenis}"
    key_edit = f"mode_edit_{jenis}"
    st.session_state.setdefault(key_hal, 1)
    st.session_state.setdefault(key_ver, 0)
    st.session_state.setdefault(key_edit, False)

    rows = st.session_state.data.get(jenis, [])
    df_all = pd.DataFrame(rows)
    for k in kunci:
        if k not in df_all.columns:
            df_all[k] = ""
    df_all = df_all[kunci].fillna("").astype(str).reset_index(drop=True)

    with st.container(border=True, key=f"card_data_{jenis}"):
        judul_col, edit_col = st.columns([4, 1])
        judul_col.markdown(f"### {cfg['judul']}")
        mode_edit = st.session_state[key_edit]
        if edit_col.button(
            "✖ Tutup edit" if mode_edit else "Edit",
            key=f"toggle_edit_{jenis}", use_container_width=True,
            disabled=df_all.empty
        ):
            st.session_state[key_edit] = not mode_edit
            st.rerun()

        if df_all.empty:
            st.info("Belum ada data.")
            df_f = df_all
        else:
            df_f = _filter_data(df_all, jenis)

        if mode_edit and not df_all.empty:
            _mode_edit(df_all, df_f, jenis)
        elif not df_all.empty:
            total = len(df_f)
            jumlah_halaman = max(1, -(-total // DATA_PER_HALAMAN))

           
            tanda = (total, tuple(df_f.index[:3]))
            if st.session_state.get(f"_tanda_{jenis}") != tanda:
                st.session_state[f"_tanda_{jenis}"] = tanda
                st.session_state[key_hal] = 1
            st.session_state[key_hal] = min(max(1, st.session_state[key_hal]), jumlah_halaman)
            hal = st.session_state[key_hal]

            if total == 0:
                st.info("Tidak ada data yang cocok dengan filter.")
            else:
                awal = (hal - 1) * DATA_PER_HALAMAN
                tampil = df_f.iloc[awal:awal + DATA_PER_HALAMAN].rename(columns=cfg["kolom"])
                tampil.insert(0, "No", range(awal + 1, awal + len(tampil) + 1))
                st.dataframe(tampil, use_container_width=True, hide_index=True)

                p1, p2, p3 = st.columns([1, 2, 1])
                p1.button(
                    "‹ Sebelumnya", key=f"prev_{jenis}",
                    disabled=hal <= 1, use_container_width=True,
                    on_click=_ganti_halaman, args=(key_hal, -1)
                )
                keterangan = f"{total} data"
                if total != len(df_all):
                    keterangan = f"{total} dari {len(df_all)} data"
                p2.markdown(
                    f"<div style='text-align:center;padding-top:.45rem;'>"
                    f"Halaman {hal} dari {jumlah_halaman} ({keterangan})</div>",
                    unsafe_allow_html=True
                )
                p3.button(
                    "Berikutnya ›", key=f"next_{jenis}",
                    disabled=hal >= jumlah_halaman, use_container_width=True,
                    on_click=_ganti_halaman, args=(key_hal, 1)
                )

        st.divider()

        c1, c2 = st.columns(2)

        c1.download_button(
            f"Unduh Template {cfg['judul']}",
            data=_buat_template(label, cfg["sheet"]),
            file_name=cfg["file"],
            mime=MIME_XLSX,
            use_container_width=True,
            key=f"template_{jenis}"
        )

        with c2.popover("Import Data", use_container_width=True):
            st.caption(
                f"Pilih file Excel (.xlsx) dengan kolom: {', '.join(label)}."
            )
            file = st.file_uploader(
                "File Excel",
                type=["xlsx"],
                key=f"upload_{jenis}_{st.session_state[key_ver]}",
                label_visibility="collapsed"
            )

        if file is not None:
            hasil, err = _baca_import(file, jenis)

            if err:
                st.error(
                    "Import dibatalkan:\n\n"
                    + "\n".join(f"- {e}" for e in err[:10])
                    + (f"\n- ...dan {len(err) - 10} masalah lain." if len(err) > 10 else "")
                )
            else:
                st.info(
                    f"File **{file.name}** berisi {len(hasil)} data. "
                    f"{cfg['judul']} saat ini ({len(df_all)} data) akan diganti seluruhnya."
                )
                if st.button(
                    f"Ganti {cfg['judul']} dengan file ini",
                    type="primary", key=f"terapkan_{jenis}"
                ):
                    try:
                        with st.spinner(f"Menyimpan {cfg['judul']}..."):
                            simpan_data(jenis, hasil)
                    except Exception as e:
                        st.error(f"Gagal menyimpan ke server: {e}")
                    else:
                        if jenis == "guru":
                            st.session_state.pop("data", None)
                        else:
                            st.session_state.data[jenis] = hasil
                        st.session_state[key_hal] = 1
                        st.session_state[key_ver] += 1
                        st.toast(f"{cfg['judul']} berhasil diganti ({len(hasil)} data).")
                        st.rerun()


def manajemen_data():
    _bagian_data("siswa")
    _bagian_data("guru")