import Link from "next/link";
import { HeroScene, Reveal } from "./site-controls";

export default function Home() {
  return (
    <main id="main" tabIndex={-1}>
      <section className="hero" aria-labelledby="hero-title">
        <HeroScene />
        <div className="hero-veil" aria-hidden="true" />
        <div className="container hero-content">
          <p className="kicker"><span />GitHub repository intelligence</p>
          <h1 id="hero-title">Read the<br />repository<span>.</span></h1>
          <p className="hero-description">See how a public GitHub project is maintained, where it needs attention, and how you can contribute.</p>
          <div className="actions">
            <a className="button primary" href="/analyze/">Analyze a repository</a>
            <Link className="button secondary" href="/how-it-works">How it works</Link>
          </div>
        </div>
        <div className="hero-foot container"><a href="#overview"><span aria-hidden="true" />Explore RepoPulse</a></div>
      </section>

      <section id="overview" className="container section editorial">
        <Reveal className="editorial-copy">
          <p className="kicker"><span />Why RepoPulse</p>
          <h2>Know where to look.</h2>
          <p>Repository health is scattered across issues, pull requests, branches, builds, and documentation. RepoPulse brings those signals together and links each finding to the GitHub evidence behind it.</p>
        </Reveal>
        <Reveal className="editorial-art">
          <img src="/art/hero.webp" width={1680} height={945} loading="lazy" decoding="async"
            alt="Dark stone slabs split by a glowing green seam" />
        </Reveal>
      </section>

      <section id="features" className="container section">
        <Reveal>
          <p className="kicker"><span />What it does</p>
          <h2>See the state of a project.</h2>
          <div className="feature-grid">
            <article><span className="feature-icon" aria-hidden="true">◈</span><h3>Repository health</h3><p>Review scores, sampled activity, and coverage gaps in one report.</p></article>
            <article><span className="feature-icon" aria-hidden="true">⌗</span><h3>Contribution readiness</h3><p>Find contribution guides, starter issues, and the evidence behind your checklist.</p></article>
            <article><span className="feature-icon" aria-hidden="true">≋</span><h3>Changes over time</h3><p>Compare snapshots, follow score trends, and export a report when you need it.</p></article>
          </div>
        </Reveal>
      </section>

      <section id="audience" className="audience section">
        <Reveal className="container audience-grid">
          <div className="audience-intro">
            <p className="kicker"><span />Who it’s for</p><h2>Get oriented faster.</h2>
            <picture className="audience-art">
              <source media="(min-width: 1100px) and (min-resolution: 2dppx), (min-width: 1680px)"
                srcSet="/art/home-audience-4k.webp" />
              <img src="/art/home-audience.webp" width={1680} height={945} loading="lazy" decoding="async"
                alt="Three differently shaped smoked-glass pieces sharing a mint-lit work surface" />
            </picture>
          </div>
          <dl>
            <div><dt>Contributors</dt><dd>Decide where to start and find an issue you can work on.</dd></div>
            <div><dt>Maintainers</dt><dd>Spot stale work and gaps in onboarding before they pile up.</dd></div>
            <div><dt>Engineering teams</dt><dd>Review a public project before adopting it or contributing back.</dd></div>
          </dl>
        </Reveal>
      </section>

      <section className="container section final-section editorial">
        <Reveal className="editorial-copy">
          <p className="kicker"><span />How it works</p>
          <h2>From GitHub URL to report.</h2>
          <p>Paste a public repository URL. RepoPulse collects a snapshot, calculates its health score, and links the findings back to GitHub.</p>
          <div className="actions">
            <Link className="button primary" href="/how-it-works">See the analysis process</Link>
            <Link className="button secondary" href="/scoring">See how scoring works</Link>
          </div>
        </Reveal>
        <Reveal className="editorial-art process-art">
          <picture>
            <source media="(min-width: 1100px) and (min-resolution: 2dppx), (min-width: 1680px)"
              srcSet="/art/home-process-4k.webp" />
            <img src="/art/home-process.webp" width={1680} height={945} loading="lazy" decoding="async"
              alt="A mint beam passes from a cluster of metal cells through a glass prism to a patterned glass plate" />
          </picture>
        </Reveal>
      </section>
    </main>
  );
}
