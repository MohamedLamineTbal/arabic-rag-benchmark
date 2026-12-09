import { RunList } from "@/components/RunView";

export default function RunsPage() {
  return (
    <>
      <h1>Runs</h1>
      <p className="lede">Every finished evaluation, newest first. Runs are read as written and never changed.</p>
      <RunList />
    </>
  );
}
