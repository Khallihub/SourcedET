import { telegram } from "./telegram";

export type Preferences = { language: "am" | "en"; topics: string[] };

type StoryBase = {
  id: number;
  headline: string;
  title_en: string | null;
  title_am: string | null;
  summary_en: string | null;
  summary_am: string | null;
  summary_status: "pending" | "ok" | "fallback";
  topic: string | null;
  updated_at: string;
};
export type Story = StoryBase & { sources: { publisher: string; url: string }[]; langs: string[] };
export type SourceItem = {
  id: number;
  title: string;
  excerpt: string;
  url: string;
  lang: string;
  published_at: string;
  source: string;
  via: string;
  stale: boolean;
};
export type StoryDetail = StoryBase & {
  differs_en: string | null;
  differs_am: string | null;
  items: SourceItem[];
};
export type StoryPage = {
  top: Story | null; // carried by most outlets in the last day
  stories: Story[];
  next_cursor: string | null;
  stale_publishers: string[];
};
export type Answer = {
  status: "answered" | "declined" | "unavailable";
  answer: string | null;
  citations: { item_id: number; title: string; url: string; source: string }[];
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message = `The server answered ${status}`,
  ) {
    super(message);
  }
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010";

type Options = {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  headers?: Record<string, string>;
  timeout?: number;
};

export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const { method = "GET", body, signal, headers = {}, timeout = 15_000 } = options;
  const limit = AbortSignal.timeout(timeout); // slow mobile networks, but never forever
  const res = await fetch(`${BASE}/api/v1${path}`, {
    method,
    headers: { ...headers, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: signal ? AbortSignal.any([signal, limit]) : limit,
  });
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({ detail: null }));
    // FastAPI sends a list of problems for invalid input, and plain text otherwise.
    const text = Array.isArray(detail)
      ? detail.map((d) => String(d.msg).replace(/^Value error, /, "")).join(". ")
      : detail;
    throw new ApiError(res.status, text || undefined);
  }
  return res.json() as Promise<T>;
}

/** Signed by Telegram and checked on the server. Only calls that need a user carry it. */
const signed = () => ({ "X-Telegram-Init-Data": telegram()?.initData ?? "" });

export function getFeed(topics: string[], cursor: string | null, signal?: AbortSignal) {
  const query = new URLSearchParams();
  if (topics.length) query.set("topics", topics.join(","));
  if (cursor) query.set("cursor", cursor);
  return request<StoryPage>(`/feed?${query}`, { signal });
}
export const getStory = (id: string, signal?: AbortSignal) =>
  request<StoryDetail>(`/clusters/${encodeURIComponent(id)}`, { signal });
export const getConfig = () => request<{ topics: string[]; ask_enabled: boolean }>("/config");
export const signIn = () =>
  request<{ preferences: Preferences }>("/auth/telegram", { method: "POST", headers: signed() });
export const savePreferences = (body: Preferences) =>
  request<Preferences>("/preferences", { method: "PUT", body, headers: signed() });
export const askNews = (question: string, storyId?: number, signal?: AbortSignal) =>
  request<Answer>("/ask", {
    method: "POST",
    body: { question, story_id: storyId ?? null },
    headers: signed(),
    signal,
    timeout: 60_000,
  });
