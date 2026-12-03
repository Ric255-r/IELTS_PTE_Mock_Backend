from tortoise import BaseDBAsyncClient


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `app_settings` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `setting_key` VARCHAR(100) NOT NULL UNIQUE,
    `setting_value` LONGTEXT NOT NULL,
    `value_type` VARCHAR(30) NOT NULL DEFAULT 'boolean',
    `description` VARCHAR(255) NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)
) CHARACTER SET utf8mb4;

        INSERT IGNORE INTO `app_settings` (`setting_key`, `setting_value`, `value_type`, `description`)
VALUES (
    'mock_test_strict_navigation',
    'false',
    'boolean',
    'Toggle mode navigasi ketat pada Mock Test (true = tidak bisa kembali/lompat soal dan sesi sebelumnya)'
);
    """


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `app_settings`;
    """
