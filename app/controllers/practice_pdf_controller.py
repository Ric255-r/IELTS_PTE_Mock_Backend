from fastapi import HTTPException

async def generate_practice_set_pdf(user_id: int, practice_set_id: int):
    raise HTTPException(status_code=501, detail="PDF generation is disabled in the Mock Test version.")

async def generate_practice_attempt_pdf(user_id: int, attempt_id: int):
    raise HTTPException(status_code=501, detail="PDF generation is disabled in the Mock Test version.")
