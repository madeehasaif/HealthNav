CREATE DATABASE IF NOT EXISTS healthnav
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
    
USE healthnav;
SELECT 'HealthNav database is ready. Tables are created by setup.bat (Django migrations).' AS status;
