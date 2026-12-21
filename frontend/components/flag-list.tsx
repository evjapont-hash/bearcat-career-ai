"use client";

import { CheckCircle2, EyeOff, Lock, RotateCcw } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import type { Flag, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEV_STYLE: Record<Severity, string> = {
  HIGH: "bg-red-600 text-white",
  MEDIUM: "bg-amber-500 text-white",
  LOW: "bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100",
};
const CATEGORY: Record<string, string> = {
  consistency: "Resume ↔ LinkedIn consistency",
  professionalism: "Professionalism",
  github: "GitHub hygiene",
  digital_footprint: "Digital footprint",
};

export function SeverityBadge({ s }: { s: Severity }) {
  return <Badge className={SEV_STYLE[s]}>{s}</Badge>;
}

export function FlagList({ flags, advisorMode, deepAudit, onChanged }: {
  flags: Flag[]; advisorMode?: boolean; deepAudit: boolean; onChanged: () => void;
}) {
  async function dismiss(f: Flag, dismissed: boolean) {
    try {
      await api(`/api/flags/${f.id}/dismiss`, { method: "PATCH", json: { dismissed } });
      onChanged();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const counts = { HIGH: 0, MEDIUM: 0, LOW: 0 } as Record<Severity, number>;
  flags.filter((f) => !f.dismissed).forEach((f) => counts[f.severity]++);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {(["HIGH", "MEDIUM", "LOW"] as Severity[]).map((s) => (
          <span key={s} className="flex items-center gap-1"><SeverityBadge s={s} /> {counts[s]}</span>
        ))}
        {!deepAudit && (
          <span className="ml-auto flex items-center gap-1 text-xs text-muted-foreground">
            <Lock className="size-3" /> Deep digital-footprint search is <Link href="/pricing" className="underline">Pro</Link>
          </span>
        )}
      </div>
      {flags.length === 0 && (
        <p className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
          <CheckCircle2 className="size-4 text-green-600" /> No red flags found in the last run.
        </p>
      )}
      {flags.map((f) => (
        <div key={f.id} className={cn("rounded-lg border p-4", f.dismissed && "opacity-50")}>
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge s={f.severity} />
            <span className="font-medium">{f.title}</span>
            <span className="text-xs text-muted-foreground">{CATEGORY[f.category] ?? f.category}</span>
            {advisorMode && (
              <Button size="xs" variant="ghost" className="ml-auto" onClick={() => dismiss(f, !f.dismissed)}>
                {f.dismissed ? <><RotateCcw className="size-3" /> Restore</> : <><EyeOff className="size-3" /> Dismiss</>}
              </Button>
            )}
          </div>
          {f.detail && <p className="mt-1.5 text-sm text-muted-foreground">{f.detail}</p>}
          {f.evidence && (
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all rounded bg-muted/60 p-2 text-xs">{f.evidence}</pre>
          )}
          {f.fix && <p className="mt-2 text-sm"><span className="font-medium">How to fix: </span>{f.fix}</p>}
        </div>
      ))}
    </div>
  );
}
