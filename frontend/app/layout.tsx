import type { Metadata } from "next";
import { AudioNoticeToaster } from "./_components/AudioNoticeToaster";
import { OfficeRuntimeProvider } from "./_components/OfficeRuntimeProvider";
import "./globals.css";
import { THEME_BOOTSTRAP } from "../lib/studioTheme";

export const metadata: Metadata = {
  title: "ClipForge Studio",
  description: "Ruang produksi video, review hasil, dan otomasi channel.",
  icons: {
    icon: { url: "/favicon.svg?v=camber", type: "image/svg+xml", sizes: "any" },
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id" data-theme="dark" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=DM+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet" />
        <script id="studio-theme-init" dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP }} />
      </head>
      <body className="studioApp">
        <OfficeRuntimeProvider>
          {children}
        </OfficeRuntimeProvider>
        <AudioNoticeToaster />
      </body>
    </html>
  );
}
