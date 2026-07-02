from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `material_chunks` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `chunk_index` INT NOT NULL,
    `content` LONGTEXT NOT NULL,
    `token_count` INT,
    `char_count` INT,
    `start_page` INT,
    `end_page` INT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    `page_id` BIGINT,
    UNIQUE KEY `uid_material_ch_materia_4caf63` (`material_id`, `chunk_index`),
    CONSTRAINT `fk_material_study_ma_13f1ca5a` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_material_material_a223cc5f` FOREIGN KEY (`page_id`) REFERENCES `material_pages` (`id`) ON DELETE SET NULL,
    KEY `idx_material_ch_materia_67ee39` (`material_id`)
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `material_chunks`;"""
