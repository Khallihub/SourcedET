"use client";

import { Broken } from "@/components/ErrorBoundary";

/** Shown when a whole page fails. */
export default function PageError({ reset }: { reset: () => void }) {
  return (
    <main>
      <Broken onRetry={reset} />
    </main>
  );
}
