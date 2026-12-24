"use client";

import { openSource } from "@/lib/telegram";

/** A link to the original report. Inside Telegram it opens the way Telegram wants. */
export function SourceLink({ url, children }: { url: string; children: React.ReactNode }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      onClick={(e) => {
        if (openSource(url)) e.preventDefault();
      }}
    >
      {children}
    </a>
  );
}
