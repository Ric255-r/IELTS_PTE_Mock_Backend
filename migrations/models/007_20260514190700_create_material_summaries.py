from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `material_summaries` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `summary_type` VARCHAR(20) NOT NULL DEFAULT 'DETAILED',
    `title` VARCHAR(255),
    `content` LONGTEXT NOT NULL,
    `provider` VARCHAR(20) NOT NULL,
    `model` VARCHAR(100) NOT NULL,
    `prompt_tokens` INT,
    `completion_tokens` INT,
    `total_tokens` INT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    CONSTRAINT `fk_material_study_ma_c592beda` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    KEY `idx_material_su_materia_e53fa2` (`material_id`)
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `material_summaries`;"""
