"""Salah Langkah di Pasar - naskah, suara, dan daftar shot (produksi 2D ClipForge)."""
from __future__ import annotations

FPS = 24
SCENES = [
    ('s1', 'Suasana pasar pagi', 40),
    ('s2', 'Kedatangan Doni', 40),
    ('s3', 'Bu Siti berbelanja', 40),
    ('s4', 'Niat buruk', 40),
    ('s5', 'Aksi pencopetan', 40),
    ('s6', 'Kejar-kejaran di pasar', 60),
    ('s7', 'Copet tertangkap', 40),
    ('s8', 'Amuk massa', 60),
    ('s9', 'Petugas keamanan datang', 45),
    ('s10', 'Pengakuan Doni', 60),
    ('s11', 'Kedatangan polisi', 45),
    ('s12', 'Setelah kejadian', 45),
    ('s13', 'Kesempatan kedua', 45),
]

# (voice, rate, pitch) - suara Indonesia neural, dibedakan per karakter.
VOICES = {
    'doni':   ('id-ID-ArdiNeural', '+10%', '-2Hz'),
    'siti':   ('id-ID-GadisNeural', '+9%', '-4Hz'),
    'slamet': ('id-ID-ArdiNeural', '+7%', '-10Hz'),
    'bowo':   ('id-ID-ArdiNeural', '+10%', '-16Hz'),
    'udin':   ('id-ID-ArdiNeural', '+14%', '+10Hz'),
    'joko':   ('id-ID-ArdiNeural', '+10%', '-8Hz'),
    'marni':  ('id-ID-GadisNeural', '+8%', '-10Hz'),
    'arif':   ('id-ID-ArdiNeural', '+10%', '-5Hz'),
    'penjual': ('id-ID-GadisNeural', '+9%', '+0Hz'),
    'pembeli': ('id-ID-GadisNeural', '+9%', '+2Hz'),
    'ikan':   ('id-ID-ArdiNeural', '+12%', '+4Hz'),
    'warga1': ('id-ID-ArdiNeural', '+14%', '+6Hz'),
    'warga2': ('id-ID-GadisNeural', '+14%', '+4Hz'),
    'warga3': ('id-ID-ArdiNeural', '+14%', '-2Hz'),
    'narrator': ('id-ID-ArdiNeural', '+6%', '-2Hz'),
}

