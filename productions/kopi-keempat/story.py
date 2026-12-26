"""Kopi Keempat. Jeda minimum (detik), pemeran, dialog."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
FPS = 24
DURATION = 60
H, N = "Pak Harun", "Nisa"
LINES = [
    (0.4, N, "Pak, ini udah gelas keempat."),
    (0.27, H, "Baru tiga."),
    (0.20, N, "Terus, yang tadi pagi?"),
    (0.25, H, "Itu nyicip."),
    (0.39, H, "Masa nyicip bayar?"),
    (0.39, N, "Nyicip kok sampai minta tambah gula."),
    (0.56, H, "Ya, soalnya pahit."),
    (0.32, N, "Pak, bentar ya. Ada pesanan masuk."),
    (0.68, H, "Nis, tadi di jalan, Bapak ketemu..."),
    (0.06, N, "Dua es kopi, satu tanpa susu."),
    (0.35, N, "Eh, ketemu siapa, Pak?"),
    (0.65, H, "Aduh, lupa."),
    (0.77, H, "Dari tadi Bapak mau cerita, kamu nunduk terus."),
    (0.86, N, "Kok enggak bilang dari tadi?"),
    (0.26, H, "Ya ini, sampai empat gelas, Nis."),
    (0.55, N, "Nah. Empat, kan?"),
    (0.72, N, "Ya udah, sini Pak. Nisa dengerin."),
    (0.53, H, "Tadi Bapak ketemu Bu Tini."),
    (0.29, N, "Yang punya kucing gendut itu?"),
    (0.23, H, "Iya. Keliling kampung naik sepeda, nyari kucingnya."),
    (0.32, N, "Lho, si Oyen hilang?"),
    (0.37, H, "Tidur di keranjang sepedanya."),
    (0.54, N, "Jadi, si Oyen ikut nyari?"),
    (0.42, H, "Dua putaran."),
    (0.94, N, "Pak, besok ke sini lagi, ya."),
    (0.31, H, "Boleh nyicip?"),
    (0.34, N, "Boleh, tapi gulanya bawa sendiri."),
]
