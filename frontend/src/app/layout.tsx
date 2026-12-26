import type { Metadata } from "next";
import "./globals.css";
import { Workspace } from "./components/Workspace";

export const metadata: Metadata = {
  title: "Knowledge Studio | Agentic RAG",
  description: "A thoughtful workspace for exploring documents and inspecting grounded AI answers.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body><Workspace>{children}</Workspace></body>
    </html>
  );
}
