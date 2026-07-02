from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `user_material_progress` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `last_opened_page` INT,
    `last_opened_tab` VARCHAR(30),
    `read_percentage` DECIMAL(5,2) NOT NULL DEFAULT 0,
    `total_chat_count` INT NOT NULL DEFAULT 0,
    `total_practice_attempts` INT NOT NULL DEFAULT 0,
    `last_accessed_at` DATETIME(6),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_user_materi_user_id_4f1164` (`user_id`, `material_id`),
    CONSTRAINT `fk_user_mat_study_ma_6a36c5df` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_user_mat_users_1a45c1bd` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `user_material_progress`;"""
