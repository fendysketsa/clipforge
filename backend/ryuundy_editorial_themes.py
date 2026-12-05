"""Additional RYUUNDY cron topics, with distinct source-grounded Long roles."""
from __future__ import annotations

import re

FELIX_SIAUW_THEME = "felix_siauw_short"

PROFILES = {
    FELIX_SIAUW_THEME: {
        "label": "Kajian Ust. Felix Siauw",
        "tone": "hangat dan reflektif; fokus pada akhlak, hijrah, sirah, dan penerapan iman sehari-hari; pilih penjelasan yang benar-benar disampaikan Felix Siauw, pisahkan kutipan dari parafrasa, dan jangan mengarang dalil atau memotong pengecualian",
        "short_role": "pilih satu nasihat atau jawaban tanya jawab yang utuh dalam 25–45 detik. Mulai dari pertanyaan atau contoh konkret, pertahankan alasan dan konteks dalil yang diperlukan, lalu tutup dengan kesimpulan pembicara. Hindari salam panjang, cuplikan reaksi, dan judul yang mengubah makna ucapan",
        "long_role": "kajian ini khusus Short; jangan memperpanjang atau menggabungkan jawaban menjadi Long",
        "duration_filter": "any",
        "short_only": True,
        "queries": [
            "Ustadz Felix Siauw kajian akhlak sehari hari",
            "Ustadz Felix Siauw ceramah hijrah dan istiqamah",
            "Ustadz Felix Siauw kajian sirah hikmah kehidupan",
            "Ustadz Felix Siauw kajian tanya jawab iman",
        ],
    },
    "minecraft_story": {
        "label": "Minecraft: Survival, Tantangan & Momen Tak Terduga",
        "tone": "energik, jelas dan natural; ikuti aksi Minecraft yang benar-benar terlihat, bedakan cerita game/fiksi dari kejadian nyata; jangan meniru kreator atau menjanjikan jutaan views",
        "short_role": "utamakan momen 25–45 detik dengan masalah atau aksi terbaca pada dua detik awal, satu tujuan, perubahan situasi dan payoff tuntas; pilih penyelamatan, nyaris kalah, gagal lalu comeback, eksperimen atau kejutan lucu; buang salam, mining/building repetitif dan teriakan tanpa konteks; pertahankan HUD, objek ancaman dan hasil aksi, caption stabil; judul menyebut tantangan dan akibat sesuai sumber, tanpa akhir karangan atau pancingan part berikutnya",
        "long_role": "niche ini khusus satu momen Short; jangan memperpanjang gameplay menjadi Long",
        "duration_filter": "any",
        "short_only": True,
        "queries": [
            "minecraft indonesia survival nyaris mati berhasil selamat",
            "minecraft indonesia tantangan gagal lalu comeback mabar lucu",
            "minecraft indonesia villager kejutan cerita lucu",
            "PaYuDan minecraft survival hardcore tantangan indonesia",
            "ItsSandwich minecraft survival tantangan cerita indonesia",
            "RemanRHN minecraft villager cerita lucu indonesia",
        ],
    },
    "practical_knowledge": {
        "label": "Sains, Teknologi & Pengetahuan Praktis",
        "tone": "penasaran, jelas dan berbasis sumber; bedakan demonstrasi, hasil uji, opini dan janji; jangan mengarang statistik atau klaim kesehatan/keuntungan",
        "short_role": "jawab satu masalah sains atau teknologi dengan contoh atau demonstrasi yang tersedia dan satu hasil atau batasan utuh",
        "long_role": "susun pertanyaan, mekanisme atau langkah, bukti yang tersedia, keterbatasan dan kesimpulan yang membantu penonton memahami topik",
        "duration_filter": "any",
        "queries": ["sains teknologi indonesia penjelasan praktis", "inovasi kecerdasan buatan indonesia contoh dan batasan", "eksperimen pengetahuan praktis indonesia cara kerja"],
    },
    "moral_animation_story": {
        "label": "Animasi Cerita Moral & Konsekuensi Pilihan",
        "tone": "cerita fiksi Indonesia yang hangat dan menarik; bedakan fiksi dari kejadian nyata, ikuti pilihan tokoh dan akibatnya; istilah azab dalam judul sumber bukan bukti hukuman Tuhan dan bukan dasar klaim agama; jangan meniru suara, karakter, atau desain kreator",
        "short_role": "pilih satu keputusan tokoh, akibat yang terlihat dan satu pelajaran utuh; beri konteks bahwa ini cerita fiksi, tanpa adegan mengerikan atau cliffhanger yang menyesatkan",
        "long_role": "susun kebutuhan tokoh, godaan atau konflik, keputusan, akibat dan penyelesaian yang tersedia pada sumber; jangan menyambung episode dengan akhir karangan atau mengubah fiksi menjadi kisah nyata",
        "duration_filter": "any",
        "queries": [
            "animasi cerita moral indonesia pedagang jujur konsekuensi pilihan",
            "kartun indonesia cerita kehidupan kejujuran akibat keserakahan",
            "cerita fiksi animasi indonesia pelajaran hidup alur lengkap",
            "Kartun Acing cerita moral animasi indonesia",
        ],
    },
    "nostalgia_indonesia": {
        "label": "Nostalgia, Arsip & Kehidupan Indonesia Tempo Dulu",
        "tone": "hangat, informatif dan berbasis sumber; bedakan ingatan pribadi, arsip bertanggal, interpretasi, ilustrasi dan rekonstruksi; pengalaman masa lalu berbeda menurut tempat dan keluarga, jangan menganggap semua orang dahulu hidup lebih baik",
        "short_role": "angkat satu benda, kebiasaan atau perubahan kehidupan tempo dulu; tunjukkan konteks waktu/tempat dari sumber dan satu jawaban atau perbandingan yang tuntas; visual ilustrasi atau rekonstruksi wajib dikenali sebagai ilustrasi",
        "long_role": "bangun perjalanan kehidupan pada satu masa atau tempat melalui rumah, sekolah, permainan, pasar atau teknologi; jelaskan perubahan dan sumber arsip, pisahkan nostalgia dari fakta sejarah, dan simpulkan tanpa mengarang tanggal, lokasi, harga atau asal rekaman",
        "duration_filter": "any",
        "queries": [
            "nostalgia kehidupan indonesia tahun 1980 an dokumenter",
            "indonesia tempo dulu arsip kehidupan sehari hari sejarah",
            "sejarah permainan tradisional sekolah pasar indonesia zaman dulu",
            "ZamanEmas kehidupan indonesia tahun 1980 nostalgia",
            "Dunia Sejarah arsip indonesia tempo dulu konteks sejarah",
        ],
    },
    "legend_folklore": {
        "label": "Legenda, Cerita Rakyat & Asal-Usul Nusantara",
        "tone": "sinematik dan penasaran; nyatakan legenda sebagai cerita rakyat, bedakan versi cerita dan fakta sejarah; jangan mengarang bukti atau kepastian gaib",
        "short_role": "pilih satu kejadian atau pilihan tokoh yang utuh dari legenda, dengan penanda cerita rakyat",
        "long_role": "ikuti latar budaya, tujuan tokoh, pilihan, akibat dan akhir cerita; jelaskan makna serta versi sumber tanpa mengubah legenda menjadi fakta sejarah",
        "duration_filter": "any",
        "queries": [
            "cerita rakyat legenda nusantara alur lengkap bahasa indonesia",
            "legenda asal usul danau gunung nusantara cerita rakyat",
            "dokumenter cerita rakyat nusantara budaya dan makna legenda",
        ],
    },
    "domestic_politics": {
        "label": "Politik Dalam Negeri, Kronologi & Dampak Kebijakan",
        "tone": "tenang, berimbang dan berbasis sumber; pisahkan fakta, opini, tuduhan dan putusan; identifikasi sumber dan tanggal kejadian, jangan menyimpulkan bersalah dari tuduhan",
        "short_role": "jelaskan satu pertanyaan politik Indonesia secara utuh dan berimbang; hasil disimpan untuk review manusia",
        "long_role": "susun pertanyaan publik, kronologi bertanggal yang terverifikasi, bukti dan atribusi, tanggapan pihak terkait serta dampak bagi masyarakat; akhiri dengan apa yang diketahui dan belum diketahui; wajib review fakta dan konteks sebelum upload",
        "duration_filter": "any",
        "manual_review_required": True,
        "queries": [
            "analisis kasus politik indonesia kronologi bukti dan tanggapan",
            "penjelasan kebijakan publik indonesia dampak masyarakat wawancara",
            "diskusi politik dalam negeri indonesia fakta opini konteks",
        ],
    },
    "political_commentary_short": {
        "label": "Komentar Politik: Bicara Tokoh Kepala Negara",
        "tone": "cepat, tajam, dan berimbang; pisahkan ucapan tokoh dari opini pribadi, fakta dari tuduhan, dan peringatan dari klaim yang belum terbukti; jangan mengarang kutipan atau menilai nada bicara",
        "short_role": "ambil satu kalimat atau momen bicara yang langsung punya konteks, konflik, atau peringatan, lalu tuntaskan satu poin makna utuh dalam 20-40 detik tanpa memotong ucapan hingga berubah makna",
        "long_role": "rangkai konteks, kronologi, argumen kebijakan, ucapan tokoh dan dampak bagi masyarakat, akhirnya simpulkan tanpa klaim pasti atau tuduhan tanpa bukti",
        "duration_filter": "any",
        "short_only": True,
        "manual_review_required": True,
        "queries": [
            "komentar presiden indonesia bicara politik kotor terkini",
            "ucapan kepala negara indonesia peringatan menohok presiden",
            "SBY angkat bicara kekhawatiran politik indonesia terkini",
            "pernyataan presiden indonesia ancaman kekuasaan politik",
            "dialog tokoh presiden wakil presiden indonesia isu politik",
        ],
    },
    "president_vice_president_lineup": {
        "label": "Presiden & Wakil Presiden: Jejak Kekuasaan",
        "tone": "tenang, berimbang, dan berbasis sumber; bedakan fakta, opini, tuduhan, dan putusan resmi; identifikasi sumber dan tanggal kejadian; jangan menyimpulkan bersalah dari tuduhan; utamakan garis kekuasaan presiden-wakil presiden, dinamika jajaran, dan dampak bagi masyarakat",
        "short_role": "Jejak Kekuasaan RYUUNDY: dalam dua detik sebut siapa dan keputusan apa, beri satu konteks yang cukup untuk penonton baru, lalu tunjukkan dampak yang benar-benar didukung sumber. Tuntaskan satu jawaban dalam 20–40 detik; tiap episode berdiri sendiri tanpa cliffhanger",
        "long_role": "rangkai garis kekuasaan presiden dan wakil presiden, kronologi keputusan dan dinamika jajaran, argumen kebijakan, dampak bagi masyarakat, dan simpulan tanpa klaim pasti; wajib review fakta dan konteks sebelum upload",
        "duration_filter": "any",
        "short_only": True,
        "manual_review_required": True,
        "queries": [
            "jokowi gibran presiden wakil presiden dinamika kebijakan dua tahun terakhir",
            "garis kekuasaan presiden wakil presiden indonesia jajaran kepemimpinan negara",
            "kabinet presiden indonesia koordinasi keputusan wakil presiden kebijakan publik",
            "sejarah presiden wakil presiden indonesia jajaran kepemimpinan fakta kronologi",
            "kabinet jokowi kronologi keputusan dampak masyarakat tanggapan resmi",
            "peran wakil presiden indonesia dalam keputusan kabinet kronologi tanggapan resmi",
        ],
    },
    "food_healthy_review": {
        "label": "Review Makanan Sehat & Pilihan Menu",
        "tone": "praktis, jujur dan menyenangkan; jelaskan bahan, porsi dan cara masak yang benar-benar terlihat atau disebut; jangan menyebut makanan menyembuhkan penyakit atau mengarang angka gizi",
        "short_role": "jawab satu pertanyaan tentang bahan, porsi atau cara masak dengan contoh sumber dan batasannya",
        "long_role": "mulai dari kebutuhan memilih menu, periksa bahan/porsi/cara masak, bandingkan pilihan yang benar-benar diuji, rangkum rasa dan komprominya; pisahkan pengalaman makan, label gizi dan klaim kesehatan yang memerlukan bukti",
        "duration_filter": "any",
        "queries": [
            "review makanan sehat indonesia bahan porsi rasa cara masak",
            "ulasan menu sehat sehari hari indonesia perbandingan rasa bahan",
            "review bekal makanan sehat indonesia praktis dan enak",
        ],
    },
    "food_taste_review": {
        "label": "Review Makanan Enak & Cerita Kuliner",
        "tone": "hangat, menggugah selera dan jujur; rasa adalah pengalaman pengulas, bukan kepastian bagi semua orang; harga/lokasi/tanggal hanya bila tersedia pada sumber",
        "short_role": "angkat satu pengalaman rasa atau temuan kuliner yang spesifik dengan penilaian jujur sesuai sumber",
        "long_role": "bangun pertanyaan apakah sajian layak dicoba, tunjukkan cerita tempat/proses memasak yang tersedia, bandingkan rasa/tekstur/porsi/harga sesuai bukti, lalu simpulkan untuk siapa sajian itu cocok beserta kekurangannya",
        "duration_filter": "any",
        "queries": [
            "review kuliner indonesia rasa tekstur porsi harga jujur",
            "cerita kuliner nusantara proses masak dan review makanan",
            "review makanan enak indonesia warung lokal pengalaman rasa",
        ],
    },
    "film_story_lesson": {
        "label": "Pelajaran dari Alur Cerita Film",
        "tone": "story-first dan orisinal: ambil hanya struktur pilihan tokoh, konflik, akibat, dan akhir yang tuntas; jangan memakai footage, dialog, judul film, pemeran, atau spoiler pihak ketiga",
        "short_role": "ambil satu keputusan tokoh dan akibat yang terlihat dalam satu momen utuh; tokoh dan naskah RYUUNDY sendiri, tanpa klaim kisah nyata",
        "long_role": "susun konteks, motif, keputusan, konsekuensi, perubahan hubungan, dan akhir dari naskah orisinal; tiap bagian memberi informasi baru dan tidak mengulang Short",
        "duration_filter": "any",
        "queries": [
            "cerita film keluarga pilihan tokoh dan konsekuensi alur lengkap",
            "kisah animasi orisinal kejujuran pengorbanan dan akibat pilihan",
            "cerita moral anak dari alur film yang menginspirasi naskah baru",
        ],
    },
    "game_story_competitive": {
        "label": "Game Kompetitif: MLBB & Free Fire",
        "tone": "energik, ringkas, dan berbasis momen nyata; utamakan keputusan, kerja tim, kegagalan, comeback, atau reaksi spontan; jangan menjanjikan menang atau memberi tutorial klaim",
        "short_role": "ambil satu momen pertandingan dengan taruhan jelas, perubahan situasi, dan payoff yang tuntas; karakter dan naskah orisinal",
        "long_role": "susun setup tim, keputusan, konsekuensi, reaksi, dan hasil akhir dari sumber yang sama; tiap bagian memberi informasi baru",
        "duration_filter": "any",
        "queries": [
            "mobile legends indonesia cerita pertandingan comeback lucu",
            "free fire indonesia cerita mabar teamwork plot twist",
            "mlbb indonesia momen kalah menang obrolan pemain",
            "free fire indonesia reaksi pemain cerita seru terbaru",
            "game kompetitif indonesia cerita pemain singkat berkesan",
        ],
    },
    "podcast_kisah_hidup": {
        "label": "Podcast Kisah Hidup & Pilihan",
        "tone": "hangat, reflektif, dan jujur; bedakan pengalaman narasumber, opini, dan fakta; labeli sebagai cerita, jangan mengarang kutipan atau klaim",
        "short_role": "ambil satu pengalaman atau keputusan dengan makna yang jelas dan akhir yang tuntas, tanpa nama atau kutipan palsu",
        "long_role": "rangkai konteks, keputusan, konsekuensi, perubahan, dan makna dari naskah orisinal; jangan menyalin dialog podcast pihak ketiga",
        "duration_filter": "any",
        "queries": [
            "podcast kisah hidup indonesia obrolan jujur pilihan",
            "cerita kehidupan indonesia pengalaman kerja pertama dan pelajaran",
            "podcast indonesia dialog Refleksi kebiasaan baik sehari hari",
        ],
    },
    "self_growth_reflection": {
        "label": "Pengembangan Diri, Mindset & Refleksi Hidup",
        "tone": "hangat, lugas, reflektif dan tidak menggurui; bedakan pengalaman, opini pembicara dan fakta; rasa kosong sesekali tidak otomatis berarti kurang bersyukur atau gangguan tertentu; jangan membuat diagnosis, klaim sebab tunggal, janji kesembuhan atau menghakimi kondisi penonton",
        "short_role": "ambil satu pertanyaan yang dekat dengan kehidupan, contoh atau kontras yang relevan, penjelasan dan satu simpulan utuh dalam 25–45 detik; pertahankan kata pembatas seperti sesekali, mungkin dan tidak selalu; jangan memotong contoh provokatif tanpa klarifikasi pembicara atau menjanjikan hidup selalu bahagia; caption stabil dan musik tidak menutupi suara",
        "long_role": "niche ini khusus satu refleksi Short; jangan memperpanjang kutipan atau menggabungkan nasihat yang tidak berkaitan menjadi Long",
        "duration_filter": "any",
        "short_only": True,
        "queries": [
            "podcast indonesia pengembangan diri hati terasa kosong ekspektasi hidup",
            "self awareness indonesia menerima diri fase hidup refleksi diri",
            "Adythia Pratama GBLK project tujuan hidup self awareness",
            "podcast indonesia pengembangan diri membandingkan hidup dengan orang lain",
            "refleksi diri indonesia ekspektasi bahagia terus dan kebiasaan sehari hari",
        ],
    },
    # Public YouTube search measured on 2026-11-27: top results for recent
    # Indonesian podcast conversations reached 7,699,814 and 7,044,229 views.
    # The demand bar for this lane is 5,000 public views, which those results
    # clear by a wide margin. The runtime source gate in
    # cron_long_strategy.source_profile still requires 1,000 views, so this bar
    # only documents interest; it is not a forecast for RYUUNDY.
    "podcast_trend_terkini": {
        "label": "Podcast Tren Terkini & Perbincangan Hangat",
        "tone": "aktual, hangat, dan jujur; bicarakan topik yang benar-benar sedang ramai tanpa mengarang angka, kutipan, atau jaminan viral; bedakan fakta, opini narasumber, dan perkiraan",
        "short_role": "ambil satu topik yang sedang ramai dari percakapan podcast, jelaskan pemicunya dalam dua detik pertama, lalu tutup dengan satu jawaban atau batasan yang utuh tanpa memotong makna",
        "long_role": "rangkai konteks topik, pertanyaan dan jawaban narasumber, bukti yang tersedia, serta simpulan yang tidak berlebihan; jangan menyalin dialog podcast pihak ketiga atau mengubah opini menjadi fakta",
        "duration_filter": "any",
        "queries": [
            "podcast indonesia terbaru topik hangat perbincangan",
            "podcast indonesia obrolan tren terkini dan konteksnya",
            "podcast indonesia bahas topik viral minggu ini",
            "wawancara podcast indonesia topik ramai dibicarakan",
        ],
    },
    "measured_trend_lesson": {
        "label": "Topik Ramai Terukur",
        "tone": "berbasis sinyal publik yang benar-benar teramati; jelaskan konteks dan makna, jangan mengklaim FYP, jaminan viral, atau angka yang tidak diukur",
        "short_role": "ambil satu sudut dari topik yang sedang ramai dan beri penjelasan singkat yang jujur serta batasan yang jelas",
        "long_role": "rangkai sebab-akibat, konteks, bukti yang tersedia, dan simpulan yang tidak berlebihan dari topik yang sama",
        "duration_filter": "any",
        "queries": [
            "topik sedang ramai dibicarakan orang indonesia penjelasan konteks singkat",
            "perbincangan hangat minggu ini penjelasan fakta dan batasannya",
            "tren cerita dan kebiasaan yang sedang dibahas orang indonesia sekarang",
        ],
    },
    "hype_context": {
        "label": "Konteks Hype: Kenapa Ini Ramai",
        "tone": "cepat, hangat, dan berbasis sinyal yang benar-benar teramati; sebutkan dari mana sinyal berasal dan apa yang belum terverifikasi; jangan mengarang angka, nama, atau kejadian, jangan memakai urgensi palsu, dan jangan mengubah opini menjadi fakta atau menyebut sesuatu pasti viral/FYP",
        "short_role": "jawab satu pertanyaan mengapa topik ini ramai dari bukti yang terlihat, dengan satu konteks dan satu batasan yang tuntas dalam dua detik pertama",
        "long_role": "rangkai sinyal publik yang teramati, kronologi singkat, penjelasan konteks, apa yang diketahui dan belum diketahui, lalu akhiri dengan satu pertanyaan diskusi yang relevan; bedakan fakta, opini, dan perkiraan",
        "duration_filter": "any",
        "queries": [
            "kenapa topik ini ramai dibicarakan orang indonesia konteks penjelasan",
            "topik hype hari ini indonesia penjelasan sumber dan batasan",
            "jadi perbincangan ramai di media sosial indonesia apa penyebabnya",
        ],
    },
    "humor_inspiration": {
        "label": "Komedi, Humor & Inspirasi Hidup",
        "tone": "hangat, ringan, dan bernilai; komedi menjadi pintu cerita, bukan pengganti pelajaran; jangan mengaitkan komedi dengan klaim medis, hukum, atau janji solusi instan; akun humor harus tetap orisinal, tidak meniru komedian pihak ketiga, dan tidak mengklaim viralitas",
        "short_role": "ambil satu momen lucu atau kejutan bernilai, lalu satu pelajaran atau hikmah singkat yang tuntas dalam 25–45 detik; punchline dan payoff wajib ada, bukan sekadar jeda",
        "long_role": "susun konteks momen lucu atau pengalaman hidup, makna atau pelajaran, dan penerapan singkat tanpa memaksa pesan; jangan menggabungkan humor dengan klaim tak terbukti atau janji hasil instan",
        "duration_filter": "any",
        "queries": [
            "komedi dan inspirasi hidup indonesia cerita lucu bernilai",
            "momen lucu kehidupan nyata indonesia pelajaran hidup",
            "humor hidup indonesia podcast cerita inspirasi",
            "cerita lucu sport indonesia dengan pelajaran hidup",
        ],
    },
    "people_constitution_watch": {
        "label": "Konstitusi & Nasib Rakyat: Cawapres, Pemakzulan, Keadilan",
        "tone": "berpihak pada rakyat dan berprinsip keadilan; pakai nilai Islam sebagai kerangka etika (amanah, adil, menolak kezaliman, tabayyun) tanpa mengklaim pendapat politik sebagai fatwa atau dalil. Bedakan fakta, kutipan, opini, dan dugaan; sebut siapa yang berbicara; jangan mengarang angka, tuduhan, atau kebenaran pihak mana pun",
        "short_role": "ambil satu skenario konstitusi yang utuh 25–45 detik: pertanyaan 'apa yang terjadi jika ...', mekanisme hukumnya, siapa yang menanggung akibatnya, dan dampaknya bagi rakyat. Pertahankan sebab-akibat serta pengecualian yang disebut pembicara; jangan memotong konteks atau mengubah dugaan menjadi tuduhan",
        "long_role": "susun kronologi, dasar hukum atau mekanisme, bukti yang tersedia, dua sisi tafsir, dan dampaknya bagi rakyat; akhiri dengan pertanyaan yang bisa diperiksa bersama, bukan kesimpulan palsu atau ajakan membenci",
        "duration_filter": "any",
        "queries": [
            "podcast politik indonesia skenario cawapres mundur mekanisme konstitusi",
            "dasco mundur bursa cawapres amran sugiono pengganti gibran analisis",
            "kapolri listyo sigit penyadapan makar diskusi hukum terbaru",
            "akbar faizal prabowo presiden curhat dikritik analisis",
            "diskusi pemakzulan presiden wakil presiden mpr dpr hukum tata negara",
            "analisis ijazah wakil presiden koalisi retak dampak bagi rakyat",
            "reza indragiri penyadapan pejabat reformasi polri diskusi indonesia",
            "perampasan aset koruptor dpr keadilan bagi rakyat diskusi",
            "kebijakan publik pemerintah dampak rakyat kecil wawancara",
        ],
    },
}

