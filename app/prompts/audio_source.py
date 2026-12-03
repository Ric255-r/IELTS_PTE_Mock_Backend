def build_generated_listening_script_prompt(
  topic: str | None,
  difficulty: str | None,
  accent: str | None,
  target_words: int,
) -> str:
  topic_line = topic or "campus services, public facilities, academic seminar, and university lecture"
  accent_line = accent or "natural international English"
  difficulty_line = difficulty or "MEDIUM"
  words_per_part = max(220, min(320, target_words // 4))
  return f"""
Create an original four-part academic listening-test audio script for an IELTS Academic mock test.
Topic theme: {topic_line}
Difficulty: {difficulty_line}
Accent style: {accent_line}
Target length: approximately {words_per_part} words per part ({words_per_part * 4} words total).

Return ONLY valid JSON with this exact top-level shape:
{{
  "title": "...",
  "topic": "...",
  "parts": [
    {{
      "part_number": 1,
      "title": "Part 1 - Everyday/Social Inquiry",
      "context": "Brief setting description for Part 1.",
      "transcript": "Spoken script for Part 1 only (around {words_per_part} words, minimum 150 words)."
    }},
    {{
      "part_number": 2,
      "title": "Part 2 - Public/Campus Information Talk",
      "context": "Brief setting description for Part 2.",
      "transcript": "Spoken script for Part 2 only (around {words_per_part} words, minimum 150 words)."
    }},
    {{
      "part_number": 3,
      "title": "Part 3 - Academic Discussion",
      "context": "Brief setting description for Part 3.",
      "transcript": "Spoken script for Part 3 only (around {words_per_part} words, minimum 150 words)."
    }},
    {{
      "part_number": 4,
      "title": "Part 4 - University Lecture",
      "context": "Brief setting description for Part 4.",
      "transcript": "Spoken script for Part 4 only (around {words_per_part} words, minimum 150 words)."
    }}
  ],
  "accent": "{accent_line}",
  "cefr_level": "B2",
  "ielts_band": 6.5,
  "language": "en",
  "speaker_notes": "..."
}}

Rules:
- Provide all 4 parts (part_number 1, 2, 3, and 4) in the `parts` array.
- Each part MUST contain 180 to 360 words of natural spoken English and rich factual details (names, dates, prices, locations, comparisons, causes, and distractors) sufficient to support 10 distinct listening questions for that part alone.
- Write each part so it sounds natural when read aloud by Text-To-Speech: DO NOT write stage labels like "Speaker 1:" or "Student:". Use spoken transitions instead (e.g., "Hi, I'm calling to ask about...", "That's a great question, Alex...").
- Do not include questions or answer keys inside the transcript.
""".strip()
