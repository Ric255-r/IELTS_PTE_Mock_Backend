# AGENTS.md - IELTS/PTE Mock Backend

## Project Overview

Backend ini adalah FastAPI service untuk platform AI Mock Test IELTS dan PTE Academic. Stack utama:

- Python + FastAPI
- Tortoise ORM
- MySQL
- Async/await
- DeepSeek API melalui AI abstraction layer
- edge-tts untuk generated listening audio
- Matplotlib/Pillow/SVG-style renderer untuk visual soal

Tujuan backend adalah menyediakan mock test yang bisa dikonsumsi Flutter frontend (source dir : E:\Documents\Univ Widya Dharma Pontianak\Skripsi\Project_Skripsi\IELTS_PTE_Mock_Frontend), dengan generation flow modular, validasi AI output, audio source otomatis, scoring AI/objective, dan attempt/result management.

## Project Status / Current Progress

Current backend status:

- IELTS mock test backend is MVP-ready and structurally close to a real IELTS Academic mock test.
- PTE mock test backend is now a real PTE-oriented MVP, with dedicated PTE sections and item types instead of reusing IELTS structure.
- Mock test generation is modular, validated, retryable through AI service retry, and section failures do not remove previously saved data.
- Background generation job model and progress API have been added, but this currently relies on FastAPI `BackgroundTasks`, not a durable queue.
- Attempt resume now returns a stable mock-test workspace payload for Flutter, including explicit question response modes, existing answers, grading status, and timer state.
- Timer persistence now exists at attempt level for compatibility and at section-attempt level for accurate per-section resume.
- Listening audio is generated automatically with edge-tts and linked through reusable `AudioSources`.
- IELTS Listening supports per-part generated audio. PTE Listening supports per-item generated audio.
- Visual generation uses AI-generated JSON specs rendered by backend, not direct AI image generation.
- Scoring supports IELTS objective band conversion, PTE objective score estimation, and AI grading for writing/speaking-style responses. AI grading now uses `AIService.generate_schema(...)` with Pydantic validation instead of direct provider calls.
- Result feedback now includes a smarter summary with weak sections, strong sections, objective gaps, and recommendations.
- Semantic quality validation exists, but is heuristic and not yet a full AI verifier.

Current backend risks/gaps:

- Speaking STT/scoring quality is still not production-grade.
- Generation jobs are not durable if the server process restarts mid-generation.
- Migration files exist but must be applied manually before runtime.
- PTE scoring is approximate and not official-grade partial-credit scoring.
- Exam anti-cheat/session locking is not fully implemented.
## What Has Been Implemented

### Modular AI Mock Test Generation

- `MockTestService` menjadi entry point generation.
- Mock test response contract distabilkan melalui `app/schemas/responses/mock_tests.py` untuk workspace attempt dan result section.
- IELTS generation dipisah menjadi generator per section:
  - `ListeningGenerator`
  - `ReadingGenerator`
  - `WritingGenerator`
  - `SpeakingGenerator`
- PTE generation memakai flow khusus melalui `PTEMockTestGenerator`.
- Section yang gagal tidak menghapus section lain yang sudah tersimpan.
- Package test divalidasi sebelum `generation_status` menjadi `READY`.

### AI Layer

- Business logic tidak langsung memanggil DeepSeek.
- AI request, termasuk generation dan grading Writing/Speaking, lewat `AIService`, provider abstraction, retry service, JSON parser, dan Pydantic schema validation.
- Prompt dipisah di folder `app/prompts`.

### IELTS Support

- IELTS Reading:
  - 3 passages.
  - 40 questions.
  - Passage disimpan di `ReadingPassages` agar tidak menduplikasi teks di setiap soal.
  - Mendukung MCQ, True/False/Not Given, matching, completion, short answer.
- IELTS Listening:
  - 4 parts.
  - 40 questions.
  - Audio generated via `GeneratedTTSAudioProvider` / edge-tts.
  - Audio segment per Listening part.
- IELTS Writing:
  - Task 1 dan Task 2.
  - Model answer disimpan terpisah.
  - Visual Task 1 optional, tidak wajib.
- IELTS Speaking:
  - Part 1, Part 2 Cue Card, Part 3.

### PTE Support

- PTE tidak lagi hanya memakai struktur IELTS.
- PTE section:
  - `SPEAKING_WRITING`
  - `READING`
  - `LISTENING`
- PTE item types mencakup:
  - Read Aloud
  - Repeat Sentence
  - Describe Image
  - Summarize Written Text
  - Write Essay
  - Re-order Paragraph
  - Fill in the Blanks
  - Summarize Spoken Text
  - Write From Dictation
  - MCQ single/multiple
- PTE Listening audio dibuat per item/group menggunakan edge-tts.

### AudioSource Architecture

- Reusable `AudioSources` model sudah tersedia.
- `AudioRecommendationService` memakai provider interface.
- Implementasi yang aktif: generated TTS audio provider.
- Tidak ada manual audio/admin flow.
- Disiapkan untuk future provider/crawler seperti YouTube, BBC, VOA, RSS, local library, Whisper transcription.

### Visual Generation

- AI menghasilkan `visual_spec` JSON, bukan gambar langsung.
- Backend render visual menjadi asset image melalui `VisualRenderService`.
- Supported visual types:
  - bar chart
  - line chart
  - pie chart
  - table
  - timeline
  - process diagram
  - town/floor/before-after map
  - simple infographic
- Reading dapat memiliki visual ringan dengan probabilitas terbatas.
- Writing Task 1 visual optional.

### Attempt, Resume, Timer, and Scoring

