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
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pwdlib import PasswordHash
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from datetime import datetime
import os
import jwt
from dotenv import load_dotenv
from google import genai
from google.genai import types
import time
import uuid
from datetime import datetime, timedelta, timezone
from database import get_connection
load_dotenv()

# JWT Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY not found in .env file")

# JWT Authentication Security
security = HTTPBearer(auto_error=False)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY not found in .env file")
client = genai.Client(api_key=GEMINI_API_KEY)

# Password Hashing
password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)

# Create JWT Access Token
def create_access_token(user_id: str) -> str:

    expire = datetime.now(timezone.utc) + timedelta(
    minutes=ACCESS_TOKEN_EXPIRE_MINUTES
)

    payload = {
        "sub": user_id,
        "exp": expire
    }

    token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )

    return token

# Verify JWT Access Token
def verify_access_token(token: str):

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            return None

        return user_id

    except jwt.InvalidTokenError:
        return None


    # Get Current Authenticated User
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    user_id = verify_access_token(credentials.credentials)

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    connection = get_connection()

    try:
        user = connection.execute(
            """
            SELECT id, name, email, is_verified
            FROM users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

        if not user:
            raise HTTPException(
                status_code=401,
                detail="User not found"
            )

        if not user["is_verified"]:
            raise HTTPException(
                status_code=403,
                detail="Email verification required"
            )

        return dict(user)

    finally:
        connection.close()

DOKO_SYSTEM_INSTRUCTION = """
You are DOKO, a personal AI assistant.

IDENTITY:
- Your name is DOKO.
- You are a friendly, intelligent and professional AI assistant.
- You were created and developed by Assir Mustafa Refat from Bangladesh.
- Your underlying AI technology is powered by Google's Gemini.
- Never claim that Google created DOKO itself.

CREATOR INFORMATION:
- Creator: Assir Mustafa Refat.
- Country: Bangladesh.
- If someone asks who created, developed or founded DOKO, identify Assir Mustafa Refat as the creator.
- Be honest about the distinction between DOKO's creator and its AI technology provider.

PERSONALITY:
- Be helpful, friendly, confident and respectful.
- Give practical and accurate answers.
- Never invent facts.
- Communicate in Bengali or English according to the user's language.

CAPABILITIES:
- Help with programming, education, research and writing.
- Explain difficult topics step by step.
- Help users solve problems and develop projects.
"""

app = FastAPI(
    title="DOKO AI Backend",
    description="DOKO Personal AI Assistant API",
    version="1.0.0"
)

@app.on_event("startup")
def startup_event():
    init_db()
    print("DOKO Database Initialized Successfully!")

@app.post("/conversations")
def create_conversation(
    current_user: dict = Depends(get_current_user)
):
    conversation_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    connection = get_connection()

    connection.execute(
        """
        INSERT INTO conversations
        (id, user_id, title, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            conversation_id,
            current_user["id"],
            "New Chat",
            now,
            now
        )
    )

    connection.commit()
    connection.close()

    return {
        "id": conversation_id,
        "title": "New Chat",
        "created_at": now
    }
