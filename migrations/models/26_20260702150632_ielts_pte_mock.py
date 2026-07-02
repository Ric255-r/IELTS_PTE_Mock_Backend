from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `mock_tests` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `title` VARCHAR(255) NOT NULL,
    `test_type` VARCHAR(20) NOT NULL,
    `total_duration_minutes` INT NOT NULL DEFAULT 180,
    `is_active` BOOL NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `test_sections` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `section_type` VARCHAR(20) NOT NULL,
    `instructions` LONGTEXT,
    `duration_minutes` INT NOT NULL DEFAULT 30,
    `order_number` INT NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `mock_test_id` BIGINT NOT NULL,
    CONSTRAINT `fk_test_sec_mock_tes_122348fa` FOREIGN KEY (`mock_test_id`) REFERENCES `mock_tests` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `test_questions` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `question_type` VARCHAR(50) NOT NULL,
    `passage_text` LONGTEXT,
    `media_url` VARCHAR(500),
    `question_text` LONGTEXT NOT NULL,
    `sample_answer` LONGTEXT,
    `options` JSON,
    `order_number` INT NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `section_id` BIGINT NOT NULL,
    CONSTRAINT `fk_test_que_test_sec_9c804071` FOREIGN KEY (`section_id`) REFERENCES `test_sections` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `mock_test_attempts` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `started_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `completed_at` DATETIME(6),
    `status` VARCHAR(20) NOT NULL DEFAULT 'IN_PROGRESS',
    `overall_score` DECIMAL(5,2),
    `ai_feedback` LONGTEXT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `mock_test_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_mock_tes_mock_tes_11960fbb` FOREIGN KEY (`mock_test_id`) REFERENCES `mock_tests` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_mock_tes_users_f6c833af` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `section_attempts` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `section_type` VARCHAR(20) NOT NULL,
    `score` DECIMAL(5,2),
    `feedback` LONGTEXT,
    `status` VARCHAR(20) NOT NULL DEFAULT 'NOT_STARTED',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `test_attempt_id` BIGINT NOT NULL,
    CONSTRAINT `fk_section__mock_tes_3feb00a5` FOREIGN KEY (`test_attempt_id`) REFERENCES `mock_test_attempts` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

        CREATE TABLE IF NOT EXISTS `user_answers` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `user_answer_text` LONGTEXT,
    `user_audio_url` VARCHAR(500),
    `is_correct` BOOL,
    `score` DECIMAL(5,2),
    `ai_feedback` LONGTEXT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `question_id` BIGINT NOT NULL,
    `section_attempt_id` BIGINT NOT NULL,
    CONSTRAINT `fk_user_ans_test_que_ed11d314` FOREIGN KEY (`question_id`) REFERENCES `test_questions` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_user_ans_section__524045dc` FOREIGN KEY (`section_attempt_id`) REFERENCES `section_attempts` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `flashcard_decks` DROP COLUMN `last_studied_index`;
        DROP TABLE IF EXISTS `test_questions`;
        DROP TABLE IF EXISTS `mock_test_attempts`;
        DROP TABLE IF EXISTS `mock_tests`;
        DROP TABLE IF EXISTS `test_sections`;
        DROP TABLE IF EXISTS `section_attempts`;
        DROP TABLE IF EXISTS `user_answers`;"""
