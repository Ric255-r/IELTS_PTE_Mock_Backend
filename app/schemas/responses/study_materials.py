from pydantic import BaseModel


class StudyMaterialUploadData(BaseModel):
  id: int
  title: str
  original_filename: str
  file_type: str
  mime_type: str
  file_size_bytes: int
  storage_provider: str
  storage_path: str
  processing_status: str
  total_pages: int | None = None
  total_chunks: int
  uploaded_at: str
  processed_at: str | None = None
  job: dict
  summary: dict | None = None


class StudyMaterialUploadResponse(BaseModel):
  status: str
  message: str
  data: StudyMaterialUploadData
