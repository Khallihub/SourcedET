import type { Metadata, Viewport } from "next";
import { Noto_Sans_Ethiopic } from "next/font/google";
import Script from "next/script";
import { LanguageProvider } from "@/lib/i18n";
import "./globals.css";

// Many phones have no good Amharic letters. Built into the app, so nothing is loaded from Google,
// and only fetched when a page shows Amharic.
const ethiopic = Noto_Sans_Ethiopic({
  subsets: ["ethiopic"],
  variable: "--font-ethiopic",
  display: "swap",
  preload: false,
});

export const metadata: Metadata = {
  title: "ZenaPulse ዜና",
  description: "Ethiopian news from many outlets, each story once, with every source.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // Telegram's script writes theme colours onto <html> before React starts.
    <html lang="am" className={ethiopic.variable} suppressHydrationWarning>
      <body>
        <Script src="https://telegram.org/js/telegram-web-app.js" strategy="beforeInteractive" />
        <LanguageProvider>{children}</LanguageProvider>
      </body>
    </html>
  );
}
