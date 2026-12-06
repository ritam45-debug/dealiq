import type { Metadata } from "next";
import "./globals.css";
import { Shell } from "@/components/Shell";
import { PreferencesProvider } from "@/lib/preferences";

export const metadata: Metadata = {
  title: "DEALIQ — M&A Deal Intelligence",
  description: "Intelligence Behind Every Deal.",
};

// Applies the stored theme before first paint to avoid a light/dark flash.
const themeScript = `try{var p=JSON.parse(localStorage.getItem('dealiq.preferences.v1')||'{}');var t=p.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');document.documentElement.dataset.theme=t;}catch(e){}`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <PreferencesProvider>
          <Shell>{children}</Shell>
        </PreferencesProvider>
      </body>
    </html>
  );
}
