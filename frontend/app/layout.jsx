import Link from "next/link";
import "@fontsource-variable/instrument-sans";
import "@fontsource/instrument-serif/latin-400.css";
import { Account, FooterActions, Navigation, SessionProvider } from "./site-controls";
import "./site.css";

export const metadata = {
  title: { default: "RepoPulse · Read the repository", template: "%s · RepoPulse" },
  description: "Understand a public GitHub repository through evidence-backed health reports.",
};

export function Mark() {
  return <span className="mark" aria-hidden="true"><i /><i /><i /></span>;
}

export default function Layout({ children }) {
  return (
    <html lang="en">
      <body>
        <SessionProvider>
          <a className="skip" href="#main">Skip to content</a>
          <header className="site-header">
            <div className="header-inner">
              <Link href="/" className="wordmark"><Mark />RepoPulse</Link>
              <Navigation />
              <Account />
            </div>
          </header>
          {children}
          <footer className="identity-footer">
            <div className="identity-footer-grid">
              <div className="footer-brand">
                <Link href="/" className="wordmark"><Mark />RepoPulse</Link>
                <p>Follow the evidence behind repository health, contribution readiness, and project activity.</p>
              </div>
              <nav aria-label="Product"><h2>Product</h2><Link href="/#overview">Why RepoPulse</Link><Link href="/how-it-works">How it works</Link><Link href="/scoring">How scoring works</Link></nav>
              <FooterActions />
            </div>
          </footer>
        </SessionProvider>
      </body>
    </html>
  );
}
