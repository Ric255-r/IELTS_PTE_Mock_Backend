from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `material_feedbacks` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `feedback_type` VARCHAR(30) NOT NULL,
    `message` LONGTEXT,
    `status` VARCHAR(15) NOT NULL DEFAULT 'OPEN',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    `related_chat_message_id` BIGINT,
    `related_question_id` BIGINT,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_material_study_ma_80899c6e` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_material_ai_chat__9e50bba6` FOREIGN KEY (`related_chat_message_id`) REFERENCES `ai_chat_messages` (`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_material_practice_0c044c21` FOREIGN KEY (`related_question_id`) REFERENCES `practice_questions` (`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_material_users_bc108c78` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `material_feedbacks`;"""
