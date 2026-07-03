from app.core.serializer import serialize_data
from app.services.mock_tests import MockTestService


async def generate_mock_test_from_ai(
  test_type: str = "IELTS", difficulty: str = "MEDIUM", topic: str | None = None
) -> dict:
  service = MockTestService()
  result = await service.generate_mock_test(test_type, difficulty, topic)
  return {
    "status": "success" if not result.failed_sections else "partial_success",
    "message": "Mock test generation completed"
    if not result.failed_sections
    else "Mock test generated partially. Failed sections remain saved as failed placeholders.",
    "data": serialize_data(result.mock_test),
    "generated_sections": result.generated_sections,
    "failed_sections": result.failed_sections,
  }
