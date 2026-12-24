type WebApp = {
  initData: string;
  ready(): void;
  expand(): void;
  openLink(url: string): void;
  openTelegramLink(url: string): void;
  BackButton: {
    show(): void;
    hide(): void;
    onClick(cb: () => void): void;
    offClick(cb: () => void): void;
  };
};

declare global {
  interface Window {
    Telegram?: { WebApp?: WebApp };
  }
}

/** The Telegram bridge, or null in a normal browser (the script loads there too, without initData). */
export function telegram(): WebApp | null {
  if (typeof window === "undefined") return null;
  const app = window.Telegram?.WebApp;
  return app?.initData ? app : null;
}

/** Open the original article. Returns false in a normal browser, so the plain link can work. */
export function openSource(url: string): boolean {
  const app = telegram();
  if (!app) return false;
  if (/^https:\/\/t\.me\//.test(url)) app.openTelegramLink(url);
  else app.openLink(url);
  return true;
}
