from typing import Any

from pydantic import BaseModel


class MockTestTimerState(BaseModel):
  current_section_type: str | None = None
  current_question_id: int | None = None
  remaining_seconds: int | None = None
  last_activity_at: str | None = None


class SectionTimerState(BaseModel):
  section_attempt_id: int | None = None
  section_type: str
  current_question_id: int | None = None
  remaining_seconds: int | None = None
  timer_started_at: str | None = None
  last_activity_at: str | None = None


class MockTestAnswerPayload(BaseModel):
  id: int
  question_id: int
  user_answer_text: str | None = None
  user_audio_url: str | None = None
  is_correct: bool | None = None
  score: float | None = None
  ai_feedback: str | None = None
  grading_status: str


class MockTestQuestionPayload(BaseModel):
  id: int
  section_id: int | None = None
  question_type: str
  question_text: str
  order_number: int
  response_mode: str
  sample_answer: str | None = None
  passage_text: str | None = None
  media_url: str | None = None
  options: dict[str, Any] | None = None
  reading_passage: dict[str, Any] | None = None
  audio_source: dict[str, Any] | None = None
  writing_task: dict[str, Any] | None = None
  speaking_prompt: dict[str, Any] | None = None
  user_answer: MockTestAnswerPayload | None = None


class MockTestSectionPayload(BaseModel):
  id: int
  section_attempt_id: int | None = None
  section_type: str
  instructions: str | None = None
  duration_minutes: int
  status: str
  timer_state: SectionTimerState | None = None
  questions: list[MockTestQuestionPayload]


class MockTestAttemptWorkspacePayload(BaseModel):
  attempt_id: int
  attempt: dict[str, Any]
  mock_test: dict[str, Any]
  sections: list[MockTestSectionPayload]
  existing_answers: dict[int, MockTestAnswerPayload]
  timer_state: MockTestTimerState
  section_timer_states: list[SectionTimerState]
  strict_navigation: bool = False


class MockTestResultAnswerPayload(MockTestAnswerPayload):
  question: MockTestQuestionPayload


class MockTestResultSectionPayload(BaseModel):
  section_type: str
  score: float | None = None
  feedback: str | None = None
  status: str
  timer_state: SectionTimerState | None = None
  answers: list[MockTestResultAnswerPayload]
