from datetime import date

from fastapi import HTTPException

from app.models import User, GainedAchievements
from app.models.practice_attemps import PracticeAttempts

ACHIEVEMENTS_MAP = {
  # --- First-time achievements ---
  "first_upload": {
    "title": "First Upload",
    "description": "Upload your first study material",
    "icon": "first_upload",
  },
  "first_practice": {
    "title": "First Practice",
    "description": "Complete your first practice exercise",
    "icon": "first_exercise",
  },
  "first_summary": {
    "title": "First Summary",
    "description": "Generate your first AI summary",
    "icon": "first_summary",
  },
  # --- Document milestones ---
  "documents_5": {
    "title": "Document Collector",
    "description": "Upload 5 study materials",
    "icon": "docs_5",
  },
  "documents_10": {
    "title": "Document Master",
    "description": "Upload 10 study materials",
    "icon": "docs_10",
  },
  "documents_25": {
    "title": "Document Expert",
    "description": "Upload 25 study materials",
    "icon": "docs_25",
  },
  "documents_50": {
    "title": "Document Veteran",
    "description": "Upload 50 study materials",
    "icon": "docs_50",
  },
  "documents_100": {
    "title": "Document Legend",
    "description": "Upload 100 study materials",
    "icon": "docs_100",
  },
  # --- Exercise milestones ---
  "exercises_10": {
    "title": "Practice Enthusiast",
    "description": "Complete 10 practice exercises",
    "icon": "ex_10",
  },
  "exercises_50": {
    "title": "Practice Expert",
    "description": "Complete 50 practice exercises",
    "icon": "ex_50",
  },
  "exercises_100": {
    "title": "Practice Master",
    "description": "Complete 100 practice exercises",
    "icon": "ex_100",
  },
  "exercises_200": {
    "title": "Practice Veteran",
    "description": "Complete 200 practice exercises",
    "icon": "ex_200",
  },
  "exercises_500": {
    "title": "Practice Legend",
    "description": "Complete 500 practice exercises",
    "icon": "ex_500",
  },
  # --- Summary milestones ---
  "summaries_5": {
    "title": "Summary Collector",
    "description": "Generate 5 AI summaries",
    "icon": "summary_5",
  },
  "summaries_10": {
    "title": "Summary Master",
    "description": "Generate 10 AI summaries",
    "icon": "summary_10",
  },
  "summaries_25": {
    "title": "Summary Expert",
    "description": "Generate 25 AI summaries",
    "icon": "summary_25",
  },
  "summaries_50": {
    "title": "Summary Legend",
    "description": "Generate 50 AI summaries",
    "icon": "summary_50",
  },
  # --- Streak achievements ---
  "streak_3": {
    "title": "3-Day Streak",
    "description": "Study for 3 consecutive days",
    "icon": "fire_3",
  },
  "streak_7": {
    "title": "Weekly Warrior",
    "description": "Study for 7 consecutive days",
    "icon": "fire_7",
  },
  "streak_30": {
    "title": "Monthly Master",
    "description": "Study for 30 consecutive days",
    "icon": "fire_30",
  },
  "streak_60": {
    "title": "Two-Month Streak",
    "description": "Study for 60 consecutive days",
    "icon": "fire_60",
  },
  "streak_100": {
    "title": "Century Streak",
    "description": "Study for 100 consecutive days",
    "icon": "fire_100",
  },
  # --- Max streak achievements ---
  "max_streak_10": {
    "title": "10-Day Record",
    "description": "Reach a max streak of 10 days",
    "icon": "max_streak_10",
  },
  "max_streak_30": {
    "title": "30-Day Record",
    "description": "Reach a max streak of 30 days",
    "icon": "max_streak_30",
  },
  "max_streak_50": {
    "title": "50-Day Record",
    "description": "Reach a max streak of 50 days",
    "icon": "max_streak_50",
  },
  # --- XP milestones ---
  "xp_500": {
    "title": "XP Hunter",
    "description": "Earn 500 XP",
    "icon": "xp_500",
  },
  "xp_2000": {
    "title": "XP Master",
    "description": "Earn 2000 XP",
    "icon": "xp_2000",
  },
  "xp_5000": {
    "title": "XP Expert",
    "description": "Earn 5000 XP",
    "icon": "xp_5000",
  },
  "xp_10000": {
    "title": "XP Legend",
    "description": "Earn 10000 XP",
    "icon": "xp_10000",
  },
  # --- Level achievements ---
  "level_5": {
    "title": "Level 5",
    "description": "Reach level 5",
    "icon": "level_5",
  },
  "level_10": {
    "title": "Level 10",
    "description": "Reach level 10",
    "icon": "level_10",
  },
  "level_25": {
    "title": "Level 25",
    "description": "Reach level 25",
    "icon": "level_25",
  },
  "level_50": {
    "title": "Level 50",
    "description": "Reach level 50",
    "icon": "level_50",
  },
  # --- Rank-tier achievements ---
  "rank_silver": {
    "title": "Silver Rank",
    "description": "Reach Silver tier",
    "icon": "rank_silver",
  },
  "rank_gold": {
    "title": "Gold Rank",
    "description": "Reach Gold tier",
    "icon": "rank_gold",
  },
  "rank_platinum": {
    "title": "Platinum Rank",
    "description": "Reach Platinum tier",
    "icon": "rank_platinum",
  },
  "rank_diamond": {
    "title": "Diamond Rank",
    "description": "Reach Diamond tier",
    "icon": "rank_diamond",
  },
  # --- Score achievements ---
  "perfect_score": {
    "title": "Perfect Score",
    "description": "Score 100% on a practice attempt",
    "icon": "perfect_score",
  },
  "avg_score_80": {
    "title": "Solid Performer",
    "description": "Maintain an average score of 80%",
    "icon": "avg_80",
  },
  "avg_score_90": {
    "title": "High Achiever",
    "description": "Maintain an average score of 90%",
    "icon": "avg_90",
  },
  "avg_score_100": {
    "title": "Flawless",
    "description": "Maintain an average score of 100%",
    "icon": "avg_100",
  },
}


