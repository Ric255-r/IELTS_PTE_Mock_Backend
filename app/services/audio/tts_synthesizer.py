import asyncio
from dataclasses import dataclass
import logging
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any
from uuid import uuid4

import requests

from app.core.config import BASE_DIR

try:
  import edge_tts
except ImportError:  # pragma: no cover - handled at runtime with fallback
  edge_tts = None

logger = logging.getLogger(__name__)

# (voice_id, accent_label, google_tts_tld)
MALE_VOICE_POOL: tuple[tuple[str, str, str], ...] = (
  ("en-GB-RyanNeural", "british", "co.uk"),
  ("en-US-GuyNeural", "american", "com"),
  ("en-AU-WilliamNeural", "australian", "com.au"),
  ("en-CA-LiamNeural", "canadian", "ca"),
  ("en-US-ChristopherNeural", "american", "com"),
)

FEMALE_VOICE_POOL: tuple[tuple[str, str, str], ...] = (
  ("en-GB-SoniaNeural", "british", "co.uk"),
  ("en-US-JennyNeural", "american", "com"),
  ("en-AU-NatashaNeural", "australian", "com.au"),
  ("en-CA-ClaraNeural", "canadian", "ca"),
  ("en-US-AriaNeural", "american", "com"),
)

MONOLOGUE_VOICE_ROTATION: tuple[tuple[str, str, str, str], ...] = (
  ("en-US-JennyNeural", "female", "american", "com"),
  ("en-GB-RyanNeural", "male", "british", "co.uk"),
  ("en-AU-NatashaNeural", "female", "australian", "com.au"),
  ("en-CA-LiamNeural", "male", "canadian", "ca"),
)

_MALE_FALLBACK_PITCH_FACTORS: tuple[float, ...] = (0.85, 0.78, 0.91, 0.74, 0.88)
_FEMALE_FALLBACK_PITCH_FACTORS: tuple[float, ...] = (1.00, 1.08, 0.95, 1.14, 1.04)
_OVERFLOW_EDGE_PITCHES: tuple[str, ...] = ("+0Hz", "+5Hz", "-5Hz", "+10Hz", "-10Hz")

_TURN_LINE_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 .'-]{0,28}):\s+(.+?)\s*$")
_SECTION_HEADER_RE = re.compile(r"^(?:part|section|track|context)\b", re.IGNORECASE)


@dataclass(frozen=True)
class VoiceAssignment:
  voice: str
  gender: str
  accent_tld: str
  edge_pitch: str = "+0Hz"
  fallback_pitch_factor: float = 1.0


def _normalize_gender(raw_gender: Any, default: str = "female") -> str:
  raw = str(raw_gender or "").strip().lower()
  if raw in {"m", "man", "male", "boy", "pria", "laki-laki"}:
    return "male"
  if raw in {"f", "woman", "female", "girl", "wanita", "perempuan"}:
    return "female"
  return default


def _normalize_accent(raw_accent: Any) -> str | None:
  value = str(raw_accent or "").strip().lower()
  if not value:
    return None
  if any(k in value for k in ("british", "uk", "england", "london")):
    return "british"
  if any(k in value for k in ("australian", "australia", "au", "sydney")):
    return "australian"
  if any(k in value for k in ("canadian", "canada", "ca", "toronto")):
    return "canadian"
  if any(k in value for k in ("american", "us", "usa")):
    return "american"
  return None


def _tld_for_voice_or_accent(voice: str | None, accent: str | None = None) -> str:
  v = (voice or "").lower()
  if "en-gb" in v:
    return "co.uk"
  if "en-au" in v:
    return "com.au"
  if "en-ca" in v:
    return "ca"
  norm = _normalize_accent(accent)
  if norm == "british":
    return "co.uk"
  if norm == "australian":
    return "com.au"
  if norm == "canadian":
    return "ca"
  return "com"


