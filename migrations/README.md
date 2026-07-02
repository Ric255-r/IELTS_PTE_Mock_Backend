## Panduan Migration Aerich

Folder ini digunakan oleh `Aerich` untuk menyimpan file migration database.

### Setup awal

Jalankan perintah berikut hanya saat pertama kali menyiapkan migration:

- `aerich init -t app.core.database.TORTOISE_ORM`
- `aerich init-db`

### Jika ingin membuat table baru

1. Tambahkan model baru pada project.
2. Pastikan model tersebut sudah terdaftar pada konfigurasi `TORTOISE_ORM`.
3. Generate file migration:
   - `aerich migrate --name add_nama_table`
4. Terapkan migration ke database:
   - `aerich upgrade`

### Jika ingin alter table

Contoh alter table:
- menambah kolom
- mengubah tipe data
- mengubah nullable / default value
- rename field (cek ulang hasil migration)

Langkahnya:

1. Ubah model yang sudah ada sesuai kebutuhan.
2. Generate file migration:
   - `aerich migrate --name alter_nama_table`
3. Review file migration yang dibuat di folder `migrations/models`.
4. Terapkan perubahan ke database:
   - `aerich upgrade`

### Catatan penting

- Selalu review isi file migration sebelum menjalankan `upgrade`.
- Gunakan nama migration yang jelas, misalnya:
  - `add_users_table`
  - `alter_questions_add_explanation`
- Jika perubahan schema cukup kompleks, test dulu di database development.
- Commit perubahan model dan file migration bersamaan agar sinkron.
