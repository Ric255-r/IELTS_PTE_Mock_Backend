import json
import unittest
from unittest.mock import AsyncMock, patch

import aiosqlite
from tortoise import Tortoise

# Compatibility shim for Tortoise ORM sqlite backend on aiosqlite >= 0.22
if not hasattr(aiosqlite.Connection, "start"):
  aiosqlite.Connection.start = lambda self: self._thread.start()  # type: ignore[attr-defined]

from app.models import TestQuestions, TestSections
from app.schemas.ai.audio_source import GeneratedListeningScript
from app.schemas.ai.mock_test_generation import AIQuestion, QuestionType
from app.schemas.ai.pte_generation import PTEQuestionPayload, PTEQuestionType
from app.schemas.ai.visual import VisualSpec
from app.services.ai.providers import AIProvider
from app.services.ai.retry import RetryService
from app.services.ai.service import AIService
from app.services.audio.providers import GeneratedTTSAudioProvider
from app.services.mock_tests.service import MockTestService
from app.services.visuals import VisualRenderService


def _words(prefix: str, count: int) -> str:
  base = (
    f"{prefix} university researchers analyzed solar wind turbine efficiency "
    "across coastal cities during summer and winter seasons with measurable outcomes."
  ).split()
  out = [base[i % len(base)] for i in range(count)]
  return " ".join(out)


class ScriptedAIProvider(AIProvider):
  def __init__(self, router_fn):
    self.router_fn = router_fn
    self.calls: list[str] = []

  async def generate_text(
    self,
    prompt: str,
    *,
    system_prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 8192,
  ) -> str:
    self.calls.append(prompt)
    payload = self.router_fn(prompt)
    return json.dumps(payload)


class TestPhase2SchemasAndVisuals(unittest.TestCase):
  def test_target_words_never_hits_1800_ceiling_and_structured_parts_validate(self):
    dummy_service = AIService(ScriptedAIProvider(lambda _p: {}))
    provider = GeneratedTTSAudioProvider(dummy_service)
    # Previously duration_seconds=1200 returned 1800 right at the failure boundary!
    self.assertLessEqual(provider._target_words(1200), 1300)
    self.assertGreaterEqual(provider._target_words(1200), 900)

    script = GeneratedListeningScript.model_validate(
      {
        "title": "Campus Sustainability Audio",
        "topic": "Sustainability",
        "parts": [
          {
            "part_number": idx,
            "title": f"Part {idx}",
            "context": f"Context {idx}",
            "transcript": _words(f"Part{idx}", 160),
          }
          for idx in range(1, 5)
        ],
      }
    )
    self.assertEqual([p.part_number for p in script.parts], [1, 2, 3, 4])
    self.assertIn("Part 1", script.transcript)

  def test_ielts_question_choice_normalization_and_malformed_optional_visual_drop(self):
    tfng = AIQuestion(
      question_type=QuestionType.TRUE_FALSE_NOT_GIVEN,
      question_text="Solar power reduces urban emissions.",
      correct_answer="ng",
      visual_spec={"type": "unknown_broken_chart"},
    )
    self.assertEqual(tfng.choices, ["TRUE", "FALSE", "NOT GIVEN"])
    self.assertEqual(tfng.correct_answer, "NOT GIVEN")
    self.assertIsNone(tfng.visual_spec)

    mcq = AIQuestion(
      question_type=QuestionType.MCQ,
      question_text="Which source grew fastest?",
      choices=["A. Solar", "B. Coal", "C. Oil", "D. Gas"],
      correct_answer="A",
    )
    self.assertEqual(mcq.correct_answer, "A. Solar")

  def test_pte_dictation_and_repeat_sentence_sync_and_hide_transcript_from_prompt(self):
    wfd = PTEQuestionPayload(
      question_type=PTEQuestionType.WRITE_FROM_DICTATION,
      question_text="Students must submit their assignments before Friday afternoon.",
      response_mode="text",
      correct_answer="Students must submit their assignments before Friday afternoon.",
    )
    self.assertEqual(
      wfd.audio_script,
      "Students must submit their assignments before Friday afternoon.",
    )
    self.assertNotIn("friday afternoon", wfd.question_text.lower())

    rs = PTEQuestionPayload(
      question_type=PTEQuestionType.REPEAT_SENTENCE,
      question_text="The university library will extend its opening hours during examinations.",
      response_mode="audio",
      response_seconds=15,
    )
    self.assertIn("extend its opening hours", rs.audio_script.lower())
    self.assertNotIn("extend its opening hours", rs.question_text.lower())

  def test_visual_spec_hoisting_and_rendering(self):
    # Table with nested data.headers/rows and numeric cells
    raw_table = {
      "type": "table",
      "title": "Energy Share",
      "data": {
        "headers": ["Source", "2020", "2025"],
        "rows": [["Solar", 12, 28], ["Wind", 15, 31]],
      },
    }
    validated = VisualSpec.model_validate(raw_table)
    self.assertEqual(validated.headers, ["Source", "2020", "2025"])

    renderer = VisualRenderService()
    url = renderer.render_to_url(raw_table)
    self.assertIsNotNone(url)
    self.assertTrue(url.startswith("/storage/mock_visuals/visual_"))


