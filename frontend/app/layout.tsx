import "./globals.css";
import Shell from "@/components/Shell";

export const metadata = { title: "IndicRAG-QA", description: "Ask in your language. Get answers backed by official evidence." };

// Runs before first paint so there is no light/dark flash.
const themeScript = `try{var m=localStorage.getItem("indicrag.theme")||"system";var d=m==="dark"||(m==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light"}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head><meta name="viewport" content="width=device-width, initial-scale=1" /><script dangerouslySetInnerHTML={{ __html: themeScript }} /></head>
      <body><Shell>{children}</Shell></body>
    </html>
  );
}
