from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `material_chunk_embeddings` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `provider` VARCHAR(20) NOT NULL,
    `model` VARCHAR(100) NOT NULL,
    `embedding` JSON NOT NULL,
    `dimensions` INT NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `chunk_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_material_ch_chunk_i_6521d8` (`chunk_id`, `provider`, `model`),
    CONSTRAINT `fk_material_material_af3d4d9e` FOREIGN KEY (`chunk_id`) REFERENCES `material_chunks` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `material_chunk_embeddings`;"""
