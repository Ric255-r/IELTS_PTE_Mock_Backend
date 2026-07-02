from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `ai_chat_practice_messages` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `role` VARCHAR(15) NOT NULL,
    `content` LONGTEXT NOT NULL,
    `provider` VARCHAR(20),
    `model` VARCHAR(100),
    `prompt_tokens` INT,
    `completion_tokens` INT,
    `total_tokens` INT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `session_id` BIGINT NOT NULL,
    CONSTRAINT `fk_ai_chat__ai_chat__127eecc8` FOREIGN KEY (`session_id`) REFERENCES `ai_chat_practice_sessions` (`id`) ON DELETE CASCADE,
    KEY `idx_ai_chat_pra_session_79aebe` (`session_id`)
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `ai_chat_practice_messages`;"""
