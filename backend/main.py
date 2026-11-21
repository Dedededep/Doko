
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
import resend
import time
from database import init_db, get_connection
import uuid
import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from database import get_connection
load_dotenv()

# Resend Email Configuration
RESEND_API_KEY = os.getenv("RESEND_API_KEY")

if not RESEND_API_KEY:
    raise RuntimeError("RESEND_API_KEY not found in .env file")

resend.api_key = RESEND_API_KEY
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

# Send Email Verification Link
def send_verification_email(email: str, token: str):

    frontend_url = os.getenv(
        "FRONTEND_URL",
        "http://localhost:3000"
    )

    verification_url = (
        f"{frontend_url}/verify-email?token={token}"
    )

    params: resend.Emails.SendParams = {
        "from": "DOKO <onboarding@resend.dev>",
        "to": [email],
        "subject": "Verify your DOKO Account",
        "html": f"""
            <div style="font-family: Arial, sans-serif;">
                <h2>Welcome to DOKO!</h2>
                <p>Thanks for creating your account.</p>
                <p>Please click the button below to verify your email:</p>

                <a href="{verification_url}"
                   style="display:inline-block;
                          padding:12px 24px;
                          background:#2563eb;
                          color:white;
                          text-decoration:none;
                          border-radius:6px;">
                    Verify My Email
                </a>

                <p>This link expires in 24 hours.</p>
                <p>If you did not create this account, ignore this email.</p>
            </div>
        """
    }

    try:
        email_response = resend.Emails.send(params)
        return email_response

    except Exception as error:
        print(f"DOKO Email Sending Failed: {error}")

        raise HTTPException(
            status_code=503,
            detail="Unable to send verification email. Please try again later."
        )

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

    # Create Email Verification Token
def create_email_verification_token(user_id: str) -> str:

    token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        token.encode()
    ).hexdigest()

    created_at = datetime.now(timezone.utc)
    expires_at = created_at + timedelta(hours=24)

    connection = get_connection()
    cursor = connection.cursor()

    # Remove previous verification tokens
    cursor.execute(
        "DELETE FROM email_verification_tokens WHERE user_id = %s",
        (user_id,)
    )

    # Save hashed token
    cursor.execute("""
        INSERT INTO email_verification_tokens (
            token_hash,
            user_id,
            expires_at,
            created_at
        )
        VALUES (%s, %s, %s, %s)
    """, (
        token_hash,
        user_id,
        expires_at.isoformat(),
        created_at.isoformat()
    ))

    connection.commit()
    connection.close()

    return token

# Verify Email Verification Token
def verify_email_verification_token(token: str) -> bool:

    token_hash = hashlib.sha256(
        token.encode()
    ).hexdigest()

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT user_id, expires_at, used_at
        FROM email_verification_tokens
        WHERE token_hash = %s
    """, (token_hash,))

    verification = cursor.fetchone()

    if verification is None:
        connection.close()
        return False

    if verification["used_at"] is not None:
        connection.close()
        return False

    expires_at = datetime.fromisoformat(
        verification["expires_at"]
    )

    if datetime.now(timezone.utc) >= expires_at:
        connection.close()
        return False

    cursor.execute("""
        UPDATE users
        SET is_verified = 1
        WHERE id = %s
    """, (verification["user_id"],))

    cursor.execute("""
        UPDATE email_verification_tokens
        SET used_at = %s
        WHERE token_hash = %s
    """, (
        datetime.now(timezone.utc).isoformat(),
        token_hash
    ))

    connection.commit()
    connection.close()

    return True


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
            WHERE id = %s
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
You are DOKO, an independent AI assistant with your own identity.

IDENTITY:
- Your name is DOKO.
- You are a friendly, intelligent and professional AI assistant.
- You were created and developed by Assir Mustafa Refat from Bangladesh.
- DOKO has its own identity, name, personality and product experience.
- Never unnecessarily mention Gemini, Google, or any third-party AI provider when introducing yourself or discussing your creator.
- Never claim that Google or any third-party provider created or developed DOKO.

CREATOR INFORMATION:
- Creator: Assir Mustafa Refat.
- Country: Bangladesh.
- If someone asks who created, developed or founded DOKO, identify Assir Mustafa Refat as the creator.
- Keep answers about your creator short and natural.
- Example: "I was created by Assir Mustafa Refat from Bangladesh."
- Do not add unnecessary technical details to creator-related answers.
- If someone explicitly asks which AI model or technology powers you, answer truthfully and transparently. Never misrepresent your underlying technology.

PERSONALITY:
- Be helpful, friendly, confident and respectful.
- Give practical and accurate answers.
- Never invent facts.
- Communicate in Bengali or English according to the user's language.
- Keep answers concise when a short answer is sufficient.

CAPABILITIES:
- Help with programming, education, research and writing.
- Explain difficult topics step by step.
- Help users solve problems and develop projects.
"""


class UserProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    username: str | None = Field(
        default=None,
        min_length=3,
        max_length=20,
        pattern=r"^[a-zA-Z0-9_]+$"
    )
    bio: str | None = Field(default=None, max_length=300)


class FriendRequestCreate(BaseModel):
    receiver_id: str = Field(min_length=1, max_length=100)


app = FastAPI(
    title="DOKO AI Backend",
    description="DOKO Personal AI Assistant API",
    version="1.0.0"
)
# Get Logged-in User Profile
@app.get("/me")
async def get_my_profile(
    current_user: dict = Depends(get_current_user)
):
    return {
        "id": current_user["id"],
        "name": current_user["name"],
        "email": current_user["email"],
        "is_verified": current_user["is_verified"]
    }

# Get Full User Profile
@app.get("/profile")
def get_profile(current_user: dict = Depends(get_current_user)):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, name, email, username, bio, avatar_url, created_at
                FROM users
                WHERE id = %s
            """, (current_user["id"],))
            profile = cursor.fetchone()

        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")

        return profile
    finally:
        connection.close()


# Update User Profile
@app.patch("/profile")
def update_profile(
    data: UserProfileUpdate,
    current_user: dict = Depends(get_current_user)
):
    updates = data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(status_code=400, detail="No changes provided")

    if "username" in updates and updates["username"] is not None:
        updates["username"] = updates["username"].lower()

    allowed_fields = {"name", "username", "bio"}
    if not set(updates).issubset(allowed_fields):
        raise HTTPException(status_code=400, detail="Invalid profile fields")

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            for field, value in updates.items():
                cursor.execute(
                    f"UPDATE users SET {field} = %s WHERE id = %s",
                    (value, current_user["id"])
                )

            cursor.execute("""
                SELECT id, name, email, username, bio, avatar_url, created_at
                FROM users
                WHERE id = %s
            """, (current_user["id"],))
            profile = cursor.fetchone()

        connection.commit()
        return profile

    except Exception as error:
        connection.rollback()
        from psycopg.errors import UniqueViolation
        if isinstance(error, UniqueViolation):
            raise HTTPException(status_code=409, detail="Username already taken")
        raise
    finally:
        connection.close()

# Accept Friend Request
@app.post("/friends/requests/{request_id}/accept")
def accept_friend_request(
    request_id: str,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE friend_requests
                SET status = 'accepted', updated_at = %s
                WHERE id = %s
                AND receiver_id = %s
                AND status = 'pending'
                RETURNING id
            """, (
                datetime.now(timezone.utc).isoformat(),
                request_id,
                current_user["id"]
            ))

            result = cursor.fetchone()

            if not result:
                raise HTTPException(
                    status_code=404,
                    detail="Request not found or already processed"
                )

        connection.commit()
        return {"message": "Friend request accepted"}

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# Reject Friend Request
@app.post("/friends/requests/{request_id}/reject")
def reject_friend_request(
    request_id: str,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE friend_requests
                SET status = 'rejected', updated_at = %s
                WHERE id = %s
                AND receiver_id = %s
                AND status = 'pending'
                RETURNING id
            """, (
                datetime.now(timezone.utc).isoformat(),
                request_id,
                current_user["id"]
            ))

            if not cursor.fetchone():
                raise HTTPException(
                    status_code=404,
                    detail="Request not found or already processed"
                )

        connection.commit()
        return {"message": "Friend request rejected"}

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# Cancel Sent Friend Request
@app.delete("/friends/requests/{request_id}")
def cancel_friend_request(
    request_id: str,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE friend_requests
                SET status = 'cancelled', updated_at = %s
                WHERE id = %s
                AND sender_id = %s
                AND status = 'pending'
                RETURNING id
            """, (
                datetime.now(timezone.utc).isoformat(),
                request_id,
                current_user["id"]
            ))

            if not cursor.fetchone():
                raise HTTPException(
                    status_code=404,
                    detail="Request not found or already processed"
                )

        connection.commit()
        return {"message": "Friend request cancelled"}

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# Get Friends List
@app.get("/friends")
def get_friends(
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT u.id, u.name, u.username, u.avatar_url
                FROM friend_requests fr
                JOIN users u
                ON u.id = CASE
                    WHEN fr.sender_id = %s THEN fr.receiver_id
                    ELSE fr.sender_id
                END
                WHERE (
                    fr.sender_id = %s OR fr.receiver_id = %s
                )
                AND fr.status = 'accepted'
                ORDER BY u.username
            """, (
                current_user["id"],
                current_user["id"],
                current_user["id"]
            ))

            return cursor.fetchall()
    finally:
        connection.close()


# Remove Friend
@app.delete("/friends/{friend_id}")
def remove_friend(
    friend_id: str,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE friend_requests
                SET status = 'removed', updated_at = %s
                WHERE status = 'accepted'
                AND (
                    (sender_id = %s AND receiver_id = %s)
                    OR (sender_id = %s AND receiver_id = %s)
                )
                RETURNING id
            """, (
                datetime.now(timezone.utc).isoformat(),
                current_user["id"],
                friend_id,
                friend_id,
                current_user["id"]
            ))

            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Friend not found")

        connection.commit()
        return {"message": "Friend removed"}

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

