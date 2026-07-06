from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `mock_tests`
    ADD COLUMN `owner_user_id` BIGINT NULL,
    ADD COLUMN `generation_status` VARCHAR(30) NOT NULL DEFAULT 'READY',
    ADD COLUMN `generation_error` LONGTEXT NULL,
    ADD CONSTRAINT `fk_mock_tests_owner_user` FOREIGN KEY (`owner_user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL;
    """


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `mock_tests`
    DROP FOREIGN KEY `fk_mock_tests_owner_user`;

        ALTER TABLE `mock_tests`
    DROP COLUMN `owner_user_id`,
    DROP COLUMN `generation_status`,
    DROP COLUMN `generation_error`;
    """
