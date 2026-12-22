import "@fontsource-variable/geist";
import "./globals.css";
export const metadata = {
  title: "Twiggy Genie · Food, in your words",
  description:
    "Find your next meal in English, Hindi or Hinglish. Simulated food ordering.",
};
export const viewport = {
  width: "device-width",
  initialScale: 1,
  interactiveWidget: "resizes-content",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
