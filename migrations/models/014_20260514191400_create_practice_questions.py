from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `practice_questions` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `question_type` VARCHAR(20) NOT NULL,
    `question_text` LONGTEXT NOT NULL,
    `explanation` LONGTEXT,
    `difficulty` VARCHAR(15) NOT NULL DEFAULT 'MEDIUM',
    `order_number` INT NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    `practice_set_id` BIGINT NOT NULL,
    `source_chunk_id` BIGINT,
    CONSTRAINT `fk_practice_study_ma_24cd30ae` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_practice_practice_1e27ae51` FOREIGN KEY (`practice_set_id`) REFERENCES `practice_sets` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_practice_material_96ee3ed6` FOREIGN KEY (`source_chunk_id`) REFERENCES `material_chunks` (`id`) ON DELETE SET NULL
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `practice_questions`;"""
