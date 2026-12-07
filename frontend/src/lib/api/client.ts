"use client";

import { useAuth } from "@clerk/nextjs";
import createClient, { type Middleware } from "openapi-fetch";
import { useMemo } from "react";

import type { paths } from "./generated/schema";

const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Typed API client for the FastAPI backend.
 * Each request gets a fresh Clerk session token in the Authorization header.
 * The types come from `make gen-client`. Do not write request types by hand.
 */
export function useApi() {
  const { getToken } = useAuth();
  return useMemo(() => {
    const client = createClient<paths>({ baseUrl });
    const auth: Middleware = {
      async onRequest({ request }) {
        const token = await getToken();
        if (token) request.headers.set("Authorization", `Bearer ${token}`);
        return request;
      },
    };
    client.use(auth);
    return client;
  }, [getToken]);
}
