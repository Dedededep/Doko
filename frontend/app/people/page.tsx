"use client";

import { API_URL } from "../../lib/api";
import { useEffect, useState } from "react";
import Link from "next/link";

type Person = {
  id: string;
  user_id?: string;
  name: string;
  username: string | null;
  avatar_url: string | null;
};

export default function PeoplePage() {
  const [query, setQuery] = useState("");
  const [people, setPeople] = useState<Person[]>([]);
  const [friends, setFriends] = useState<string[]>([]);
  const [outgoing, setOutgoing] = useState<string[]>([]);
  const [incoming, setIncoming] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadStatuses() {
      const token = localStorage.getItem("access_token");
      if (!token) return;

      const headers = { Authorization: `Bearer ${token}` };

      try {
        const [f, o, i] = await Promise.all([
          fetch(API_URL + "/friends", { headers }),
          fetch(API_URL + "/friends/requests/outgoing", { headers }),
          fetch(API_URL + "/friends/requests/incoming", { headers }),
        ]);

        if (f.ok) {
          const data = await f.json();
          setFriends(data.map((p: Person) => p.id));
        }
        if (o.ok) {
          const data = await o.json();
          setOutgoing(data.map((p: Person) => p.user_id));
        }
        if (i.ok) {
          const data = await i.json();
          setIncoming(data.map((p: Person) => p.user_id));
        }
      } catch {
        setError("Unable to load friend status.");
      }
    }

    loadStatuses();
  }, []);

  async function searchPeople(e: React.FormEvent) {
    e.preventDefault();
    if (query.trim().length < 2) {
      setPeople([]);
      return;
    }

    const token = localStorage.getItem("access_token");
    if (!token) {
      setError("Please log in to find people.");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/users/search?q=${encodeURIComponent(query.trim())}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );

      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Search failed.");
      setPeople(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  }

  async function sendRequest(userId: string) {
    const token = localStorage.getItem("access_token");
    if (!token) {
      setError("Please log in first.");
      return;
    }

    setSending(userId);
    setError("");

    try {
      const response = await fetch(API_URL + "/friends/requests", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ receiver_id: userId }),
      });

      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Request failed.");

      setOutgoing((previous) => [...previous, userId]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setSending(null);
    }
  }

  function status(person: Person) {
    if (friends.includes(person.id)) return "Friends";
    if (outgoing.includes(person.id)) return "Request Sent";
    if (incoming.includes(person.id)) return "Request Received";
    return null;
  }

  return (
    <main className="min-h-screen bg-gray-950 text-white px-5 py-10">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="text-3xl font-bold">Find People</h1>
            <p className="text-gray-400 mt-2">
              Discover people and build your DOKO network.
            </p>
          </div>
          <Link href="/" className="text-sm text-blue-400 hover:text-blue-300">
            Back to DOKO
          </Link>
        </div>

        <form onSubmit={searchPeople} className="flex gap-2 mb-6">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by name or username..."
            className="flex-1 min-w-0 rounded-xl bg-gray-900 border border-gray-700 px-4 py-3 outline-none focus:border-blue-500"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-blue-600 hover:bg-blue-500 px-5 py-3 font-medium disabled:opacity-50"
          >
            {loading ? "Searching..." : "Search"}
          </button>
        </form>

        {error && (
          <p className="mb-5 rounded-lg bg-red-950 text-red-300 p-3">
            {error}
          </p>
        )}

        <div className="space-y-3">
          {people.map((person) => {
            const currentStatus = status(person);

            return (
              <div
                key={person.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-gray-800 bg-gray-900 p-4"
              >
                <div className="flex items-center gap-3 min-w-0">
                  {person.avatar_url ? (
                    <img
                      src={person.avatar_url}
                      alt=""
                      className="h-12 w-12 rounded-full object-cover"
                    />
                  ) : (
                    <div className="h-12 w-12 rounded-full bg-blue-700 flex items-center justify-center text-lg font-bold">
                      {person.name.charAt(0).toUpperCase()}
                    </div>
                  )}

                  <div className="min-w-0">
                    <p className="font-semibold truncate">{person.name}</p>
                    <p className="text-sm text-gray-400 truncate">
                      {person.username ? `@${person.username}` : "DOKO member"}
                    </p>
                  </div>
                </div>

                {currentStatus ? (
                  <span className="text-sm text-gray-400 text-right">
                    {currentStatus}
                  </span>
                ) : (
                  <button
                    onClick={() => sendRequest(person.id)}
                    disabled={sending === person.id}
                    className="shrink-0 rounded-lg bg-blue-600 hover:bg-blue-500 px-4 py-2 text-sm font-medium disabled:opacity-50"
                  >
                    {sending === person.id ? "Sending..." : "Add Friend"}
                  </button>
                )}
              </div>
            );
          })}
        </div>

        {!loading && query.trim().length >= 2 && people.length === 0 && !error && (
          <p className="text-center text-gray-500 py-12">
            No people found.
          </p>
        )}

        {people.length === 0 && query.length === 0 && (
          <p className="text-center text-gray-500 py-12">
            Search for people by their name or username.
          </p>
        )}
      </div>
    </main>
  );
}
