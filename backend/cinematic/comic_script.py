"""Editable story format for the local motion-comic renderer."""

import re

from pydantic import Field, model_validator

from .local_director import Contract

TITLE = 'Dua Belas Bungkus Sebelum Hujan'
IDEA = 'Giliran pertama Dimas di warung makan berubah jadi perlombaan menyiapkan dua belas bungkus sebelum hujan.'
MAX_SECONDS = 300
MAX_SCRIPT = 20_000
FPS = 24
VIEWS = ('pasar', 'warung', 'dimas', 'bu-rini', 'pesanan', 'nasi', 'telur', 'cabe',
         'dapur', 'hujan', 'pelanggan', 'kotak', 'jam', 'buku', 'penutup', 'gambar')
STAGE_LABELS = {
    'director': 'Naskah & panel',
    'narration': 'Narasi Indonesia · lokal',
    'render': 'Kamera & transisi panel',
    'assembly': 'Rakit MP4',
    'qc': 'QC akhir',
}
STAGES = tuple(STAGE_LABELS)

# One blank line separates panels. The first line selects the picture and its
# short on-screen caption; the rest is read by the narrator.
DEMO = """nasi | Dua belas bungkus. Sembilan menit.
Di depanmu ada dua belas bungkus nasi. Di belakangmu, air hujan sudah sampai ke pintu. Mobil yang mau membawa semua pesanan itu akan jalan sembilan menit lagi. Dan baru sekarang kamu sadar: enam bungkusnya salah.

pasar | Pagi tadi, semuanya terasa gampang.
Pagi tadi kamu datang ke Pasar Pucuk dengan satu tas kain dan rasa percaya diri yang terlalu besar. Namamu Dimas. Ini hari pertama kamu membantu di warung makan milik Bu Rini, bibi yang hampir tidak pernah membuang waktu.

warung | “Lihat dulu, baru gerak.”
Warungnya kecil. Ada tiga bangku panjang, satu kipas yang bunyinya seperti motor tua, dan etalase yang sudah berembun. Bu Rini menyodorkan celemek. Katanya, lihat dulu orang pesan apa. Baru tanganmu bergerak.

dimas | Kamu pikir tinggal bungkus nasi.
Kedengarannya gampang. Ambil kertas, taruh nasi, tambahkan lauk. Waktu pembeli pertama datang, kamu bahkan berani bilang, sebentar saja, Pak. Lalu kamu membuka gulungan kertas dari ujung yang salah dan menjatuhkan semuanya ke lantai.

bu-rini | Satu gerakan, satu tujuan.
Bu Rini tidak tertawa. Dia memindahkan kertas bersih ke kiri dan menaruh tempat sambal di kanan. Tangan kiri pegang bungkus, tangan kanan ambil lauk. Kalau kamu masih harus mencari sendok, katanya, berarti tempat sendoknya yang salah.

telur | Ternyata urutan itu penting.
Pesanan berikutnya telur kecap. Kamu menyendok kuah lebih dulu, dan kertasnya langsung lembek. Bu Rini mengambil bungkus lain dan menunjukkan urutannya. Nasi dulu. Telur setelahnya. Kuah sedikit saja, supaya tidak bocor ketika dibawa naik motor.

pelanggan | Satu pesanan untuk dua belas orang.
Menjelang tengah hari, Pak Arif, sopir pengantar barang, masuk sambil mengibas helm. Dia memesan makan untuk anak-anak bengkel di seberang rel. Dua belas bungkus, katanya. Nanti dia kembali sebelum mobil terakhir berangkat.

pesanan | Enam biasa. Enam tanpa sambal.
Kamu menulis angka dua belas besar-besar pada nota. Di bawahnya, kamu mencatat dua baris: enam pakai sambal, enam tanpa sambal. Pak Arif juga bilang, jangan campur kantongnya. Biar di bengkel orang langsung tahu mana yang mana.

cabe | Satu sendok merah.
Di meja, sambal Bu Rini kelihatan seperti selai tomat. Warnanya merah mengilap, tetapi satu sendok kecil saja sudah bikin hidungmu panas. Kamu menaruh sendok itu di kanan, persis seperti posisi yang diajarkan sejak pagi.

dapur | Lalu pesanan datang bersamaan.
Belum sempat kamu mulai, tiga orang datang berurutan. Satu mau dua telur, satu mau nasi sedikit, satu lagi cuma beli tempe. Semua bicara hampir bersamaan. Dari dapur Bu Rini bertanya jumlah piring, dan kamu menjawab tanpa sempat melihat nota.

buku | Catatan yang tertutup.
Sambil menunggu telur berikutnya matang, kamu melipat nota supaya tidak kena cipratan kuah. Angka dua belas masih kelihatan. Dua baris di bawahnya tertutup lipatan. Kamu bilang pada diri sendiri, enggak usah dibuka lagi. Aku ingat kok.

hujan | Atap mulai berbunyi.
Dari pintu, pasar yang tadi terang berubah kelabu. Tukang sayur menarik terpal, dan suara rintik pertama terdengar di seng. Kamu ingin menyelesaikan pesanan sebelum orang berlarian masuk mencari tempat berteduh. Tanganmu bekerja lebih cepat dari biasanya.

kotak | Dua belas bungkus siap.
Bungkus pertama jadi. Lalu kedua, ketiga, dan seterusnya. Setiap kali tangan kananmu sampai di sudut meja, sendok merah itu ikut terangkat. Waktu menghitung hasilnya kamu merasa bangga. Pas dua belas. Tidak ada satu pun kertas yang bocor.

pesanan | Kamu buka lagi notanya.
Kamu mulai memisahkan bungkus ke dua kantong. Baru saat meratakan nota, kamu melihat kata tanpa. Kamu berhenti. Mulutmu ingin bilang mungkin enam bungkus tadi berbeda. Tetapi tanganmu ingat persis: sendok yang sama bergerak dua belas kali.

jam | Tinggal sembilan menit.
Pak Arif menelepon dari depan pasar. Mobilnya berangkat sembilan menit lagi. Kamu menatap enam bungkus yang seharusnya aman, lalu menghitung nasi sisa di penanak. Cukup untuk mengulang. Asalkan kamu tidak mencoba mengerjakan semuanya sendiri lagi.

bu-rini | “Bilang salahnya di mana.”
Bu Rini menghampiri meja. Kamu mulai menjelaskan soal hujan, pembeli yang ramai, dan nota yang terlipat. Dia menggeleng. Bukan itu dulu. Bilang salahnya di mana. Kamu menarik napas. Semua pakai sambal. Yang tanpa sambal belum ada.

dapur | Sekarang, bagi tugas.
Dia menggeser penanak nasi ke arahmu dan mengambil lauk untuk enam bungkus baru. Kamu membungkus; dia menghitung. Untuk sementara keduanya berhenti melayani pesanan baru. Kamu baru sadar, bekerja cepat juga berarti berani bilang pada orang bahwa mereka perlu menunggu.

telur | Bukan lauk seadanya.
Satu telur yang tersisa terlalu kecil. Kamu hampir memasukkannya agar cepat selesai, tetapi Bu Rini menggantinya dengan potongan tempe dan sepotong telur lain. Kalau orang pesan makan siang, katanya, jangan kirim rasa terburu-burumu di dalam bungkusnya.

kotak | Tanda yang kelihatan.
Bungkus tanpa sambal masuk kantong dengan pegangan dilipat dua kali. Bu Rini menempelkan kertas bertuliskan tanpa, besar-besar, di bagian depan. Kamu membuat tanda berbeda pada kantong biasa. Kali ini siapa pun bisa membedakannya tanpa harus membuka satu bungkus pun.

hujan | Menyeberang lewat bawah terpal.
Pak Arif tidak bisa masuk dengan mobil karena jalan pasar tergenang. Kamu menenteng dua kantong sampai ujung lorong, berpindah dari satu terpal ke terpal lain. Sudut celemekmu basah. Label di kedua kantong tetap kering karena kamu menutupinya dengan telapak tangan.

pelanggan | Sampai sebelum mobil jalan.
Di tikungan terakhir, Pak Arif sudah berdiri di samping mobil. Dia memeriksa dua label dan mengangkat jempol. Sebelum masuk, dia bilang terima kasih. Salah satu anak bengkel sedang sakit perut. Hari ini dia tetap bisa ikut makan bareng.

nasi | Enam bungkus lainnya gimana?
Sepulangnya, kamu tidak membuang enam bungkus yang masih tersegel. Bu Rini menyimpannya terpisah dan menawarkan yang pakai sambal kepada pedagang sebelah, dengan jelas menyebut isinya. Empat langsung diambil untuk makan siang. Dua sisanya kalian makan setelah warung sepi.

buku | Yang diubah bukan resepnya.
Sebelum tutup, kamu menulis cara baru di balik nota. Baca pesanan keras-keras. Taruh bungkus biasa dan tanpa sambal di sisi berbeda. Periksa jumlah sebelum memasukkan ke kantong. Bu Rini membaca catatan itu. Dia mengambil selotip dan menempelkannya di depanmu.

penutup | Besok, baca sampai bawah.
Besok pagi kamu kembali dengan tas kain yang sama. Warung masih kecil, kipas masih berisik, dan gelas teh masih disusun di sudut meja. Seorang pembeli memesan tiga bungkus. Kamu tersenyum, mengambil pensil, dan kali ini membaca notanya sampai bawah."""


