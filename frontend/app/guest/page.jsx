import { GuestWorkspace } from "./guest-workspace";

export const metadata = { title: "Guest workspace" };

export default function GuestPage() {
  return (
    <main id="main" tabIndex={-1} className="container guest-main">
      <GuestWorkspace />
    </main>
  );
}