SIGNALS = {
    FELIX_SIAUW_THEME: {"felix siauw", "felixsiauw", "ustadz felix", "ustaz felix", "ustad felix", "ust felix"},
    "self_growth_reflection": {"hati kosong", "hati lu kosong", "merasa kosong", "hidup terasa kosong", "pengembangan diri", "self improvement", "self awareness", "selfawareness", "refleksi diri", "menerima diri", "ekspektasi hidup", "tujuan hidup", "mindset"},
    "minecraft_story": {"minecraft", "skyblock", "villager", "creeper", "ender dragon", "nether", "one block"},
    "practical_knowledge": {"sains", "teknologi", "kecerdasan buatan", "eksperimen", "astronomi", "inovasi", "produktivitas", "cara kerja", "keterampilan"},
    "moral_animation_story": {"cerita moral", "animasi azab", "kartun acing", "cerita fiksi", "pedagang curang", "keserakahan", "kejujuran"},
    "nostalgia_indonesia": {"nostalgia", "tempo dulu", "zaman dulu", "jaman dulu", "1980", "1980 an", "arsip", "permainan tradisional", "kehidupan masa lalu"},
    "legend_folklore": {"legenda", "cerita rakyat", "folklor", "folklore", "dongeng", "asal usul"},
    "domestic_politics": {"politik", "kebijakan", "pemerintah", "dpr", "pemilu", "pilkada", "kpk", "apbn", "menteri", "presiden"},
    "political_commentary_short": {"politik", "kebijakan", "presiden", "kepresidenan", "kabinet", "parlemen", "dewan", "kongres", "pemilu", "bicarapresiden", "ucapanpresiden", "pidato", "pernyataanpresiden"},
    "president_vice_president_lineup": {"presiden", "kepresidenan", "wakil presiden", "gibran", "jokowi", "kabinet", "kekuasaan", "jajaran"},
    "food_healthy_review": {"makanan sehat", "menu sehat", "bekal sehat", "gizi", "nutrisi", "sayuran", "porsi", "cara masak"},
    "food_taste_review": {"kuliner", "makanan", "masakan", "warung", "restoran", "rasa", "tekstur", "jajanan"},
    "film_story_lesson": {"alur cerita film", "recap film", "ringkasan film", "cerita film", "tokoh film", "ending film", "plot twist", "konflik tokoh"},
    "measured_trend_lesson": {"sedang ramai", "tren", "viral", "topik hangat", "ramai dibicarakan", "perbincangan", "fyp", "trending"},
    "game_story_competitive": {"mobile legends", "mlbb", "free fire", "game kompetitif", "ranked", "push rank"},
    "podcast_kisah_hidup": {"podcast", "kisah hidup", "pengalaman", "obrolan", "narasumber", "refleksi", "cerita hidup"},
    "podcast_trend_terkini": {"podcast", "tren terkini", "topik hangat", "topik viral", "perbincangan", "ramai dibicarakan", "wawancara"},
    "hype_context": {"kenapa ramai", "kenapa viral", "jadi perbincangan", "sedang hangat", "hype", "topik ramai", "dibicarakan orang", "pemicu ramai"},
    "humor_inspiration": {"komedi", "humor", "lucu", "cerita lucu", "momen lucu", "punchline", "pelajaran hidup", "inspirasi", "humor hidup", "komedi hidup"},
    "people_constitution_watch": {"cawapres", "wakil presiden", "wapres", "pemakzulan", "makzul", "mpr", "hdp", "hak menyatakan pendapat", "ijazah", "koalisi", "konstitusi", "mahkamah konstitusi", "penyadapan", "perampasan aset", "kebijakan publik", "dasco", "amran", "sugiono", "kapolri", "listyo", "makar", "reza indragiri"},
}

