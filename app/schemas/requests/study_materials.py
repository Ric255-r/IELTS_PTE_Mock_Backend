from fastapi import HTTPException
from pydantic import BaseModel, Field
from starlette.datastructures import FormData, UploadFile


class StudyMaterialUploadFormRequest(BaseModel):
  file: UploadFile
  title: str | None = Field(default=None, max_length=255)
  prompt: str | None = Field(default=None, max_length=4000)
  generate_summary: bool = True
  generate_practice: bool = False
  generate_flashcards: bool = False
  practice_question_count: int = Field(default=10, ge=1, le=50)
  practice_question_type: str = "MIXED"
  practice_difficulty: str = "MIXED"
  page_start: int | None = Field(default=None, ge=1)
  page_end: int | None = Field(default=None, ge=1)

  class Config:
    """
    class Config ini dipakai supaya Pydantic mengizinkan field
    dengan tipe yang bukan tipe data standar Pydantic. karena UploadFile
    berasal dari fastAPI bukan Pydantic
    """

    arbitrary_types_allowed = True

  def get_practice_question_types_for_generation(self) -> list[str]:
    if self.practice_question_type == "MIXED":
      return ["MULTIPLE_CHOICE", "ESSAY"]
    return [self.practice_question_type]


def build_form_request_study_material(
  upload_form_data: FormData,
) -> StudyMaterialUploadFormRequest:
  uploaded_file = upload_form_data.get("file")
  if not isinstance(uploaded_file, UploadFile):
    raise HTTPException(status_code=400, detail="File is required")

  practice_question_type = _get_string_value_from_upload_form_data(
    upload_form_data,
    "practice_question_type",
    "MIXED",
  )
  practice_difficulty = _get_string_value_from_upload_form_data(
    upload_form_data,
    "practice_difficulty",
    "MIXED",
  )

  practice_question_type = _validate_practice_question_type_value(
    practice_question_type
  )
  practice_difficulty = _validate_practice_difficulty_value(practice_difficulty)

  page_start_raw = upload_form_data.get("page_start")
  page_start = int(str(page_start_raw).strip()) if page_start_raw and str(page_start_raw).strip() else None

  page_end_raw = upload_form_data.get("page_end")
  page_end = int(str(page_end_raw).strip()) if page_end_raw and str(page_end_raw).strip() else None

  upload_request = StudyMaterialUploadFormRequest(
    file=uploaded_file,
    title=_get_string_value_from_upload_form_data(upload_form_data, "title"),
    prompt=_get_string_value_from_upload_form_data(upload_form_data, "prompt"),
    generate_summary=_get_boolean_value_from_upload_form_data(
      upload_form_data,
      "generate_summary",
      True,
    ),
    generate_practice=_get_boolean_value_from_upload_form_data(
      upload_form_data,
      "generate_practice",
      False,
    ),
    generate_flashcards=_get_boolean_value_from_upload_form_data(
      upload_form_data,
      "generate_flashcards",
      False,
    ),
    practice_question_count=_get_integer_value_from_upload_form_data(
      upload_form_data,
      "practice_question_count",
      10,
    ),
    practice_question_type=practice_question_type,
    practice_difficulty=practice_difficulty,
    page_start=page_start,
    page_end=page_end,
  )

  _validate_at_least_one_generation_option_is_selected(upload_request)
  _validate_practice_and_flashcard_are_exclusive(upload_request)

  # Enforce mandatory page range check for PDFs when generating flashcards
  filename = uploaded_file.filename or ""
  if upload_request.generate_flashcards and filename.lower().endswith(".pdf"):
    if not upload_request.page_start or not upload_request.page_end:
      raise HTTPException(
        status_code=422,
        detail="Rentang halaman (Halaman Awal & Akhir) wajib diisi untuk pembuatan flashcard dari file PDF.",
      )

  _validate_practice_question_count_value(upload_request.practice_question_count)

  return upload_request


def _validate_practice_question_type_value(value: str | None) -> str:
  cleaned_value = (value or "MIXED").strip().upper()
  allowed_types = {"MULTIPLE_CHOICE", "ESSAY", "MIXED"}

  if cleaned_value not in allowed_types:
    raise HTTPException(
      status_code=422,
      detail="practice_question_type must be MULTIPLE_CHOICE, ESSAY, or MIXED",
    )

  return cleaned_value


def _validate_practice_difficulty_value(value: str | None) -> str:
  cleaned_value = (value or "MIXED").strip().upper()
  allowed_difficulties = {"EASY", "MEDIUM", "HARD", "MIXED"}

  if cleaned_value not in allowed_difficulties:
    raise HTTPException(
      status_code=422,
      detail="practice_difficulty must be EASY, MEDIUM, HARD, or MIXED",
    )

  return cleaned_value


def _validate_at_least_one_generation_option_is_selected(
  upload_request: StudyMaterialUploadFormRequest,
) -> None:
  if (
    upload_request.generate_summary
    or upload_request.generate_practice
    or upload_request.generate_flashcards
  ):
    return

  raise HTTPException(
    status_code=400,
    detail="Choose summary, practice, or flashcard generation",
  )


def _validate_practice_and_flashcard_are_exclusive(
  upload_request: StudyMaterialUploadFormRequest,
) -> None:
  if not (upload_request.generate_practice and upload_request.generate_flashcards):
    return

  raise HTTPException(
    status_code=422,
    detail="Choose either practice generation or flashcard generation, not both",
  )


def _validate_practice_question_count_value(question_count: int) -> None:
  if 1 <= question_count <= 50:
    return

  raise HTTPException(
    status_code=422,
    detail="practice_question_count must be between 1 and 50",
  )


def _get_string_value_from_upload_form_data(
  upload_form_data: FormData,
  field_name: str,
  default_value: str | None = None,
) -> str | None:
  value = upload_form_data.get(field_name)
  if value is None:
    return default_value

  cleaned_value = str(value).strip()
  if not cleaned_value:
    return default_value

  return cleaned_value


def _get_boolean_value_from_upload_form_data(
  upload_form_data: FormData,
  field_name: str,
  default_value: bool = False,
) -> bool:
  value = upload_form_data.get(field_name)
  if value is None:
    return default_value

  text = str(value).strip().lower()
  return text in {"true", "1", "yes", "on"}


def _get_integer_value_from_upload_form_data(
  upload_form_data: FormData,
  field_name: str,
  default_value: int = 0,
) -> int:
  value = upload_form_data.get(field_name)
  if value is None:
    return default_value

  try:
    return int(str(value).strip())
  except ValueError:
    return default_value