# speaker, teks, (opsional) volume/pitch khusus
SCRIPTS = {
    's1': [
        ('slamet', 'Sayur, sayur! Bayam segar, kangkung segar! Monggo, Bu!'),
        ('udin', 'Jeruk manis! Kalau kecut, berarti belum jodoh!'),
        ('pembeli', 'Lho, kok begitu jualannya?'),
        ('udin', 'Hehehe, bercanda, Bu. Silakan dicicipi.'),
        ('bowo', 'Minggir sebentar, Din! Ini karung berat!'),
        ('udin', 'Iya, iya. Jangan sampai karungnya jatuh ke daganganku.'),
    ],
    's2': [
        ('penjual', 'Mau makan, Mas?'),
        ('doni', 'Enggak, Bu. Cuma lihat-lihat.'),
        ('penjual', 'Nasi pecelnya masih hangat, lho.'),
        ('doni', 'Nanti saja, Bu.'),
        ('doni', 'Sudah tiga hari belum dapat kerja. Uang juga habis. Gimana ini?'),
    ],
    's3': [
        ('siti', 'Pak Slamet, cabainya berapa sekarang?'),
        ('slamet', 'Enam puluh ribu sekilo, Bu.'),
        ('siti', 'Lha kok mahal banget? Kemarin masih empat puluh ribu.'),
        ('slamet', 'Barangnya lagi sedikit, Bu. Dari sananya sudah mahal.'),
        ('siti', 'Ya sudah, seperempat saja. Sama bayam dua ikat.'),
        ('slamet', 'Siap, Bu.'),
        ('slamet', 'Ini kembaliannya, Bu.'),
        ('siti', 'Maturnuwun, Pak.'),
        ('slamet', 'Sami-sami. Hati-hati, Bu. Pasar lagi ramai.'),
    ],
    's4': [
        ('doni', 'Apa aku minta bantuan saja, ya?'),
        ('doni', 'Ah, malu.'),
        ('siti', 'Bu Marni, bawang merahnya seperempat.'),
        ('marni', 'Bawang putih sekalian, Bu?'),
        ('siti', 'Iya, sekalian.'),
    ],
    's5': [
        ('marni', 'Bu Siti, itu tadi siapa yang dekat tas sampeyan?'),
        ('siti', 'Siapa, Bu?'),
        ('marni', 'Mas-mas pakai topi hitam itu, lho.'),
        ('siti', 'Lho! Dompetku mana?'),
        ('siti', 'Ya Allah! Dompetku!'),
        ('marni', 'Itu orangnya! Mas yang pakai topi!'),
        ('siti', 'COPEEET! TOLONG! COPEEET!'),
    ],
    's6': [
        ('bowo', 'Woy! Berhenti kamu!'),
        ('udin', 'Copet! Copet! Tangkap!'),
        ('doni', 'Minggir! Minggir!'),
        ('pembeli', 'Astaghfirullah! Hati-hati!'),
        ('ikan', 'Lho, ada apa ini?'),
        ('udin', 'Copet, Pak! Tangkap!'),
        ('pedagang', 'Woy! Daganganku!'),
        ('bowo', 'Berhenti! Jangan lari!'),
        ('udin', 'Wo! Cepetan, Wo! Aku sudah enggak kuat!'),
        ('bowo', 'Makanya jangan kebanyakan makan gorengan!'),
        ('udin', 'Lha kok malah ceramah!'),
    ],
    's7': [
        ('bowo', 'Mau lari ke mana kamu?!'),
        ('doni', 'Ampun, Pak! Ampun!'),
        ('bowo', 'Dompetnya mana?!'),
        ('doni', 'Saya enggak tahu, Pak!'),
        ('udin', 'Enggak tahu bagaimana? Kamu tadi lari kencang banget!'),
        ('warga1', 'Periksa barangnya!'),
        ('siti', 'Mana dompet saya, Mas?'),
        ('bowo', 'Ayo, kembalikan!'),
        ('siti', 'Ini! Ini dompet saya!'),
        ('warga2', 'Dasar maling!'),
        ('warga3', 'Sudah meresahkan pasar!'),
    ],
    's8': [
        ('bowo', 'Orang susah cari uang, kamu malah mencuri!'),
        ('doni', 'Ampun! Saya salah, Pak!'),
        ('warga1', 'Biar kapok!'),
        ('warga2', 'Kemarin dompet istri saya juga hilang!'),
        ('udin', 'Sudah! Sudah! Jangan semuanya ikut mukul!'),
        ('bowo', 'Orang kayak begini bikin pasar enggak aman!'),
        ('doni', 'Tolong, Pak! Saya janji enggak mengulangi lagi!'),
        ('slamet', 'Woy! Sudah! Berhenti!'),
        ('slamet', 'Kalian mau menyelesaikan masalah atau menambah masalah?!'),
        ('bowo', 'Tapi dia maling, Pak!'),
        ('slamet', 'Saya tahu! Tapi bukan berarti kalian boleh menghajarnya sesuka hati!'),
        ('siti', 'Sudah, Pak. Dompet saya juga sudah kembali.'),
        ('slamet', 'Panggil keamanan pasar!'),
    ],
    's9': [
        ('joko', 'Mundur semuanya! Jangan berkerumun!'),
        ('bowo', 'Ini copetnya, Pak!'),
        ('joko', 'Iya, sekarang biar saya yang tangani.'),
        ('slamet', 'Untung cepat datang, Pak. Hampir tambah kacau.'),
        ('joko', 'Kamu bisa berdiri?'),
        ('doni', 'Bisa, Pak.'),
        ('joko', 'Ada yang sakit parah?'),
        ('doni', 'Badan saya sakit semua, Pak.'),
        ('joko', 'Udin, ambilkan air minum.'),
        ('udin', 'Siap, Pak.'),
        ('joko', 'Bu, sampeyan ikut ke pos keamanan. Kita buat laporan.'),
        ('siti', 'Baik, Pak.'),
        ('joko', 'Warga yang lain silakan kembali beraktivitas. Jangan main hakim sendiri.'),
    ],
    's10': [
        ('joko', 'Namamu siapa?'),
        ('doni', 'Doni, Pak.'),
        ('joko', 'Kenapa kamu mencuri?'),
        ('doni', 'Saya kehabisan uang, Pak. Sudah lama enggak dapat pekerjaan.'),
        ('joko', 'Sudah berapa kali kamu melakukan ini?'),
        ('doni', 'Hari ini pertama kali, Pak.'),
        ('joko', 'Nanti polisi yang akan memeriksa keteranganmu.'),
        ('siti', 'Mas, uang di dompet itu buat belanja dan beli obat suami saya.'),
        ('siti', 'Kalau uang itu hilang, saya juga bingung mau bagaimana.'),
        ('doni', 'Maafkan saya, Bu. Saya benar-benar salah.'),
        ('slamet', 'Kamu masih muda. Badanmu juga sehat. Kenapa enggak cari kerja serabutan?'),
        ('doni', 'Saya sudah coba, Pak. Tapi belum ada yang menerima.'),
        ('slamet', 'Susah bukan alasan untuk merugikan orang lain.'),
        ('doni', 'Saya menyesal, Pak.'),
        ('joko', 'Menyesal saja tidak cukup. Kamu harus bertanggung jawab.'),
    ],
    's11': [
        ('arif', 'Selamat pagi. Siapa yang melaporkan pencopetan?'),
        ('joko', 'Saya, Pak. Ini pelakunya dan ini korban.'),
        ('arif', 'Baik. Kami akan meminta keterangan semuanya.'),
        ('arif', 'Kamu terluka?'),
        ('doni', 'Tadi dipukuli warga, Pak.'),
        ('arif', 'Nanti kita periksa kondisi kesehatanmu juga.'),
        ('arif', 'Kalau menangkap pelaku kejahatan, segera serahkan kepada petugas. Jangan melakukan kekerasan.'),
        ('bowo', 'Maaf, Pak. Saya tadi kebawa emosi.'),
        ('arif', 'Semua tindakan ada tanggung jawabnya.'),
        ('doni', 'Bu, sekali lagi saya minta maaf.'),
        ('siti', 'Semoga kamu benar-benar berubah, Mas.'),
    ],
    's12': [
        ('udin', 'Wo, tadi kamu galak banget. Singa saja mungkin takut.'),
        ('bowo', 'Aku cuma kesal, Din.'),
        ('slamet', 'Kesal boleh, tapi jangan sampai kehilangan akal.'),
        ('bowo', 'Iya, Pak. Saya juga nyesel tadi.'),
        ('udin', 'Untung Pak Slamet datang. Kalau enggak, bisa panjang urusannya.'),
        ('bowo', 'Sudah, sudah. Bantu angkat ini.'),
        ('udin', 'Lho, kok malah aku yang disuruh kerja?'),
        ('bowo', 'Anggap saja olahraga setelah lari tadi.'),
        ('udin', 'Halah!'),
        ('siti', 'Terima kasih ya, semuanya.'),
        ('slamet', 'Sama-sama, Bu. Hati-hati di jalan.'),
    ],
    's13': [
        ('doni', 'Permisi, Pak.'),
        ('slamet', 'Lho, Doni?'),
        ('doni', 'Iya, Pak. Saya mau tanya. Apa ada pekerjaan buat saya?'),
        ('slamet', 'Kamu serius mau bekerja?'),
        ('doni', 'Serius, Pak. Saya enggak mau mengulangi kesalahan.'),
        ('slamet', 'Ya sudah. Bantu angkat sayuran itu. Nanti saya kasih upah.'),
        ('doni', 'Terima kasih banyak, Pak!'),
        ('udin', 'Nah, begitu! Kalau mau lari sekarang, lari sambil angkat sayuran!'),
        ('bowo', 'Ayo, sini. Tak ajari kerja yang benar.'),
        ('narrator', 'Kesulitan hidup bukan alasan untuk mengambil hak orang lain.'),
        ('narrator', 'Kejahatan harus dipertanggungjawabkan, tetapi kemarahan juga tidak boleh menghilangkan kemanusiaan.'),
        ('narrator', 'Selama seseorang mau memperbaiki diri, selalu ada kesempatan untuk memulai kembali.'),
    ],
}

