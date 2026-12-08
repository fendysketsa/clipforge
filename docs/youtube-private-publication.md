# Publikasi otomatis Short dari Private

Di **Settings → Antrean publikasi Short YouTube**, audit katalog dengan OAuth pemilik channel. Untuk satu Short orisinal yang sudah Private, periksa ID-nya lalu cocokkan video, hak aset, QC, audiens, disclosure dan YouTube Checks di Studio. Catat referensi pemeriksaan dan pilih apakah video pernah Publik. Tombol **Setujui publikasi otomatis** adalah persetujuan akhir untuk ID dan metadata itu. Persetujuan Kantor AI sebelum transfer masih berlaku sebagai izin transfer Private.

Antrean menyimpan hingga dua slot per tanggal Jakarta dengan jam 12.00 dan 19.00. Slot yang sudah terpakai di YouTube atau dicatat ClipForge ikut dihitung. Jadwal yang sudah ada di YouTube dipertahankan. Slot yang dihapus oleh operator sebelum tayang memerlukan pencocokan ulang. Proses memakai ID video yang sama sepanjang tahap review, penjadwalan, dan verifikasi publikasi.

Untuk video Private yang belum pernah Publik, ClipForge memasang jadwal native ketika waktu tayang berada di dalam jendela verifikasi Studio yang masih berlaku. Untuk video yang pernah Publik, worker mengubah visibilitas pada slot yang sudah dipesan. Worker membaca ulang status setelah perubahan. Jika slot internal terlewat, video masuk ke slot kosong berikutnya. Hasil perubahan Public yang tidak diketahui ditahan untuk dicocokkan. [Status video YouTube](https://developers.google.com/youtube/v3/docs/videos#status.publishAt) · [Perubahan status video](https://developers.google.com/youtube/v3/docs/videos/update)

## Pengamanan

- Persetujuan video tersimpan untuk ID, rencana editorial, dan data status yang diperiksa. Video yang masuk daftar hold operator, klaim, atau takedown ditahan. Perubahan metadata memerlukan pemeriksaan ulang.
- Guard strike dan emergency stop menahan aktivasi jadwal serta perubahan Public. Status channel diperiksa di Studio karena API video tidak menyediakan verifikasi lengkap atas strike dan YouTube Checks. Satu verifikasi channel berlaku untuk antrean hingga 24 jam. Jika masa verifikasi habis, slot tetap tercatat dan worker melanjutkan antrean setelah verifikasi channel diperbarui.
- Worker pemulihan hanya menerapkan Private pada ID yang ada di ledger insiden channel tujuan dan memiliki referensi bukti langsung dari Studio atau kecocokan ID sumber. Hold lama tanpa bukti tetap menghalangi publikasi baru. Jadwal yang sudah ada di luar daftar insiden tetap di YouTube.
- ClipForge dapat membatalkan jadwal native yang tepat selama OAuth dan YouTube dapat dijangkau. Jadwal yang sudah disimpan berjalan di sisi YouTube ketika ClipForge offline. Jika ada masalah hak cipta saat koneksi gagal, periksa jadwal langsung di Studio.
- Worker memeriksa antrean setiap lima menit saat sehat. Kegagalan API memicu jeda percobaan ulang. Antrean dan catatan verifikasi disimpan di `backend/data/youtube_private_publication*.json`. Notifikasi terbit dikirim ke pemilik Telegram yang dikonfigurasi setelah bukti publikasi diterima.

## Konfigurasi

`YOUTUBE_PRIVATE_PUBLICATION_ENABLED=true` mengaktifkan alur ini di Compose. Isi `YOUTUBE_PUBLISH_CLIENT_ID`, `YOUTUBE_PUBLISH_CLIENT_SECRET`, dan `YOUTUBE_PUBLISH_REFRESH_TOKEN` untuk akun channel tujuan. Penjadwalan memakai OAuth dengan cakupan `youtube.force-ssl` atau cakupan tulis yang didukung. Kredensial Analytics tetap terpisah. Pengaturan ini dibaca pada rebuild standar ClipForge dan status worker diperiksa melalui `GET /api/youtube/private-publication`. Jangan simpan kredensial pada dokumentasi atau commit. [Cakupan OAuth videos.update](https://developers.google.com/youtube/v3/docs/videos/update#authorization-scopes)
