from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `practice_answers` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `essay_answer` LONGTEXT,
    `is_correct` BOOL,
    `score` DECIMAL(5,2),
    `ai_feedback` LONGTEXT,
    `ai_explanation` LONGTEXT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `attempt_id` BIGINT NOT NULL,
    `question_id` BIGINT NOT NULL,
    `selected_option_id` BIGINT,
    UNIQUE KEY `uid_practice_an_attempt_e079e7` (`attempt_id`, `question_id`),
    CONSTRAINT `fk_practice_practice_5042592b` FOREIGN KEY (`attempt_id`) REFERENCES `practice_attempts` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_practice_practice_21b27760` FOREIGN KEY (`question_id`) REFERENCES `practice_questions` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_practice_practice_6c222c54` FOREIGN KEY (`selected_option_id`) REFERENCES `practice_question_options` (`id`) ON DELETE SET NULL
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `practice_answers`;"""
