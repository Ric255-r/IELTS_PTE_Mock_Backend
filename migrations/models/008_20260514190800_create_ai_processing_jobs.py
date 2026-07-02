from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `ai_processing_jobs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `job_type` VARCHAR(30) NOT NULL,
    `status` VARCHAR(15) NOT NULL DEFAULT 'PENDING',
    `current_step` VARCHAR(255),
    `progress_percentage` SMALLINT NOT NULL DEFAULT 0,
    `started_at` DATETIME(6),
    `finished_at` DATETIME(6),
    `error_message` LONGTEXT,
    `metadata` JSON,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_ai_proce_study_ma_a3b5a6a3` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ai_proce_users_6d243c67` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
    KEY `idx_ai_processi_materia_245eac` (`material_id`, `status`)
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `ai_processing_jobs`;"""
