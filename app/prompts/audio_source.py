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
Target length: approximately {words_per_part} spoken words per part ({words_per_part * 4} words total).

Return ONLY valid JSON with this exact top-level shape:
{{
  "title": "...",
  "topic": "...",
  "parts": [
    {{
      "part_number": 1,
      "title": "Part 1 - Everyday/Social Inquiry",
      "context": "Brief setting description for Part 1.",
      "speakers": [
        {{"name": "Sarah", "gender": "female", "accent": "british"}},
        {{"name": "David", "gender": "male", "accent": "american"}}
      ],
      "turns": [
        {{"speaker": "Sarah", "text": "Spoken dialogue line without speaker prefix..."}},
        {{"speaker": "David", "text": "Spoken reply line without speaker prefix..."}}
      ]
    }},
    {{
      "part_number": 2,
      "title": "Part 2 - Public/Campus Information Talk",
      "context": "Brief setting description for Part 2.",
      "speakers": [
        {{"name": "Emma", "gender": "female", "accent": "australian"}}
      ],
      "turns": [
        {{"speaker": "Emma", "text": "Monologue section..."}}
      ]
    }},
    {{
      "part_number": 3,
      "title": "Part 3 - Academic Discussion",
      "context": "Brief setting description for Part 3.",
      "speakers": [
        {{"name": "Dr. Evans", "gender": "male", "accent": "british"}},
        {{"name": "Maya", "gender": "female", "accent": "american"}},
        {{"name": "Liam", "gender": "male", "accent": "australian"}}
      ],
      "turns": [
        {{"speaker": "Dr. Evans", "text": "..."}},
        {{"speaker": "Maya", "text": "..."}},
        {{"speaker": "Liam", "text": "..."}}
      ]
    }},
    {{
      "part_number": 4,
      "title": "Part 4 - University Lecture",
      "context": "Brief setting description for Part 4.",
      "speakers": [
        {{"name": "Prof. Carter", "gender": "male", "accent": "canadian"}}
      ],
      "turns": [
        {{"speaker": "Prof. Carter", "text": "Academic lecture monologue..."}}
      ]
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
- Part 1 MUST be a 2-speaker dialogue with contrasting genders (1 female, 1 male) and 8-14 natural turns.
- Part 2 MUST be a 1-speaker monologue (1-3 turns).
- Part 3 MUST be an academic discussion with 2-3 speakers (mixing genders and accents, e.g. tutor + 2 students) and 10-16 natural turns.
- Part 4 MUST be a 1-speaker university lecture (1-3 turns) using a different speaker profile from Part 2.
- The combined words across `turns[*].text` in each part MUST be 180 to 360 words of natural spoken English with rich factual details (names, dates, prices, locations, comparisons, causes, and distractors) sufficient to support 10 distinct listening questions for that part.
- Each `turn.text` MUST contain ONLY spoken words: DO NOT repeat the speaker's name prefix (no "Sarah:") and DO NOT include stage directions like "(laughs)" or "[pause]".
- Do not include questions or answer keys inside `turns`.
""".strip()