def _build_mock_pte_ai_router():
  def _router(prompt: str) -> dict:
    if "ONLY the `SPEAKING_WRITING` section" in prompt:
      return {
        "section_type": "SPEAKING_WRITING",
        "section_title": "Speaking & Writing",
        "instructions": "Complete all speaking and writing tasks.",
        "duration_minutes": 54,
        "questions": [
          {
            "question_type": "READ_ALOUD",
            "question_text": "Read aloud: Renewable energy adoption has accelerated globally over the past decade.",
            "response_mode": "audio",
            "model_answer": "Renewable energy adoption has accelerated globally over the past decade.",
            "preparation_seconds": 35,
            "response_seconds": 40,
          },
          {
            "question_type": "READ_ALOUD",
            "question_text": "Read aloud: Academic libraries provide digital archives for postgraduate research.",
            "response_mode": "audio",
            "model_answer": "Academic libraries provide digital archives for postgraduate research.",
            "preparation_seconds": 35,
            "response_seconds": 40,
          },
          {
            "question_type": "REPEAT_SENTENCE",
            "question_text": "Listen to the recording and repeat the sentence.",
            "response_mode": "audio",
            "audio_script": "All laboratory safety procedures must be followed by undergraduate researchers.",
            "preparation_seconds": 3,
            "response_seconds": 15,
          },
          {
            "question_type": "REPEAT_SENTENCE",
            "question_text": "Listen to the recording and repeat the sentence.",
            "response_mode": "audio",
            "audio_script": "The seminar on climate policy has been moved to lecture hall three.",
            "preparation_seconds": 3,
            "response_seconds": 15,
          },
          {
            "question_type": "DESCRIBE_IMAGE",
            "question_text": "Look at the chart below and describe it in detail.",
            "response_mode": "audio",
            "visual_spec": {
              "type": "bar_chart",
              "title": "Solar Output",
              "data": {
                "categories": ["2021", "2022", "2023"],
                "unit": "GW",
                "series": [{"name": "Output", "values": [20, 35, 50]}],
              },
            },
            "model_answer": "Solar output rose steadily from 20 GW to 50 GW.",
            "preparation_seconds": 25,
            "response_seconds": 40,
          },
          {
            "question_type": "SUMMARIZE_WRITTEN_TEXT",
            "question_text": "Summarize the following passage about urban transit in one sentence.",
            "response_mode": "essay",
            "model_answer": "Expanding electric public transit significantly reduces urban congestion and carbon emissions.",
            "word_limit": 75,
          },
          {
            "question_type": "WRITE_ESSAY",
            "question_text": "Should universities make attendance at lectures optional? Discuss.",
            "response_mode": "essay",
            "model_answer": _words("EssayModel", 120),
            "word_limit": 250,
          },
        ],
      }

    if "ONLY the `READING` section" in prompt:
      return {
        "section_type": "READING",
        "section_title": "Reading",
        "instructions": "Answer all reading items.",
        "duration_minutes": 32,
        "questions": [
          {
            "question_type": "MCQ_SINGLE",
            "question_text": "Passage on marine biology: Coral reefs support biodiversity. What do reefs support?",
            "response_mode": "single_choice",
            "choices": ["A. Biodiversity", "B. Desertification", "C. Glaciers", "D. Mining"],
            "correct_answer": "A. Biodiversity",
          },
          {
            "question_type": "MCQ_MULTIPLE",
            "question_text": "Passage on batteries: Lithium and sodium are studied for grid storage. Which two elements are mentioned?",
            "response_mode": "multiple_choice",
            "choices": ["Lithium", "Sodium", "Mercury", "Lead"],
            "correct_answer": ["Lithium", "Sodium"],
          },
          {
            "question_type": "REORDER_PARAGRAPH",
            "question_text": "Restore the original order of the paragraph sentences below.",
            "response_mode": "reorder",
            "reorder_items": ["Sentence C.", "Sentence A.", "Sentence B."],
            "correct_order": ["Sentence A.", "Sentence B.", "Sentence C."],
          },
          {
            "question_type": "READING_FILL_BLANKS",
            "question_text": "fill blanks 1: Solar (1) ____ and wind (2) ____ are clean.",
            "response_mode": "text",
            "correct_answer": ["panels", "turbines"],
          },
          {
            "question_type": "READING_FILL_BLANKS",
            "question_text": "fill blanks 2: Digital (1) ____ improve clinical (2) ____.",
            "response_mode": "text",
            "correct_answer": ["records", "outcomes"],
          },
          {
            "question_type": "READING_WRITING_FILL_BLANKS",
            "question_text": "Researchers must ____ their methodology clearly.",
            "response_mode": "single_choice",
            "choices": ["justify", "ignore", "erase", "hide"],
            "correct_answer": "justify",
          },
        ],
      }

    return {
      "section_type": "LISTENING",
      "section_title": "Listening",
      "instructions": "Listen and answer each item.",
      "duration_minutes": 45,
      "questions": [
        {
          "question_type": "SUMMARIZE_SPOKEN_TEXT",
          "question_text": "Summarize the lecture in 50-70 words.",
          "response_mode": "essay",
          "audio_script": _words("SpokenLecture", 70),
          "model_answer": _words("SummaryModel", 55),
          "word_limit": 70,
        },
        {
          "question_type": "LISTENING_MCQ_MULTIPLE",
          "question_text": "Which two factors influenced urban growth?",
          "response_mode": "multiple_choice",
          "audio_script": "Urban growth was driven primarily by railway expansion and port trade.",
          "choices": ["Railway expansion", "Port trade", "Space travel", "Volcanoes"],
          "correct_answer": ["Railway expansion", "Port trade"],
        },
        {
          "question_type": "LISTENING_FILL_BLANKS",
          "question_text": "Coastal cities rely on (1) ____ barriers and modern (2) ____.",
          "response_mode": "text",
          "audio_script": "Coastal cities rely on natural barriers and modern drainage.",
          "correct_answer": ["natural", "drainage"],
        },
        {
          "question_type": "HIGHLIGHT_CORRECT_SUMMARY",
          "question_text": "Select the summary that best matches the recording.",
          "response_mode": "single_choice",
          "audio_script": "The speaker explains how reforestation stabilizes hillside soil and prevents flooding.",
          "choices": [
            "Reforestation stabilizes soil and reduces flood risk.",
            "Deforestation increases agricultural exports.",
            "Urban highways reduce travel times.",
            "Ocean currents warm polar ice.",
          ],
          "correct_answer": "Reforestation stabilizes soil and reduces flood risk.",
        },
        {
          "question_type": "LISTENING_MCQ_SINGLE",
          "question_text": "When will the museum exhibition open?",
          "response_mode": "single_choice",
          "audio_script": "The museum exhibition will open to visitors next Tuesday morning.",
          "choices": ["Monday", "Tuesday", "Thursday", "Sunday"],
          "correct_answer": "Tuesday",
        },
        {
          "question_type": "SELECT_MISSING_WORD",
          "question_text": "Select the missing final word.",
          "response_mode": "single_choice",
          "audio_script": "To confirm their hypothesis, the scientists repeated the",
          "choices": ["experiment", "vacation", "concert", "painting"],
          "correct_answer": "experiment",
        },
        {
          "question_type": "WRITE_FROM_DICTATION",
          "question_text": "Listen to the recording and type the sentence.",
          "response_mode": "text",
          "audio_script": "Graduate students should register for research workshops before next Wednesday.",
          "correct_answer": "Graduate students should register for research workshops before next Wednesday.",
        },
      ],
    }

  return _router


