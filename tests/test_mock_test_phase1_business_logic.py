from decimal import Decimal
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import aiosqlite
from fastapi import BackgroundTasks, HTTPException
from tortoise import Tortoise

# Compatibility shim for Tortoise ORM sqlite backend on aiosqlite >= 0.22
if not hasattr(aiosqlite.Connection, "start"):
  aiosqlite.Connection.start = lambda self: self._thread.start()  # type: ignore[attr-defined]

from app.controllers.ai_evaluation_controller import (
  calculate_overall_score,
  evaluate_writing_async,
)
from app.controllers.mock_test_controller import (
  finish_mock_test,
  get_mock_test_attempt,
  get_mock_test_results,
  get_mock_test_settings,
  start_mock_test,
  submit_question_answer,
  sync_mock_test_timer,
  update_mock_test_settings,
)
from app.models import (
  AudioSources,
  MockTestAttempts,
  MockTests,
  ReadingPassages,
  SectionAttempts,
  SpeakingPrompts,
  TestQuestions,
  TestSections,
  User,
  UserAnswers,
  WritingTasks,
)
from app.schemas.ai.grading import AIGradingResponse, GradingCriterionFeedback
from app.services.mock_tests.scoring import (
  compute_ielts_writing_score,
  evaluate_objective_answer,
  round_ielts_band,
)


def _fake_auth(user_id: int):
  return SimpleNamespace(subject={"id": user_id, "email": f"user{user_id}@example.com"})


def _fake_request():
  return SimpleNamespace(base_url="http://localhost:8000/")


