from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `material_pages` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `page_number` INT NOT NULL,
    `extracted_text` LONGTEXT,
    `extraction_status` VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    `error_message` LONGTEXT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_material_pa_materia_df54f5` (`material_id`, `page_number`),
    CONSTRAINT `fk_material_study_ma_95ae9e86` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `material_pages`;"""
