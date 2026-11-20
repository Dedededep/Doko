
"use client";

import { API_URL } from "../lib/api";
import { useEffect, useState } from "react";
import Link from "next/link";

type Message = {
  role: "user" | "assistant";
  content: string;
};


type Conversation = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages?: Message[];
};


export default function Home() {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "Hello! I'm DOKO, your personal AI assistant. I'm ready to help you think, learn, research and get things done. What would you like to work on today?",
    },
  ]);

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const [conversationId, setConversationId] = useState<string | null>(null);

const [conversations, setConversations] = useState<Conversation[]>([]);
const [currentUser, setCurrentUser] = useState<{
  name: string;
  email: string;
} | null>(null);

// Load Logged-in User Profile
useEffect(() => {
  async function loadUserProfile() {
    const token = localStorage.getItem("access_token");

    if (!token) return;

    try {
      const response = await fetch(API_URL + "/me", {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (response.status === 401) {
        localStorage.removeItem("access_token");
        return;
      }

      if (!response.ok) {
        throw new Error("Failed to load user profile");
      }

      const user = await response.json();
      setCurrentUser(user);

    } catch (error) {
      console.error("User Profile Error:", error);
    }
  }

  loadUserProfile();
}, []);

// Load Conversation History
useEffect(() => {
  async function loadConversations() {
    try {
      const token = localStorage.getItem("access_token");

      // Guest Mode: Load history from browser
      if (!token) {
        const savedHistory = localStorage.getItem("guest_conversations");

        const guestConversations: Conversation[] = savedHistory
          ? JSON.parse(savedHistory)
          : [];

        setConversations(guestConversations);
        return;
      }

      // Logged-in Mode: Load history from database
      const response = await fetch(
        API_URL + "/conversations",
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        throw new Error("Failed to load conversations");
      }

      const data = await response.json();
      setConversations(data.conversations || []);

    } catch (error) {
      console.error("Conversation Loading Error:", error);
    }
  }

  loadConversations();
}, []);

 // Start a new conversation
const handleNewChat = () => {
  setMessages([
    {
      role: "assistant",
      content:
        "Hello! I'm DOKO, your personal AI assistant. I'm ready to help you think, learn, research and get things done. What would you like to work on today?",
    },
  ]);

  setInput("");
  setConversationId(null);
};
  
async function sendMessage(e: React.FormEvent<HTMLFormElement>) {
  e.preventDefault();

  const userMessage = input.trim();

  if (!userMessage || loading) return;

  setInput("");
  setLoading(true);

  setMessages((prev) => [
    ...prev,
    { role: "user", content: userMessage },
  ]);

  const token = localStorage.getItem("access_token");
let activeConversationId: string | null = conversationId;

  try {
    // Create conversation for both Guest and Logged-in users
if (!activeConversationId) {
  if (token) {
    const conversationResponse = await fetch(
      API_URL + "/conversations",
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    if (!conversationResponse.ok) {
      throw new Error("Failed to create conversation");
    }

    const conversationData = await conversationResponse.json();

    activeConversationId = conversationData.id;
    setConversationId(activeConversationId);
  } else {
    activeConversationId = crypto.randomUUID();
    setConversationId(activeConversationId);
  }
}

    // Save user message only for logged-in users
    if (token && activeConversationId) {
      const saveUserResponse = await fetch(
  `${API_URL}/conversations/${activeConversationId}/messages`,
  {
      method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            role: "user",
            content: userMessage,
          }),
        }
      );

      if (!saveUserResponse.ok) {
        throw new Error("Failed to save user message");
      }
    }

    // Send request to DOKO Streaming API
    const response = await fetch(
      `${API_URL}/chat/stream`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message: userMessage,
          history: messages.map((msg) => ({
            role: msg.role === "assistant" ? "model" : "user",
            content: msg.content,
          })),
        }),
      }
    );

    if (!response.ok) {
      throw new Error(`Server error: ${response.status}`);
    }

    // Read streaming response
    const reader = response.body?.getReader();

    if (!reader) {
      throw new Error("Streaming response is not available");
    }

    const decoder = new TextDecoder();
    let assistantReply = "";

    // Create an empty assistant message
    setMessages((prev) => [
      ...prev,
      {
        role: "assistant",
        content: "",
      },
    ]);

    // Receive response chunks
    while (true) {
      const { value, done } = await reader.read();

      if (value) {
        const chunk = decoder.decode(value, {
          stream: !done,
        });

        if (chunk) {
          assistantReply += chunk;

          setMessages((prev) =>
            prev.map((msg, index) =>
              index === prev.length - 1
                ? {
                    ...msg,
                    content: msg.content + chunk,
                  }
                : msg
            )
          );
        }
      }

      if (done) break;
    }

    if (!assistantReply.trim()) {
      throw new Error("DOKO returned an empty response");
    }

    // Save conversation for Logged-in users
