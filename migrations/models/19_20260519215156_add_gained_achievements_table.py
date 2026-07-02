from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `gained_achievements` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `achievement_key` VARCHAR(100) NOT NULL,
    `title` VARCHAR(150) NOT NULL,
    `description` LONGTEXT,
    `icon` VARCHAR(50),
    `unlocked_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_gained_achi_user_id_fb0350` (`user_id`, `achievement_key`),
    CONSTRAINT `fk_gained_a_users_245ee253` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4;
        ALTER TABLE `users` ADD `max_streak` INT NOT NULL DEFAULT 0;
        ALTER TABLE `users` ADD `last_activity_date` DATE;
        ALTER TABLE `users` ADD `xp` INT NOT NULL DEFAULT 0;
        ALTER TABLE `users` ADD `streak` INT NOT NULL DEFAULT 0;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` DROP COLUMN `max_streak`;
        ALTER TABLE `users` DROP COLUMN `last_activity_date`;
        ALTER TABLE `users` DROP COLUMN `xp`;
        ALTER TABLE `users` DROP COLUMN `streak`;
        DROP TABLE IF EXISTS `gained_achievements`;"""