def compute_rank_tier(xp: int) -> str:
  if xp < 100:
    return "IRON"
  elif xp < 300:
    return "BRONZE"
  elif xp < 600:
    return "SILVER"
  elif xp < 1000:
    return "GOLD"
  elif xp < 2000:
    return "PLATINUM"
  return "DIAMOND"


def compute_level(xp: int) -> int:
  level, _, _ = _compute_level_progress(xp)
  return level


def _compute_level_progress(total_xp: int) -> tuple[int, int, int]:
  """
  Untuk menciptakan Keseimbangan Jangka Menengah (Retention) yang sempurna sesuai prinsip psikologi permainan (game design), kita sebaiknya menerapkan rumus Skala Aritmatika Progresif:

  Setiap naik level, jumlah XP yang dibutuhkan akan meningkat secara bertahap (ditambah 50 XP per level):

  Level 1 → 2: Butuh 100 XP (Total Akumulasi XP: 100)
  Level 2 → 3: Butuh 150 XP (Total Akumulasi XP: 250)
  Level 3 → 4: Butuh 200 XP (Total Akumulasi XP: 450)
  Level 4 → 5: Butuh 250 XP (Total Akumulasi XP: 700)
  Rumus Kebutuhan Level L: XP(L)=100+(L-1)x50
  """
  level = 1
  xp_needed = 100
  remaining_xp = total_xp

  while remaining_xp >= xp_needed:
    remaining_xp -= xp_needed
    level += 1
    xp_needed = 100 + (level - 1) * 50

  return level, remaining_xp, xp_needed


def _serialize_achievement(ach) -> dict:
  return {
    "id": ach.id,
    "achievement_key": ach.achievement_key,
    "title": ach.title,
    "description": ach.description,
    "icon": ach.icon,
    "unlocked_at": ach.unlocked_at.isoformat() if ach.unlocked_at else None,
  }


async def get_gamification_profile(user_id: int) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  total_documents = 0
  total_exercises = await PracticeAttempts.filter(user_id=user_id).count()

  summaries = 0

  attempts = await PracticeAttempts.filter(user_id=user_id).values("score")
  if attempts:
    avg_score = round(
      sum(a["score"] for a in attempts if a["score"] is not None) / len(attempts), 2
    )
  else:
    avg_score = 0.0

  achievement_rows = await GainedAchievements.filter(user_id=user_id).all()

  level, xp_in_level, xp_needed_for_next = _compute_level_progress(user.xp)

  return {
    "xp": user.xp,
    "level": level,
    "xp_in_level": xp_in_level,
    "xp_needed_for_next": xp_needed_for_next,
    "rank_tier": compute_rank_tier(user.xp),
    "streak": user.streak,
    "max_streak": user.max_streak,
    "total_documents": total_documents,
    "total_exercises": total_exercises,
    "total_summaries": summaries,
    "avg_score": avg_score,
    "achievements": [_serialize_achievement(a) for a in achievement_rows],
  }


