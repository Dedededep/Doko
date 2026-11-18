
"use client";

import { useEffect, useRef, useState } from "react";
import { API_URL } from "../../lib/api";

export default function VerifyEmailPage() {
  const [status, setStatus] = useState("Verifying your email...");
  const [success, setSuccess] = useState(false);
  const verificationStarted = useRef(false);

  useEffect(() => {
    if (verificationStarted.current) return;

    verificationStarted.current = true;

    async function verifyEmail() {
      const params = new URLSearchParams(window.location.search);
      const token = params.get("token");

      if (!token) {
        setStatus("Verification token is missing.");
        return;
      }

      try {
        const response = await fetch(
          `${API_URL}/verify-email?token=${encodeURIComponent(token)}`,
          {
            method: "POST",
          }
        );

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.detail || "Email verification failed."
          );
        }

        setSuccess(true);
        setStatus("Your email has been verified successfully!");
      } catch (error) {
        setStatus(
          error instanceof Error
            ? error.message
            : "Something went wrong."
        );
      }
    }

    verifyEmail();
  }, []);

  return (
    <main className="min-h-screen flex items-center justify-center bg-gray-950 px-4">
      <div className="w-full max-w-md rounded-2xl bg-gray-900 p-8 text-center shadow-xl">
        <h1 className="mb-4 text-3xl font-bold text-white">
          DOKO
        </h1>

        <div
          className={`mb-4 text-5xl ${
            success ? "text-green-400" : "text-blue-400"
          }`}
        >
          {success ? "✓" : "✉"}
        </div>

        <h2 className="mb-3 text-xl font-semibold text-white">
          {success ? "Email Verified!" : "Email Verification"}
        </h2>

        <p className="text-gray-300">{status}</p>

        {success && (
          <a
            href="/login"
            className="mt-6 inline-block rounded-lg bg-blue-600 px-6 py-3 font-medium text-white hover:bg-blue-700"
          >
            Continue to Login
          </a>
        )}
      </div>
    </main>
  );
}
