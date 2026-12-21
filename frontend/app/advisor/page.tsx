"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Download, Loader2, Lock, Play, ShieldAlert } from "lucide-react";
import { toast } from "sonner";

import { SeverityBadge } from "@/components/flag-list";
import { RequireUser } from "@/components/require-user";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, ApiError, downloadFile, errorMessage, isUpgrade } from "@/lib/api";
import type { AdvisorStudentRow, User } from "@/lib/types";

interface ListOut { students: AdvisorStudentRow[]; total: number; hidden: number; limit: number | null }

function Dashboard({ user }: { user: User }) {
  const [data, setData] = useState<ListOut | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const load = useCallback(() => api<ListOut>("/api/advisor/students").then(setData).catch((e) => toast.error(errorMessage(e))), []);
  useEffect(() => {
    load();
    const t = setInterval(load, 8000); // keep run status fresh
    return () => clearInterval(t);
  }, [load, user.plan]);

  async function run(id: number) {
    setBusy(id);
    try {
      await api("/api/runs", { method: "POST", json: { student_id: id } });
      toast.success("Pipeline started");
      load();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  async function exportCsv() {
    try {
      await downloadFile("/api/advisor/export.csv", "bearcat_students.csv");
    } catch (e) {
      if (!(e instanceof ApiError && isUpgrade(e.detail))) toast.error(errorMessage(e));
    }
  }

  const flagged = data?.students.filter((s) => s.high_flags > 0) ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Advisor dashboard</h1>
          <p className="text-sm text-muted-foreground">Readiness, background-check risks and matches for your students.</p>
        </div>
        <Button variant="outline" onClick={exportCsv}>
          {user.plan === "pro" ? <Download className="size-4" /> : <Lock className="size-4" />} Export CSV
        </Button>
      </div>

      {flagged.length > 0 && (
        <Alert variant="destructive" className="border-destructive/40 bg-destructive/5">
          <ShieldAlert />
          <AlertTitle>{flagged.length} student{flagged.length > 1 ? "s have" : " has"} HIGH-severity background-check flags</AlertTitle>
          <AlertDescription>{flagged.map((s) => s.name).join(", ")}</AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Students</CardTitle>
          <CardDescription>{data ? `${data.students.length} shown of ${data.total}` : "Loading…"}</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Student</TableHead>
                <TableHead className="text-right">Readiness</TableHead>
                <TableHead>Risk flags</TableHead>
                <TableHead>Top match</TableHead>
                <TableHead className="text-right">Matches</TableHead>
                <TableHead>Last run</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {data?.students.length === 0 && (
                <TableRow><TableCell colSpan={7} className="py-8 text-center text-muted-foreground">No students yet. Students appear here once they create an account.</TableCell></TableRow>
              )}
              {data?.students.map((s) => (
                <TableRow key={s.id}>
                  <TableCell>
                    <Link href={`/advisor/students/${s.id}`} className="font-medium hover:underline">{s.name}</Link>
                    <div className="text-xs text-muted-foreground">{s.email}</div>
                  </TableCell>
                  <TableCell className="text-right text-base font-semibold tabular-nums">{s.readiness_score ?? "—"}</TableCell>
                  <TableCell>
                    <div className="flex gap-1">
                      {s.high_flags > 0 && <span className="flex items-center gap-0.5"><SeverityBadge s="HIGH" /><span className="text-xs">{s.high_flags}</span></span>}
                      {s.medium_flags > 0 && <span className="flex items-center gap-0.5"><SeverityBadge s="MEDIUM" /><span className="text-xs">{s.medium_flags}</span></span>}
                      {!s.high_flags && !s.medium_flags && <span className="text-xs text-muted-foreground">{s.last_run ? "Clear" : "—"}</span>}
                    </div>
                  </TableCell>
                  <TableCell className="max-w-56">
                    {s.top_match ? (
                      <div className="truncate text-sm">{s.top_match.title} <span className="text-muted-foreground">@ {s.top_match.company}</span></div>
                    ) : <span className="text-xs text-muted-foreground">—</span>}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{s.match_count}</TableCell>
                  <TableCell>
                    {s.last_run ? (
                      <Badge variant={s.last_run.status === "failed" ? "destructive" : s.last_run.status === "completed" ? "secondary" : "default"}>
                        {s.last_run.status}{s.last_run.status === "running" ? ` ${s.last_run.progress}%` : ""}
                      </Badge>
                    ) : <span className="text-xs text-muted-foreground">never</span>}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button size="sm" variant="outline" onClick={() => run(s.id)} disabled={busy === s.id || s.last_run?.status === "running"}>
                      {busy === s.id ? <Loader2 className="size-3.5 animate-spin" /> : <Play className="size-3.5" />} Run
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {data && data.hidden > 0 && (
                <TableRow>
                  <TableCell colSpan={7} className="bg-muted/40 py-4 text-center text-sm">
                    <Lock className="mr-1 inline size-3.5" /> {data.hidden} more student{data.hidden > 1 ? "s" : ""} hidden — the Free plan shows {data.limit}.{" "}
                    <Link href="/pricing" className="font-medium text-primary underline">Upgrade to Pro</Link> for unlimited students.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

export default function AdvisorPage() {
  return <RequireUser role="advisor">{(u) => <Dashboard user={u} />}</RequireUser>;
}
