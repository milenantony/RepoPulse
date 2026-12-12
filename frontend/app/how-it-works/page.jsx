import { Reveal } from "../site-controls";
import Link from "next/link";

export const metadata = { title: "How It Works" };

const steps = [
  ["Submit a public repository", "Paste a GitHub URL, then choose Quick for a score and evidence sample or Standard for specialist findings."],
  ["Collect and score the snapshot", "RepoPulse reads GitHub metadata, root files, issues, pull requests, branches, commits, and CI runs. It scores the evidence with fixed rules and records coverage gaps."],
  ["Run specialist analysis", "In Standard mode, four specialists examine structure, issues, pull requests, and branches. The Report Agent uses their cited findings to prioritize recommendations when available."],
  ["Review the report", "Follow citations, work through the contribution checklist, compare snapshots, or export the report as JSON, Markdown, HTML, or PDF."],
];

export default function HowItWorks() {
  return (
    <main id="main" tabIndex={-1}>
      <section className="guide-hero" aria-labelledby="guide-title">
        <picture className="guide-art" aria-hidden="true">
          <source media="(min-width: 1680px)" srcSet="/art/how-it-works-hero-4k.webp" />
          <img src="/art/how-it-works-hero.webp" width={1680} height={945} alt="" fetchPriority="high" />
        </picture>
        <div className="container guide-copy">
          <p className="kicker"><span />The analysis process</p>
          <h1 id="guide-title">From URL<br />to insight<span>.</span></h1>
          <p className="hero-description">Follow an analysis from its first GitHub request to the evidence behind your report.</p>
          <div className="actions">
            <a className="button primary" href="/analyze/">Analyze a repository</a>
            <Link className="button secondary" href="/scoring">See the scoring rules</Link>
          </div>
        </div>
      </section>
      <section className="container section guide-steps">
        <Reveal><h2>What happens during a run</h2></Reveal>
        <ol>
          {steps.map(([title, description]) => <li key={title}><Reveal><h3>{title}</h3><p>{description}</p></Reveal></li>)}
        </ol>
      </section>
      <section id="modes" className="container section">
        <Reveal>
          <h2>Choose a mode</h2>
          <div className="mode-grid">
            <article><h3>Quick</h3><p>Best for a first look. See the evidence sample, score, and contribution readiness.</p></article>
            <article><h3>Standard</h3><p>Best for a closer review. Get a broader sample and findings from the four specialists, when configured.</p></article>
          </div>
          <p className="coverage-note">Every analysis uses a bounded sample. The report marks unavailable evidence and explains which categories were assessed.</p>
        </Reveal>
      </section>
    </main>
  );
}
