# Kopi Keempat

[Putar V5 lokal](outputs/Kopi-Keempat-v5.mp4) · [V4 vs V5](http://localhost:8010/outputs/kopi-keempat-v5/Kopi-Keempat-v4-vs-v5.mp4) · [Naskah](naskah.md) · [QC per shot](outputs/qc-v5.json) · [Timeline V5](outputs/timeline-v5.json)

Di warung pinggir sawah, Pak Harun sibuk membantah hitungan kopi. Nisa melayani pesanan di ponselnya. Baru saat Bapak salah hitung sendiri, Nisa sadar sudah berapa lama beliau menunggu.

## Penyutradaraan dan model karakter V5.4

[Putar revisi 5.4](outputs/Kopi-Keempat-v5.4.mp4) · [Bandingkan V5.3 dan V5.4](outputs/Kopi-Keempat-v5.3-vs-v5.4.mp4) · [Laporan QC V5.4](outputs/qc-v5.4.json)

Sekitar 00:25, kamera beralih ke Nisa selagi Pak Harun masih bicara. Pada 00:34, lensa meninggalkan ponsel setelah jari mulai lepas, cukup awal untuk melihat Nisa mengangkat tatapan sebelum menjawab. Sejak 00:52.5, kedua pemeran berada dalam satu shot penutup yang melebar perlahan sampai cangkir kembali ke meja.

[`character_model.py`](character_model.py) menyimpan kontur rahang, palet kulit, bentuk kelopak, iris, dan ketebalan garis sebagai `FaceModel` yang bisa diberikan ke `actors.face`. Kontur menerima bukaan rahang dari rig, sehingga dua desain wajah bisa memakai kontrol ekspresi yang sama. [`actors.py`](actors.py) menggambar motif batik yang sama pada badan, saku, dan kedua lengan Pak Harun. Jahitan mengikuti mesh kerudung Nisa; maskernya mengikuti putaran bahu agar lengan bawah dan ponsel tetap di depan kain.

## Audit generator gambar V5.3

[Putar revisi 5.3](outputs/Kopi-Keempat-v5.3.mp4) · [Bandingkan V5.2 dan V5.3](outputs/Kopi-Keempat-v5.2-vs-v5.3.mp4) · [Laporan QC V5.3](outputs/qc-v5.3.json)

Detail rambut dan bayangan rahang dibatasi oleh kontur masing-masing. Kelopak, rongga mulut, gigi, dan lidah berubah bertahap saat ekspresi berganti. Lipatan dan bros Nisa bergerak bersama bentuk kerudung. Bayangan ponsel dan tangan mengikuti jaraknya dari meja; gerak telinga Oyen mengalun masuk dan keluar.

Render V5 sekarang memeriksa piksel di bagian dalam siku kedua pemeran pada setiap frame pose. Garis gelap yang melintang atau celah tembus latar menggagalkan pemeriksaan sebelum encode, meski panjang tulang dan kontak properti sudah benar.

## Kontur siku V5.2

[Putar revisi 5.2](outputs/Kopi-Keempat-v5.2.mp4) · [Bandingkan V5.1 dan V5.2](outputs/Kopi-Keempat-v5.1-vs-v5.2.mp4)

Kontur lengan Pak Harun menyambung dari ujung baju sampai pergelangan saat siku bertumpu di meja dan saat tangan berputar naik untuk menggaruk kepala (00:22–00:25). Bayangan menipis saat siku terangkat. Lipatan lengan Nisa mengikuti tekukan saat ia meletakkan ponsel (00:34).

Perintah `render.py --v5` menghasilkan master terbaru di `Kopi-Keempat-v5.mp4`. Tautan bernomor menyimpan hasil tiap revisi.

## Gerak dan ekspresi V5.1

[Putar revisi 5.1](outputs/Kopi-Keempat-v5.1.mp4) · [Bandingkan dengan versi sebelumnya](outputs/Kopi-Keempat-v5-vs-v5.1.mp4) · [Versi sebelumnya](outputs/Kopi-Keempat-v5-rig.mp4)

Garis bahu Pak Harun tersambung ke kerah. Kain mengikuti putaran lengan, sementara cahaya tetap datang dari atas. Saat Pak Harun menggaruk rambut, telunjuk bergerak lebih dulu, lalu jari tengah menyusul. Ia melirik Nisa sebelum tangan turun. Kerudung Nisa menutupi pangkal lengan, sementara tangan dan ponsel tetap di depan kain.

## Rig tubuh V5

[Perbandingan saat rig pertama diperbaiki](outputs/Kopi-Keempat-v5-perbandingan-rig.mp4) · [Dua frame pembanding](outputs/perbandingan-rig.jpg)

Pada 00:22–00:25, Pak Harun melepaskan cangkir, mengangkat siku ke samping, menggaruk rambut dua kali lalu menurunkan tangan. Kepala berputar pada pangkal tengkorak. Sambungan leher bagian atas berada di dalam bentuk rahang yang dipakai untuk menggambar wajah.

Untuk produksi vektor lain, [ArmRig](../figure_rig.py) menerima panjang lengan atas dan bawah sekali saat rig dibuat. Berikan posisi bahu, sasaran pergelangan dan pose istirahat. Saat tangan terangkat, `pole` mengarahkan siku dan `depth` mengatur jarak pergelangan dari bidang bahu. Kedalaman positif mengarah ke kamera. Gambar tetap 2D. Di V5, `natural.solve_arm` memakai rig ini untuk kedua pemeran. `actors.arm` menggambar lengan bawah Pak Harun sesudah lengan baju sehingga lipatan siku dapat melintas di depan kain.

Dari direktori ini, `python3 check_figure.py` menguji gerak pada beberapa kemiringan kepala, batas jangkauan, urutan gambar dan penolakan pose rusak. Tes ini juga memeriksa piksel kulit di siku saat bertumpu, saat lengan menutupi manset, dan saat proyeksi lengan atas dan bawah berimpit. Tes ini tidak memerlukan rekaman. Saat `render.py --v5` dijalankan, `delivery.inspect_poses` memeriksa satu film sebelum encode. Selain panjang tulang, proyeksi lengan dan tekukan pergelangan, pemeriksaan mencakup sambungan leher serta posisi telunjuk dan jari tengah terhadap kontur rambut. Periksa juga ekspresi dan lintasan gerak pada video hasil encode.

## Revisi gerak dan genggaman

Pada 00:18 Nisa membaca pesanan sambil memegang HP. Di 00:34 ia memutar ponsel, menaruhnya di meja, lalu melepas genggamannya. Di 00:51 Pak Harun mengangkat dua jari saat menyebut jumlah putaran. Versi 3 merapikan ruas jari, lipatan ibu jari, dan siluet siku saat lengan bertumpu atau terangkat. Posisi jari, kemiringan ponsel dan hubungan gagang cangkir dengan tangan dikendalikan oleh `performance.py` dan digambar di `actors.py`. Trek suara versi pertama tetap sama.

Pada 00:22, ketika Pak Harun bilang “Aduh, lupa”, versi 4 membuat bagian atas leher mengikuti rahang sementara pangkalnya tetap menempel pada kerah.

Versi 5 mempertahankan pemeran dan dialog. Pada 00:22 Pak Harun menggaruk sisi kepala sambil melirik ke bawah dengan senyum canggung saat bilang “Aduh, lupa”. Perhatikan juga Nisa membaca pesanan di 00:18, HP ditaruh di 00:34, dan Pak Harun mengangkat cangkir, menyeruput, lalu meletakkannya kembali pada 00:57–00:59. [Baseline V4](outputs/Kopi-Keempat-v4.mp4) tetap tersedia.

Jalankan dari root repo: `python3 productions/kopi-keempat/render.py --v5`. Naskah, model/aset suara lokal, dan cache produksi yang sudah ada digunakan kembali. Tambahkan `--shot shot-19` untuk merender ulang hanya penutup V5.4; `--encoder cpu` memilih fallback software. Detail audit awal ada di [laporan V5](../../docs/CLIPFORGE-V5.md).

Jalankan `python check_contacts.py` untuk menguji posisi sendi, kontak jari tengah dengan bidang HP sebelum dilepas, kestabilan HP di meja, jarak pergelangan ke cangkir saat diangkat, serta waktu cut terhadap dialog dan tatapan. Pemeriksaan visual tetap diperlukan untuk menilai bentuk jari dan tumpang tindihnya. Versi awal tersimpan di `outputs/Kopi-Keempat-v1.mp4`.

## Catatan penyutradaraan

Saya memakai [video Ruang Cerita Animasi](https://youtu.be/0JEEu7AlmbY) untuk mempelajari komposisi dan struktur percakapan. Bahan yang bisa diperiksa meliputi lembar pratinjau pemutar pada interval sepuluh detik dan takarir otomatis bahasa Indonesia. Stream penuh tidak dapat diputar. Tempo suara dan detail gerak antargambar rujukan belum terukur.

| Bagian rujukan | Yang terlihat atau terbaca | Penerapan di warung |
| --- | --- | --- |
| 00:00–00:30 | Konsekuensi muncul sebelum latar peristiwa dijelaskan. | Langsung masuk ke perdebatan tiga atau empat gelas. |
| 01:00–01:30 | Pakaian dan postur membedakan orang yang sedang bercakap di satu lokasi. | Uban, kumis dan batik Pak Harun berhadapan dengan kerudung hijau, celemek dan ponsel Nisa. |
| 07:00–07:36 | Sebuah pertanyaan harfiah soal alat pancing memberi celah untuk humor. | Bapak menganggap kopi pertama cuma cicipan. Nisa mengingat tambahan gulanya. |
| 14:50–15:40 | Obrolan bergeser dari pengalaman di kolam ke kebiasaan di rumah. | Nisa memotong pembicaraan untuk membaca pesanan. Kamera bertahan pada Nisa saat Bapak mengeluh. |
| 28:50–30:00 | Hubungan ayah dan anak memberi arti lain pada kegiatan sehari-hari. | Nisa menaruh ponsel, mendengarkan cerita kucing, lalu mengundang Bapak datang lagi. |

Gambar, dialog dan suara dibuat terpisah dari karya acuan. Kamera mempertahankan Bapak di kiri dan Nisa di kanan. Perubahan sudut kepala, bukaan mulut, kedipan, alis, posisi bahu dan siku mengikuti waktu dialog. Bukaan mulut menggunakan energi rekaman dan perkiraan bentuk vokal. Gerak tangan dan pose disutradarai untuk adegan ini.

## Produksi lokal

Proyek mandiri di folder produksi ClipForge. Tidak ada perubahan pada jadwal, pengaturan operator, jalur penerbitan atau mode bawaan Studio. File lokal ada di `outputs/`. Tautan putar menggunakan salinan bertaut di folder media backend.

- `story.py` menyimpan peran, jeda dan dialog. Urutan dialog juga menentukan gerak dan potongan kamera di `film.py`.
- `pocket.py` memakai dua profil suara Indonesia dari `backend/cinematic/local_voice.py`. Model dan prompt suara tersedia secara lokal. Penggantian baris yang belum direkam memerlukan lingkungan Pocket TTS ClipForge melalui `FREE_ANIMATION_PYTHON` serta aset di `CLIPFORGE_CINEMATIC_VOICE_MODELS` atau `backend/data/local-voice/pocket-id`.
- `actors.py`, `village.py` dan `insert.py` menggambar tokoh, warung dan Oyen dengan Pycairo. Primitif gambar diambil dari `../copet-pasar/art.py`. Render menggunakan Python 3.12, NumPy, SciPy, OpenCV, FFmpeg, FFprobe dan font Lato.
- Di folder produksi ini, `python voice.py` menyusun audio dan waktu dialog. `python render.py` menghasilkan MP4 dari audio yang sudah disiapkan. `python verify.py` memeriksa file akhir dan membuat lembar cuplikan. Ketiganya hanya memproses file lokal.

Pemeriksaan teknis menghitung frame, memeriksa durasi audio dan gambar, mengukur sinyal setiap giliran bicara dan membandingkan sampel area gambar di luar takarir pada frame berurutan. Penilaian ekspresi dan kewajaran gerak tetap memerlukan tinjauan visual.
