"use client";

import { Component, type ReactNode } from "react";
import { useLanguage } from "@/lib/i18n";

/** One broken part must not take the whole page with it. `quiet` leaves the part out instead. */
export class ErrorBoundary extends Component<
  { children: ReactNode; quiet?: boolean; onRetry?: () => void },
  { broken: boolean }
> {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  retry = () => {
    this.props.onRetry?.();
    this.setState({ broken: false });
  };

  render() {
    if (!this.state.broken) return this.props.children;
    return this.props.quiet ? null : <Broken onRetry={this.retry} />;
  }
}

export function Broken({ onRetry }: { onRetry: () => void }) {
  const { t } = useLanguage();
  return (
    <div className="notice" role="alert">
      <p>{t.broken}</p>
      <button onClick={onRetry}>{t.retry}</button>
    </div>
  );
}
