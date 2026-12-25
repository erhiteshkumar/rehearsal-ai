import type { ReactNode } from "react";
import { Inter, Noto_Sans_Devanagari, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

// Downloaded at build time and served from this site, so visitors never contact Google.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], variable: "--font-jakarta" });
const devanagari = Noto_Sans_Devanagari({ subsets: ["devanagari"], variable: "--font-devanagari" });

export const metadata = {
  title: "Rehearsal AI · Delayed order",
  description: "Practise a Hindi and Hinglish customer support conversation.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${jakarta.variable} ${devanagari.variable}`}>
      <body>{children}</body>
    </html>
  );
}
