-- Migration: Add scopes column to users table
-- Date: 2026-02-10
-- Purpose: Fix auth API 500 error by adding missing scopes column

-- Add scopes column if it doesn't exist
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 
        FROM information_schema.columns 
        WHERE table_name = 'users' 
        AND column_name = 'scopes'
    ) THEN
        ALTER TABLE users 
        ADD COLUMN scopes TEXT DEFAULT '[]' NOT NULL;
        
        RAISE NOTICE 'Added scopes column to users table';
    ELSE
        RAISE NOTICE 'scopes column already exists';
    END IF;
END $$;

-- Add last_login alias if needed
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 
        FROM information_schema.columns 
        WHERE table_name = 'users' 
        AND column_name = 'last_login'
    ) THEN
        ALTER TABLE users 
        ADD COLUMN last_login TIMESTAMPTZ;
        
        -- Copy data from last_login_at if it exists
        IF EXISTS (
            SELECT 1 
            FROM information_schema.columns 
            WHERE table_name = 'users' 
            AND column_name = 'last_login_at'
        ) THEN
            UPDATE users SET last_login = last_login_at WHERE last_login_at IS NOT NULL;
        END IF;
        
        RAISE NOTICE 'Added last_login column to users table';
    ELSE
        RAISE NOTICE 'last_login column already exists';
    END IF;
END $$;

-- Update existing users with default scopes based on role
UPDATE users 
SET scopes = CASE 
    WHEN is_superuser = true THEN '["admin:read", "admin:write", "trade:read", "trade:write", "read"]'
    WHEN username = 'trader' THEN '["trade:read", "trade:write", "read"]'
    ELSE '["read"]'
END
WHERE scopes = '[]' OR scopes IS NULL;

SELECT 'Migration completed successfully' AS status;