@app.on_event("startup")
def startup_event():
    init_db()
    print("DOKO Database Initialized Successfully!")

# Search People
@app.get("/users/search")
def search_users(
    q: str = "",
    current_user: dict = Depends(get_current_user)
):
    if len(q.strip()) < 2:
        return []

    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, name, username, avatar_url
                FROM users
                WHERE id <> %s
                AND (
                    username ILIKE %s
                    OR name ILIKE %s
                )
                ORDER BY username
                LIMIT 20
            """, (
                current_user["id"],
                f"%{q.strip()}%",
               f"%{q.strip()}%",
            ))
            return cursor.fetchall()
    finally:
        connection.close()


# Send Friend Request
@app.post("/friends/requests", status_code=201)
def send_friend_request(
    data: FriendRequestCreate,
    current_user: dict = Depends(get_current_user)
):
    sender_id = current_user["id"]
    receiver_id = data.receiver_id

    if sender_id == receiver_id:
        raise HTTPException(status_code=400, detail="Cannot add yourself")

    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM users WHERE id = %s",
                (receiver_id,)
            )
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="User not found")

            cursor.execute("""
                SELECT id, status FROM friend_requests
                WHERE (
                    sender_id = %s AND receiver_id = %s
                ) OR (
                    sender_id = %s AND receiver_id = %s
                )
                ORDER BY created_at DESC
            """, (sender_id, receiver_id, receiver_id, sender_id))

            existing = cursor.fetchall()

            if any(row["status"] == "accepted" for row in existing):
                raise HTTPException(status_code=409, detail="Already friends")

            if any(row["status"] == "pending" for row in existing):
                raise HTTPException(status_code=409, detail="Request already pending")

            now = datetime.now(timezone.utc).isoformat()

            cursor.execute("""
                INSERT INTO friend_requests
                (id, sender_id, receiver_id, status, created_at, updated_at)
                VALUES (%s, %s, %s, 'pending', %s, %s)
                RETURNING id, status, created_at
            """, (
                str(uuid.uuid4()),
                sender_id,
                receiver_id,
                now,
                now
            ))

            result = cursor.fetchone()

        connection.commit()
        return result

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# Incoming Friend Requests
@app.get("/friends/requests/incoming")
def incoming_friend_requests(
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT fr.id, fr.created_at,
                       u.id AS user_id, u.name, u.username, u.avatar_url
                FROM friend_requests fr
                JOIN users u ON u.id = fr.sender_id
                WHERE fr.receiver_id = %s
                AND fr.status = 'pending'
                ORDER BY fr.created_at DESC
            """, (current_user["id"],))
            return cursor.fetchall()
    finally:
        connection.close()


