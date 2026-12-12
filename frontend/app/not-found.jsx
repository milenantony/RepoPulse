import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" tabIndex={-1} className="container site-not-found">
      <h1>Page not found<span>.</span></h1>
      <p>Check the address, or open your workspace to find a saved run.</p>
      <div className="actions">
        <Link className="button primary" href="/workspace/">Open workspace</Link>
        <Link className="button secondary" href="/">Return home</Link>
      </div>
    </main>
  );
}
