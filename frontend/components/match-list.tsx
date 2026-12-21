"use client";

import { useState } from "react";
import { Download, ExternalLink, FileText, Loader2, MapPin, Pencil } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, downloadFile, errorMessage, isUpgrade, ApiError } from "@/lib/api";
import type { Match, ResumeInfo } from "@/lib/types";
import { cn } from "@/lib/utils";

function ScoreBadge({ score }: { score: number }) {
  const s = Math.round(score);
  return (
    <div className="score-ring flex size-14 shrink-0 items-center justify-center rounded-full" style={{ ["--v" as string]: s }}>
      <div className="flex size-11 flex-col items-center justify-center rounded-full bg-card">
        <span className="text-base font-semibold leading-none tabular-nums">{s}</span>
        <span className="text-[9px] uppercase text-muted-foreground">fit</span>
      </div>
    </div>
  );
}

export function MatchList({ matches, advisorMode, onChanged }: { matches: Match[]; advisorMode?: boolean; onChanged: () => void }) {
  const [busy, setBusy] = useState<number | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [score, setScore] = useState("");
  const [note, setNote] = useState("");

  async function tailor(m: Match) {
    setBusy(m.id);
    try {
      const r = await api<ResumeInfo>(`/api/matches/${m.id}/resume`, { method: "POST" });
      const rejected = r.guardrail?.rejected?.length ?? 0;
      toast.success(`Tailored resume ready (${r.render?.pages ?? 1} page, ${r.method}).`, {
        description: rejected ? `Guardrail reverted ${rejected} AI rewrite(s) that added unsupported claims.` : undefined,
      });
      await downloadFile(r.pdf_url, "resume.pdf");
      onChanged();
    } catch (e) {
      if (!(e instanceof ApiError && isUpgrade(e.detail))) toast.error(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  async function saveOverride(m: Match) {
    try {
      await api(`/api/matches/${m.id}/override`, {
        method: "PATCH", json: { score: score === "" ? null : Number(score), note },
      });
      toast.success("Advisor override saved");
      setEditing(null);
      onChanged();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  if (!matches.length) {
    return <p className="py-8 text-center text-sm text-muted-foreground">No matches yet. Run the AI agent to search live internship postings.</p>;
  }

  return (
    <div className="space-y-3">
      {matches.map((m) => (
        <Card key={m.id} className="py-4">
          <CardContent className="flex gap-4">
            <ScoreBadge score={m.fit_score} />
            <div className="min-w-0 flex-1 space-y-2">
              <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
                <div className="min-w-0">
                  <div className="font-medium leading-tight">{m.title}</div>
                  <div className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
                    <span>{m.company}</span>
                    {m.location && <span className="flex items-center gap-0.5"><MapPin className="size-3" />{m.location}</span>}
                  </div>
                </div>
                <div className="ml-auto flex gap-1.5">
                  <Badge variant="outline">{m.job_type}</Badge>
                  <Badge variant="secondary">{m.source}</Badge>
                </div>
              </div>
              <p className="text-sm">{m.rationale}</p>
              {m.advisor_score_override != null || m.advisor_note ? (
                <p className="rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                  Advisor{m.advisor_score_override != null ? ` set fit to ${m.advisor_score_override} (AI: ${Math.round(m.ai_fit_score)})` : ""}
                  {m.advisor_note ? ` — “${m.advisor_note}”` : ""}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-1">
                {m.matched_skills.slice(0, 8).map((s) => <Badge key={s} className="bg-green-600/10 text-green-800 dark:text-green-300">{s}</Badge>)}
                {m.missing_skills.slice(0, 5).map((s) => <Badge key={s} variant="outline" className="text-muted-foreground">gap: {s}</Badge>)}
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button size="sm" onClick={() => tailor(m)} disabled={busy === m.id}>
                  {busy === m.id ? <Loader2 className="size-3.5 animate-spin" /> : <FileText className="size-3.5" />}
                  {m.resume_id ? "Re-tailor resume" : "Tailor resume (PDF)"}
                </Button>
                {m.resume_id && (
                  <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/resumes/${m.resume_id}/pdf`, "resume.pdf").catch((e) => toast.error(errorMessage(e)))}>
                    <Download className="size-3.5" /> Download
                  </Button>
                )}
                {m.url && (
                  <Button size="sm" variant="ghost" asChild>
                    <a href={m.url} target="_blank" rel="noreferrer"><ExternalLink className="size-3.5" /> Posting</a>
                  </Button>
                )}
                {advisorMode && (
                  <Button size="sm" variant="ghost" onClick={() => {
                    setEditing(editing === m.id ? null : m.id);
                    setScore(m.advisor_score_override?.toString() ?? "");
                    setNote(m.advisor_note ?? "");
                  }}>
                    <Pencil className="size-3.5" /> Override
                  </Button>
                )}
              </div>
              {advisorMode && editing === m.id && (
                <div className={cn("grid gap-2 rounded-md border p-3 sm:grid-cols-[120px_1fr_auto]")}>
                  <Input type="number" min={0} max={100} placeholder="Score" value={score} onChange={(e) => setScore(e.target.value)} />
                  <Textarea rows={1} placeholder="Note for the student" value={note} onChange={(e) => setNote(e.target.value)} />
                  <Button size="sm" onClick={() => saveOverride(m)}>Save</Button>
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
