import Link from "next/link";
import "./scoring.css";

export const metadata = {
  title: "How scoring works",
  description: "See what RepoPulse checks, how points are earned, and what an unassessed score means.",
};

const flow = [
  ["Check the link", "RepoPulse checks that the URL points to a public GitHub repository."],
  ["Collect a sample", "It reads repository details, top-level files, issues, pull requests, branches, commits, and recent CI runs where available."],
  ["Add up the points", "Fixed rules turn the evidence into six category scores. The same evidence gives the same score."],
  ["Build the report", "RepoPulse shows what it found, where coverage is missing, and which evidence supports its findings and recommendations."],
];

const categories = [
  ["Documentation", 20, "10 points for a README, 5 for a docs folder or entry, and 5 for a contribution guide in the repository’s top-level files."],
  ["Testing and CI", 10, "5 points for a recognized test entry and 5 for a recognized CI configuration or observed workflow runs."],
  ["Issues", 20, "Among sampled open issues with a known update date, more recent activity earns more points. An issue is stale after 90 days without an update. A sample with no open issues earns all 20 points."],
  ["Pull requests", 20, "The same 90-day rule applies to sampled open pull requests. A sample with no open pull requests earns all 20 points."],
  ["Development activity", 20, "An active repository earns 2 points per sampled commit dated within the last 90 days, capped at 20. Archived repositories skip this category."],
  ["Branch activity", 10, "RepoPulse checks the latest commit date on up to five sampled branches. The score is based on the share of checked non-default branches updated in under 90 days."],
];

export default function ScoringPage() {
  return (
    <main id="main" tabIndex={-1} className="scoring-page">
      <section className="scoring-intro">
        <picture className="scoring-art" aria-hidden="true">
          <source media="(min-width: 1680px)" srcSet="/art/scoring-4k.webp" />
          <img src="/art/scoring.webp" width={1680} height={945} alt="" fetchPriority="high" />
        </picture>
        <div className="container">
          <p className="kicker"><span />Repository analysis</p>
          <h1>How scoring works<span>.</span></h1>
          <p className="hero-description">See what RepoPulse checks, where the points come from, and how to read a report with missing evidence.</p>
          <div className="actions"><a className="button primary" href="#score-rules">View the six categories</a><a className="button secondary" href="/analyze/">Analyze a repository</a></div>
        </div>
      </section>

      <section className="container section scoring-section" aria-labelledby="flow-title">
        <h2 id="flow-title">From link to report</h2>
        <figure className="scoring-flow">
          <ol>{flow.map(([title, text], index) => <li key={title}>
            <span className="flow-index" aria-hidden="true">{index + 1}</span>
            <h3>{title}</h3><p>{text}</p>
          </li>)}</ol>
          <figcaption>A signed-in run goes to a background worker and is saved in your workspace. A guest run streams straight to your open page and creates no saved report.</figcaption>
        </figure>
      </section>

      <section id="score-rules" className="container section scoring-section" aria-labelledby="rules-title">
        <div className="scoring-section-head"><h2 id="rules-title">What earns points</h2><p>100 points available</p></div>
        <dl className="scoring-categories">{categories.map(([name, maximum, description]) => <div key={name}>
          <dt><strong>{name}</strong><span>{maximum} pts</span></dt><dd>{description}</dd>
        </div>)}</dl>
        <p className="coverage-note">For example, if three of four sampled open issues with known update dates were updated in under 90 days, the issues category earns 15 of 20 points.</p>
      </section>

      <section className="scoring-example" aria-labelledby="example-title">
        <div className="container scoring-example-inner">
          <div><h2 id="example-title">What if evidence is missing?</h2>
            <p>RepoPulse leaves a category unassessed when it can’t score it. An overall score out of 100 appears only when all six categories are assessed.</p></div>
          <div className="scoring-example-card">
            <p className="example-number">68 <span>/ 90</span></p>
            <h3>Example report</h3>
            <p>Branch data was unavailable, so the 10 branch points were left out. The report shows 68 of 90 assessed points and leaves the overall score blank.</p>
          </div>
        </div>
      </section>

      <section className="container section scoring-section" aria-labelledby="modes-title">
        <h2 id="modes-title">Quick and Standard samples</h2>
        <div className="mode-grid scoring-modes">
          <article><h3>Quick</h3><p>Up to 20 issues, 20 pull requests, 20 commits, and 10 branches. You get a score, evidence, and recommendations.</p></article>
          <article><h3>Standard</h3><p>Up to 100 issues, 100 pull requests, 100 commits, and 30 branches. When available, four AI specialists inspect structure, issues, pull requests, and branches.</p></article>
        </div>
        <p className="coverage-note">Both modes sample up to 100 top-level files and 10 recent workflow runs. The scoring rules are the same in both modes.</p>
        <div className="scoring-recommendations">
          <h3>Who helps write the recommendations?</h3>
          <p>RepoPulse uses <strong>CrewAI</strong> to run the Report Agent, powered by <strong>Google Gemini</strong>. It prioritizes actions using the score, findings, and citations collected through the GitHub MCP service. If the agent is unavailable, RepoPulse uses built-in rules and names that source in the report.</p>
        </div>
        <p className="coverage-note">Contribution readiness is reported separately. It shows evidence for setup and contribution guides, code of conduct, licensing, and open issues labeled <strong>good first issue</strong> or <strong>help wanted</strong>.</p>
        <div className="actions"><a className="button primary" href="/analyze/">Analyze a repository</a><Link className="button secondary" href="/how-it-works">Back to How It Works</Link></div>
      </section>
    </main>
  );
}
