import { redirect } from "next/navigation";
import { resultPath, uuidPattern } from "./api";
import { WorkspaceClient } from "./workspace-client";

export const metadata = { title: "Workspace" };

export default async function WorkspacePage({ searchParams }) {
  const { analysis, view, evidence } = await searchParams;
  if (typeof analysis === "string" && uuidPattern.test(analysis)) {
    redirect(resultPath(analysis.toLowerCase(), typeof view === "string" ? view : "report",
      typeof evidence === "string" ? evidence : undefined));
  }
  return <main id="main" tabIndex={-1} className="container app-workspace"><WorkspaceClient /></main>;
}
