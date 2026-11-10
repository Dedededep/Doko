import sqlite3
from pathlib import Path

# Database file location
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "doko.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    connection = get_connection()

    cursor = connection.cursor()
        # Users table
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

    # Conversations table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            user_id TEXT,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
        # Add user_id to existing conversations table
    cursor.execute("PRAGMA table_info(conversations)")

    columns = [
        column["name"]
        for column in cursor.fetchall()
    ]

    if "user_id" not in columns:
        cursor.execute("""
            ALTER TABLE conversations
            ADD COLUMN user_id TEXT REFERENCES users(id)
            ON DELETE CASCADE
        """)

    # Messages table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id)
            REFERENCES conversations(id)
            ON DELETE CASCADE
        )
    """)

    # Automatically Rename Old Conversations
    cursor.execute("""
        UPDATE conversations
        SET title = (
            SELECT SUBSTR(
                TRIM(REPLACE(messages.content, CHAR(10), ' ')),
                1,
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
    connection.close()