from typing import Any

from tortoise.exceptions import OperationalError

from app.models import AppSettings

STRICT_NAVIGATION_KEY = "mock_test_strict_navigation"
_STRICT_NAVIGATION_DESCRIPTION = (
  "Toggle mode navigasi ketat pada Mock Test "
  "(true = tidak bisa kembali/lompat soal dan sesi sebelumnya)"
)

# Fallback in-memory state when migration 31 has not been applied on the active DB yet.
_fallback_settings: dict[str, str] = {
  STRICT_NAVIGATION_KEY: "false",
}


def _parse_bool(value: object) -> bool:
  return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


async def is_strict_navigation_enabled() -> bool:
  try:
    record = await AppSettings.get_or_none(setting_key=STRICT_NAVIGATION_KEY)
    if record is None:
      return _parse_bool(_fallback_settings.get(STRICT_NAVIGATION_KEY, "false"))
    return _parse_bool(record.setting_value)
  except OperationalError:
    return _parse_bool(_fallback_settings.get(STRICT_NAVIGATION_KEY, "false"))


async def get_mock_test_settings_payload() -> dict[str, Any]:
  strict = await is_strict_navigation_enabled()
  return {
    "strict_navigation": strict,
  }


async def update_mock_test_settings_payload(*, strict_navigation: bool) -> dict[str, Any]:
  serialized = "true" if strict_navigation else "false"
  _fallback_settings[STRICT_NAVIGATION_KEY] = serialized
  try:
    record = await AppSettings.get_or_none(setting_key=STRICT_NAVIGATION_KEY)
    if record:
      record.setting_value = serialized
      record.value_type = "boolean"
      await record.save()
    else:
      await AppSettings.create(
        setting_key=STRICT_NAVIGATION_KEY,
        setting_value=serialized,
        value_type="boolean",
        description=_STRICT_NAVIGATION_DESCRIPTION,
      )
  except OperationalError:
    # Table not migrated yet; keep runtime in-memory setting active without crashing.
    pass

  return {
    "strict_navigation": strict_navigation,
  }
