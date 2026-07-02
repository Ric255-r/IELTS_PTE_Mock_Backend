from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` ADD `notify_practice` BOOL NOT NULL DEFAULT 1;
        ALTER TABLE `users` ADD `notify_support` BOOL NOT NULL DEFAULT 1;
        ALTER TABLE `users` ADD `notify_gamification` BOOL NOT NULL DEFAULT 1;
        ALTER TABLE `users` ADD `notify_ai` BOOL NOT NULL DEFAULT 1;
        ALTER TABLE `users` ADD `notify_reminder` BOOL NOT NULL DEFAULT 1;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` DROP COLUMN `notify_practice`;
        ALTER TABLE `users` DROP COLUMN `notify_support`;
        ALTER TABLE `users` DROP COLUMN `notify_gamification`;
        ALTER TABLE `users` DROP COLUMN `notify_ai`;
        ALTER TABLE `users` DROP COLUMN `notify_reminder`;"""
