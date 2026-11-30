# Niche Pengembangan Diri, Mindset & Refleksi Hidup

Diperiksa 30 November 2026, Asia/Jakarta. Referensi pengguna: [Alasan Kenapa Hati Lu Kosong](https://www.youtube.com/shorts/NyDuiz4vudA).

## Bukti dan klasifikasi

Metadata YouTube/oEmbed mengidentifikasi judul tersebut, durasi **174 detik**, dan pengunggah **Zeplin Nanda Pratama**, channel `UCii_UIrzf4ftM_jHV10bPVA`. Thumbnail sudah diperiksa. Subtitle otomatis Bahasa Indonesia berhasil diambil dan dibaca; ini belum merupakan pemeriksaan audio kata demi kata atau playback audiovisual lengkap.

Ringkasan berdasarkan subtitle otomatis, bukan klaim ilmiah dari audit ini:

- Sekitar 0–42 detik: pembicara memberi kontras keinginan orang terhadap keadaan yang berbeda.
- Sekitar 42–95 detik: rasa kurang/kosong dipertanyakan, lalu pembicara menantang penilaian yang langsung menghubungkannya dengan kurang bersyukur.
- Sekitar 96–151 detik: pembicara membahas ekspektasi untuk selalu merasa bahagia/terpenuhi dan menerima bahwa ada fase hidup yang terasa sepi.
- Sekitar 152–174 detik: tidur dan aktivitas fisik disebut sebagai contoh kemungkinan sehari-hari. Pendapat ini tidak dijadikan diagnosis atau penjelasan tunggal kondisi penonton.

Kesimpulan editorial: format obrolan/refleksi yang membahas ekspektasi dan penerimaan diri. Referensi tidak otomatis masuk kategori ceramah hanya karena menyebut agama atau bersyukur, dan tidak diperlakukan sebagai konsultasi klinis.

## Implementasi

Niche baru `self_growth_reflection` ditambahkan ke profil editorial, sinyal pencarian/tren, rotasi cron, hashtags, kontrak format, dan katalog referensi. Nama tampilnya **Pengembangan Diri, Mindset & Refleksi Hidup**.

- **Shorts saja**: satu pertanyaan, contoh yang relevan, penjelasan, dan simpulan utuh dalam 25–45 detik. Long berpasangan/seleksi Long tidak memakai niche ini.
- Pencarian mencakup pengembangan diri, self awareness, ekspektasi hidup, penerimaan diri, perbandingan sosial, dan Adythia Pratama/GBLK Project.
- Arah editorial mempertahankan pembatas seperti sesekali, mungkin, dan tidak selalu. Contoh provokatif tidak boleh dipisahkan dari klarifikasinya. Tidak membuat diagnosis, janji kesembuhan, atau janji hidup selalu bahagia.
- Hashtags: `PengembanganDiri`, `RefleksiHidup`, `SelfAwareness`, ditambah tag format yang sudah ada.
- Routing playlist: **Pengembangan Diri & Refleksi**. Ini konfigurasi routing lokal, bukan bukti playlist sudah dibuat di YouTube.

Kanal pengunggah referensi disimpan sebagai bukti referensi, dengan exact-channel discovery **dimatikan**. Kanal **Adythia Pratama**, `UC9pfPuiEDx96OHPOIqT6qWA`, diverifikasi dari [metadata video kanal tersebut](https://www.youtube.com/watch?v=vuQx3D-YhMc) dan ditambahkan sebagai petunjuk pencarian sumber. Belum dibuktikan bahwa Short pengguna berasal dari episode tertentu di kanal itu. Identitas kanal bukan izin menggunakan video: gate hak penggunaan dan QC yang sudah ada tetap berlaku, tanpa reupload referensi otomatis.

Tidak menambah layanan berbayar, kuota harian produksi, atau mengubah pengaturan operator/hold publikasi. Perubahan niche politik yang sudah ada di workspace dipertahankan.

## Verifikasi dan aktivasi

**175 tes lulus**, mencakup rotasi dan discovery niche, penerusan brief, format Shorts tanpa Long, hashtag, routing playlist, pemisahan pengunggah/pembuat materi, serta regresi katalog dan strategi Long. Compile Python dan `git diff --check` juga lulus. Hasil akhir dicatat pada `evidence.json`. Tes memakai dependensi dan jalur state sementara yang terisolasi, bukan runtime container produksi.

Perintah deployment standar sudah dicoba:

```bash
sudo docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
```

Sudo meminta password sehingga rebuild tidak berjalan. **Niche sudah ditambahkan pada sumber; aktivasi container belum terverifikasi.** Tidak ada video dirender, diunggah, atau dipublikasikan pada tugas ini.
