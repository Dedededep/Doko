
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv


# Load backend environment variables
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


# PostgreSQL Connection
def get_connection():

    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL not found in backend/.env")

    connection = psycopg.connect(
        database_url,
        row_factory=dict_row,
        connect_timeout=10
    )

    return connection


# Initialize PostgreSQL Database
def init_db():

    connection = get_connection()

    try:
        with connection.cursor() as cursor:

            # Users
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    is_verified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)

            # User Profile Fields
            cursor.execute("""
                ALTER TABLE users
                ADD COLUMN IF NOT EXISTS username TEXT
            """)

            cursor.execute("""
                ALTER TABLE users
                ADD COLUMN IF NOT EXISTS bio TEXT NOT NULL DEFAULT ''
            """)

            cursor.execute("""
                ALTER TABLE users
                ADD COLUMN IF NOT EXISTS avatar_url TEXT
            """)

            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS users_username_unique
                ON users (LOWER(username))
                WHERE username IS NOT NULL
            """)

            # Email Verification Tokens
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS email_verification_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id)
                        ON DELETE CASCADE,
                    expires_at TEXT NOT NULL,
                    used_at TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            # Conversations
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT REFERENCES users(id)
                        ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

                        # Friend Requests
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS friend_requests (
                    id TEXT PRIMARY KEY,
                    sender_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    receiver_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN (
                            'pending', 'accepted', 'rejected',
                            'cancelled', 'removed'
                        )),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK (sender_id <> receiver_id)
                )
            """)

            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                friend_requests_one_pending_pair
                ON friend_requests (
                    LEAST(sender_id, receiver_id),
                    GREATEST(sender_id, receiver_id)
                )
                WHERE status = 'pending'
            """)

            # Messages
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id BIGSERIAL PRIMARY KEY,
                    conversation_id TEXT NOT NULL
                        REFERENCES conversations(id)
                        ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)


            # Automatically Rename Old Conversations
            cursor.execute("""
                UPDATE conversations
                SET title = (
                    SELECT LEFT(
                        TRIM(REPLACE(messages.content, CHR(10), ' ')),
                        40
                    )
                    FROM messages
                    WHERE messages.conversation_id = conversations.id
                    AND messages.role = 'user'
                    ORDER BY messages.id ASC
                    LIMIT 1
                )
                WHERE title = 'New Chat'
                AND EXISTS (
                    SELECT 1
                    FROM messages
                    WHERE messages.conversation_id = conversations.id
                    AND messages.role = 'user'
                )
            """)

        connection.commit()
        print("DOKO PostgreSQL Database Initialized Successfully!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