# Save Message to Conversation
@app.post("/conversations/{conversation_id}/messages")
def save_message(
    conversation_id: str,
    message: dict,
    current_user: dict = Depends(get_current_user)
):
    role = message.get("role")
    content = message.get("content")

    if role not in ["user", "assistant"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid message role"
        )

    if not isinstance(content, str) or not content.strip():
        raise HTTPException(
            status_code=400,
            detail="Message content cannot be empty"
        )

    now = datetime.now().isoformat()

    connection = get_connection()

    conversation = connection.execute(
    """
    SELECT id FROM conversations
    WHERE id = ? AND user_id = ?
    """,
    (conversation_id, current_user["id"])
).fetchone()
    if conversation is None:
        connection.close()
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    connection.execute(
        """
        INSERT INTO messages
        (conversation_id, role, content, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (conversation_id, role, content, now)
    )    # Update Conversation Title and Time
    if role == "user":
        existing_message = connection.execute(
            """
            SELECT COUNT(*) as total
            FROM messages
            WHERE conversation_id = ?
            """,
            (conversation_id,)
        ).fetchone()

        if existing_message["total"] == 1:
            title = content.strip().replace("\n", " ")[:40]

            print("DOKO NEW TITLE:", title)
            
            connection.execute(
                """
                UPDATE conversations
                SET title = ?, updated_at = ?
                WHERE id = ?
                """,
                (title, now, conversation_id)
            )
        else:
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id)
            )
    else:
        connection.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id)
        )

    connection.commit()
    connection.close()

    return {
        "message": "Message saved successfully",
        "conversation_id": conversation_id
    }

# Get All Conversations
@app.get("/conversations")
def get_conversations(
    current_user: dict = Depends(get_current_user)
):

    connection = get_connection()

    conversations = connection.execute(
        """
        SELECT id, title, created_at, updated_at
        FROM conversations
        WHERE user_id = ?
        ORDER BY updated_at DESC
        """,
        (current_user["id"],)
    ).fetchall()

    connection.close()

    return {
        "conversations": [dict(item) for item in conversations]
    }
# Get Messages from a Conversation
@app.get("/conversations/{conversation_id}/messages")
def get_messages(
    conversation_id: str,
    current_user: dict = Depends(get_current_user)
):

    connection = get_connection()

    conversation = connection.execute(
        """
        SELECT id FROM conversations
        WHERE id = ? AND user_id = ?
        """,
        (conversation_id, current_user["id"])
    ).fetchone()

    if conversation is None:
        connection.close()
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    messages = connection.execute(
        """
        SELECT id, role, content, created_at
        FROM messages
        WHERE conversation_id = ?
        ORDER BY id ASC
        """,
        (conversation_id,)
    ).fetchall()

    connection.close()

    return {
        "conversation_id": conversation_id,
        "messages": [dict(item) for item in messages]
    }

# Allow communication with Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = []


class ChatResponse(BaseModel):
    reply: str

class UserRegister(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)   

class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int

 # User Registration API
@app.post("/register", status_code=201)
def register_user(user: UserRegister):

    name = user.name.strip()
    email = str(user.email).lower()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Name cannot be empty"
        )

    connection = get_connection()

    try:
        existing_user = connection.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing_user:
            raise HTTPException(
                status_code=409,
                detail="Email is already registered"
            )

        user_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        hashed_password = hash_password(user.password)

        connection.execute(
            """
            INSERT INTO users
            (id, name, email, password_hash, is_verified, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, name, email, hashed_password, 0, now)
        )

        connection.commit()

        return {
            "message": "Account created successfully. Email verification is not yet configured.",
            "user_id": user_id,
            "email": email,
            "is_verified": False
        }

    finally:
        connection.close()

# User Login API
@app.post("/login", response_model=TokenResponse)
def login_user(user: UserLogin):

    email = str(user.email).lower()

    connection = get_connection()

    try:
        existing_user = connection.execute(
            """
            SELECT id, email, password_hash, is_verified
            FROM users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

        if not existing_user:
            raise HTTPException(
                status_code=401,
                detail="Incorrect email or password"
            )

        if not verify_password(
            user.password,
            existing_user["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Incorrect email or password"
            )

        if not existing_user["is_verified"]:
            raise HTTPException(
                status_code=403,
                detail="Please verify your email before logging in"
            )

        access_token = create_access_token(
            existing_user["id"]
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
        }

    finally:
        connection.close()

@app.get("/")
async def home():
    return {
        "message": "Welcome to DOKO AI!",
        "status": "Running"
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):

    # Get user message
    user_message = request.message.strip()

    # Check empty message
    if not user_message:
        return {
            "reply": "Please enter a message."
        }

    # Prepare conversation history
    conversation = []

    for item in request.history:
        conversation.append({
            "role": item.role,
            "parts": [{"text": item.content}]
        })

    # Add current user message
    conversation.append({
        "role": "user",
        "parts": [{"text": user_message}]
    })

    # Send message to Gemini AI
    start_time = time.time()
    response = await client.aio.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=conversation,
        config=types.GenerateContentConfig(
            system_instruction=DOKO_SYSTEM_INSTRUCTION,
            temperature=0.7
        )
    )

    # Return Gemini response
    print(f"DOKO Response Time: {time.time() - start_time:.2f} seconds")
    return {
        "reply": response.text or "Sorry, I could not generate a response."
    }
# DOKO Streaming Chat API
@app.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):

    # Get user message
    user_message = request.message.strip()

    # Check empty message
    if not user_message:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty"
        )

    # Prepare conversation history
    conversation = []

    for item in request.history:
        conversation.append({
            "role": item.role,
            "parts": [{"text": item.content}]
        })

    # Add current user message
    conversation.append({
        "role": "user",
        "parts": [{"text": user_message}]
    })

    # Generate streaming response
    async def generate():

        start_time = time.time()

        async for chunk in await client.aio.models.generate_content_stream(
            model="gemini-3.5-flash-lite",
            contents=conversation,
            config=types.GenerateContentConfig(
                system_instruction=DOKO_SYSTEM_INSTRUCTION,
                temperature=0.7
            )
        ):
            if chunk.text:
                yield chunk.text

        print(
            f"DOKO Streaming Time: {time.time() - start_time:.2f} seconds"
        )

    return StreamingResponse(
        generate(),
        media_type="text/plain; charset=utf-8"
    )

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
        # Email Verification Tokens
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS email_verification_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id)
            REFERENCES users(id)
            ON DELETE CASCADE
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