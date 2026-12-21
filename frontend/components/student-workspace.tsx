"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Bot, Loader2, Settings2 } from "lucide-react";
import { toast } from "sonner";

import { HighFlagBanner, IntegrationNotice } from "@/components/banners";
import { ContactList } from "@/components/contact-list";
import { FlagList } from "@/components/flag-list";
import { MatchList } from "@/components/match-list";
import { ProfileView } from "@/components/profile-view";
import { RunProgress } from "@/components/run-progress";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, errorMessage } from "@/lib/api";
import type { Run, StudentData } from "@/lib/types";
import { useUser } from "@/lib/user-context";

export function StudentWorkspace({ studentId, advisorMode = false }: { studentId?: number; advisorMode?: boolean }) {
  const { user, refresh: refreshUser } = useUser();
  const [data, setData] = useState<StudentData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeRun, setActiveRun] = useState<Run | null>(null);
  const [starting, setStarting] = useState(false);
  const [tab, setTab] = useState("matches");

  const qs = studentId ? `?student_id=${studentId}` : "";
  const load = useCallback(async () => {
    try {
      const d = await api<StudentData>(`/api/students/data${qs}`);
      setData(d);
      setError(null);
      if (d.latest_run && ["queued", "running"].includes(d.latest_run.status)) setActiveRun(d.latest_run);
    } catch (e) {
      setError(errorMessage(e));
    }
  }, [qs]);

  useEffect(() => { load(); }, [load]);

  async function startRun() {
    setStarting(true);
    try {
      const run = await api<Run>("/api/runs", { method: "POST", json: { student_id: studentId ?? null } });
      setActiveRun(run);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setStarting(false);
    }
  }

  const onRunDone = useCallback(async () => {
    await load();
    await refreshUser();
    setActiveRun(null);
    toast.success("AI agent finished — results updated.");
  }, [load, refreshUser]);

  if (error) return <p className="py-10 text-center text-sm text-destructive">{error}</p>;
  if (!data) return <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>;

  const s = data.student;
  const hasInputs = data.inputs.resume_uploaded || data.inputs.linkedin_uploaded || !!data.inputs.github_url || !!data.inputs.handshake_text;
  const effectivePro = s.plan === "pro" || (advisorMode && user?.plan === "pro");
  const resumeLimit = s.limits.resumes_per_month;
  const lastRun = data.latest_run;

  return (
    <div className="space-y-5">
      <HighFlagBanner count={data.high_flag_count} who={advisorMode ? `${s.name}'s` : "your"} onView={() => setTab("audit")} />
      {!advisorMode && <IntegrationNotice />}

      <div className="grid gap-4 md:grid-cols-[220px_1fr]">
        <Card className="items-center justify-center gap-2 text-center">
          <div className="score-ring flex size-28 items-center justify-center rounded-full" style={{ ["--v" as string]: data.readiness_score ?? 0 }}>
            <div className="flex size-22 flex-col items-center justify-center rounded-full bg-card">
              <span className="text-3xl font-semibold tabular-nums">{data.readiness_score ?? "—"}</span>
              <span className="text-[10px] uppercase tracking-wide text-muted-foreground">readiness</span>
            </div>
          </div>
          <CardDescription>Application readiness</CardDescription>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex flex-wrap items-center gap-2">
              {advisorMode ? s.name : "Your AI career agent"}
              <Badge variant={s.plan === "pro" ? "default" : "secondary"}>{s.plan.toUpperCase()}</Badge>
            </CardTitle>
            <CardDescription>
              {advisorMode ? s.email : "Ingests your materials, runs an employer-style background check, finds live internships, and drafts outreach."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {activeRun ? (
              <RunProgress run={activeRun} onDone={onRunDone} />
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <Button onClick={startRun} disabled={starting || !hasInputs}>
                  {starting ? <Loader2 className="size-4 animate-spin" /> : <Bot className="size-4" />}
                  {advisorMode ? "Run pipeline for student" : lastRun ? "Re-run AI agent" : "Run AI agent"}
                </Button>
                <Button variant="outline" asChild>
                  <Link href={advisorMode ? `/student/onboarding?student_id=${s.id}` : "/student/onboarding"}>
                    <Settings2 className="size-4" /> {hasInputs ? "Edit materials & preferences" : "Add materials"}
                  </Link>
                </Button>
                <div className="text-xs text-muted-foreground">
                  {!hasInputs && "Upload a resume first. "}
                  {lastRun && `Last run: ${lastRun.status} · ${new Date(lastRun.started_at).toLocaleString()}. `}
                  {!effectivePro && resumeLimit != null && `Tailored resumes: ${s.usage.resumes_generated}/${resumeLimit} this month.`}
                </div>
              </div>
            )}
            {lastRun?.status === "failed" && !activeRun && lastRun.error && (
              <p className="text-sm text-destructive">Last run failed: {lastRun.error}</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="matches">Matches ({data.matches.length})</TabsTrigger>
          <TabsTrigger value="networking">Networking ({data.contacts.length})</TabsTrigger>
          <TabsTrigger value="audit">
            Background report{data.high_flag_count > 0 && <span className="ml-1 rounded-full bg-red-600 px-1.5 text-[10px] text-white">{data.high_flag_count}</span>}
          </TabsTrigger>
          <TabsTrigger value="profile">Profile</TabsTrigger>
        </TabsList>
        <TabsContent value="matches" className="pt-3">
          {!effectivePro && data.matches.length > 0 && (
            <p className="mb-3 text-xs text-muted-foreground">Free plan shows your top {s.limits.job_matches_per_run} matches per run. <Link href="/pricing" className="underline">Pro</Link> shows all of them.</p>
          )}
          <MatchList matches={data.matches} advisorMode={advisorMode} onChanged={() => { load(); refreshUser(); }} />
        </TabsContent>
        <TabsContent value="networking" className="pt-3"><ContactList contacts={data.contacts} /></TabsContent>
        <TabsContent value="audit" className="pt-3">
          <FlagList flags={data.flags} advisorMode={advisorMode} deepAudit={lastRun?.plan_at_run === "pro"} onChanged={load} />
        </TabsContent>
        <TabsContent value="profile" className="pt-3"><ProfileView profile={data.profile} sources={data.source_summary} /></TabsContent>
      </Tabs>
    </div>
  );
}
