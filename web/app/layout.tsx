import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Garden watering",
  description: "Water use by zone",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">
        <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">{children}</div>
      </body>
    </html>
  );
}