def _build_mock_ielts_ai_router():
  def _router(prompt: str) -> dict:
    if "four-part academic listening-test audio script" in prompt:
      return {
        "title": "IELTS Campus & Science Audio",
        "topic": "Academic Skills",
        "parts": [
          {
            "part_number": p,
            "title": f"Part {p} Audio",
            "context": f"Part {p} Context",
            "transcript": _words(f"AudioPart{p}", 180),
          }
          for p in range(1, 5)
        ],
      }

    if "questions for a IELTS Academic Listening mock test" in prompt:
      for p in range(1, 5):
        if f"Generate Part {p}" in prompt:
          start_q = (p - 1) * 10 + 1
          questions = []
          for idx in range(10):
            q_num = start_q + idx
            if idx % 2 == 0:
              questions.append(
                {
                  "question_type": "MCQ",
                  "question_text": f"Listening Q{q_num}: What did researchers analyze in Part {p}?",
                  "choices": ["A. Solar", "B. Coal", "C. Gas", "D. Nuclear"],
                  "correct_answer": "A. Solar",
                  "metadata": {"question_number": q_num},
                }
              )
            else:
              questions.append(
                {
                  "question_type": "SHORT_ANSWER",
                  "question_text": f"Listening Q{q_num}: Which season was studied besides winter?",
                  "choices": None,
                  "correct_answer": "summer",
                  "metadata": {"question_number": q_num},
                }
              )
          return {
            "instructions": f"Listen to Part {p}.",
            "part": {
              "part_number": p,
              "title": f"Part {p} Audio",
              "context": f"Part {p} Context",
              "questions": questions,
            },
          }

    if "Academic Reading mock test" in prompt:
      for p_num, count, start_q in ((1, 13, 1), (2, 13, 14), (3, 14, 27)):
        if f"Generate Passage {p_num}" in prompt:
          questions = []
          for idx in range(count):
            q_num = start_q + idx
            mod = idx % 3
            if mod == 0:
              questions.append(
                {
                  "question_type": "MCQ",
                  "question_text": f"Reading Q{q_num}: What factor is highlighted?",
                  "choices": ["A. Efficiency", "B. Noise", "C. Cost", "D. Weight"],
                  "correct_answer": "A. Efficiency",
                  "metadata": {"question_number": q_num},
                }
              )
            elif mod == 1:
              questions.append(
                {
                  "question_type": "TRUE_FALSE_NOT_GIVEN",
                  "question_text": f"Reading Q{q_num}: Coastal cities were studied.",
                  "choices": ["TRUE", "FALSE", "NOT GIVEN"],
                  "correct_answer": "TRUE",
                  "metadata": {"question_number": q_num},
                }
              )
            else:
              questions.append(
                {
                  "question_type": "SENTENCE_COMPLETION",
                  "question_text": f"Reading Q{q_num}: Researchers measured turbine ____.",
                  "choices": None,
                  "correct_answer": "efficiency",
                  "metadata": {"question_number": q_num},
                }
              )
          return {
            "instructions": f"Read Passage {p_num}.",
            "passage": {
              "passage_number": p_num,
              "title": f"Passage {p_num} Renewable Systems",
              "topic": "Energy",
              "passage_text": _words(f"ReadingPassage{p_num}", 650),
              "questions": questions,
            },
          }

    if "Generate the Writing section" in prompt:
      return {
        "section_title": "Academic Writing",
        "instructions": "Complete Task 1 and Task 2.",
        "tasks": [
          {
            "task_number": 1,
            "task_type": "Bar Chart",
            "prompt_text": "The bar chart shows renewable share in three countries.",
            "visual_description": "Country A rose from 20% to 45%.",
            "visual_spec": {
              "type": "bar_chart",
              "title": "Renewable Share",
              "data": {
                "categories": ["2015", "2025"],
                "unit": "%",
                "series": [{"name": "Country A", "values": [20, 45]}],
              },
            },
            "model_answer": _words("Task1Model", 160),
            "word_limit": 150,
          },
          {
            "task_number": 2,
            "task_type": "Essay",
            "prompt_text": "Discuss the advantages and disadvantages of remote university lectures.",
            "visual_description": None,
            "visual_spec": None,
            "model_answer": _words("Task2Model", 260),
            "word_limit": 250,
          },
        ],
      }

    return {
      "section_title": "Academic Speaking",
      "instructions": "Answer all three speaking parts.",
      "prompts": [
        {
          "part_number": 1,
          "prompt_type": "Interview",
          "prompt_text": "Tell me about your hometown and daily routine.",
          "follow_up_questions": ["Do you prefer mornings or evenings?"],
          "preparation_seconds": None,
          "speaking_seconds": 30,
        },
        {
          "part_number": 2,
          "prompt_type": "Cue Card",
          "prompt_text": "Describe a book that influenced your thinking.",
          "follow_up_questions": ["Would you recommend it to others?"],
          "preparation_seconds": 60,
          "speaking_seconds": 120,
        },
        {
          "part_number": 3,
          "prompt_type": "Discussion",
          "prompt_text": "How have digital media changed reading habits in society?",
          "follow_up_questions": ["Will printed books disappear?"],
          "preparation_seconds": None,
          "speaking_seconds": 60,
        },
      ],
    }

  return _router


