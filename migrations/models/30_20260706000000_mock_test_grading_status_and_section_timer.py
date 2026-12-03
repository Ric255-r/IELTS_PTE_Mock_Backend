from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `user_answers`
    ADD COLUMN `grading_status` VARCHAR(20) NOT NULL DEFAULT 'NOT_REQUIRED';

        ALTER TABLE `section_attempts`
    ADD COLUMN `current_question_id` BIGINT NULL,
    ADD COLUMN `remaining_seconds` INT NULL,
    ADD COLUMN `timer_started_at` DATETIME(6) NULL,
    ADD COLUMN `last_activity_at` DATETIME(6) NULL;
    """


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `section_attempts`
    DROP COLUMN `current_question_id`,
    DROP COLUMN `remaining_seconds`,
    DROP COLUMN `timer_started_at`,
    DROP COLUMN `last_activity_at`;

        ALTER TABLE `user_answers`
    DROP COLUMN `grading_status`;
    """
