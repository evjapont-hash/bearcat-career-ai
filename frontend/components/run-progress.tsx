"use client";

import { useEffect, useRef, useState } from "react";
import { CheckCircle2, CircleDashed, Loader2, XCircle } from "lucide-react";

import { Progress } from "@/components/ui/progress";
import { API_URL, getUserId } from "@/lib/api";
import type { Run, RunEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

const STEPS = [
  { key: "ingestion", label: "Profile ingestion" },
  { key: "audit", label: "Background check" },
  { key: "jobs", label: "Internship discovery" },
  { key: "networking", label: "Networking" },
  { key: "finalize", label: "Readiness" },
];

/** Live pipeline progress over Server-Sent Events. Calls onDone when the run finishes. */
export function RunProgress({ run, onDone }: { run: Run; onDone: () => void }) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [state, setState] = useState({ status: run.status, progress: run.progress, current_step: run.current_step, error: run.error });
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setEvents([]);
    const es = new EventSource(`${API_URL}/api/runs/${run.id}/events?user_id=${getUserId()}`);
    es.addEventListener("log", (e) => setEvents((prev) => [...prev, JSON.parse((e as MessageEvent).data)]));
    es.addEventListener("state", (e) => setState(JSON.parse((e as MessageEvent).data)));
    es.addEventListener("done", () => {
      es.close();
      doneRef.current();
    });
    es.onerror = () => {
      // Browser auto-reconnects; if the run is already finished the server closes cleanly.
    };
    return () => es.close();
  }, [run.id]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [events]);

  const activeIdx = STEPS.findIndex((s) => s.key === state.current_step);
  const finished = state.status === "completed";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium">
          {state.status === "failed" ? "Run failed" : finished ? "Run complete" : "AI agent running…"}
        </span>
        <span className="tabular-nums text-muted-foreground">{state.progress}%</span>
      </div>
      <Progress value={state.progress} />
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {STEPS.map((s, i) => {
          const done = finished || i < activeIdx;
          const active = !finished && i === activeIdx && state.status === "running";
          return (
            <li key={s.key} className={cn("flex items-center gap-1.5 text-xs", done ? "text-foreground" : "text-muted-foreground")}>
              {done ? <CheckCircle2 className="size-3.5 text-green-600" /> : active ? <Loader2 className="size-3.5 animate-spin text-primary" />
                : state.status === "failed" && i === activeIdx ? <XCircle className="size-3.5 text-destructive" /> : <CircleDashed className="size-3.5" />}
              {s.label}
            </li>
          );
        })}
      </ol>
      <div ref={logRef} className="max-h-48 overflow-y-auto rounded-md border bg-muted/30 p-3 font-mono text-xs leading-relaxed">
        {events.length === 0 && <div className="text-muted-foreground">Waiting for the agent…</div>}
        {events.map((ev, i) => (
          <div key={i} className={cn(
            ev.level === "warning" && "text-amber-700 dark:text-amber-400",
            ev.level === "error" && "text-destructive",
            ev.level === "success" && "text-green-700 dark:text-green-400",
          )}>
            <span className="text-muted-foreground">{new Date(ev.ts).toLocaleTimeString()} </span>
            [{ev.step}] {ev.message}
          </div>
        ))}
      </div>
    </div>
  );
}