async def get_achievements(user_id: int) -> dict:
  achievements = await GainedAchievements.filter(user_id=user_id).all()
  return {
    "status": "success",
    "message": "Achievements fetched",
    "data": [_serialize_achievement(a) for a in achievements],
  }


async def unlock_achievement(user_id: int, achievement_key: str) -> dict | None:
  definition = ACHIEVEMENTS_MAP.get(achievement_key)
  if not definition:
    return None

  existing = await GainedAchievements.get_or_none(
    user_id=user_id, achievement_key=achievement_key
  )
  if existing:
    return _serialize_achievement(existing)

  ach = await GainedAchievements.create(
    user_id=user_id,
    achievement_key=achievement_key,
    title=definition["title"],
    description=definition["description"],
    icon=definition["icon"],
  )

  try:
    from app.controllers.notifications_controller import create_notification

    await create_notification(
      user_id=user_id,
      notification_type="ACHIEVEMENT_UNLOCKED",
      title="Pencapaian Baru Terbuka!",
      message=f"Selamat! Anda membuka pencapaian '{definition['title']}': {definition['description']}",
      data={"achievement_key": achievement_key, "title": definition["title"]},
    )
  except Exception:
    pass

  return _serialize_achievement(ach)


async def add_xp(user_id: int, amount: int) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    return {"status": "error", "message": "User not found"}

  old_tier = compute_rank_tier(user.xp)
  old_level = compute_level(user.xp)
  user.xp += amount
  await user.save()
  new_tier = compute_rank_tier(user.xp)
  new_level = compute_level(user.xp)

  # Kirim notifikasi Naik Level
  if new_level > old_level:
    try:
      from app.controllers.notifications_controller import create_notification

      await create_notification(
        user_id=user_id,
        notification_type="LEVEL_UP",
        title="Naik Level!",
        message=f"Selamat! Level Anda naik dari {old_level} ke {new_level}.",
        data={"old_level": old_level, "new_level": new_level},
      )
    except Exception:
      pass

  # Kirim notifikasi Rank Naik
  tier_order = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "DIAMOND"]
  if new_tier != old_tier and tier_order.index(new_tier) > tier_order.index(old_tier):
    try:
      from app.controllers.notifications_controller import create_notification

      await create_notification(
        user_id=user_id,
        notification_type="RANK_UP",
        title="Rank Naik!",
        message=f"Luar biasa! Peringkat Anda naik dari {old_tier} ke {new_tier}.",
        data={"old_tier": old_tier, "new_tier": new_tier},
      )
    except Exception:
      pass

  unlocked_achievements = []

  # XP milestone checks
  xp_milestones = [500, 2000, 5000, 10000]
  for milestone in xp_milestones:
    if user.xp >= milestone:
      key = f"xp_{milestone}"
      result = await unlock_achievement(user_id, key)
      if result:
        unlocked_achievements.append(result)

  # Level milestone checks
  level_milestones = [5, 10, 25, 50]
  for milestone in level_milestones:
    if new_level >= milestone:
      key = f"level_{milestone}"
      result = await unlock_achievement(user_id, key)
      if result:
        unlocked_achievements.append(result)

  # Rank tier checks
  tier_to_key = {
    "SILVER": "rank_silver",
    "GOLD": "rank_gold",
    "PLATINUM": "rank_platinum",
    "DIAMOND": "rank_diamond",
  }
  if new_tier in tier_to_key:
    result = await unlock_achievement(user_id, tier_to_key[new_tier])
    if result:
      unlocked_achievements.append(result)

  return {
    "status": "success",
    "message": f"{amount} XP added",
    "data": {
      "xp": user.xp,
      "level": new_level,
      "rank_tier": new_tier,
      "tier_up": new_tier != old_tier,
    },
    "unlocked_achievements": unlocked_achievements,
  }