class TestScoringPureLogic(unittest.TestCase):
  def test_ielts_round_half_up(self):
    # Python round() would wrongly turn 6.25 -> 6.0 and 8.25 -> 8.0 (banker's rounding)
    self.assertEqual(round_ielts_band(Decimal("6.25")), Decimal("6.5"))
    self.assertEqual(round_ielts_band(Decimal("8.25")), Decimal("8.5"))
    self.assertEqual(round_ielts_band(Decimal("6.75")), Decimal("7.0"))
    self.assertEqual(round_ielts_band(Decimal("6.125")), Decimal("6.0"))
    self.assertEqual(round_ielts_band(Decimal("9.8")), Decimal("9.0"))

  def test_ielts_writing_one_third_two_thirds_weighting(self):
    # Task 1 = 6.0 (weight 1), Task 2 = 7.5 (weight 2) -> (6 + 15) / 3 = 7.0
    score = compute_ielts_writing_score([(1, Decimal("6.0")), (2, Decimal("7.5"))])
    self.assertEqual(score, Decimal("7.0"))

  def test_objective_normalization_punctuation_hyphens_tfng_and_choice_prefix(self):
    # Trailing punctuation
    res_punct = evaluate_objective_answer(
      response_mode="text",
      options={"correct_answer": "Paris"},
      sample_answer="Paris",
      user_answer_text="  paris.  ",
    )
    self.assertTrue(res_punct.is_correct)
    self.assertEqual(res_punct.credit, Decimal("1"))

    # Hyphen equivalence
    res_hyphen = evaluate_objective_answer(
      response_mode="text",
      options={"correct_answer": "non-renewable"},
      sample_answer="non-renewable",
      user_answer_text="non renewable",
    )
    self.assertTrue(res_hyphen.is_correct)

    # TFNG alias
    res_tfng = evaluate_objective_answer(
      response_mode="single_choice",
      options={"choices": ["TRUE", "FALSE", "NOT GIVEN"], "correct_answer": "NOT GIVEN"},
      sample_answer=None,
      user_answer_text="ng",
    )
    self.assertTrue(res_tfng.is_correct)

    # MCQ prefix matching ("A", "Renewable energy", and "A. Renewable energy" all match)
    mcq_opts = {
      "choices": ["A. Renewable energy", "B. Fossil fuels", "C. Nuclear power", "D. Coal"],
      "correct_answer": "A. Renewable energy",
    }
    for candidate in ("A. Renewable energy", "Renewable energy", "A"):
      res = evaluate_objective_answer(
        response_mode="single_choice",
        options=mcq_opts,
        sample_answer=None,
        user_answer_text=candidate,
      )
      self.assertTrue(res.is_correct, f"Expected {candidate!r} to match")

  def test_multi_blank_does_not_accept_single_word_as_full_correct(self):
    opts = {"correct_answer": ["solar", "wind"]}
    partial = evaluate_objective_answer(
      response_mode="text",
      options=opts,
      sample_answer="solar | wind",
      user_answer_text="solar",
    )
    self.assertFalse(partial.is_correct)
    self.assertEqual(partial.credit, Decimal("0.5"))

    exact = evaluate_objective_answer(
      response_mode="text",
      options=opts,
      sample_answer="solar | wind",
      user_answer_text="solar | wind",
    )
    self.assertTrue(exact.is_correct)
    self.assertEqual(exact.credit, Decimal("1"))

  def test_pte_multiple_choice_and_reorder_partial_credit(self):
    mc_opts = {
      "choices": ["Opt A", "Opt B", "Opt C", "Opt D"],
      "correct_answer": ["Opt A", "Opt C"],
    }
    # 1 right, 0 wrong -> 0.5 credit
    res_half = evaluate_objective_answer(
      response_mode="multiple_choice",
      options=mc_opts,
      sample_answer=None,
      user_answer_text=json.dumps(["Opt A"]),
    )
    self.assertFalse(res_half.is_correct)
    self.assertEqual(res_half.credit, Decimal("0.5"))

    # 1 right, 1 wrong -> +1 -1 = 0 credit
    res_zero = evaluate_objective_answer(
      response_mode="multiple_choice",
      options=mc_opts,
      sample_answer=None,
      user_answer_text=json.dumps(["Opt A", "Opt B"]),
    )
    self.assertFalse(res_zero.is_correct)
    self.assertEqual(res_zero.credit, Decimal("0"))

    # Reorder: 4 items -> 3 adjacent pairs; ["S1", "S2", "S4", "S3"] matches ("s1","s2") = 1/3
    ro_opts = {
      "reorder_items": ["S3", "S1", "S4", "S2"],
      "correct_order": ["S1", "S2", "S3", "S4"],
    }
    res_ro = evaluate_objective_answer(
      response_mode="reorder",
      options=ro_opts,
      sample_answer=None,
      user_answer_text=json.dumps(["S1", "S2", "S4", "S3"]),
    )
    self.assertFalse(res_ro.is_correct)
    self.assertAlmostEqual(float(res_ro.credit), 1.0 / 3.0, places=5)

  def test_ai_grading_schema_clamps_hallucinated_scores_and_computes_from_breakdown(self):
    hallucinated_ielts = AIGradingResponse(
      overall_score=72.0,
      feedback="Bagus.",
      breakdown={
        "task_response": GradingCriterionFeedback(score=6.5, feedback="ok"),
        "coherence_cohesion": GradingCriterionFeedback(score=6.5, feedback="ok"),
        "lexical_resource": GradingCriterionFeedback(score=6.0, feedback="ok"),
        "grammatical_accuracy": GradingCriterionFeedback(score=6.0, feedback="ok"),
      },
    )
    # Average of (6.5, 6.5, 6.0, 6.0) = 6.25 -> IELTS ROUND_HALF_UP = 6.5
    self.assertEqual(hallucinated_ielts.resolved_overall_score("IELTS"), Decimal("6.5"))

    pte_writing = AIGradingResponse(
      overall_score=10.0,
      feedback="Cukup baik.",
      breakdown={
        "content": GradingCriterionFeedback(score=3.0, feedback="ok"),
        "form": GradingCriterionFeedback(score=2.0, feedback="ok"),
        "grammar": GradingCriterionFeedback(score=2.0, feedback="ok"),
        "vocabulary": GradingCriterionFeedback(score=2.0, feedback="ok"),
        "spelling": GradingCriterionFeedback(score=2.0, feedback="ok"),
        "written_discourse": GradingCriterionFeedback(score=2.0, feedback="ok"),
      },
    )
    # 13/13 -> 90
    self.assertEqual(pte_writing.resolved_overall_score("PTE"), Decimal("90"))