- User dapat start/resume attempt.
- Existing `IN_PROGRESS` attempt dilanjutkan, bukan selalu membuat attempt baru.
- Jawaban yang sudah tersimpan dikirim kembali ke frontend.
- Timer compatibility fields tersedia di `MockTestAttempts`:
  - `current_section_type`
  - `current_question_id`
  - `remaining_seconds`
  - `timer_started_at`
  - `last_activity_at`
- Timer utama untuk resume frontend tersedia per `SectionAttempts`:
  - `current_question_id`
  - `remaining_seconds`
  - `timer_started_at`
  - `last_activity_at`
- Endpoint sync timer mengupdate attempt dan section timer state.
- Reading/Listening IELTS memakai objective band conversion.
- PTE objective scoring memakai skala 10-90.
- Writing/Speaking dikoreksi AI dengan explicit `grading_status`: `PENDING`, `GRADING`, `GRADED`, `FAILED`; objective answers memakai `NOT_REQUIRED`.
- Mixed-section scoring untuk PTE didukung.
- Result feedback summary mencakup strength, weak section, objective gaps, dan rekomendasi belajar.

### Background Generation Job

- Generate test dipindahkan ke background job.
- Model job: `MockTestGenerationJobs`.
- Endpoint generate mengembalikan job id.
- Endpoint progress job tersedia untuk polling frontend.

### Database/Migrations Added

- `migrations/models/27_20260702172000_mock_test_modular_generation.py`
- `migrations/models/28_20260704000000_mock_test_readiness.py`
- `migrations/models/29_20260704010000_mock_test_jobs_and_timer.py`
- `migrations/models/30_20260706000000_mock_test_grading_status_and_section_timer.py`

Pastikan migration dijalankan sebelum runtime pada database baru/lokal.

## Working Rules

- Jangan menghapus perubahan user yang belum di-commit.
- Jangan melakukan `git reset --hard`, `git checkout --`, atau destructive command tanpa izin eksplisit.
- Pertahankan endpoint publik yang sudah dipakai Flutter kecuali benar-benar diperlukan.
- Business logic tidak boleh langsung memanggil DeepSeek API.
- Semua AI output harus divalidasi schema Pydantic sebelum disimpan, termasuk output grading Writing/Speaking.
- Jangan menyimpan raw AI output ke database tanpa normalisasi/validasi.
- Prompt harus tinggal di `app/prompts`, bukan di controller/service besar.
- Generator section harus bisa gagal secara independen.
- Gunakan typing dan async/await dengan benar.
- Jangan tambah admin/manual flow untuk audio; aplikasi ini user-only dan fully automated.
- Saat menambah file migration, jangan otomatis menjalankan migration kecuali diminta.

## Environment Notes

- OS dev utama: Windows / PowerShell.
- Backend workspace:
  `E:\Documents\Univ Widya Dharma Pontianak\Skripsi\Project_Skripsi\IELTS_PTE_Mock_Backend`
- Frontend sibling repo:
  `E:\Documents\Univ Widya Dharma Pontianak\Skripsi\Project_Skripsi\IELTS_PTE_Mock_Frontend`
- Python venv biasanya ada di `.venv`.
- Network/API bergantung pada konfigurasi DeepSeek dan edge-tts.
- MySQL wajib tersedia untuk runtime.

## Useful Commands

### Backend validation

```powershell
.\.venv\Scripts\python.exe -m py_compile app\controllers\mock_test_controller.py app\controllers\mock_test_generator_controller.py app\controllers\ai_evaluation_controller.py app\services\mock_tests\generators.py app\services\mock_tests\service.py app\schemas\responses\mock_tests.py app\schemas\ai\grading.py
```

```powershell
.\.venv\Scripts\python.exe -c "import app.models; import app.routers.mock_test_router; import app.services.mock_tests.service; print('backend-import-ok')"
```

### Git inspection

```powershell
git status --short
```

```powershell
git diff --cached --name-status
```

```powershell
git diff --check
```

### Search

```powershell
rg "MockTestService|PTEMockTestGenerator|AudioSources|generation_status|sync-timer" app migrations
```

## Public API Notes

Important routes:

- `POST /mock-tests/generate`
- `GET /mock-tests/generation-jobs/{job_id}`
- `GET /mock-tests`
- `GET /mock-tests/history`
- `POST /mock-tests/{id}/start`
- `GET /mock-tests/attempts/{attempt_id}`
- `POST /mock-tests/attempts/{attempt_id}/sync-timer` - mengembalikan `section_timer_state` dan menolak section yang bukan milik attempt.
- `POST /mock-tests/attempts/{attempt_id}/submit-answer`
- `POST /mock-tests/attempts/{attempt_id}/finish`
- `GET /mock-tests/attempts/{attempt_id}/results`

## Expected Direction

Target akhir proyek:

- IELTS mock test terasa seperti real IELTS Academic mock test.
- PTE mock test memakai item type khas PTE, bukan IELTS dengan label PTE.
- Generate soal/audio/visual full AI-assisted dan automated, tanpa admin/manual content management.
- AI provider bisa diganti di masa depan tanpa mengubah business logic.
- Flutter frontend dapat consume media URL, visual image, audio, attempt state, progress job, dan result feedback dengan stabil.
- Scoring tetap user-only: tidak ada role admin/lecturer untuk penilaian.

## Known Gaps / Future Work

- Speaking STT masih belum ideal dan sengaja dikesampingkan sementara.
- Background job saat ini memakai FastAPI BackgroundTasks, belum durable queue seperti Celery/RQ/Arq.
- Semantic quality validation masih heuristic, belum memakai verifier AI kedua.
- Timer persistence per section sudah ada, tetapi policy exam locking/anti-cheat belum lengkap.
- PTE scoring masih estimasi, belum official-grade partial credit/enabling skills penuh.