async def update_daily_streak(user_id: int) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    return {"status": "error", "message": "User not found"}

  today = date.today()

  if user.last_activity_date == today:
    return {
      "status": "success",
      "message": "Already active today",
      "data": {"streak": user.streak, "max_streak": user.max_streak},
    }

  if user.last_activity_date is None:
    user.streak = 1
  else:
    delta = (today - user.last_activity_date).days
    if delta == 1:
      user.streak += 1
    else:
      user.streak = 1

  if user.streak > user.max_streak:
    user.max_streak = user.streak

  user.last_activity_date = today
  await user.save()

  # Kirim notifikasi streak aktif
  if user.streak > 0:
    try:
      from app.controllers.notifications_controller import create_notification

      await create_notification(
        user_id=user_id,
        notification_type="STREAK_ACTIVE",
        title="Streak Aktif!",
        message=f"Hebat! Streak harian Anda aktif. Pertahankan hingga {user.streak} hari!",
        data={"streak": user.streak},
      )
    except Exception:
      pass

  unlocked_achievements = []

  # Streak milestone checks
  streak_milestones = [3, 7, 30, 60, 100]
  for milestone in streak_milestones:
    if user.streak >= milestone:
      key = f"streak_{milestone}"
      result = await unlock_achievement(user_id, key)
      if result:
        unlocked_achievements.append(result)

  # Max streak milestone checks
  max_streak_milestones = [10, 30, 50]
  for milestone in max_streak_milestones:
    if user.max_streak >= milestone:
      key = f"max_streak_{milestone}"
      result = await unlock_achievement(user_id, key)
      if result:
        unlocked_achievements.append(result)

  return {
    "status": "success",
    "message": "Streak updated",
    "data": {"streak": user.streak, "max_streak": user.max_streak},
    "unlocked_achievements": unlocked_achievements,
  }


async def check_and_unlock_achievements(user_id: int) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    return {"status": "error", "message": "User not found"}

  unlocked = []

  total_documents = 0

  # --- Exercise achievements ---
  total_exercises = await PracticeAttempts.filter(user_id=user_id).count()
  ex_milestones = [1, 10, 50, 100, 200, 500]
  for milestone in ex_milestones:
    if total_exercises >= milestone:
      key = "first_practice" if milestone == 1 else f"exercises_{milestone}"
      result = await unlock_achievement(user_id, key)
      if result:
        unlocked.append(result)

  summaries = 0

  # --- Score achievements ---
  # Perfect score (any single attempt with 100%)
  perfect = await PracticeAttempts.filter(user_id=user_id, score=100.00).first()
  if perfect:
    result = await unlock_achievement(user_id, "perfect_score")
    if result:
      unlocked.append(result)

  # Average score achievements
  attempts = await PracticeAttempts.filter(user_id=user_id).values("score")
  if attempts:
    scores = [a["score"] for a in attempts if a["score"] is not None]
    if scores:
      avg_score = sum(scores) / len(scores)
      avg_milestones = [80, 90, 100]
      for milestone in avg_milestones:
        if avg_score >= milestone:
          result = await unlock_achievement(user_id, f"avg_score_{milestone}")
          if result:
            unlocked.append(result)

  # --- Streak achievements ---
  streak_milestones = [3, 7, 30, 60, 100]
  for milestone in streak_milestones:
    if user.streak >= milestone:
      result = await unlock_achievement(user_id, f"streak_{milestone}")
      if result:
        unlocked.append(result)

  # --- Max streak achievements ---
  max_streak_milestones = [10, 30, 50]
  for milestone in max_streak_milestones:
    if user.max_streak >= milestone:
      result = await unlock_achievement(user_id, f"max_streak_{milestone}")
      if result:
        unlocked.append(result)

  # --- XP achievements ---
  xp_milestones = [500, 2000, 5000, 10000]
  for milestone in xp_milestones:
    if user.xp >= milestone:
      result = await unlock_achievement(user_id, f"xp_{milestone}")
      if result:
        unlocked.append(result)

  # --- Level achievements ---
  level = compute_level(user.xp)
  level_milestones = [5, 10, 25, 50]
  for milestone in level_milestones:
    if level >= milestone:
      result = await unlock_achievement(user_id, f"level_{milestone}")
      if result:
        unlocked.append(result)

  # --- Rank tier achievements ---
  tier = compute_rank_tier(user.xp)
  tier_to_key = {
    "SILVER": "rank_silver",
    "GOLD": "rank_gold",
    "PLATINUM": "rank_platinum",
    "DIAMOND": "rank_diamond",
  }
  if tier in tier_to_key:
    result = await unlock_achievement(user_id, tier_to_key[tier])
    if result:
      unlocked.append(result)

  return {
    "status": "success",
    "message": "Achievements checked",
    "data": unlocked,
  }