class TestMockTestEndToEndBusinessLifecycle(unittest.IsolatedAsyncioTestCase):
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

    self.user = await User.create(
      id=1,
      name="Ricardo",
      email="ricardo@example.com",
      is_active=True,
    )
    self.other_user = await User.create(
      id=2,
      name="Other",
      email="other@example.com",
      is_active=True,
    )

    # Ensure default strict_navigation = False
    await update_mock_test_settings(False, _fake_auth(self.user.id))

    # Build an IELTS Mock Test with Listening, Reading (with passage), and Writing (Task 1 & Task 2)
    self.ielts_test = await MockTests.create(
      title="IELTS Academic Test",
      owner_user=self.user,
      test_type="IELTS",
      total_duration_minutes=165,
      is_active=True,
      generation_status="READY",
    )
    self.sec_listening = await TestSections.create(
      mock_test=self.ielts_test,
      section_type="LISTENING",
      instructions="Listen carefully.",
      duration_minutes=30,
      order_number=1,
    )
    self.audio_src = await AudioSources.create(
      title="Part 1 Audio",
      source="TTS_GENERATED_SEGMENT",
      audio_url="/storage/listening_generated/part1.mp3",
      transcript="SECRET LISTENING TRANSCRIPT ABOUT LIBRARY MEMBERSHIP",
    )
    self.q_listen_1 = await TestQuestions.create(
      section=self.sec_listening,
      audio_source=self.audio_src,
      question_type="SHORT_ANSWER",
      question_text="Where is the conversation taking place?",
      media_url="/storage/listening_generated/part1.mp3",
      sample_answer="library",
      options={"correct_answer": "library", "response_mode": "text"},
      order_number=1,
    )
    self.q_listen_2 = await TestQuestions.create(
      section=self.sec_listening,
      audio_source=self.audio_src,
      question_type="MCQ",
      question_text="What fee is required?",
      media_url="/storage/listening_generated/part1.mp3",
      options={
        "choices": ["A. Free", "B. Ten dollars", "C. Twenty dollars", "D. Fifty dollars"],
        "correct_answer": "A. Free",
        "response_mode": "single_choice",
      },
      order_number=2,
    )

    self.sec_reading = await TestSections.create(
      mock_test=self.ielts_test,
      section_type="READING",
      instructions="Read passage.",
      duration_minutes=60,
      order_number=2,
    )
    self.passage = await ReadingPassages.create(
      mock_test=self.ielts_test,
      title="Urban Forestry",
      passage_text="Urban trees cool cities significantly during summer heatwaves.",
      passage_number=1,
      topic="Environment",
      word_count=9,
    )
    self.q_read_1 = await TestQuestions.create(
      section=self.sec_reading,
      reading_passage=self.passage,
      question_type="TRUE_FALSE_NOT_GIVEN",
      question_text="Urban trees reduce heat during summer.",
      sample_answer="TRUE",
      options={
        "choices": ["TRUE", "FALSE", "NOT GIVEN"],
        "correct_answer": "TRUE",
        "response_mode": "single_choice",
      },
      order_number=1,
    )

    self.sec_writing = await TestSections.create(
      mock_test=self.ielts_test,
      section_type="WRITING",
      instructions="Complete both tasks.",
      duration_minutes=60,
      order_number=3,
    )
    self.wt1 = await WritingTasks.create(
      mock_test=self.ielts_test,
      task_number=1,
      task_type="Bar Chart",
      prompt_text="Summarize the chart.",
      model_answer="SECRET MODEL ANSWER TASK 1",
      word_limit=150,
    )
    self.wt2 = await WritingTasks.create(
      mock_test=self.ielts_test,
      task_number=2,
      task_type="Essay",
      prompt_text="Discuss both views.",
      model_answer="SECRET MODEL ANSWER TASK 2",
      word_limit=250,
    )
    self.q_write_1 = await TestQuestions.create(
      section=self.sec_writing,
      writing_task=self.wt1,
      question_type="ESSAY",
      question_text="Summarize the chart.",
      sample_answer="SECRET MODEL ANSWER TASK 1",
      options={"task_type": "Bar Chart", "word_limit": 150, "response_mode": "essay"},
      order_number=1,
    )
    self.q_write_2 = await TestQuestions.create(
      section=self.sec_writing,
      writing_task=self.wt2,
      question_type="ESSAY",
      question_text="Discuss both views.",
      sample_answer="SECRET MODEL ANSWER TASK 2",
      options={"task_type": "Essay", "word_limit": 250, "response_mode": "essay"},
      order_number=2,
    )

  async def asyncTearDown(self):
    await Tortoise.close_connections()

  async def test_workspace_preserves_passage_text_and_strips_all_answer_keys(self):
    resp = await start_mock_test(self.ielts_test.id, _fake_auth(self.user.id), _fake_request())
    workspace = resp["data"]
    sections_by_type = {s["section_type"]: s for s in workspace["sections"]}

    # Reading passage_text MUST survive Pydantic validation!
    read_q = sections_by_type["READING"]["questions"][0]
    self.assertEqual(
      read_q["passage_text"],
      "Urban trees cool cities significantly during summer heatwaves.",
    )
    self.assertIsNone(read_q["sample_answer"])
    self.assertNotIn("correct_answer", read_q["options"])

    # Listening transcript & answer key MUST be hidden during active exam!
    listen_q = sections_by_type["LISTENING"]["questions"][0]
    self.assertIsNone(listen_q["sample_answer"])
    self.assertNotIn("correct_answer", listen_q["options"])
    self.assertNotIn("transcript", listen_q["audio_source"])
    self.assertTrue(listen_q["media_url"].startswith("http://localhost:8000/storage/"))

    # Writing model_answer MUST be hidden during active exam!
    write_q = sections_by_type["WRITING"]["questions"][0]
    self.assertIsNone(write_q["sample_answer"])
    self.assertNotIn("model_answer", write_q["writing_task"])

  async def test_writing_submission_never_prematurely_completes_in_progress_attempt(self):
    start_resp = await start_mock_test(self.ielts_test.id, _fake_auth(self.user.id), _fake_request())
    attempt_id = start_resp["data"]["attempt_id"]

    # Answer objective questions
    await submit_question_answer(
      attempt_id, self.q_listen_1.id, "Library.", None, _fake_auth(self.user.id), BackgroundTasks()
    )
    await submit_question_answer(
      attempt_id, self.q_listen_2.id, "A. Free", None, _fake_auth(self.user.id), BackgroundTasks()
    )
    await submit_question_answer(
      attempt_id, self.q_read_1.id, "TRUE", None, _fake_auth(self.user.id), BackgroundTasks()
    )

    # Submit Writing Task 1 draft (simulating clicking "Next" to Task 2)
    bg = BackgroundTasks()
    await submit_question_answer(
      attempt_id,
      self.q_write_1.id,
      "The bar chart illustrates urban tree growth over two decades.",
      None,
      _fake_auth(self.user.id),
      bg,
    )
    # Background tasks must NOT be scheduled during IN_PROGRESS
    self.assertEqual(len(bg.tasks), 0)

    # Even if calculate_overall_score is invoked somehow, IN_PROGRESS must remain untouched
    await calculate_overall_score(attempt_id)
    attempt = await MockTestAttempts.get(id=attempt_id)
    self.assertEqual(attempt.status, "IN_PROGRESS")

    # Submitting Writing Task 2 MUST succeed (previously failed with HTTP 400!)
    await submit_question_answer(
      attempt_id,
      self.q_write_2.id,
      "Some argue economic growth matters more, while others prioritize environmental protection.",
      None,
      _fake_auth(self.user.id),
      BackgroundTasks(),
    )

    # Results endpoint must block IN_PROGRESS (409) and block other users (404 IDOR check)
    with self.assertRaises(HTTPException) as ctx_in_progress:
      await get_mock_test_results(attempt_id, _fake_auth(self.user.id), _fake_request())
    self.assertEqual(ctx_in_progress.exception.status_code, 409)

    with self.assertRaises(HTTPException) as ctx_idor:
      await get_mock_test_results(attempt_id, _fake_auth(self.other_user.id), _fake_request())
    self.assertEqual(ctx_idor.exception.status_code, 404)

    # Now finish the test with mocked AI grading: Task 1 = 6.0, Task 2 = 7.5 -> Writing = 7.0
    # Listening = 2/2 -> 40/40 = 9.0; Reading = 1/1 -> 40/40 = 9.0
    # Average of (9.0, 9.0, 7.0) = 25 / 3 = 8.333... -> 8.5
    fake_ai_scores = iter(
      [
        AIGradingResponse(
          overall_score=6.0,
          feedback="Task 1 cukup jelas.",
          breakdown={"task_response": GradingCriterionFeedback(score=6.0, feedback="Baik")},
        ),
        AIGradingResponse(
          overall_score=7.5,
          feedback="Task 2 sangat kuat.",
          breakdown={"task_response": GradingCriterionFeedback(score=7.5, feedback="Kuat")},
        ),
      ]
    )

    finish_bg = BackgroundTasks()
    finish_resp = await finish_mock_test(attempt_id, _fake_auth(self.user.id), finish_bg)
    self.assertEqual(finish_resp["data"]["status"], "GRADING")
    self.assertEqual(len(finish_bg.tasks), 2)

    with patch(
      "app.controllers.ai_evaluation_controller._request_ai_grading",
      new=AsyncMock(side_effect=lambda _prompt: next(fake_ai_scores)),
    ):
      for task in finish_bg.tasks:
        await task.func(*task.args, **task.kwargs)

    results_resp = await get_mock_test_results(attempt_id, _fake_auth(self.user.id), _fake_request())
    result_data = results_resp["data"]
    self.assertEqual(result_data["attempt"]["status"], "COMPLETED")
    self.assertEqual(result_data["attempt"]["overall_score"], 8.5)

    sec_scores = {s["section_type"]: s["score"] for s in result_data["sections"]}
    self.assertEqual(sec_scores["LISTENING"], 9.0)
    self.assertEqual(sec_scores["READING"], 9.0)
    self.assertEqual(sec_scores["WRITING"], 7.0)

    # Answer keys MUST be restored on /results!
    listen_ans_q = [
      s for s in result_data["sections"] if s["section_type"] == "LISTENING"
    ][0]["answers"][0]["question"]
    self.assertEqual(listen_ans_q["sample_answer"], "library")
    self.assertIn("transcript", listen_ans_q["audio_source"])

  async def test_timer_isolation_pause_resume_and_app_settings_strict_navigation(self):
    start_resp = await start_mock_test(self.ielts_test.id, _fake_auth(self.user.id), _fake_request())
    attempt_id = start_resp["data"]["attempt_id"]
    self.assertFalse(start_resp["data"]["strict_navigation"])

    # Clamp excessive seconds to section duration (30m = 1800s)
    sync_resp = await sync_mock_test_timer(
      attempt_id=attempt_id,
      section_type="LISTENING",
      question_id=self.q_listen_2.id,
      remaining_seconds=99999,
      auth_user=_fake_auth(self.user.id),
      paused=False,
    )
    self.assertEqual(sync_resp["data"]["section_timer_state"]["remaining_seconds"], 1800)

    # Pause on exit: timer_started_at becomes None and remaining_seconds preserved
    await sync_mock_test_timer(
      attempt_id=attempt_id,
      section_type="LISTENING",
      question_id=self.q_listen_2.id,
      remaining_seconds=1420,
      auth_user=_fake_auth(self.user.id),
      paused=True,
    )
    sa_listening = await SectionAttempts.get(test_attempt_id=attempt_id, section_type="LISTENING")
    self.assertIsNone(sa_listening.timer_started_at)
    self.assertEqual(sa_listening.remaining_seconds, 1420)

    # Resume restores 1420s and restarts timer_started_at
    resumed = await get_mock_test_attempt(attempt_id, _fake_auth(self.user.id), _fake_request())
    self.assertEqual(resumed["data"]["timer_state"]["remaining_seconds"], 1420)

    # Enable strict navigation via app_settings
    put_settings = await update_mock_test_settings(True, _fake_auth(self.user.id))
    self.assertTrue(put_settings["data"]["strict_navigation"])
    fetched_settings = await get_mock_test_settings(_fake_auth(self.user.id))
    self.assertTrue(fetched_settings["data"]["strict_navigation"])

    # In strict mode, going backward from q_listen_2 (order 2) -> q_listen_1 (order 1) is blocked (409)
    with self.assertRaises(HTTPException) as ctx_back_q:
      await submit_question_answer(
        attempt_id, self.q_listen_1.id, "library", None, _fake_auth(self.user.id)
      )
    self.assertEqual(ctx_back_q.exception.status_code, 409)

    # Moving forward to READING succeeds and locks LISTENING as COMPLETED
    await submit_question_answer(
      attempt_id, self.q_read_1.id, "TRUE", None, _fake_auth(self.user.id)
    )
    sa_listening_after = await SectionAttempts.get(
      test_attempt_id=attempt_id, section_type="LISTENING"
    )
    self.assertEqual(sa_listening_after.status, "COMPLETED")
    self.assertIsNone(sa_listening_after.timer_started_at)

    # Trying to jump back to LISTENING in strict mode is blocked (409)
    with self.assertRaises(HTTPException) as ctx_back_sec:
      await sync_mock_test_timer(
        attempt_id=attempt_id,
        section_type="LISTENING",
        question_id=self.q_listen_2.id,
        remaining_seconds=1400,
        auth_user=_fake_auth(self.user.id),
      )
    self.assertEqual(ctx_back_sec.exception.status_code, 409)

  async def test_pte_mixed_section_item_weighted_scoring_and_min_10_floor(self):
    pte_test = await MockTests.create(
      title="PTE Academic Test",
      owner_user=self.user,
      test_type="PTE",
      total_duration_minutes=45,
      is_active=True,
      generation_status="READY",
    )
    sec_listen = await TestSections.create(
      mock_test=pte_test,
      section_type="LISTENING",
      instructions="PTE Listening",
      duration_minutes=45,
      order_number=1,
    )
    # 1 subjective Summarize Spoken Text (unanswered -> should get 10, NOT 0!)
    # + 3 objective items (all correct -> 90 each)
    # Item-weighted average = (10 + 90 + 90 + 90) / 4 = 280 / 4 = 70!
    # (Old buggy 50:50 split gave (0 + 90)/2 = 45!)
    await TestQuestions.create(
      section=sec_listen,
      question_type="SUMMARIZE_SPOKEN_TEXT",
      question_text="Summarize the lecture.",
      options={"response_mode": "essay", "word_limit": 70},
      order_number=1,
    )
    obj_questions = []
    for idx in range(2, 5):
      q = await TestQuestions.create(
        section=sec_listen,
        question_type="WRITE_FROM_DICTATION",
        question_text=f"Dictation {idx}",
        sample_answer=f"sentence {idx}",
        options={"correct_answer": f"sentence {idx}", "response_mode": "text"},
        order_number=idx,
      )
      obj_questions.append(q)

    start_resp = await start_mock_test(pte_test.id, _fake_auth(self.user.id), _fake_request())
    attempt_id = start_resp["data"]["attempt_id"]

    for q in obj_questions:
      await submit_question_answer(
        attempt_id, q.id, q.sample_answer, None, _fake_auth(self.user.id)
      )

    await finish_mock_test(attempt_id, _fake_auth(self.user.id), BackgroundTasks())
    res = await get_mock_test_results(attempt_id, _fake_auth(self.user.id), _fake_request())
    self.assertEqual(res["data"]["attempt"]["status"], "COMPLETED")
    self.assertEqual(res["data"]["attempt"]["overall_score"], 70.0)


if __name__ == "__main__":
  unittest.main()
