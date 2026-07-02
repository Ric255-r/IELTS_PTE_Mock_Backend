from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `flashcard_decks` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `title` VARCHAR(255) NOT NULL,
    `total_cards` SMALLINT NOT NULL DEFAULT 0,
    `page_start` INT,
    `page_end` INT,
    `source_type` VARCHAR(20) NOT NULL DEFAULT 'ORIGINAL_DOCUMENT',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `material_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_flashcar_study_ma_e5b168e7` FOREIGN KEY (`material_id`) REFERENCES `study_materials` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_flashcar_users_277a9776` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;
        CREATE TABLE IF NOT EXISTS `flashcards` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `front_content` LONGTEXT NOT NULL,
    `back_content` LONGTEXT NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `deck_id` BIGINT NOT NULL,
    CONSTRAINT `fk_flashcar_flashcar_28dbba2c` FOREIGN KEY (`deck_id`) REFERENCES `flashcard_decks` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;
        CREATE TABLE IF NOT EXISTS `user_flashcard_progress` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `status` VARCHAR(15) NOT NULL DEFAULT 'BELUM_PAHAM',
    `repetitions` SMALLINT NOT NULL DEFAULT 0,
    `last_reviewed_at` DATETIME(6),
    `next_review_at` DATETIME(6),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `flashcard_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_user_flashc_user_id_c28c6e` (`user_id`, `flashcard_id`),
    CONSTRAINT `fk_user_fla_flashcar_12756859` FOREIGN KEY (`flashcard_id`) REFERENCES `flashcards` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_user_fla_users_42049af8` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `flashcard_decks`;
        DROP TABLE IF EXISTS `flashcards`;
        DROP TABLE IF EXISTS `user_flashcard_progress`;"""
