# Menjalankan PeopleFlow

## Lihat hasil tanpa akun

Unduh [PeopleFlow-RAG-Demo.html](PeopleFlow-RAG-Demo.html) lewat tombol **Download raw file** di GitHub lalu buka di browser. Pilih **Kerja remote** dan buka kutipan sumber. Pertanyaannya tidak memakai istilah persis dari daftar kata kunci. Bandingkan hasilnya dengan **Gaji**, lalu coba simulasi persetujuan HR. HTML ini hanya memutar hasil uji lokal dengan percakapan contoh. Tidak ada panggilan jaringan.

## Menyiapkan proyek di Windows

Unduh ZIP repo GitHub, ekstrak, lalu buka PowerShell di dalam folder **peopleflow** yang berisi package.json. Siapkan Python 3.12, Node.js 24, npm 11, internet untuk instalasi awal, dan beberapa GB ruang kosong. Versi lengkap memakai Qwen dan multilingual E5 lokal. Total unduhan model sekitar 627 MB, di luar paket Python dan npm. Pengujian dilakukan pada Linux x86-64. Jika wheel CPU Windows tidak tersedia, ikuti petunjuk Linux di README menggunakan WSL2.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --only-binary=llama-cpp-python -r requirements-model.txt
npm ci --legacy-peer-deps --no-fund
.\.venv\Scripts\python.exe scripts/embeddings.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/local.py --test
.\.venv\Scripts\python.exe scripts/local.py
```

Buka http://127.0.0.1:8000 untuk meja HR. Kontrak API ada di http://127.0.0.1:8000/docs dan editor n8n di http://127.0.0.1:5678. Tunggu sampai terminal menyatakan aplikasi siap. Model memakai port 8081. Gunakan Ctrl+C untuk menghentikan proses. Jangan buka port ke internet.

Workflow n8n diimpor dan dipublikasikan ke instance lokal khusus di .demo saat program dimulai. Ekspor perubahan sebelum memulai ulang. Jika muncul peringatan tentang Python runner internal, workflow ini menjalankan Python di FastAPI dan hanya memakai node Webhook, HTTP Request dan IF. n8n 2.x dikunci untuk reproduksi lokal. Siapkan lingkungan terpisah untuk penggunaan di luar demo.

## Menghubungkan Telegram secara opsional

Gunakan bot khusus demo. Jalankan versi lengkap terlebih dahulu. Gunakan contoh fiktif saja. Chat bot melewati layanan Telegram meskipun model berjalan lokal.

1. Di Telegram buka [@BotFather](https://t.me/BotFather) dan gunakan `/newbot`. Simpan token secara pribadi. Jangan masukkan ke workflow, repo, tangkapan layar, atau percakapan ChatGPT.
2. Buka bot yang kamu buat dan kirim `/start` melalui chat pribadi. Gunakan ID numerik akun Telegram milikmu sebagai chat ID. Jika belum tahu, jalankan perintah berikut dari PowerShell kedua di folder peopleflow. Masukkan token saat diminta. Cocokkan kode acak dan kirim ke bot dari akunmu dalam batas waktu yang tampil. Langkah ini memakai bot baru tanpa webhook dan tanpa polling lain.
3. Jalankan bot dengan perintah kedua. Masukkan token dan ID ketika diminta. Token disembunyikan oleh terminal.

```powershell
.\.venv\Scripts\python.exe -m app.pair
.\.venv\Scripts\python.exe -m app.telegram
```

4. Kirim `/tanya Bagaimana cara mengajukan cuti tahunan?`. Bot membalas nomor tiket dan status awal. Draf belum bisa dibaca. Tekan **Muat ulang antrean** di meja HR, pilih tiket TG, bandingkan draf dengan panduan, lalu pilih **Setujui draf untuk /status Telegram**. Klik konfirmasi hanya jika sudah sesuai.
5. Ketik `/status` di chat yang sama untuk mengambil jawaban yang sudah disetujui. Perintah ini hanya memeriksa tiket terbaru. Ulangi dengan `/tanya Ada selisih gaji bulan ini, bagaimana?`. Kasus ini hanya menerima status pemeriksaan. Bot tidak menampilkan detail pertanyaan sensitif di balasannya.

Tidak perlu domain publik atau tunnel. Satu bot hanya melayani satu ID chat pribadi. Bot menolak grup dan chat lain. Jika bot punya webhook aktif, program berhenti tanpa mengubahnya. Jangan menjalankan dua proses polling sekaligus. Hentikan proses dengan Ctrl+C. Saat mengganti akun atau bot, pindahkan .demo/bot-state.json ke tempat pribadi dan gunakan database baru. Jika token bocor, cabut lewat BotFather.

## Cara kerja RAG

- Enam bagian panduan fiktif di app/policies.json diubah menjadi vektor 384 dimensi dengan multilingual E5. Indeks sqlite-vec dibuat di memori saat pencarian pertama.
- Aturan awal menahan beberapa kasus sensitif, pertanyaan personal, instruksi mencurigakan, dan topik ganda. Pertanyaan lain dicocokkan dengan dua bagian terdekat. Skor kosinus bukan probabilitas kebenaran.
- Skor teratas di bawah 0,84, selisih di bawah 0,02 atau konflik dengan topik yang dikenali membuat tiket masuk pemeriksaan HR. Angka ini khusus untuk contoh kecil ini.
- Qwen menerima pertanyaan dan satu bagian terpilih. Draf wajib berupa kutipan kalimat utuh yang berurutan dari bagian tersebut. Model juga bisa menolak. Periksa kembali kecocokan makna sebelum menyetujui.
- Untuk menambah panduan, tambahkan objek dengan id unik, topic, terms, text ke app/policies.json. Gunakan kalimat pendek. Tambahkan contoh positif dan negatif di scripts/cases.json, mulai ulang, lalu periksa skor kedua kandidat.

## Mode ringan dan data lokal

Untuk menguji pencarian tanpa model generatif atau n8n, instal requirements.txt, jalankan scripts/embeddings.py lalu jalankan `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` dari lingkungan virtual. Mode ini menampilkan teks panduan terpilih secara langsung. scripts/start.py menambahkan n8n tanpa Qwen jika LLM_BASE_URL kosong.

Pertanyaan tersimpan sebagai teks di peopleflow.db. .demo berisi model dan konfigurasi lokal. Jangan membagikan folder ini, database, token atau log. Gunakan hanya data sintetis. Aplikasi belum memiliki autentikasi pengguna meja HR. Tindakan persetujuan hanya cocok untuk sandbox satu pengguna di komputer tepercaya.
