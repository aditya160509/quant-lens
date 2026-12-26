import { IBM_Plex_Mono, DM_Sans, JetBrains_Mono, Inter } from "next/font/google";
import NextTopLoader from "nextjs-toploader";
import "./globals.css";
import { Providers } from "../components/Providers.js";

// Loaded only where one is used: the pages themselves are set in Geist.
const ibmPlexMono = IBM_Plex_Mono({
  weight: ['400', '500', '600', '700'],
  subsets: ['latin'],
  variable: '--font-ibm-plex-mono',
  display: 'swap',
  preload: false,
});

const dmSans = DM_Sans({
  subsets: ['latin'],
  variable: '--font-dm-sans',
  display: 'swap',
  preload: false,
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ['latin'],
  variable: '--font-jetbrains',
  display: 'swap',
  preload: false,
});

const inter = Inter({
  subsets: ['latin'],
  variable: '--font-inter',
  display: 'swap',
  preload: false,
});

export const metadata = {
  title: "ATLAS Research",
  description: "Quantitative research, backtesting, and portfolio analytics.",
  openGraph: {
    title: "ATLAS Research",
    description: "Quantitative research, backtesting, and portfolio analytics.",
    type: "website",
  },
};

export const viewport = {
  themeColor: "#080C10",
  colorScheme: "dark",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className={`${inter.variable} ${ibmPlexMono.variable} ${dmSans.variable} ${jetbrainsMono.variable} antialiased`}>
        <NextTopLoader color="#2F81F7" height={2} showSpinner={false} />
        <Providers>
          {children}
        </Providers>
      </body>
    </html>
  );
}