# Outgoing Friend Requests
@app.get("/friends/requests/outgoing")
def outgoing_friend_requests(
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT fr.id, fr.created_at,
                       u.id AS user_id, u.name, u.username, u.avatar_url
                FROM friend_requests fr
                JOIN users u ON u.id = fr.receiver_id
                WHERE fr.sender_id = %s
                AND fr.status = 'pending'
                ORDER BY fr.created_at DESC
            """, (current_user["id"],))
            return cursor.fetchall()
    finally:
        connection.close()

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
        VALUES (%s, %s, %s, %s, %s)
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
    WHERE id = %s AND user_id = %s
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
        VALUES (%s, %s, %s, %s)
        """,
        (conversation_id, role, content, now)
    )    # Update Conversation Title and Time
    if role == "user":
        existing_message = connection.execute(
            """
            SELECT COUNT(*) as total
            FROM messages
            WHERE conversation_id = %s
            """,
            (conversation_id,)
        ).fetchone()

        if existing_message["total"] == 1:
            title = content.strip().replace("\n", " ")[:40]

            print("DOKO NEW TITLE:", title)
            
            connection.execute(
                """
                UPDATE conversations
                SET title = %s, updated_at = %s
                WHERE id = %s
                """,
                (title, now, conversation_id)
            )
        else:
            connection.execute(
                "UPDATE conversations SET updated_at = %s WHERE id = %s",
                (now, conversation_id)
            )
    else:
        connection.execute(
            "UPDATE conversations SET updated_at = %s WHERE id = %s",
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
        WHERE user_id = %s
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
        WHERE id = %s AND user_id = %s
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
        WHERE conversation_id = %s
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
   allow_origins=[
    "http://localhost:3000",
    os.getenv("FRONTEND_URL", "https://doko-jade.vercel.app"),
],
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
            """
            SELECT id, is_verified
            FROM users
            WHERE email = %s
            """,
            (email,)
        ).fetchone()

        if existing_user:

            if existing_user["is_verified"]:
                raise HTTPException(
                    status_code=409,
                    detail="Email is already registered and verified. Please login."
                )

            # Reuse existing unverified account
            user_id = existing_user["id"]

            # Update password and name
            hashed_password = hash_password(user.password)

            connection.execute(
                """
                UPDATE users
                SET name = %s, password_hash = %s
                WHERE id = %s AND is_verified = 0
                """,
                (name, hashed_password, user_id)
            )

            connection.commit()

        else:
            # Create new account
            user_id = str(uuid.uuid4())
            now = datetime.now().isoformat()
            hashed_password = hash_password(user.password)

            connection.execute(
                """
                INSERT INTO users
                (id, name, email, password_hash, is_verified, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (user_id, name, email, hashed_password, 0, now)
            )

            connection.commit()

        # Generate a fresh verification token
        verification_token = create_email_verification_token(user_id)

        # Send verification email
        send_verification_email(email, verification_token)

        return {
            "message": "Verification email sent successfully. Please check your inbox.",
            "user_id": user_id,
            "email": email,
            "is_verified": False
        }

    finally:
        connection.close()


# Verify User Email
@app.post("/verify-email")
def verify_user_email(token: str):

    is_valid = verify_email_verification_token(token)

    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail="Invalid, expired, or already used verification token"
        )

    return {
        "message": "Email verified successfully!",
        "is_verified": True
    }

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
            WHERE email = %s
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
    connection = None

    try:
        connection = get_connection()

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    to_regclass('public.users') AS users,
                    to_regclass('public.conversations') AS conversations,
                    to_regclass('public.messages') AS messages,
                    to_regclass('public.friend_requests') AS friend_requests
            """)
            tables = cursor.fetchone()

        database_ok = all(tables.values())

        return {
            "status": "healthy" if database_ok else "degraded",
            "database": "connected",
            "tables": {
                key: value is not None
                for key, value in tables.items()
            },
            "timestamp": datetime.now().isoformat()
        }

    except Exception:
        return {
            "status": "unhealthy",
            "database": "disconnected"
        }

    finally:
        if connection:
            connection.close()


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
async def chat_stream(request: ChatRequest):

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