def parse(script):
    lines = script.replace('\r\n', '\n').replace('\r', '\n')
    groups = re.split(r'\n[ \t]*\n(?:[ \t]*\n)*', lines.strip())
    if not 2 <= len(groups) <= 36:
        raise ValueError('Naskah komik perlu 2–36 panel. Pisahkan panel dengan satu baris kosong.')
    panels = []
    for index, group in enumerate(groups, 1):
        heading, _, narration = group.partition('\n')
        view, sep, caption = map(str.strip, heading.partition('|'))
        narration = ' '.join(narration.split())
        if (view not in VIEWS or not sep or not 1 <= len(caption) <= 64
                or not 10 <= len(narration) <= 430 or not any(char.isalpha() for char in narration)):
            raise ValueError(f'Panel {index}: pakai “gambar | judul pendek”, lalu isi narasi (10–430 karakter).')
        panels.append({'view': view, 'caption': caption, 'narration': narration})
    return panels


class Settings(Contract):
    title: str = Field(min_length=3, max_length=100)
    script: str = Field(min_length=1, max_length=MAX_SCRIPT)
    seconds: int = Field(default=MAX_SECONDS, ge=15, le=MAX_SECONDS)

    @model_validator(mode='after')
    def valid_panels(self):
        parse(self.script)
        return self
