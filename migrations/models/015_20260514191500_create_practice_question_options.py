from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `practice_question_options` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `option_label` VARCHAR(10) NOT NULL,
    `option_text` LONGTEXT NOT NULL,
    `is_correct` BOOL NOT NULL DEFAULT 0,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `question_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_practice_qu_questio_a6ef87` (`question_id`, `option_label`),
    CONSTRAINT `fk_practice_practice_068d0384` FOREIGN KEY (`question_id`) REFERENCES `practice_questions` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `practice_question_options`;"""
