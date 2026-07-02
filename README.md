# IELTS & PTE AI Mock Test - Backend (FastAPI) 🐍

Backend FastAPI ini dirancang untuk melayani platform simulasi (mock test) **IELTS dan PTE** secara asinkron. Backend ini menangani transkripsi suara (Speech-to-Text) otomatis, mengoreksi esai menulis (Writing) dan rekaman audio berbicara (Speaking) menggunakan **DeepSeek API**, serta menghitung skor komprehensif.

Project ini merupakan hasil duplikasi dan pengembangan dari basis kode **backend_fastapi_study_app**, di mana modul RAG (Retrieval-Augmented Generation) dinonaktifkan/tidak digunakan, dan digantikan oleh endpoint penilaian ujian terintegrasi AI.

---

## Fitur Utama Backend ⚙️

1.  **Speech-to-Text (STT) Perantara**:
    *   Menerima berkas audio WAV pengerjaan speaking dari pengguna.
    *   Melakukan transkripsi suara ke teks menggunakan library Python `SpeechRecognition` secara gratis (Google Web Speech API).
2.  **Evaluasi AI & Rubrik Dinamis (`ai_evaluation_controller.py`)**:
    *   **Sesi Writing**: Menilai esai esai berdasarkan kriteria IELTS (Task Response, Coherence, Lexical, Grammar) atau kriteria PTE (Content, Form, Grammar, Vocabulary, Spelling, Written Discourse) melalui **DeepSeek API**.
    *   **Sesi Speaking**: Mengirim transkrip audio ke DeepSeek untuk dianalisis kelancaran, tata bahasa, dan kosa katanya.
3.  **Kalkulator Skor Dinamis**:
    *   Menggabungkan penilaian otomatis Reading/Listening dengan hasil evaluasi AI untuk Writing/Speaking.
    *   Menghasilkan skor skala band **0.0 - 9.0 (IELTS)** atau skala skor **10 - 90 (PTE)** secara dinamis.
4.  **Static Serving**:
    *   Menggunakan static mount `/storage` di FastAPI untuk menyajikan rekaman audio speaking agar dapat didengarkan kembali di frontend.

---

## Daftar File / Folder yang Tidak Terpakai (Unused Files) 🗑️

Karena aplikasi ini dikhususkan untuk simulasi IELTS/PTE Mock Test, file/folder peninggalan modul RAG (Retrieval-Augmented Generation) dan pemrosesan ringkasan PDF tidak lagi digunakan:

### 1. Database Models (`app/models/`)
*   `study_materials.py`, `material_pages.py`, `material_chunks.py`, `material_chunk_embeddings.py` (Model unggah dan chunking PDF/buku).
*   `material_summaries.py`, `material_feedbacks.py`, `user_material_progress.py` (Model ringkasan dan progres baca materi).
*   `ai_processing_jobs.py` (Pekerjaan latar belakang summarization/RAG).
*   `ai_chat_sessions.py`, `ai_chat_messages.py`, `ai_chat_message_sources.py` (Log chat RAG dokumen).
*   `ai_practice_chat_sessions.py`, `ai_practice_chat_messages.py`, `ai_practice_chat_sources.py` (Log chat RAG latihan soal).

### 2. Controllers (`app/controllers/`)
*   `study_materials_controller.py`, `material_summaries_controller.py` (Logika memotong teks PDF dan merangkum).
*   `ai_chat_messages_controller.py`, `ai_chat_sessions_controller.py` (Logika chatbot RAG).
*   `ai_chat_practice_messages_controller.py`, `ai_chat_practice_sessions_controller.py` (Logika chatbot pendamping soal).
*   `ai_processing_jobs_controller.py`, `practice_pdf_controller.py` (Helper eksport PDF ringkasan dan progres).

### 3. Routers (`app/routers/`)
*   `study_materials_router.py`, `material_summaries_router.py` (Endpoint unduh/unggah PDF).
*   `ai_chat_sessions_router.py`, `ai_chat_messages_router.py`, `ai_chat_message_sources_router.py` (Endpoint chat dokumen).
*   `ai_processing_jobs_router.py` (Endpoint monitoring progres job).

---

## Cara Menjalankan Project 🚀

1.  Buat virtual environment dan install requirements:
    ```bash
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    ```
2.  Konfigurasi `.env` (isi `DEEPSEEK_API_KEY`, database credentials).
3.  Jalankan migrasi database:
    ```bash
    .\.venv\Scripts\aerich upgrade
    ```
4.  Jalankan server:
    ```bash
    python -m uvicorn main:app --reload
    ```
