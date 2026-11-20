
"use client";

import { API_URL } from "../../lib/api";
import { useEffect, useState } from "react";
import Link from "next/link";

type Profile = {
  id: string;
  name: string;
  email: string;
  username: string | null;
  bio: string;
  avatar_url: string | null;
  created_at: string;
};

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    async function loadProfile() {
      const token = localStorage.getItem("access_token");

      if (!token) {
        setError("Please log in to view your profile.");
        setLoading(false);
        return;
      }

      try {
        const response = await fetch(API_URL + "/profile", {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        if (!response.ok) {
          throw new Error("Unable to load profile.");
        }

        const data = await response.json();
        setProfile(data);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Something went wrong."
        );
      } finally {
        setLoading(false);
      }
    }

    loadProfile();
  }, []);

  function updateField(field: "name" | "username" | "bio", value: string) {
    setProfile((previous) =>
      previous ? { ...previous, [field]: value } : previous
    );
  }

  async function saveProfile() {
    if (!profile) return;

    const token = localStorage.getItem("access_token");

    if (!token) {
      setError("Please log in again.");
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const response = await fetch(API_URL + "/profile", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          name: profile.name,
          username: profile.username?.trim() || null,
          bio: profile.bio,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Failed to update profile.");
      }

      setProfile(data);
      setEditing(false);
      setSuccess("Profile updated successfully!");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Something went wrong."
      );
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <main className="min-h-screen bg-[#0a0a0a] text-white flex items-center justify-center">
        Loading profile...
      </main>
    );
  }

  if (!profile) {
    return (
      <main className="min-h-screen bg-[#0a0a0a] text-white flex flex-col items-center justify-center gap-4 p-6">
        <p className="text-red-400">{error || "Profile unavailable."}</p>
        <Link href="/" className="text-blue-400 hover:underline">
          Back to DOKO
        </Link>
      </main>
    );
  }

  const initials = profile.name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <main className="min-h-screen bg-[#0a0a0a] text-white px-5 py-10">
      <div className="max-w-3xl mx-auto">

        <div className="flex items-center justify-between mb-10">
          <Link href="/" className="text-2xl font-bold tracking-tight">
            DOKO<span className="text-blue-500">.</span>
          </Link>

          <Link
            href="/"
            className="text-sm text-gray-400 hover:text-white transition"
          >
            ← Back to Home
          </Link>
        </div>

        <div className="border border-white/10 rounded-2xl bg-[#111111] p-6 md:p-9">

          <div className="flex flex-col sm:flex-row sm:items-center gap-5 mb-8">

            <div className="w-24 h-24 rounded-full bg-blue-600 flex items-center justify-center text-3xl font-bold">
              {initials || "D"}
            </div>

            <div>
              <h1 className="text-2xl font-bold">{profile.name}</h1>
              <p className="text-gray-400 text-sm mt-1">
                {profile.username ? `@${profile.username}` : "Username not set"}
              </p>
              <p className="text-gray-500 text-sm mt-1">
                DOKO Member
              </p>
            </div>

          </div>

          <div className="border-t border-white/10 pt-7">

            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-semibold">Personal Information</h2>

              {!editing && (
                <button
                  onClick={() => {
                    setEditing(true);
                    setError("");
                    setSuccess("");
                  }}
                  className="px-4 py-2 rounded-lg border border-white/20 text-sm hover:bg-white/10 transition"
                >
                  Edit Profile
                </button>
              )}
            </div>

            {error && (
              <p className="text-red-400 text-sm mb-4">{error}</p>
            )}

            {success && (
              <p className="text-green-400 text-sm mb-4">{success}</p>
            )}

            <div className="space-y-5">

              <div>
                <label className="block text-sm text-gray-400 mb-2">
                  Full Name
                </label>
                <input
                  value={profile.name}
                  disabled={!editing}
                  onChange={(e) => updateField("name", e.target.value)}
                  maxLength={80}
                  className="w-full rounded-lg bg-[#1c1c1c] border border-white/10 px-4 py-3 outline-none focus:border-blue-500 disabled:opacity-70"
                />
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-2">
                  Username
                </label>
                <input
                  value={profile.username || ""}
                  disabled={!editing}
                  onChange={(e) => updateField("username", e.target.value)}
                  placeholder="Choose a unique username"
                  minLength={3}
                  maxLength={20}
                  className="w-full rounded-lg bg-[#1c1c1c] border border-white/10 px-4 py-3 outline-none focus:border-blue-500 disabled:opacity-70"
                />
                <p className="text-xs text-gray-500 mt-2">
                  3–20 characters. Letters, numbers and underscores only.
                </p>
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-2">
                  Email Address
                </label>
                <input
                  value={profile.email}
                  disabled
                  className="w-full rounded-lg bg-[#1c1c1c] border border-white/10 px-4 py-3 text-gray-500"
                />
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-2">
                  About Me
                </label>
                <textarea
                  value={profile.bio || ""}
                  disabled={!editing}
                  onChange={(e) => updateField("bio", e.target.value)}
                  placeholder="Tell people something about yourself..."
                  maxLength={300}
                  rows={4}
                  className="w-full rounded-lg bg-[#1c1c1c] border border-white/10 px-4 py-3 outline-none focus:border-blue-500 disabled:opacity-70 resize-none"
                />
                <p className="text-xs text-gray-500 text-right mt-1">
                  {(profile.bio || "").length}/300
                </p>
              </div>

              <div>
                <label className="block text-sm text-gray-400 mb-2">
                  Member Since
                </label>
                <p className="bg-[#1c1c1c] border border-white/10 rounded-lg px-4 py-3 text-gray-400">
                  {profile.created_at
                    ? new Date(profile.created_at).toLocaleDateString()
                    : "Not available"}
                </p>
              </div>

            </div>

            {editing && (
              <div className="flex gap-3 mt-7">

                <button
                  onClick={saveProfile}
                  disabled={saving || !profile.name.trim()}
                  className="px-6 py-3 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 font-medium transition"
                >
                  {saving ? "Saving..." : "Save Changes"}
                </button>

                <button
                  onClick={() => {
                    setEditing(false);
                    window.location.reload();
                  }}
                  disabled={saving}
                  className="px-6 py-3 rounded-lg border border-white/20 hover:bg-white/10 transition"
                >
                  Cancel
                </button>

              </div>
            )}

          </div>
        </div>

        <p className="text-center text-gray-600 text-xs mt-6">
          DOKO — Your Personal AI & Social Platform
        </p>

      </div>
    </main>
  );
}