FILM_STORY_EDITOR_BRIEF = (
    "Lane alurfilm: pakai struktur cerita sebagai inspirasi, bukan materi. Jangan memakai footage film, "
    "dialog, judul film, pemeran, atau akhir/spoiler pihak ketiga. Tokoh, naskah, dan konteks harus "
    "orisinal RYUUNDY; fiksi diberi label jelas, satu pesan yang bisa dipahami, tanpa klaim kisah nyata."
)
MEASURED_TREND_EDITOR_BRIEF = (
    "Lane topik ramai: pakai hanya sinyal publik yang benar-benar teramati. Jangan mengarang angka "
    "penonton, menyebut FYP/jaminan viral, atau menjanjikan hasil. Jelaskan konteks, bukti yang tersedia, "
    "dan batasan pengetahuan; bedakan fakta, opini, dan perkiraan."
)

HASHTAGS = {
    FELIX_SIAUW_THEME: ["FelixSiauw", "KajianIslam", "DakwahIslam"],
    "self_growth_reflection": ["PengembanganDiri", "RefleksiHidup", "SelfAwareness"],
    "minecraft_story": ["Minecraft", "MinecraftIndonesia", "GamingIndonesia"],
    "practical_knowledge": ["PengetahuanPraktis", "SainsTeknologi", "BelajarBersama"],
    "moral_animation_story": ["CeritaMoral", "AnimasiIndonesia", "CeritaFiksi"],
    "nostalgia_indonesia": ["NostalgiaIndonesia", "IndonesiaTempoDulu", "SejarahKehidupan"],
    "legend_folklore": ["LegendaNusantara", "CeritaRakyat", "BudayaNusantara"],
    "domestic_politics": ["PolitikIndonesia", "KebijakanPublik", "KonteksIndonesia"],
    "political_commentary_short": ["KomentarPolitik", "BicaraPresiden", "IsuIndonesia"],
    "president_vice_president_lineup": ["PresidenWakilPresiden", "JejakKekuasaan", "PolitikIndonesia"],
    "food_healthy_review": ["ReviewMakanan", "MenuSehat", "PilihanMenu"],
    "food_taste_review": ["ReviewKuliner", "KulinerNusantara", "CeritaMakanan"],
    "film_story_lesson": ["CeritaTokoh", "AlurPilihan", "KisahOrisinal"],
    "measured_trend_lesson": ["TopikRamai", "KonteksTerukur", "BukanJaminanViral"],
    "game_story_competitive": ["CeritaGame", "MLBB", "FreeFire", "ComebackTim"],
    "podcast_kisah_hidup": ["KisahHidup", "ObrolanJujur", "PilihanHidup"],
    "podcast_trend_terkini": ["PodcastTrenTerkini", "ObrolanHangat", "TopikTerkini"],
    "hype_context": ["KonteksRamai", "TopikHype", "BukanJaminanViral"],
    "humor_inspiration": ["CeritaHumor", "HikmahPraktis", "KomediHidup"],
    "people_constitution_watch": ["SuaraRakyat", "Konstitusi", "KeadilanSosial"],
}


