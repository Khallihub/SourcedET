type WebApp = {
  initData: string;
  initDataUnsafe?: { start_param?: string }; // only used to choose a screen, never to trust a user
  requestWriteAccess?(cb: (allowed: boolean) => void): void;
  colorScheme: "light" | "dark";
  onEvent(name: "themeChanged", cb: () => void): void;
  offEvent(name: "themeChanged", cb: () => void): void;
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

/** Ask the reader to let the bot message them. Old Telegram versions cannot ask. */
export function mayMessage(): Promise<boolean> {
  const app = telegram();
  if (!app?.requestWriteAccess) return Promise.resolve(true);
  return new Promise((resolve) => {
    try {
      app.requestWriteAccess!(resolve);
    } catch {
      resolve(true);
    }
  });
}

/** The story a shared link asked for, once per visit. */
let startUsed = false;
export function startStory(): string | null {
  if (startUsed) return null;
  startUsed = true;
  return /^story_(\d+)$/.exec(telegram()?.initDataUnsafe?.start_param ?? "")?.[1] ?? null;
}

/** Share a story. Resolves to "copied" when all we could do was copy the link. */
export async function shareStory(id: number, title: string): Promise<"shared" | "copied"> {
  const bot = process.env.NEXT_PUBLIC_APP_LINK;
  const url = bot ? `${bot}?startapp=story_${id}` : window.location.href.split("#")[0]!;
  const app = telegram();
  if (app) {
    const query = new URLSearchParams({ url, text: title }).toString().replaceAll("+", "%20");
    app.openTelegramLink(`https://t.me/share/url?${query}`);
    return "shared";
  }
  if (navigator.share) {
    await navigator.share({ title, url });
    return "shared";
  }
  await navigator.clipboard.writeText(url);
  return "copied";
}
