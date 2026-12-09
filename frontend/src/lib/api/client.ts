"use client";

import { useAuth } from "@clerk/nextjs";
import createClient, { type Middleware } from "openapi-fetch";
import { useMemo } from "react";

import { getActiveOrg } from "../active-org";
import type { paths } from "./generated/schema";

const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Local development sign-in without Clerk. On only in `next dev` with NEXT_PUBLIC_DEV_AUTH_USER set.
 * The backend accepts it only when APP_ENV=local, DEV_AUTH_USER is the same email, and the request
 * comes from this computer. A production build always sees "".
 */
const DEV_AUTH_LIST =
  process.env.NODE_ENV === "development" ? (process.env.NEXT_PUBLIC_DEV_AUTH_USER ?? "") : "";

/** The people that a developer can act as (a comma-separated list). The first is the default. */
export const DEV_AUTH_USERS = DEV_AUTH_LIST.split(",")
  .map((e) => e.trim())
  .filter(Boolean);
export const DEV_AUTH_USER = DEV_AUTH_USERS[0] ?? "";
const DEV_USER_KEY = "neev.devUser";

/** The person that the developer acts as now (local development only). */
export function devUser(): string {
  if (!DEV_AUTH_USER || typeof window === "undefined") return DEV_AUTH_USER;
  const chosen = window.localStorage.getItem(DEV_USER_KEY);
  return chosen && DEV_AUTH_USERS.includes(chosen) ? chosen : DEV_AUTH_USER;
}

export function setDevUser(email: string): void {
  window.localStorage.setItem(DEV_USER_KEY, email);
}

/** An API error. `code` is the business rule code ("claim_party_required"); `field` is the input that failed. */
export class ApiError extends Error {
  code: string;
  field: string;
  constructor(message: string, code = "", field = "") {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.field = field;
  }
}

/**
 * An API error as an Error that a person can read. It keeps the business rule `code` and the field
 * (for a validation error, the path after "body", for example "lines.0.quantity").
 */
export function apiError(error: unknown): ApiError {
  if (error && typeof error === "object") {
    const e = error as { message?: unknown; detail?: unknown; code?: unknown; field?: unknown };
    const code = typeof e.code === "string" ? e.code : "";
    const field = typeof e.field === "string" ? e.field : "";
    if (typeof e.message === "string") return new ApiError(e.message, code, field);
    if (typeof e.detail === "string") return new ApiError(e.detail, code, field);
    if (Array.isArray(e.detail) && e.detail[0] && typeof e.detail[0].msg === "string") {
      const loc: unknown[] = Array.isArray(e.detail[0].loc) ? e.detail[0].loc : [];
      const path = loc.filter((x) => x !== "body").join(".");
      return new ApiError(e.detail[0].msg, code || "validation", field || path);
    }
  }
  return new ApiError("The server did not accept the request.");
}

function makeClient(getToken: () => Promise<string | null>) {
  const client = createClient<paths>({ baseUrl });
  const auth: Middleware = {
    async onRequest({ request }) {
      const org = getActiveOrg();
      if (org) request.headers.set("X-Org-Id", org);
      if (DEV_AUTH_USER) {
        request.headers.set("X-Dev-User", devUser());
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
