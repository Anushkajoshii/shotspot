import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { Fraunces, Inter } from "next/font/google";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { SITE_URL } from "@/lib/site";
import "../globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const fraunces = Fraunces({ subsets: ["latin"], variable: "--font-fraunces", display: "swap" });


export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#14120f" },
    { media: "(prefers-color-scheme: light)", color: "#f5f0e6" },
  ],
};

export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return {
    metadataBase: new URL(SITE_URL),
    title: { default: dict.meta.title, template: `%s · ShotSpot` },
    description: dict.meta.description,
    applicationName: "ShotSpot",
    alternates: { canonical: `/${lang}`, types: { "application/atom+xml": "/feed.xml" } },
    openGraph: {
      type: "website",
      siteName: "ShotSpot",
      title: dict.meta.title,
      description: dict.meta.description,
      locale: "en_IN",
    },
    twitter: { card: "summary_large_image", title: dict.meta.title, description: dict.meta.description },
    icons: { icon: "/icon.svg", apple: "/icons/apple-touch-icon.png" },
    formatDetection: { telephone: false },
  };
}

export default async function RootLayout({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  // Reading the request makes every page render per request, which the
  // per-request CSP nonce (set in src/proxy.ts) needs.
  await headers();
  return (
    <html lang={lang} className={`${inter.variable} ${fraunces.variable} antialiased`}>
      <body className="flex min-h-dvh flex-col font-sans">{children}</body>
    </html>
  );
}
