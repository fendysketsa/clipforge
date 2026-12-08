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
])
