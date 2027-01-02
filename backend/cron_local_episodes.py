"""Original, action-led episodes authored for the limited local prop renderer.

Each entry is a separate story. The cron ledger records its topic for the
lifetime of the series so a bank episode can be rendered only once.
"""


def episode(genre, topic, title, setting, time, prop, names, meaning, shots):
    return topic, (genre, dict(
        title=title, caption='Animasi fiksi RYUUNDY. ' + meaning, setting=setting, time=time, prop=prop,
        name=names[0], partner=names[1], meaning=meaning,
        scenes=[dict(narration=line, actor=actor, motion=motion, expression=expression, cue=cue,
                     outcome=outcome, dialogue=[dict(actor=speaker,text=quote) for speaker,quote in dialogue])
                for line, actor, motion, expression, cue, outcome, *dialogue in shots],
    ))


EPISODES = dict([
    episode('life', 'Penjahit menunda menyerahkan pesanan karena ia dan pelanggannya membaca catatan yang berbeda.',
        'Pesanan yang Diselamatkan Catatan Kecil', 'home', 'dawn', 'book', ('Mira', 'Sinta'),
        'Mira meminta Sinta memeriksa catatan pesanan sebelum pekerjaan diteruskan.', [
            ('Mira menatap buku pesanan. Ukurannya berbeda.', 'hero', 'observe', 'worried', 'menatap buku', 'Perbedaan ukuran diketahui.'),
            ('Pagi itu di teras rumah, Sinta berjalan mendekat. Mira bertanya, “Sinta, ukuran mana yang kamu pesan kemarin?”', 'partner', 'walk', 'curious', 'berjalan mendekat', 'Sinta mendekat dan memahami alasan Mira berhenti.', ('hero', 'Sinta, ukuran mana yang kamu pesan kemarin?')),
            ('Mira menyerahkan buku kepada Sinta. Kali ini ia memberi waktu untuk memeriksa catatan bersama sebelum keduanya menyepakati ukuran yang memang diminta.', 'hero', 'give', 'focused', 'menyerahkan buku', 'Buku pesanan berpindah kepada Sinta.'),
            ('Sinta meletakkan buku kembali di meja. “Enam puluh sentimeter, ya.” Mira tersenyum lega. Ukurannya sudah jelas dan pesanan jahit bisa dilanjutkan.', 'partner', 'put_down', 'relieved', 'meletakkan buku', 'Buku berada di meja dengan ukuran pesanan yang disepakati.', ('partner', 'Enam puluh sentimeter, ya.')),
        ]),
    episode('mystery', 'Penjaga perpustakaan menemukan penyebab buku yang selalu berpindah setelah perpustakaan tutup.',
        'Buku yang Berpindah Setelah Tutup', 'school', 'night', 'book', ('Laras', 'Dewi'),
        'Laras memeriksa siapa yang mengembalikan buku sebelum menyimpulkan penyebabnya.', [
            ('Laras menatap buku yang berpindah setiap malam.', 'hero', 'observe', 'worried', 'menatap buku', 'Laras memperhatikan buku yang berbeda posisi.'),
            ('Malam ini di perpustakaan, Laras bertanya kepada Dewi, “Kamu yang merapikan buku ini sebelum pintu dikunci?”', 'hero', 'talk', 'curious', 'bertanya kepada Dewi', 'Dewi memahami buku mana yang dimaksud.', ('hero', 'Kamu yang merapikan buku ini sebelum pintu dikunci?')),
            ('Laras menyerahkan buku kepada Dewi. Dari percakapan itu Laras baru paham bahwa Dewi menyisihkannya agar pembaca yang memesan bisa menemukannya esok pagi.', 'hero', 'give', 'focused', 'menyerahkan buku', 'Dewi menerima buku pesanan pembaca.'),
            ('Dewi meletakkan buku di meja pengembalian. Sekarang Laras tahu ke mana buku itu dipindahkan, dan mereka bisa memberi tahu pembaca tanpa saling menebak.', 'partner', 'put_down', 'relieved', 'meletakkan buku', 'Buku kembali ke meja pengembalian.'),
        ]),
    episode('emotion', 'Seorang pekerja mengembalikan cangkir kenangan kepada teman yang pindah kantor.',
        'Cangkir yang Menunggu Pemiliknya', 'office', 'dusk', 'cup', ('Sari', 'Tari'),
        'Sari mengembalikan cangkir yang mengingatkan Tari pada kebaikan kecil temannya.', [
            ('Sari mengamati cangkir lama di meja kosong.', 'hero', 'observe', 'curious', 'mengamati cangkir', 'Sari mengenali cangkir Tari.'),
            ('Sore itu di kantor, Tari bertanya, “Sari, kamu masih ingat cangkir yang kita pakai bergantian waktu lembur?”', 'partner', 'talk', 'curious', 'Tari bertanya', 'Tari tahu mengapa cangkir itu disimpan.', ('partner', 'Sari, kamu masih ingat cangkir yang kita pakai bergantian waktu lembur?')),
            ('Sari menyerahkan cangkir kepada Tari. Ia menyimpannya karena teringat bagaimana Tari dulu membawakan minuman hangat saat pekerjaan terasa terlalu berat untuk ditangani sendirian.', 'hero', 'give', 'focused', 'menyerahkan cangkir', 'Cangkir lama kembali di tangan Tari.'),
            ('Tari berkata terima kasih sambil memegang cangkir itu. Mereka bekerja di tempat berbeda sekarang, tetapi bantuan kecil dulu masih menjadi hal yang ia ingat.', 'partner', 'talk', 'relieved', 'berkata terima kasih', 'Tari menyimpan kembali cangkir kenangannya.'),
        ]),
    episode('comedy', 'Dua panitia bengong ketika menyadari kotak perlengkapan yang hendak dibawa adalah kotak kudapan.',
        'Kotak Panitia yang Isinya Salah', 'home', 'day', 'box', ('Raka', 'Nara'),
        'Raka dan Nara saling memeriksa kotak sebelum acara supaya perlengkapan tidak tertukar.', [
            ('Raka mengamati kotak itu. Yang harus dibawa ternyata berbeda.', 'hero', 'observe', 'worried', 'mengamati kotak', 'Raka menyadari kotaknya tertukar.'),
            ('Siang itu di teras rumah, Raka bertanya pada Nara, “Kita bawa perlengkapan rapat atau camilan satu kampung?”', 'hero', 'talk', 'curious', 'bertanya pada Nara', 'Keduanya mengetahui kotak yang benar.', ('hero', 'Kita bawa perlengkapan rapat atau camilan satu kampung?')),
            ('Nara sudah mengenali kotak yang benar dari bentuknya. Raka menyerahkan kotak itu kepada Nara supaya hanya perlengkapan yang dibutuhkan yang dibawa ke pertemuan.', 'hero', 'give', 'focused', 'menyerahkan kotak', 'Kotak berpindah dari Raka kepada Nara.'),
            ('Nara memegang kotak yang tepat. Raka berkata terima kasih. Waktu untuk acara masih cukup, dan mereka sepakat memeriksa barang bersama sebelum berangkat lain kali.', 'hero', 'talk', 'relieved', 'berkata terima kasih', 'Nara memegang kotak siap dibawa, Raka merasa lega.'),
        ]),
    episode('moral', 'Seorang murid mengembalikan buku sebelum berpura-pura bahwa ia tidak tahu siapa yang memakai buku itu.',
        'Mengembalikan Buku Sebelum Terlambat', 'school', 'day', 'book', ('Dina', 'Ayu'),
        'Dina berani mengembalikan buku, mengakui kesalahan dan menyepakati cara meminjam yang benar.', [
            ('Dina menatap buku pinjaman yang belum kembali.', 'hero', 'observe', 'worried', 'menatap buku', 'Dina mengenali buku yang seharusnya dikembalikan.'),
            ('Siang itu di sekolah, Dina bertanya kepada Ayu, “Buku yang lupa kukembalikan masih kamu perlukan untuk pelajaran hari ini?”', 'hero', 'talk', 'curious', 'bertanya kepada Ayu', 'Ayu tahu Dina membawa buku pinjaman.', ('hero', 'Buku yang lupa kukembalikan masih kamu perlukan untuk pelajaran hari ini?')),
            ('Dina menyerahkan buku kepada Ayu dan menjelaskan apa yang terjadi. Ia memilih mengaku bahwa ia lupa, sebab Ayu sudah lama menunggu buku itu.', 'hero', 'give', 'focused', 'menyerahkan buku', 'Ayu menerima kembali bukunya.'),
            ('Ayu meletakkan buku di meja agar siap digunakan bersama. Dina kini mencatat waktu mengembalikan buku setiap kali meminjam, dan Ayu bisa belajar dengan tenang.', 'partner', 'put_down', 'relieved', 'meletakkan buku', 'Buku berada kembali di meja kelas.'),
        ]),
    episode('mystery', 'Urutan lampu koridor berubah setiap malam. Penghuni mencatat polanya dan menemukan alasan yang menyentuh.',
        'Pola Lampu Koridor', 'home', 'night', 'lamp', ('Rina', 'Bayu'),
        'Rina dan Bayu memahami bahwa perubahan lampu koridor adalah tanda tolong dari tetangga yang merawat ibunya.', [
            ('Lampu koridor berubah urutan setiap malam tanpa pernah gagal.', 'hero', 'observe', 'worried', 'Lampu koridor', 'Rina melihat urutan lampu berubah lagi.'),
            ('Malam itu di rumah, Rina mencatat nyala lampu, lalu Bayu berjalan mendekat sambil membawa buku kecil.', 'partner', 'walk', 'curious', 'berjalan mendekat', 'Bayu ikut memperhatikan lampu koridor.'),
            ('Rina memeriksa lampu koridor dan menyalakannya tiga kali, lalu Bayu mengikuti pola yang sama sambil mengangguk pelan.', 'hero', 'work', 'focused', 'memeriksa lampu', 'Mereka menemukan pola tiga nyala yang berulang.'),
            ('Bayu berkata, “Ternyata lampu itu tanda tetangga meminta tolong untuk ibunya.” Mereka sepakat menjaga urutan lampu itu setiap malam agar ibunya merasa ditemani.', 'partner', 'talk', 'relieved', 'Bayu berkata', 'Lampu koridor kini menjadi tanda yang mereka jaga bersama.', ('partner', 'Ternyata lampu itu tanda tetangga meminta tolong untuk ibunya.')),
        ]),
    episode('comedy', 'Seorang penghuni memasang petunjuk untuk kurir. Tetangganya membaca petunjuk itu dengan cara yang tidak ia duga.',
        'Petunjuk untuk Kurir', 'home', 'day', 'sign', ('Dimas', 'Tari'),
        'Dimas dan Tari belajar bahwa petunjuk singkat lebih mudah dipahami bila ditulis dengan jelas.', [
            ('Dimas menempel papan tanda besar di pintu rumahnya.', 'hero', 'observe', 'curious', 'papan tanda', 'Papan tanda terpasang di pintu.'),
            ('Siang itu di rumah, Tari berjalan mendekat sambil membawa cangkir, lalu membaca papan tanda itu dengan heran.', 'partner', 'walk', 'curious', 'berjalan mendekat', 'Tari penasaran membaca tulisan di papan tanda.'),
            ('Dimas menjelaskan bahwa papan tanda itu untuk kurir, lalu menyerahkan papan tanda kepada Tari agar ia membacanya dari dekat sambil tersenyum.', 'hero', 'give', 'focused', 'menyerahkan papan tanda', 'Papan tanda berpindah ke tangan Tari.'),
            ('Tari meletakkan papan tanda di meja dan tertawa, “Aku kira petunjuknya untuk tamuku.” Dimas ikut tersenyum lalu memperjelas tulisan di papan itu.', 'partner', 'put_down', 'relieved', 'meletakkan papan tanda', 'Papan tanda kini jelas untuk kurir dan tamu.', ('partner', 'Aku kira petunjuknya untuk tamuku.')),
        ]),
    episode('life', 'Keluarga berselisih soal pengeluaran, mencatat kebutuhan bersama dan menyepakati satu perubahan kecil.',
        'Catatan Pengeluaran Keluarga', 'home', 'dusk', 'book', ('Rina', 'Wulan'),
        'Rina dan Wulan berdamai setelah mencatat kebutuhan bersama dan menyepakati satu perubahan kecil.', [
            ('Rina dan Wulan berselisih soal pengeluaran bulan ini.', 'hero', 'talk', 'worried', 'berselisih soal pengeluaran', 'Mereka saling menyalahkan pengeluaran.'),
            ('Sore itu di rumah, Wulan menunjukkan tumpukan struk belanja di meja sambil menahan kesal di depan meja makan.', 'partner', 'observe', 'worried', 'menunjukkan tumpukan', 'Wulan menunjukkan pengeluaran yang membengkak.'),
            ('Rina membuka buku catatan, menulis setiap pengeluaran dengan teliti, lalu menunjukkan dua pos yang paling boros kepada Wulan.', 'hero', 'work', 'focused', 'membuka buku catatan', 'Pengeluaran bulan ini tercatat rapi.'),
            ('Wulan tersenyum, “Mulai sekarang kita catat belanja mingguan dulu.” Mereka sepakat memangkas satu langganan yang jarang dipakai dan menyisihkan uangnya untuk kebutuhan pokok.', 'partner', 'talk', 'relieved', 'Wulan tersenyum', 'Mereka menyepakati catatan belanja mingguan.', ('partner', 'Mulai sekarang kita catat belanja mingguan dulu.')),
        ]),
    episode('life', 'Pekerja mendapat penghasilan pertama setelah masa sulit, memisahkan kebutuhan pokok dari belanja impulsif.',
        'Penghasilan Pertama yang Tertata', 'home', 'dusk', 'book', ('Damar', 'Sari'),
        'Damar memisahkan kebutuhan pokok dari belanja impulsif setelah menerima upah pertamanya.', [
            ('Damar menatap buku lama di meja. Upah pertama akhirnya tiba.', 'hero', 'observe', 'worried', 'menatap buku', 'Damar memegang upah pertamanya.'),
            ('Sore itu di rumah, Sari berjalan mendekat sambil membawa buku catatan lama milik keluarga yang tersimpan di lemari.', 'partner', 'walk', 'curious', 'berjalan mendekat', 'Sari ikut melihat catatan lama itu.'),
            ('Damar membuka buku catatan, menulis kebutuhan pokok lebih dulu, lalu menyisihkan sisa upah untuk tabungan keluarga.', 'hero', 'work', 'focused', 'membuka buku catatan', 'Kebutuhan pokok tercatat sebelum belanja lain.'),
            ('Sari meletakkan buku catatan di meja, “Mulai besok kita belanja dari daftar ini.” Damar mengangguk lega dan menunda membeli barang yang tidak mendesak.', 'partner', 'put_down', 'relieved', 'meletakkan buku catatan', 'Mereka sepakat berbelanja dari daftar kebutuhan.', ('partner', 'Mulai besok kita belanja dari daftar ini.')),
        ]),
    episode('mystery', 'Sebuah jam berhenti pada menit yang sama di rumah kosong. Dua tetangga menguji petunjuk yang berbeda.',
        'Jam yang Berhenti di 17.30', 'home', 'day', 'lamp', ('Nadia', 'Fajar'),
        'Nadia dan Fajar memeriksa jam yang berhenti dan menemukan penyebab sederhana yang masuk akal.', [
            ('Jam dinding di rumah kosong berhenti pada menit yang sama.', 'hero', 'observe', 'worried', 'Jam dinding', 'Nadia melihat jam berhenti lagi.'),
            ('Siang itu di rumah yang sepi, Fajar berjalan mendekat sambil membawa lampu meja untuk memeriksa jam dinding itu.', 'partner', 'walk', 'curious', 'berjalan mendekat', 'Fajar menyalakan lampu meja di dekat jam.'),
            ('Nadia memeriksa lampu meja, mengganti baterainya, lalu menunjuk jarum jam yang berhenti di angka yang sama sambil mencatat.', 'hero', 'work', 'focused', 'memeriksa lampu meja', 'Lampu meja menyala dan baterainya diganti.'),
            ('Fajar berkata, “Ternyata baterai jamnya habis, bukan rumahnya berhantu.” Mereka mengganti baterai jam lalu menutup pintu dengan tenang dan lega.', 'partner', 'talk', 'relieved', 'Fajar berkata', 'Jam kembali berjalan dan rumah itu tenang.', ('partner', 'Ternyata baterai jamnya habis, bukan rumahnya berhantu.')),
        ]),
])
