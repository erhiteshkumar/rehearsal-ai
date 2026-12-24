import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "Rehearsal AI · Delayed order",
  description: "Practise a Hindi and Hinglish customer support conversation.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