# Suara khusus: baris teriak / tegas.
LOUD = {
    ('s5', 6): {'rate': '+8%', 'pitch': '+14Hz', 'volume': '+25%'},
    ('s8', 7): {'rate': '+4%', 'pitch': '+16Hz', 'volume': '+35%'},
    ('s8', 8): {'rate': '+4%', 'pitch': '+12Hz', 'volume': '+30%'},
    ('s8', 10): {'rate': '+4%', 'pitch': '+10Hz', 'volume': '+25%'},
    ('s6', 0): {'rate': '+8%', 'pitch': '+3Hz', 'volume': '+20%'},
    ('s6', 7): {'rate': '+8%', 'pitch': '+2Hz', 'volume': '+20%'},
    ('s9', 0): {'rate': '+8%', 'pitch': '+2Hz', 'volume': '+25%'},
}
VOICE_ALIAS = {'pedagang': 'ikan'}
VOICE_ALIAS.get('pedagang', 'ikan')

# Daftar shot: (durasi minimum detik, [id baris dialog]) - durasi akhir diskalakan
# agar total tiap scene tepat sesuai tabel naskah (40/40/40/40/40/60/40/60/45/60/45/45/45).
SHOTS = {
    's1': [
        (5.0, []),                      # 0 gapura pasar, pagi, becak & motor
        (6.0, ['s1_1']),                # 1 Pak Slamet menata sayur
        (5.5, ['s1_2']),                # 2 Udin menyusun jeruk
        (7.0, ['s1_3', 's1_4']),        # 3 pembeli & Udin
        (7.5, ['s1_5', 's1_6']),        # 4 Bowo membawa karung, Udin
        (4.0, []),                      # 5 lorong pasar hidup
        (4.5, []),                      # 6 push-in lorong menuju scene 2
    ],
    's2': [
        (5.0, []),                      # 0 Doni masuk dari gapura
        (6.5, ['s2_1', 's2_2']),        # 1 penjual warung & Doni
        (6.5, ['s2_3', 's2_4']),        # 2 warung menawarkan, Doni menolak
        (4.0, []),                      # 3 insert saku kosong
        (8.0, ['s2_5']),                # 4 Doni menjauh, duduk di bangku
        (5.0, []),                      # 5 close-up gelisah melihat keramaian
    ],
    's3': [
        (4.5, []),                      # 0 wide Bu Siti datang
        (6.5, ['s3_1', 's3_2']),        # 1 tanya harga cabe
        (8.0, ['s3_3', 's3_4']),        # 2 tawar-menawar
        (6.0, ['s3_5', 's3_6']),        # 3 Bu Siti memilih sayur
        (4.5, ['s3_7', 's3_8']),        # 4 insert uang & kembalian
        (6.0, ['s3_9']),                # 5 senyum, Bu Siti pamit
        (4.0, []),                      # 6 Doni mengawasi dari jauh
    ],
    's4': [
        (4.5, []),                      # 0 Doni di keramaian melihat Bu Siti
        (6.5, ['s4_1', 's4_2']),        # 1 ragu & mengepalkan tangan
        (4.5, []),                      # 2 pengemis tua dibantu pembeli
        (8.5, ['s4_3', 's4_4', 's4_5']),  # 3 Bu Siti di lapak Bu Marni
        (4.0, []),                      # 4 Bu Marni melayani
        (4.0, []),                      # 5 Doni mendekat, tegang
        (4.0, []),                      # 6 gerobak lewat, kerumunan berdesakan
    ],
    's5': [
        (5.5, []),                      # 0 lorong padat, Bu Siti & Bu Marni
        (3.5, []),                      # 1 tangan Doni mengambil dompet
        (4.0, []),                      # 2 Doni berbalik & menjauh
        (7.5, ['s5_1', 's5_2', 's5_3']),  # 3 Bu Marni curiga
        (6.0, ['s5_4', 's5_5']),        # 4 Bu Siti panik
        (5.5, ['s5_6', 's5_7']),        # 5 menunjuk & berteriak
        (4.5, []),                      # 6 Doni terkejut lalu lari
        (3.5, []),                      # 7 Doni menerobos pasar
    ],
    's6': [
        (3.5, []),                      # 0 Bowo menaruh karung
        (3.5, []),                      # 1 Udin meninggalkan lapak
        (6.0, ['s6_1', 's6_2']),        # 2 pengejaran dimulai
        (5.5, ['s6_3']),                # 3 Doni berlari zig-zag
        (4.5, ['s6_4']),                # 4 hampir tabrakan pembeli
        (5.5, ['s6_5', 's6_6']),        # 5 pedagang ikan
        (5.0, ['s6_7']),                # 6 keranjang terguling
        (4.5, ['s6_8']),                # 7 Bowo berteriak
        (4.0, []),                      # 8 Doni menoleh panik
        (7.5, ['s6_9', 's6_10', 's6_11']),  # 9 Udin ngos-ngosan, Bowo & Udin
        (4.5, []),                      # 10 warga menghindar
        (5.0, []),                      # 11 Doni terjatuh di ujung lorong
    ],
    's7': [
        (4.0, []),                      # 0 Doni bangkit, Bowo menahan
        (5.0, ['s7_1', 's7_2']),        # 1 Bowo menekan Doni
        (5.0, ['s7_3', 's7_4']),        # 2 tanya dompet
        (5.5, ['s7_5']),                # 3 Udin tiba terengah
        (5.5, ['s7_6', 's7_7']),        # 4 warga & Bu Siti datang
        (5.0, ['s7_8']),                # 5 Doni menyerahkan dompet
        (5.0, ['s7_9', 's7_10', 's7_11']),  # 6 dompet kembali, warga marah
        (4.0, []),                      # 7 kerumunan mengurung Doni
    ],
    's8': [
        (7.0, ['s8_1', 's8_2']),        # 0 Bowo marah, Doni meringkuk
        (4.5, ['s8_3']),                # 1 warga mendorong
        (5.0, ['s8_4']),                # 2 warga lain emosi
        (5.0, ['s8_5']),                # 3 Udin melerai
        (5.0, ['s8_6']),                # 4 Bowo
        (5.0, ['s8_7']),                # 5 Doni memohon
        (5.5, ['s8_8']),                # 6 Pak Slamet menerobos
        (6.0, ['s8_9', 's8_10']),       # 7 Pak Slamet menengahi
        (6.5, ['s8_11']),               # 8 Pak Slamet menegur
        (4.5, ['s8_12']),               # 9 Bu Siti meredakan
        (4.5, ['s8_13']),               # 10 perintah panggil keamanan
    ],
    's9': [
        (5.0, ['s9_1']),                # 0 Pak Joko datang
        (5.5, ['s9_2', 's9_3']),        # 1 Bowo menunjuk pelaku
        (5.5, ['s9_4']),                # 2 Slamet & Pak Joko memeriksa
        (4.5, ['s9_5', 's9_6']),        # 3 Doni bisa berdiri
        (4.5, ['s9_7', 's9_8']),        # 4 Doni kesakitan
        (4.0, ['s9_9', 's9_10']),       # 5 Udin ambil air
        (5.5, ['s9_11', 's9_12']),      # 6 Bu Siti ikut ke pos
        (6.5, ['s9_13']),               # 7 warga bubar
    ],
    's10': [
        (4.5, []),                      # 0 suasana pos keamanan
        (6.5, ['s10_1', 's10_2', 's10_3']),  # 1 identitas Doni
        (6.5, ['s10_4']),               # 2 pengakuan Doni
        (6.0, ['s10_5', 's10_6']),      # 3 berapa kali
        (4.5, ['s10_7']),               # 4 Pak Joko
        (7.5, ['s10_8', 's10_9']),      # 5 Bu Siti bicara
        (5.0, ['s10_10']),              # 6 Doni minta maaf
        (8.0, ['s10_11', 's10_12']),    # 7 Pak Slamet menasihati
        (9.5, ['s10_13', 's10_14', 's10_15']),  # 8 penutup
    ],
    's11': [
        (4.5, []),                      # 0 mobil polisi tiba
        (7.5, ['s11_1', 's11_2', 's11_3']),  # 1 Pak Arif masuk pos
        (6.5, ['s11_4', 's11_5', 's11_6']),  # 2 kondisi Doni
        (9.0, ['s11_7', 's11_8', 's11_9']),  # 3 pesan ke Bowo
        (6.0, ['s11_10', 's11_11']),    # 4 permintaan maaf terakhir
        (4.0, []),                      # 5 Doni dibawa keluar
        (3.5, []),                      # 6 pasar kembali normal
    ],
    's12': [
        (4.5, []),                      # 0 pasar ramai kembali
        (6.0, ['s12_1', 's12_2']),      # 1 Udin menggoda Bowo
        (7.5, ['s12_3', 's12_4']),      # 2 Pak Slamet menasihati
        (6.0, ['s12_5', 's12_6']),      # 3 Bowo menyuruh Udin
        (6.5, ['s12_7', 's12_8', 's12_9']),  # 4 Udin & Bowo bercanda
        (6.0, ['s12_10', 's12_11']),    # 5 Bu Siti berterima kasih
        (3.5, []),                      # 6 suasana hangat
    ],
    's13': [
        (4.5, []),                      # 0 beberapa bulan kemudian, Doni datang
        (4.0, ['s13_1', 's13_2']),      # 1 Doni menghampiri Pak Slamet
        (6.0, ['s13_3', 's13_4']),      # 2 mencari pekerjaan
        (4.5, ['s13_5']),               # 3 Janji Doni
        (6.5, ['s13_6', 's13_7']),      # 4 Pak Slamet memberi pekerjaan
        (5.0, ['s13_8']),               # 5 Udin menyemangati
        (4.5, ['s13_9']),               # 6 Bowo mengajari
        (5.0, []),                      # 7 Doni bekerja, kamera menjauh
        (5.0, ['s13_10']),              # 8 narasi 1
        (5.0, ['s13_11']),              # 9 narasi 2
        (5.0, ['s13_12']),              # 10 narasi 3 & TAMAT
    ],
}


def flat_lines():
    """Return ordered line definitions across all scenes."""
    lines = []
    for scene_id, _, _ in SCENES:
        for index, (speaker, text) in enumerate(SCRIPTS[scene_id]):
            line_id = f'{scene_id}_{index + 1}'
            override = LOUD.get((scene_id, index), {})
            voice_source = VOICE_ALIAS.get(speaker, speaker)
            voice, rate, pitch = VOICES[voice_source]
            lines.append({
                'id': line_id, 'scene': scene_id, 'index': index,
                'speaker': speaker, 'text': text, 'voice': voice,
                'rate': override.get('rate', rate),
                'pitch': override.get('pitch', pitch),
                'volume': override.get('volume', '+0%'),
                'loud': bool(override),
            })
    return lines


SCENE_SECONDS = {sid: seconds for sid, _, seconds in SCENES}
SCENE_TITLES = {sid: title for sid, title, _ in SCENES}