if (token && activeConversationId) {
 const saveAssistantResponse = await fetch(
  `${API_URL}/conversations/${activeConversationId}/messages`,
  {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        role: "assistant",
        content: assistantReply,
      }),
    }
  );

  if (!saveAssistantResponse.ok) {
    throw new Error("Failed to save DOKO reply");
  }

  // Refresh conversation history
  const historyResponse = await fetch(
    API_URL + "/conversations",
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  if (historyResponse.ok) {
    const historyData = await historyResponse.json();
    setConversations(historyData.conversations || []);
  }
}

// Save conversation for Guest users
else if (!token && activeConversationId) {
  const savedHistory = localStorage.getItem("guest_conversations");

  const history: Conversation[] = savedHistory
    ? JSON.parse(savedHistory)
    : [];

  const existingConversation = history.find(
    (conversation) => conversation.id === activeConversationId
  );

  const previousMessages =
    messages.length === 1 && messages[0].role === "assistant"
      ? []
      : messages;

  const guestMessages: Message[] = [
    ...(existingConversation?.messages || previousMessages),
    { role: "user", content: userMessage },
    { role: "assistant", content: assistantReply },
  ];

  const now = new Date().toISOString();

  const updatedConversation: Conversation = {
    id: activeConversationId,
    title: existingConversation?.title || userMessage.slice(0, 40),
    created_at: existingConversation?.created_at || now,
    updated_at: now,
    messages: guestMessages,
  };

  const updatedHistory = [
    updatedConversation,
    ...history.filter(
      (conversation) => conversation.id !== activeConversationId
    ),
  ];

  localStorage.setItem(
    "guest_conversations",
    JSON.stringify(updatedHistory)
  );

  setConversations(updatedHistory);
}
  } catch (error) {
    console.error("DOKO API Error:", error);

    setMessages((prev) => [
      ...prev,
      {
        role: "assistant",
        content:
          "Sorry, something went wrong while connecting to DOKO. Please try again.",
      },
    ]);

  } finally {
    setLoading(false);
  }
}

    // Load Previous Conversation
 
