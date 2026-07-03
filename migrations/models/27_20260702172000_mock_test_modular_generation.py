from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `audio_sources` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `title` VARCHAR(255) NOT NULL,
    `topic` VARCHAR(255),
    `source` VARCHAR(100) NOT NULL,
    `source_url` VARCHAR(1000),
    `audio_url` VARCHAR(1000),
    `transcript` LONGTEXT,
    `transcript_source` VARCHAR(255),
    `duration_seconds` INT,
    `accent` VARCHAR(100),
    `cefr_level` VARCHAR(20),
    `ielts_band` DECIMAL(3,1),
    `language` VARCHAR(50) NOT NULL DEFAULT 'en',
    `license` VARCHAR(255),
    `metadata` JSON,
    `is_active` BOOL NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `reading_passages` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `title` VARCHAR(255) NOT NULL,
    `passage_text` LONGTEXT NOT NULL,
    `passage_number` INT NOT NULL,
    `topic` VARCHAR(255),
    `word_count` INT NOT NULL DEFAULT 0,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `mock_test_id` BIGINT NOT NULL,
    CONSTRAINT `fk_reading_mock_tests` FOREIGN KEY (`mock_test_id`) REFERENCES `mock_tests` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `writing_tasks` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `task_number` INT NOT NULL,
    `task_type` VARCHAR(50) NOT NULL,
    `prompt_text` LONGTEXT NOT NULL,
    `visual_description` LONGTEXT,
    `model_answer` LONGTEXT,
    `word_limit` INT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `mock_test_id` BIGINT NOT NULL,
    CONSTRAINT `fk_writing_mock_tests` FOREIGN KEY (`mock_test_id`) REFERENCES `mock_tests` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `speaking_prompts` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `part_number` INT NOT NULL,
    `prompt_type` VARCHAR(50) NOT NULL,
    `prompt_text` LONGTEXT NOT NULL,
    `follow_up_questions` JSON,
    `preparation_seconds` INT,
    `speaking_seconds` INT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `mock_test_id` BIGINT NOT NULL,
    CONSTRAINT `fk_speaking_mock_tests` FOREIGN KEY (`mock_test_id`) REFERENCES `mock_tests` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        ALTER TABLE `test_questions`
    ADD COLUMN `reading_passage_id` BIGINT NULL,
    ADD COLUMN `audio_source_id` BIGINT NULL,
    ADD COLUMN `writing_task_id` BIGINT NULL,
    ADD COLUMN `speaking_prompt_id` BIGINT NULL,
    ADD CONSTRAINT `fk_question_reading_passage` FOREIGN KEY (`reading_passage_id`) REFERENCES `reading_passages` (`id`) ON DELETE SET NULL,
    ADD CONSTRAINT `fk_question_audio_source` FOREIGN KEY (`audio_source_id`) REFERENCES `audio_sources` (`id`) ON DELETE SET NULL,
    ADD CONSTRAINT `fk_question_writing_task` FOREIGN KEY (`writing_task_id`) REFERENCES `writing_tasks` (`id`) ON DELETE SET NULL,
    ADD CONSTRAINT `fk_question_speaking_prompt` FOREIGN KEY (`speaking_prompt_id`) REFERENCES `speaking_prompts` (`id`) ON DELETE SET NULL;
    """


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `test_questions`
    DROP FOREIGN KEY `fk_question_reading_passage`,
    DROP FOREIGN KEY `fk_question_audio_source`,
    DROP FOREIGN KEY `fk_question_writing_task`,
    DROP FOREIGN KEY `fk_question_speaking_prompt`;

        ALTER TABLE `test_questions`
    DROP COLUMN `reading_passage_id`,
    DROP COLUMN `audio_source_id`,
    DROP COLUMN `writing_task_id`,
    DROP COLUMN `speaking_prompt_id`;

        DROP TABLE IF EXISTS `speaking_prompts`;
        DROP TABLE IF EXISTS `writing_tasks`;
        DROP TABLE IF EXISTS `reading_passages`;
        DROP TABLE IF EXISTS `audio_sources`;
    """