class TestPhase2ModularGenerationEndToEnd(unittest.IsolatedAsyncioTestCase):
  async def asyncSetUp(self):
    await Tortoise.init(
      db_url="sqlite://:memory:",
      modules={
        "models": [
          "app.models.audit_log",
          "app.models.user",
          "app.models.app_settings",
          "app.models.mock_tests",
          "app.models.test_sections",
          "app.models.test_questions",
          "app.models.mock_test_attempts",
          "app.models.mock_test_generation_jobs",
          "app.models.section_attempts",
          "app.models.user_answers",
          "app.models.audio_sources",
          "app.models.reading_passages",
          "app.models.writing_tasks",
          "app.models.speaking_prompts",
        ]
      },
    )
    await Tortoise.generate_schemas()

  async def asyncTearDown(self):
    await Tortoise.close_connections()

  async def test_pte_modular_generation_reaches_ready_with_per_item_audio_and_visual(self):
    ai_service = AIService(
      ScriptedAIProvider(_build_mock_pte_ai_router()),
      RetryService(max_attempts=1, base_delay_seconds=0.01),
    )
    service = MockTestService(ai_service=ai_service)

    with patch(
      "app.services.mock_tests.generators._synthesize_tts_mp3",
      new=AsyncMock(return_value="/storage/listening_generated/mock_pte_item.mp3"),
    ):
      result = await service.generate_mock_test(test_type="PTE", difficulty="MEDIUM")

    self.assertEqual(result.quality_errors, [])
    self.assertEqual(result.failed_sections, {})
    self.assertEqual(result.mock_test.generation_status, "READY")
    self.assertTrue(result.mock_test.is_active)
    self.assertEqual(result.mock_test.total_duration_minutes, 131)
    self.assertEqual(result.generated_sections, ["SPEAKING_WRITING", "READING", "LISTENING"])

    # Verify REPEAT_SENTENCE has audio_source & media_url!
    repeat_q = await TestQuestions.filter(question_type="REPEAT_SENTENCE").prefetch_related("audio_source").first()
    self.assertIsNotNone(repeat_q)
    self.assertIsNotNone(repeat_q.audio_source_id)
    self.assertEqual(repeat_q.media_url, "/storage/listening_generated/mock_pte_item.mp3")

    # Verify WRITE_FROM_DICTATION transcript matches sample_answer 100%!
    wfd_q = await TestQuestions.filter(question_type="WRITE_FROM_DICTATION").prefetch_related("audio_source").first()
    self.assertEqual(wfd_q.sample_answer, wfd_q.audio_source.transcript)

    # Verify DESCRIBE_IMAGE has rendered visual_image_url!
    di_q = await TestQuestions.filter(question_type="DESCRIBE_IMAGE").first()
    self.assertTrue(str(di_q.options.get("visual_image_url", "")).startswith("/storage/mock_visuals/"))

  async def test_ielts_modular_generation_reaches_ready_with_165_mins_and_40_questions(self):
    ai_service = AIService(
      ScriptedAIProvider(_build_mock_ielts_ai_router()),
      RetryService(max_attempts=1, base_delay_seconds=0.01),
    )
    service = MockTestService(ai_service=ai_service)

    with patch(
      "app.services.mock_tests.generators._synthesize_tts_mp3",
      new=AsyncMock(return_value="/storage/listening_generated/mock_ielts_part.mp3"),
    ):
      result = await service.generate_mock_test(test_type="IELTS", difficulty="MEDIUM")

    self.assertEqual(result.quality_errors, [])
    self.assertEqual(result.failed_sections, {})
    self.assertEqual(result.mock_test.generation_status, "READY")
    self.assertTrue(result.mock_test.is_active)
    self.assertEqual(result.mock_test.total_duration_minutes, 165)

    sections = await TestSections.filter(mock_test_id=result.mock_test.id).order_by("order_number")
    self.assertEqual([s.section_type for s in sections], ["LISTENING", "READING", "WRITING", "SPEAKING"])

    listen_count = await TestQuestions.filter(section__mock_test_id=result.mock_test.id, section__section_type="LISTENING").count()
    read_count = await TestQuestions.filter(section__mock_test_id=result.mock_test.id, section__section_type="READING").count()
    self.assertEqual(listen_count, 40)
    self.assertEqual(read_count, 40)

  async def test_pte_single_section_failure_preserves_other_sections_as_partial_failed(self):
    base_router = _build_mock_pte_ai_router()

    def _failing_listening_router(prompt: str) -> dict:
      if "ONLY the `LISTENING` section" in prompt:
        raise RuntimeError("Simulated DeepSeek timeout on Listening")
      return base_router(prompt)

    ai_service = AIService(
      ScriptedAIProvider(_failing_listening_router),
      RetryService(max_attempts=1, base_delay_seconds=0.01),
    )
    service = MockTestService(ai_service=ai_service)

    with patch(
      "app.services.mock_tests.generators._synthesize_tts_mp3",
      new=AsyncMock(return_value="/storage/listening_generated/mock_pte_item.mp3"),
    ):
      result = await service.generate_mock_test(test_type="PTE", difficulty="MEDIUM")

    self.assertEqual(result.mock_test.generation_status, "PARTIAL_FAILED")
    self.assertFalse(result.mock_test.is_active)
    self.assertEqual(result.generated_sections, ["SPEAKING_WRITING", "READING"])
    self.assertIn("LISTENING", result.failed_sections)

    # Previously saved SPEAKING_WRITING and READING questions remain intact!
    saved_sw = await TestQuestions.filter(
      section__mock_test_id=result.mock_test.id, section__section_type="SPEAKING_WRITING"
    ).count()
    saved_read = await TestQuestions.filter(
      section__mock_test_id=result.mock_test.id, section__section_type="READING"
    ).count()
    self.assertEqual(saved_sw, 7)
    self.assertEqual(saved_read, 6)


if __name__ == "__main__":
  unittest.main()
