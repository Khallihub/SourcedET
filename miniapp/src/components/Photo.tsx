"use client";

import { useState } from "react";

/** A picture loaded from the outlet's own server. If it is gone, the space closes. */
export function Photo({ url, className }: { url: string; className: string }) {
  const [broken, setBroken] = useState(false);
  if (broken) return null;
  return (
    <img src={url} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer"
      className={`${className}`} onError={() => setBroken(true)} />
  );
}
