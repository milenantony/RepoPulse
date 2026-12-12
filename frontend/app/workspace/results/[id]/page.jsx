import { notFound } from "next/navigation";
import { uuidPattern } from "../../api";
import { ResultClient } from "../../result-client";

export const metadata = { title: "Analysis results" };

export default async function ResultPage({ params, searchParams }) {
  const { id } = await params;
  if (!uuidPattern.test(id)) notFound();
  const { view, evidence } = await searchParams;
  return (
    <main id="main" tabIndex={-1} className="container app-workspace">
      <ResultClient key={id} id={id.toLowerCase()} view={typeof view === "string" ? view : "report"}
        evidence={typeof evidence === "string" ? evidence : undefined} />
    </main>
  );
}
