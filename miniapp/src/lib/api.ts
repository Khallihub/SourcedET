export type Story = {
  id: number;
  headline: string;
  summary_en: string | null;
  summary_am: string | null;
  summary_status: "pending" | "ok" | "fallback";
  topic: string | null;
  updated_at: string;
  source_count: number;
  source_names: string[];
};

export type SourceItem = {
  id: number;
  title: string;
  excerpt: string;
  url: string;
  lang: string;
  published_at: string;
  source: string;
  source_type: "rss" | "telegram";
};

export type StoryDetail = Omit<Story, "source_count" | "source_names"> & { items: SourceItem[] };
export type StoryPage = { stories: Story[]; next_cursor: string | null };

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`API answered ${status}`);
  }
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8010";

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(15_000); // slow mobile networks, but never forever
  const res = await fetch(BASE + path, {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
  if (!res.ok) throw new ApiError(res.status);
  return res.json() as Promise<T>;
}

export function getStories(topic: string | null, cursor: string | null, signal?: AbortSignal) {
  const query = new URLSearchParams();
  if (topic) query.set("topic", topic);
  if (cursor) query.set("cursor", cursor);
  return get<StoryPage>(`/stories?${query}`, signal);
}

export const getStory = (id: string, signal?: AbortSignal) =>
  get<StoryDetail>(`/stories/${encodeURIComponent(id)}`, signal);