async function loadConversation(id: string) {
  try {
    const token = localStorage.getItem("access_token");

// Guest Mode: Load conversation from browser
if (!token) {
  const savedHistory = localStorage.getItem("guest_conversations");

  const history: Conversation[] = savedHistory
    ? JSON.parse(savedHistory)
    : [];

  const selectedConversation = history.find(
    (conversation) => conversation.id === id
  );

  if (!selectedConversation) {
    console.warn("Guest conversation not found.");
    return;
  }

  setConversationId(id);
  setMessages(selectedConversation.messages || []);
  setInput("");

  return;
}

    const response = await fetch(
      `${API_URL}/conversations/${id}/messages`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    if (!response.ok) {
      throw new Error("Failed to load conversation");
    }

    const data = await response.json();

    setConversationId(id);

    setMessages(
      data.messages.map((msg: { role: string; content: string }) => ({
        role: msg.role as "user" | "assistant",
        content: msg.content,
      }))
    );

    setInput("");

  } catch (error) {
    console.error("Conversation Loading Error:", error);
  }
}


  return (
    <main className="flex h-screen overflow-hidden bg-[#09090b] text-white">
      {/* Sidebar */}
      <aside className="hidden w-[260px] shrink-0 flex-col border-r border-white/10 bg-[#0d0d10] p-5 md:flex">
        <div className="mb-10 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-600 text-xl font-bold">
            D
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-wide">DOKO</h1>
            <p className="text-xs text-zinc-500">Personal AI Assistant</p>
          </div>
        </div>

       <button
  onClick={handleNewChat}
  className="mb-8 flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm transition hover:bg-white/10"
>
  <span className="text-lg">＋</span>
  New Chat
</button>

        <p className="mb-4 text-xs font-semibold uppercase tracking-widest text-zinc-500">
          Workspace
        </p>

        <nav className="space-y-2 text-sm text-zinc-400">
          <button className="flex w-full items-center gap-3 rounded-lg bg-violet-500/10 px-3 py-3 text-violet-300">
            <span>◈</span> AI Assistant
          </button>
                    <button className="flex w-full items-center gap-3 rounded-lg px-3 py-3 hover:bg-white/5">
            <span>◷</span> History
          </button>

          {/* Conversation History */}
          <div className="mt-2 space-y-1">
            {conversations.map((conversation) => (
              <div
  key={conversation.id}
  onClick={() => loadConversation(conversation.id)}
  className="cursor-pointer truncate rounded-lg px-3 py-2 text-xs text-zinc-400 hover:bg-white/5"
  title={conversation.title}
>
  <span className="mr-2">◷</span>
  {conversation.title}
</div>
            ))}
          </div>
          <button className="flex w-full items-center gap-3 rounded-lg px-3 py-3 hover:bg-white/5">
            <span>◇</span> Memory
          </button>
          <button className="flex w-full items-center gap-3 rounded-lg px-3 py-3 hover:bg-white/5">
            <span>⌘</span> AI Agents
          </button>
          <button className="flex w-full items-center gap-3 rounded-lg px-3 py-3 hover:bg-white/5">
            <span>⚙</span> Settings
          </button>
        </nav>

        <div className="mt-auto rounded-xl border border-white/10 bg-white/[0.03] p-4">
          <p className="text-sm font-semibold">DOKO Development</p>
          <p className="mt-2 text-xs leading-5 text-zinc-500">
            Your personal AI platform is taking shape.
          </p>
          <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-zinc-800">
            <div className="h-full w-[10%] rounded-full bg-violet-500" />
          </div>
          <p className="mt-2 text-xs text-zinc-500">Initial setup</p>
        </div>
      </aside>

      {/* Main Area */}
      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-[72px] shrink-0 items-center justify-between border-b border-white/10 px-5 md:px-8">
          <div>
            <h2 className="font-semibold">AI Assistant</h2>
            <p className="text-xs text-zinc-500">
              Your intelligent workspace
            </p>
          </div>

          <div className="flex items-center gap-3">
  <span className="hidden rounded-full border border-green-500/20 bg-green-500/10 px-3 py-1.5 text-xs text-green-400 sm:block">
    Backend Connected
  </span>

    {currentUser ? (
    <>
     <Link
       href="/people"
       className="text-sm text-zinc-300 hover:text-white transition"
     >
       People
     </Link>
     <Link
  href="/profile"
  className="text-sm text-zinc-300 hover:text-white cursor-pointer transition"
>
  {currentUser.name}
</Link>

      <button
        onClick={() => {
          localStorage.removeItem("access_token");
          setCurrentUser(null);
          setConversationId(null);
          setMessages([
            {
              role: "assistant",
              content:
                "Hello! I'm DOKO, your personal AI assistant. I'm ready to help you think, learn, research and get things done. What would you like to work on today?",
            },
          ]);

          const savedHistory = localStorage.getItem("guest_conversations");
          setConversations(savedHistory ? JSON.parse(savedHistory) : []);
        }}
        className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300 transition hover:bg-white/10"
      >
        Logout
      </button>
    </>
  ) : (
    <>
      <Link
        href="/login"
        className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300 transition hover:bg-white/10"
      >
        Login
      </Link>

      <Link
        href="/signup"
        className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500"
      >
        Sign Up
      </Link>
    </>
  )}
</div>
        </header>

        {/* Chat */}
        <div className="flex flex-1 flex-col overflow-y-auto">
          <div className="mx-auto flex w-full max-w-4xl flex-1 flex-col px-5 py-8 md:px-10">
            {messages.length === 1 && (
              <div className="mb-10 mt-8 text-center md:mt-16">
                <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-500 to-indigo-700 text-3xl font-bold shadow-lg shadow-violet-900/30">
                  D
                </div>

                <h1 className="text-3xl font-bold tracking-tight md:text-4xl">
                  Meet your new
                  <span className="text-violet-400"> AI companion.</span>
                </h1>

                <p className="mx-auto mt-4 max-w-lg text-sm leading-7 text-zinc-400">
                  Think smarter. Work faster. Explore further.
                  Welcome to DOKO, your personal AI workspace.
                </p>
              </div>
            )}

            <div className="flex flex-1 flex-col gap-6">
              {messages.map((message, index) => (
                <div
                  key={index}
                  className={`flex gap-3 ${
                    message.role === "user"
                      ? "flex-row-reverse"
                      : "flex-row"
                  }`}
                >
                  <div
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-sm font-bold ${
                      message.role === "assistant"
                        ? "bg-violet-600"
                        : "bg-zinc-700"
                    }`}
                  >
                    {message.role === "assistant" ? "D" : "R"}
                  </div>

                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-7 ${
                      message.role === "user"
                        ? "bg-violet-600 text-white"
                        : "border border-white/10 bg-[#151519] text-zinc-200"
                    }`}
                  >
                    {message.content}
                  </div>
                </div>
              ))}

              {loading && (
                <div className="flex gap-3">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-violet-600 text-sm font-bold">
                    D
                  </div>
                  <div className="rounded-2xl border border-white/10 bg-[#151519] px-4 py-3 text-sm text-zinc-400">
                    DOKO is thinking...
                  </div>
                </div>
              )}
            </div>

            {messages.length === 1 && (
              <div className="mt-10 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {[
                  ["✦", "Research something", "Explore a topic in depth"],
                  ["⌘", "Plan my day", "Organize tasks and priorities"],
                  ["◇", "Learn something", "Understand a new concept"],
                  ["↗", "Build a project", "Turn an idea into reality"],
                ].map(([icon, title, subtitle]) => (
                  <button
                    key={title}
                    onClick={() => setInput(title)}
                    className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-left transition hover:border-violet-500/50 hover:bg-violet-500/5"
                  >
                    <span className="text-lg text-violet-400">{icon}</span>
                    <p className="mt-3 text-sm font-semibold">{title}</p>
                    <p className="mt-1 text-xs text-zinc-500">{subtitle}</p>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Input */}
        <div className="shrink-0 px-4 pb-5 md:px-8">
          <form
            onSubmit={sendMessage}
            className="mx-auto flex max-w-4xl items-end gap-3 rounded-2xl border border-white/10 bg-[#17171c] p-3 shadow-xl focus-within:border-violet-500/50"
          >
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Message DOKO..."
              rows={1}
              className="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm text-white outline-none placeholder:text-zinc-500"
            />

            <button
              type="submit"
              disabled={!input.trim() || loading}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-600 text-lg transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              ↑
            </button>
          </form>

          <p className="mt-3 text-center text-[11px] text-zinc-600">
            DOKO AI · Your Personal Intelligence Workspace
          </p>
        </div>
      </section>
    </main>
  );
}
