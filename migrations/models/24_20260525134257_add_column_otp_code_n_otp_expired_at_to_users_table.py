from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` ADD `otp_code` VARCHAR(6);
        ALTER TABLE `users` ADD `otp_expired_at` DATETIME(6);
        ALTER TABLE `users` ALTER COLUMN `is_active` SET DEFAULT 0;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` DROP COLUMN `otp_code`;
        ALTER TABLE `users` DROP COLUMN `otp_expired_at`;
        ALTER TABLE `users` ALTER COLUMN `is_active` SET DEFAULT 1;"""
