import { telegram } from "./telegram";

export type Preferences = { language: "am" | "en"; topics: string[] };

/** Name, username and photo come from Telegram. City and occupation are optional. */
export type Profile = Preferences & {
  id: number;
  first_name: string;
  last_name: string;
  username: string;
  photo_url: string | null;
  city: string;
  occupation: string;
  plan: "free" | "plus";
  plan_until: string | null;
  plus_requested_at: string | null;
  digest: boolean;
  digest_hour: number;
  blocked: boolean;
};
export type Extras = Pick<Profile, "city" | "occupation" | "digest" | "digest_hour">;
export type Config = {
  topics: string[];
  ask_enabled: boolean;
  free_ask_per_day: number;
  plus_ask_per_day: number;
  plus_price_birr: number;
  plus_payment: "off" | "test" | "live"; // through Chapa
};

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
export type Story = StoryBase & { sources: { publisher: string; url: string }[]; langs: string[];
  reports: number; // one outlet can have several, such as interviews on one issue
  has_views: boolean;
  image: { url: string; source: string } | null; // hosted by the outlet, never by us
};
export type SourceItem = {
  id: number;
  title: string;
  excerpt: string;
  url: string;
  lang: string;
  published_at: string;
  image_url: string | null;
  source: string;
  via: string;
  stale: boolean;
};
export type View = {
  holder_group: string;
  stance: "supports" | "opposes" | "mixed";
  holder_en: string;
  holder_am: string;
  view_en: string;
  view_am: string;
  publisher: string;
  kind: string;
  title: string;
  url: string;
  published_at: string;
};
export type Tone = "favourable" | "neutral" | "critical";
/** Read from the headline and excerpt. `tone` is null when two AI readings did not agree. */
export type ToneReport = { item_id: number; tone: Tone | null; quote: string; loaded: string };
export type StoryTone = { subject_en?: string; subject_am?: string; reports: ToneReport[] };
export type StoryDetail = StoryBase & {
  tone: StoryTone | null; // null until it has been read
  views: View[];
  differs_en: string | null;
  differs_am: string | null;
  coverage: { item_id: number; en: string; am: string }[]; // what each outlet leads with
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
export const getConfig = () => request<Config>("/config");
export const signIn = () =>
  request<{ user: Profile; preferences: Preferences }>("/auth/telegram", { method: "POST", headers: signed() });
export const savePreferences = (body: Preferences) =>
  request<Preferences>("/preferences", { method: "PUT", body, headers: signed() });
export const saveExtras = (body: Extras) =>
  request<Profile>("/me", { method: "PUT", body, headers: signed() });
export const askForPlus = () =>
  request<Profile>("/me/plus", { method: "POST", headers: signed() });
export const startPayment = () =>
  request<{ checkout_url: string }>("/me/plus/checkout", { method: "POST", headers: signed() });
/** Has a payment arrived? The server asks Chapa, and only if this reader started one. */
export const checkPayment = () =>
  request<Profile>("/me/plus/check", { method: "POST", headers: signed() });
export const deleteMe = () => request("/me", { method: "DELETE", headers: signed() });
export const askNews = (question: string, storyId?: number, signal?: AbortSignal) =>
  request<Answer>("/ask", {
    method: "POST",
    body: { question, story_id: storyId ?? null },
    headers: signed(),
    signal,
    timeout: 60_000,
  });
