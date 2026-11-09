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

    # Conversations table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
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