def parse_turns_from_transcript(
  transcript: str,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
  """Parse `Speaker: text` lines when structured turns were not supplied."""
  lines = [line.strip() for line in (transcript or "").splitlines() if line.strip()]
  if len(lines) < 2:
    return [], []

  parsed_turns: list[dict[str, str]] = []
  speaker_order: list[str] = []

  for line in lines:
    match = _TURN_LINE_RE.match(line)
    if match:
      label = " ".join(match.group(1).split())
      spoken = " ".join(match.group(2).split())
      if not _SECTION_HEADER_RE.match(label) and spoken:
        if label not in speaker_order:
          speaker_order.append(label)
        parsed_turns.append({"speaker": label, "text": spoken})
        continue

    if parsed_turns:
      parsed_turns[-1]["text"] = f"{parsed_turns[-1]['text']} {line}".strip()

  if len(speaker_order) < 2:
    return [], []

  speakers = [
    {"name": name, "gender": "female" if idx % 2 == 0 else "male"}
    for idx, name in enumerate(speaker_order)
  ]
  return speakers, parsed_turns


def assign_speaker_voices(
  speakers: list[dict[str, Any]],
  *,
  default_accent: str | None = None,
  part_offset: int = 0,
) -> dict[str, VoiceAssignment]:
  """Assign a distinct, contrasting TTS voice to every speaker (2, 3, 4+ supported)."""
  assignments: dict[str, VoiceAssignment] = {}
  used_voices: set[str] = set()
  used_accents: set[str] = set()
  used_fallback_profiles: set[tuple[str, float]] = set()
  male_count = 0
  female_count = 0

  fallback_accent = _normalize_accent(default_accent)

  for idx, raw_speaker in enumerate(speakers):
    name = " ".join(str(raw_speaker.get("name") or f"Speaker {idx + 1}").split())
    if not name or name.lower() in {k.lower() for k in assignments}:
      continue

    gender = _normalize_gender(
      raw_speaker.get("gender"),
      default="female" if idx % 2 == 0 else "male",
    )
    preferred_accent = _normalize_accent(raw_speaker.get("accent")) or fallback_accent

    if gender == "male":
      pool = MALE_VOICE_POOL
      pitch_factors = _MALE_FALLBACK_PITCH_FACTORS
      gender_index = male_count
      male_count += 1
    else:
      pool = FEMALE_VOICE_POOL
      pitch_factors = _FEMALE_FALLBACK_PITCH_FACTORS
      gender_index = female_count
      female_count += 1

    shift = (part_offset + gender_index) % len(pool)
    rotated_pool = pool[shift:] + pool[:shift]

    chosen: tuple[str, str, str] | None = None
    # Pass 1: unused voice + unused accent + preferred accent
    if preferred_accent:
      for item in rotated_pool:
        if item[0] not in used_voices and item[1] not in used_accents and item[1] == preferred_accent:
          chosen = item
          break
    # Pass 2: unused voice + unused accent
    if chosen is None:
      for item in rotated_pool:
        if item[0] not in used_voices and item[1] not in used_accents:
          chosen = item
          break
    # Pass 3: any unused voice in the gender pool
    if chosen is None:
      for item in rotated_pool:
        if item[0] not in used_voices:
          chosen = item
          break
    # Pass 4: pool wrapped around (>5 same-gender speakers)
    if chosen is None:
      chosen = rotated_pool[0]

    voice_id, accent_label, tld = chosen
    used_voices.add(voice_id)
    used_accents.add(accent_label)

    # Distinct fallback pitch + tld profile
    factor = pitch_factors[gender_index % len(pitch_factors)]
    if (tld, factor) in used_fallback_profiles:
      for candidate in pitch_factors:
        if (tld, candidate) not in used_fallback_profiles:
          factor = candidate
          break
    used_fallback_profiles.add((tld, factor))

    overflow_idx = max(0, gender_index - len(pool))
    edge_pitch = _OVERFLOW_EDGE_PITCHES[overflow_idx % len(_OVERFLOW_EDGE_PITCHES)]
    if overflow_idx > 0 and edge_pitch == "+0Hz":
      edge_pitch = "+5Hz"

    assignments[name] = VoiceAssignment(
      voice=voice_id,
      gender=gender,
      accent_tld=tld,
      edge_pitch=edge_pitch,
      fallback_pitch_factor=factor,
    )

  return assignments


def _chunk_tts_text(text: str, max_chars: int = 180) -> list[str]:
  cleaned = " ".join((text or "").split())
  if not cleaned:
    return []
  chunks: list[str] = []
  current: list[str] = []
  current_len = 0
  for word in cleaned.split(" "):
    add_len = len(word) + (1 if current else 0)
    if current and current_len + add_len > max_chars:
      chunks.append(" ".join(current))
      current = [word]
      current_len = len(word)
    else:
      current.append(word)
      current_len += add_len
  if current:
    chunks.append(" ".join(current))
  return chunks


def _google_tts_save_sync(
  transcript: str,
  output_path: Path,
  voice_or_tld: str = "com",
) -> bool:
  value = (voice_or_tld or "com").lower()
  if value in {"com", "co.uk", "com.au", "ca"}:
    tld = value
  else:
    tld = _tld_for_voice_or_accent(value)

  chunks = _chunk_tts_text(transcript, max_chars=180)
  if not chunks:
    return False

  url = f"https://translate.google.{tld}/translate_tts"
  audio_bytes = bytearray()
  headers = {"User-Agent": "Mozilla/5.0"}
  for chunk in chunks:
    resp = requests.get(
      url,
      params={"ie": "UTF-8", "client": "tw-ob", "tl": "en", "q": chunk},
      headers=headers,
      timeout=15,
    )
    if resp.status_code != 200 or not resp.content:
      return False
    audio_bytes.extend(resp.content)

  if not audio_bytes:
    return False
  output_path.write_bytes(bytes(audio_bytes))
  return True


def _apply_ffmpeg_pitch_shift_sync(
  ffmpeg_path: str,
  input_path: Path,
  output_path: Path,
  pitch_factor: float,
) -> bool:
  if abs(pitch_factor - 1.0) < 0.02:
    return False
  atempo = 1.0 / pitch_factor
  atempo = max(0.5, min(2.0, atempo))
  filter_arg = (
    f"asetrate=24000*{pitch_factor:.3f},"
    f"atempo={atempo:.3f},"
    "aresample=24000"
  )
  proc = subprocess.run(
    [
      ffmpeg_path,
      "-y",
      "-loglevel",
      "error",
      "-i",
      str(input_path),
      "-af",
      filter_arg,
      "-ar",
      "24000",
      "-ac",
      "1",
      "-b:a",
      "48k",
      str(output_path),
    ],
    capture_output=True,
    check=False,
  )
  return proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0


def _stitch_with_ffmpeg_sync(
  ffmpeg_path: str,
  segment_paths: list[Path],
  output_path: Path,
  pause_ms: int,
  work_dir: Path,
) -> bool:
  silence_path = work_dir / "silence.mp3"
  pause_sec = max(0.1, min(1.5, pause_ms / 1000.0))
  silence_proc = subprocess.run(
    [
      ffmpeg_path,
      "-y",
      "-loglevel",
      "error",
      "-f",
      "lavfi",
      "-i",
      "anullsrc=r=24000:cl=mono",
      "-t",
      f"{pause_sec:.2f}",
      "-ar",
      "24000",
      "-ac",
      "1",
      "-b:a",
      "48k",
      str(silence_path),
    ],
    capture_output=True,
    check=False,
  )
  use_silence = (
    silence_proc.returncode == 0
    and silence_path.exists()
    and silence_path.stat().st_size > 0
  )

  # Normalize each turn segment first so concat demuxer handles mixed encoders/bitrates cleanly
  normalized_segments: list[Path] = []
  for idx, seg_path in enumerate(segment_paths):
    norm_path = work_dir / f"norm_{idx:03d}.mp3"
    norm_proc = subprocess.run(
      [
        ffmpeg_path,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(seg_path),
        "-ar",
        "24000",
        "-ac",
        "1",
        "-b:a",
        "48k",
        str(norm_path),
      ],
      capture_output=True,
      check=False,
    )
    if norm_proc.returncode != 0 or not norm_path.exists() or norm_path.stat().st_size == 0:
      return False
    normalized_segments.append(norm_path)

  concat_list_path = work_dir / "concat.txt"
  lines: list[str] = []
  for idx, norm_path in enumerate(normalized_segments):
    escaped = str(norm_path).replace("\\", "/").replace("'", "'\\''")
    lines.append(f"file '{escaped}'")
    if use_silence and idx < len(normalized_segments) - 1:
      silence_escaped = str(silence_path).replace("\\", "/").replace("'", "'\\''")
      lines.append(f"file '{silence_escaped}'")
  concat_list_path.write_text("\n".join(lines), encoding="utf-8")

  concat_proc = subprocess.run(
    [
      ffmpeg_path,
      "-y",
      "-loglevel",
      "error",
      "-f",
      "concat",
      "-safe",
      "0",
      "-i",
      str(concat_list_path),
      "-c",
      "copy",
      str(output_path),
    ],
    capture_output=True,
    check=False,
  )
  return concat_proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0


def _stitch_pure_python(segment_paths: list[Path], output_path: Path) -> bool:
  combined = bytearray()
  for path in segment_paths:
    if path.exists():
      combined.extend(path.read_bytes())
  if not combined:
    return False
  output_path.write_bytes(bytes(combined))
  return True


async def _synthesize_turn_to_path(
  text: str,
  target_path: Path,
  assignment: VoiceAssignment,
  ffmpeg_path: str | None,
  work_dir: Path,
  turn_idx: int,
) -> bool:
  cleaned = " ".join((text or "").split())
  if not cleaned:
    return False

  if edge_tts is not None:
    try:
      if assignment.edge_pitch and assignment.edge_pitch != "+0Hz":
        communicate = edge_tts.Communicate(
          cleaned,
          voice=assignment.voice,
          pitch=assignment.edge_pitch,
        )
      else:
        communicate = edge_tts.Communicate(cleaned, voice=assignment.voice)
      await communicate.save(str(target_path))
      if target_path.exists() and target_path.stat().st_size > 0:
        return True
    except Exception as exc:
      logger.warning(
        "edge-tts failed for voice=%s (%s); falling back to HTTP TTS.",
        assignment.voice,
        exc,
      )

  raw_fallback = work_dir / f"raw_fallback_{turn_idx:03d}.mp3"
  try:
    ok = await asyncio.to_thread(
      _google_tts_save_sync,
      cleaned,
      raw_fallback,
      assignment.accent_tld,
    )
    if not ok or not raw_fallback.exists():
      return False
    if ffmpeg_path and abs(assignment.fallback_pitch_factor - 1.0) >= 0.02:
      shifted = await asyncio.to_thread(
        _apply_ffmpeg_pitch_shift_sync,
        ffmpeg_path,
        raw_fallback,
        target_path,
        assignment.fallback_pitch_factor,
      )
      if shifted:
        return True
    shutil.copyfile(raw_fallback, target_path)
    return target_path.exists() and target_path.stat().st_size > 0
  except Exception as exc:
    logger.error("Fallback HTTP TTS also failed: %s", exc)
    return False


async def synthesize_multi_speaker_mp3(
  transcript: str,
  *,
  turns: list[dict[str, Any]] | None = None,
  speakers: list[dict[str, Any]] | None = None,
  default_voice: str = "en-US-JennyNeural",
  default_accent: str | None = None,
  part_offset: int = 0,
  pause_ms: int = 350,
) -> tuple[str | None, dict[str, str]]:
  """Synthesize dialogue or monologue into a single MP3 with distinct speaker voices."""
  resolved_turns: list[dict[str, str]] = []
  for item in turns or []:
    if isinstance(item, dict):
      spk = " ".join(str(item.get("speaker") or "").split())
      txt = " ".join(str(item.get("text") or "").split())
      if spk and txt:
        resolved_turns.append({"speaker": spk, "text": txt})

  resolved_speakers: list[dict[str, Any]] = [
    dict(s) for s in (speakers or []) if isinstance(s, dict) and str(s.get("name") or "").strip()
  ]

  if not resolved_turns:
    parsed_speakers, parsed_turns = parse_turns_from_transcript(transcript)
    if parsed_turns:
      resolved_turns = parsed_turns
      if not resolved_speakers:
        resolved_speakers = parsed_speakers

  # Single-speaker monologue path
  if not resolved_turns:
    cleaned = (transcript or "").strip()
    if not cleaned:
      return None, {}
    if resolved_speakers:
      voice_map = assign_speaker_voices(
        resolved_speakers[:1],
        default_accent=default_accent,
        part_offset=part_offset,
      )
      only_name = next(iter(voice_map))
      assignment = voice_map[only_name]
      resolved_turns = [{"speaker": only_name, "text": cleaned}]
    else:
      rot = MONOLOGUE_VOICE_ROTATION[part_offset % len(MONOLOGUE_VOICE_ROTATION)]
      monologue_voice = default_voice if part_offset == 0 else rot[0]
      monologue_gender = "female" if "jenny" in monologue_voice.lower() or "sonia" in monologue_voice.lower() or "natasha" in monologue_voice.lower() or "clara" in monologue_voice.lower() else "male"
      assignment = VoiceAssignment(
        voice=monologue_voice,
        gender=monologue_gender,
        accent_tld=_tld_for_voice_or_accent(monologue_voice, default_accent),
        fallback_pitch_factor=0.85 if monologue_gender == "male" else 1.0,
      )
      voice_map = {"Narrator": assignment}
      resolved_turns = [{"speaker": "Narrator", "text": cleaned}]
  else:
    known_lower = {str(s["name"]).strip().lower() for s in resolved_speakers}
    for turn in resolved_turns:
      spk = turn["speaker"]
      if spk.lower() not in known_lower:
        known_lower.add(spk.lower())
        resolved_speakers.append(
          {
            "name": spk,
            "gender": "female" if len(resolved_speakers) % 2 == 0 else "male",
          }
        )
    voice_map = assign_speaker_voices(
      resolved_speakers,
      default_accent=default_accent,
      part_offset=part_offset,
    )

  assignments_by_lower = {k.lower(): v for k, v in voice_map.items()}
  speaker_voice_summary = {k: v.voice for k, v in voice_map.items()}
  fallback_assignment = VoiceAssignment(
    voice=default_voice,
    gender="female",
    accent_tld=_tld_for_voice_or_accent(default_voice, default_accent),
  )

  storage_dir = BASE_DIR / "storage" / "listening_generated"
  storage_dir.mkdir(parents=True, exist_ok=True)
  filename = f"listening_seg_{uuid4().hex}.mp3"
  output_path = storage_dir / filename
  ffmpeg_path = shutil.which("ffmpeg")

  with tempfile.TemporaryDirectory(prefix="tts_stitch_") as tmp_dir_str:
    work_dir = Path(tmp_dir_str)
    segment_paths: list[Path] = []
    for idx, turn in enumerate(resolved_turns):
      seg_path = work_dir / f"turn_{idx:03d}.mp3"
      assignment = assignments_by_lower.get(
        turn["speaker"].lower(), fallback_assignment
      )
      ok = await _synthesize_turn_to_path(
        turn["text"],
        seg_path,
        assignment,
        ffmpeg_path,
        work_dir,
        idx,
      )
      if ok:
        segment_paths.append(seg_path)

    if not segment_paths:
      return None, speaker_voice_summary

    if len(segment_paths) == 1:
      shutil.copyfile(segment_paths[0], output_path)
    else:
      stitched = False
      if ffmpeg_path:
        stitched = await asyncio.to_thread(
          _stitch_with_ffmpeg_sync,
          ffmpeg_path,
          segment_paths,
          output_path,
          pause_ms,
          work_dir,
        )
      if not stitched:
        ok_concat = await asyncio.to_thread(
          _stitch_pure_python, segment_paths, output_path
        )
        if not ok_concat:
          return None, speaker_voice_summary

  if output_path.exists() and output_path.stat().st_size > 0:
    return f"/storage/listening_generated/{filename}", speaker_voice_summary
  return None, speaker_voice_summary


async def synthesize_tts_mp3(
  transcript: str,
  voice: str = "en-US-JennyNeural",
) -> str | None:
  """Single-clip helper (also handles inline `Speaker: text` dialogues if present)."""
  url, _ = await synthesize_multi_speaker_mp3(
    transcript,
    default_voice=voice,
    part_offset=0,
  )
  return url
