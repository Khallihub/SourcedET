import { useCallback, useEffect, useState } from "react";
import { ApiError, type Profile, request, type View } from "./api";

const KEY = "zena-admin"; // sessionStorage: forgotten when the tab closes

export const readSecret = () => sessionStorage.getItem(KEY) ?? "";
export const saveSecret = (secret: string) => sessionStorage.setItem(KEY, secret);
export const forgetSecret = () => sessionStorage.removeItem(KEY);

export const call = <T>(path: string, method = "GET", body?: unknown) =>
  request<T>(`/admin${path}`, {
    method,
    body,
    headers: { "X-Admin-Secret": readSecret() },
    timeout: 60_000,
  });

export const problem = (e: unknown) =>
  e instanceof ApiError ? e.message : "Could not reach the server. Check your connection.";

/** Load something for a tab, with a way to load it again after a change. */
export function useAdmin<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setData(await call<T>(path));
      setError(null);
    } catch (e) {
      setError(problem(e));
    }
  }, [path]);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { data, error, reload, setError };
}

export type Source = {
  id: string;
  name: string;
  publisher: string;
  type: string;
  url: string;
  lang: "am" | "en" | "mixed";
  enabled: boolean;
  fetch_minutes: number;
  link_selector: string | null;
  status: "ok" | "error" | "unknown";
  last_ok_at: string | null;
  last_error: string | null;
  item_count: number;
  items_24h: number;
  newest_item_at: string | null;
  quiet: boolean;
};
export type SourceInput = Pick<
  Source,
  "name" | "publisher" | "type" | "url" | "lang" | "enabled" | "fetch_minutes"
> & { link_selector: string };

export type Settings = {
  ai_enabled: boolean;
  daily_ai_budget_usd: number;
  summaries_per_cycle: number;
  ask_enabled: boolean;
  ask_min_similarity: number;
  ask_per_user_per_day: number;
  plus_ask_per_day: number;
  plus_price_birr: number;
  show_images: boolean;
  show_views: boolean;
  show_tone: boolean;
  sim_ask_llm: number;
  sim_auto_merge: number;
  cluster_window_hours: number;
  story_max_age_days: number;
  source_quiet_hours: number;
  topics: string[];
  blocked_words: string[];
};

export type AdminStory = {
  id: number;
  headline: string;
  topic: string | null;
  summary_status: string;
  is_news: boolean;
  hidden: boolean;
  updated_at: string;
  views_status: "none" | "pending" | "ok" | "empty";
  views_at: string | null;
  views: (View & { approved: boolean })[];
  items: { id: number; title: string; url: string; publisher: string; similarity: number | null }[];
};

export type AdminUser = Profile & {
  plus_requested_at: string | null;
  created_at: string;
  last_seen_at: string | null;
  questions_24h: number;
};

export type Payment = {
  tx_ref: string;
  amount_birr: number;
  status: "pending" | "paid" | "failed";
  test: boolean;
  created_at: string;
  telegram_user_id: number | null;
  name: string;
};

export type Overview = {
  items_24h: number;
  stories_24h: number;
  fallbacks: number;
  sources_on: number;
  sources_ok: number;
  users: number;
  plus_requests: number;
  views_waiting: number;
  daily_ai_budget_usd: number;
  items: number;
  stories: number;
  summarised: number;
  grouped: number;
  ai_calls_24h: number;
  ai_off_reason: string | null;
  ai_last_call_failed: boolean | null;
  ai_spent_today_usd: number;
  worker_seen: { at: string } | null;
  last_cycle: { at: string } | null;
  fetch_requested: boolean;
  rejected: {
    id: number;
    stage: string;
    created_at: string;
    issue: {
      problem?: string;
      unsupported_claims?: string[];
      draft?: { answer?: string; summary_en?: string };
    };
  }[];
};
