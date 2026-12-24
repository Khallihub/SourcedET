"use client";

import { useState } from "react";

/** The reader's Telegram photo, or a letter when there is none. */
export function Avatar({ name, photo, size = 44 }: { name: string; photo?: string | null; size?: number }) {
  const [broken, setBroken] = useState<string | null>(null);
  const style = { width: size, height: size };
  if (photo && photo !== broken)
    return (
      <img src={photo} alt="" style={style} referrerPolicy="no-referrer"
        className="flex-none rounded-full object-cover" onError={() => setBroken(photo)} />
    );
  return (
    <span style={{ ...style, fontSize: size * 0.42 }} aria-hidden="true"
      className="flex flex-none items-center justify-center rounded-full bg-soft font-bold text-accent">
      {[...name.trim()][0]?.toUpperCase() ?? "?"}
    </span>
  );
}
