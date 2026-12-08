"use client";

import { useAuth } from "@clerk/nextjs";
import createClient, { type Middleware } from "openapi-fetch";
import { useMemo } from "react";

import type { paths } from "./generated/schema";

const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Local development sign-in without Clerk. On only in `next dev` with NEXT_PUBLIC_DEV_AUTH_USER set.
 * The backend accepts it only when APP_ENV=local, DEV_AUTH_USER is the same email, and the request
 * comes from this computer. A production build always sees "".
 */
export const DEV_AUTH_USER =
  process.env.NODE_ENV === "development" ? (process.env.NEXT_PUBLIC_DEV_AUTH_USER ?? "") : "";

/** An API error as a message that a person can read. */
export function apiError(error: unknown): Error {
  if (error && typeof error === "object") {
    const e = error as { message?: unknown; detail?: unknown };
    if (typeof e.message === "string") return new Error(e.message);
    if (typeof e.detail === "string") return new Error(e.detail);
    if (Array.isArray(e.detail) && e.detail[0] && typeof e.detail[0].msg === "string") {
      return new Error(e.detail[0].msg);
    }
  }
  return new Error("The server did not accept the request.");
}

function makeClient(getToken: () => Promise<string | null>) {
  const client = createClient<paths>({ baseUrl });
  const auth: Middleware = {
    async onRequest({ request }) {
      if (DEV_AUTH_USER) {
        request.headers.set("X-Dev-User", DEV_AUTH_USER);
        return request;
      }
      const token = await getToken();
      if (token) request.headers.set("Authorization", `Bearer ${token}`);
      return request;
    },
  };
  client.use(auth);
  return client;
}

const noToken = async () => null;

function useClerkApi() {
  const { getToken } = useAuth();
  return useMemo(() => makeClient(getToken), [getToken]);
}

function useDevApi() {
  return useMemo(() => makeClient(noToken), []);
}

/**
 * Typed API client for the FastAPI backend.
 * Each request gets a fresh Clerk session token in the Authorization header.
 * The types come from `make gen-client`. Do not write request types by hand.
 */
// The choice is fixed at build time, so the hook order never changes between renders.
export const useApi = DEV_AUTH_USER ? useDevApi : useClerkApi;
