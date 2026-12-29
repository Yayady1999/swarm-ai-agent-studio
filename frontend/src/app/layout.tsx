import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/components/AuthProvider";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const jetbrains = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "SWARM — AI Agent Orchestration Studio",
  description:
    "Connect multiple AI providers, install MCP tool plugins, build specialized agents, and orchestrate collaborative autonomous workflows in real time.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrains.variable} dark`}>
      <body className="font-sans bg-[#09090b] text-zinc-100 antialiased selection:bg-sky-500/25 selection:text-sky-100">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