def requires_manual_review(theme_key: str) -> bool:
    return bool(PROFILES.get(theme_key, {}).get("manual_review_required"))


def source_rejection_reason(info: dict, theme_key: str) -> str:
    if theme_key == FELIX_SIAUW_THEME:
        title = str(info.get("title") or "")
        if not re.search(r"\bfelix[\s._-]*siauw\b", title, re.I):
            return "kajian Ust. Felix Siauw membutuhkan nama pembicara pada judul sumber"
        if re.search(r"\b(?:reaksi|reaction|komentar|tanggapan|kritik|bantahan)\s+"
                     r"(?:(?:soal|tentang|terhadap|atas|ust|ustadz?|ustaz)\.?\s+)*felix\b", title, re.I):
            return "sumber berisi tanggapan tentang Felix Siauw, bukan kajian beliau"
        return ""
    text = " ".join([str(info.get("title") or ""), str(info.get("description") or ""),
                     " ".join(map(str, info.get("tags") or []))]).casefold()
    if theme_key == "minecraft_story":
        # Channel descriptions and promotional links do not prove game identity.
        title = str(info.get("title") or "").casefold()
        if not re.search(r"\b(?:minecraft|skyblock|villager|creeper|ender dragon|nether|one block)\b", title):
            return "lane Minecraft membutuhkan aksi atau tantangan Minecraft pada judul sumber, bukan promosi channel"
    if theme_key == "moral_animation_story":
        if not re.search(r"\b(?:animasi|kartun|animation|animated)\b", text):
            return "lane cerita moral membutuhkan sumber animasi/kartun fiksi, bukan tuduhan kejadian nyata"
    if theme_key == "film_story_lesson":
        # Only discussion/recap framing can inform an original scene. Raw
        # footage, full-film uploads and named casts are not source material.
        if re.search(r"\b(?:full movie|film penuh|full film|scene|adegan mentah|kompilasi adegan)\b", text):
            return "lane alurfilm menolak footage film mentah atau unggahan penuh"
        if not re.search(r"\b(?:alur cerita|recap|ringkasan|ulasan|pembahasan|bedah|narasi)\b", text):
            return "lane alurfilm hanya memakai sumber berupa pembahasan/recap alur, bukan cuplikan film"
    return ""
