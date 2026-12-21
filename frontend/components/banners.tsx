"use client";

import { AlertTriangle, Info, ShieldAlert } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useUser } from "@/lib/user-context";

export function HighFlagBanner({ count, who = "your", onView }: { count: number; who?: string; onView?: () => void }) {
  if (!count) return null;
  return (
    <Alert variant="destructive" className="border-destructive/40 bg-destructive/5">
      <ShieldAlert />
      <AlertTitle>{count} HIGH-severity background-check flag{count > 1 ? "s" : ""} found</AlertTitle>
      <AlertDescription>
        A recruiter screening {who} profile would likely see {count > 1 ? "these" : "this"}. Fix before applying.
        {onView && (
          <button onClick={onView} className="ml-1 font-medium underline underline-offset-2">View report</button>
        )}
      </AlertDescription>
    </Alert>
  );
}

/** Tells the user which free-tier integrations are missing and what that changes. */
export function IntegrationNotice() {
  const { integrations } = useUser();
  if (!integrations) return null;
  const notes: string[] = [];
  if (!integrations.llm.configured) notes.push(`LLM: ${integrations.llm.message}`);
  if (!integrations.serpapi.configured) notes.push(integrations.serpapi.message);
  if (!integrations.search.configured || integrations.search.provider === "duckduckgo") notes.push(integrations.search.message);
  if (!notes.length) return null;
  return (
    <Alert className="bg-muted/40">
      {integrations.llm.configured ? <Info /> : <AlertTriangle />}
      <AlertTitle>Running with limited integrations</AlertTitle>
      <AlertDescription>
        <ul className="list-disc pl-4">{notes.map((n) => <li key={n}>{n}</li>)}</ul>
        <span className="text-xs">Add free API keys to <code>backend/.env</code> (see README) and restart the backend.</span>
      </AlertDescription>
    </Alert>
  );
}
