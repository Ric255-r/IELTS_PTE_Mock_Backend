from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `mock_test_attempts`
    ADD COLUMN `current_section_type` VARCHAR(30) NULL,
    ADD COLUMN `current_question_id` BIGINT NULL,
    ADD COLUMN `remaining_seconds` INT NULL,
    ADD COLUMN `timer_started_at` DATETIME(6) NULL,
    ADD COLUMN `last_activity_at` DATETIME(6) NULL;

        CREATE TABLE IF NOT EXISTS `mock_test_generation_jobs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `test_type` VARCHAR(20) NOT NULL,
    `difficulty` VARCHAR(30) NOT NULL,
    `topic` VARCHAR(255),
    `status` VARCHAR(30) NOT NULL DEFAULT 'QUEUED',
    `progress_percent` INT NOT NULL DEFAULT 0,
    `current_step` VARCHAR(100),
    `generated_sections` JSON,
    `failed_sections` JSON,
    `quality_errors` JSON,
    `error_message` LONGTEXT,
    `metadata` JSON,
    `started_at` DATETIME(6),
    `completed_at` DATETIME(6),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    `mock_test_id` BIGINT NULL,
    CONSTRAINT `fk_generation_jobs_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_generation_jobs_mock_test` FOREIGN KEY (`mock_test_id`) REFERENCES `mock_tests` (`id`) ON DELETE SET NULL
) CHARACTER SET utf8mb4;
    """


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `mock_test_generation_jobs`;

        ALTER TABLE `mock_test_attempts`
    DROP COLUMN `current_section_type`,
    DROP COLUMN `current_question_id`,
    DROP COLUMN `remaining_seconds`,
    DROP COLUMN `timer_started_at`,
    DROP COLUMN `last_activity_at`;
    """
