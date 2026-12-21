import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Profile, StudentData } from "@/lib/types";

export function ProfileView({ profile, sources }: { profile: Profile | null; sources: StudentData["source_summary"] }) {
  if (!profile) return <p className="py-8 text-center text-sm text-muted-foreground">Your merged profile appears here after the first run.</p>;
  const skills = [...profile.skills.languages, ...profile.skills.frameworks, ...profile.skills.tools, ...profile.skills.other];
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <div className="space-y-4 md:col-span-2">
        <Card className="gap-3">
          <CardHeader><CardTitle className="text-base">Experience</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {profile.experience.length === 0 && <p className="text-sm text-muted-foreground">None parsed.</p>}
            {profile.experience.map((e) => (
              <div key={e.id}>
                <div className="flex flex-wrap justify-between gap-2 text-sm">
                  <span className="font-medium">{e.title}{e.org && ` · ${e.org}`}</span>
                  <span className="text-muted-foreground">{[e.start, e.end].filter(Boolean).join(" – ")}</span>
                </div>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-muted-foreground">
                  {e.bullets.slice(0, 5).map((b, i) => <li key={i}>{b}</li>)}
                </ul>
                <span className="text-[10px] uppercase text-muted-foreground">source: {e.source}</span>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card className="gap-3">
          <CardHeader><CardTitle className="text-base">Projects</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {profile.projects.length === 0 && <p className="text-sm text-muted-foreground">None parsed.</p>}
            {profile.projects.slice(0, 10).map((p) => (
              <div key={p.id} className="text-sm">
                <span className="font-medium">{p.url ? <a className="underline" href={p.url} target="_blank" rel="noreferrer">{p.name}</a> : p.name}</span>
                {p.tech.length > 0 && <span className="text-muted-foreground"> · {p.tech.slice(0, 5).join(", ")}</span>}
                {(p.description || p.bullets[0]) && <p className="text-muted-foreground">{p.description || p.bullets[0]}</p>}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
      <div className="space-y-4">
        <Card className="gap-3">
          <CardHeader><CardTitle className="text-base">{profile.identity.name || "Identity"}</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm text-muted-foreground">
            {profile.identity.emails.map((e) => <div key={e}>{e}</div>)}
            {profile.identity.phone && <div>{profile.identity.phone}</div>}
            {profile.identity.links.map((l) => <div key={l} className="truncate">{l}</div>)}
          </CardContent>
        </Card>
        <Card className="gap-3">
          <CardHeader><CardTitle className="text-base">Education</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            {profile.education.map((e, i) => (
              <div key={i}>
                <div className="font-medium">{e.school}</div>
                <div className="text-muted-foreground">{[e.degree, e.major].filter(Boolean).join(", ")}</div>
                <div className="text-muted-foreground">{[e.gpa && `GPA ${e.gpa}`, e.grad_term].filter(Boolean).join(" · ")}</div>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card className="gap-3">
          <CardHeader><CardTitle className="text-base">Skills ({skills.length})</CardTitle></CardHeader>
          <CardContent className="flex flex-wrap gap-1">{skills.map((s) => <Badge key={s} variant="secondary">{s}</Badge>)}</CardContent>
        </Card>
        <Card className="gap-3">
          <CardHeader><CardTitle className="text-base">Sources</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            {Object.entries(sources || {}).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-2">
                <span className="capitalize">{k}</span>
                <span className={v.ok ? "text-green-700 dark:text-green-400" : "text-destructive"}>{v.ok ? (v.method ?? "ok") : (v.message ?? "failed")}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
