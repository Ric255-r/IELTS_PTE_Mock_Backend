from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `ai_chat_practice_message_sources` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `similarity_score` DECIMAL(8,6),
    `rank_order` INT NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `chunk_id` BIGINT NOT NULL,
    `message_id` BIGINT NOT NULL,
    CONSTRAINT `fk_ai_chat__material_d3d1a901` FOREIGN KEY (`chunk_id`) REFERENCES `material_chunks` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ai_chat__ai_chat__56accdcc` FOREIGN KEY (`message_id`) REFERENCES `ai_chat_practice_messages` (`id`) ON DELETE CASCADE,
    KEY `idx_ai_chat_pra_message_b70565` (`message_id`)
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `ai_chat_practice_message_sources`;"""
