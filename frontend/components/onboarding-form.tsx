"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, Upload } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api";
import type { Inputs, Preferences } from "@/lib/types";

const splitList = (s: string) => s.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean);
const urlOk = (s: string) => !s || /^(https?:\/\/)?[\w.-]+\.[a-z]{2,}(\/\S*)?$/i.test(s.trim());

function FileField({ id, label, hint, uploaded, file, onFile }: {
  id: string; label: string; hint: string; uploaded: boolean; file: File | null; onFile: (f: File | null) => void;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <label htmlFor={id} className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed p-3 text-sm hover:bg-muted/50">
        {file || uploaded ? <CheckCircle2 className="size-4 text-green-600" /> : <Upload className="size-4 text-muted-foreground" />}
        <span className="truncate">{file ? file.name : uploaded ? "Uploaded — choose a file to replace" : "Choose PDF…"}</span>
      </label>
      <input id={id} type="file" accept="application/pdf,.pdf" className="sr-only"
        onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
      <p className="text-xs text-muted-foreground">{hint}</p>
    </div>
  );
}

export function OnboardingForm({ studentId }: { studentId?: number }) {
  const router = useRouter();
  const [inputs, setInputs] = useState<Inputs | null>(null);
  const [resume, setResume] = useState<File | null>(null);
  const [linkedinPdf, setLinkedinPdf] = useState<File | null>(null);
  const [handshakePdf, setHandshakePdf] = useState<File | null>(null);
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [handshakeText, setHandshakeText] = useState("");
  const [githubUrl, setGithubUrl] = useState("");
  const [portfolioUrl, setPortfolioUrl] = useState("");
  const [freeText, setFreeText] = useState("");
  const [roles, setRoles] = useState("");
  const [industry, setIndustry] = useState("");
  const [jobType, setJobType] = useState<Preferences["job_type"]>("either");
  const [locations, setLocations] = useState("");
  const [remoteOk, setRemoteOk] = useState(true);
  const [gradTerm, setGradTerm] = useState("");
  const [saving, setSaving] = useState(false);
  const qs = studentId ? `?student_id=${studentId}` : "";

  useEffect(() => {
    api<Inputs>(`/api/students/inputs${qs}`).then((i) => {
      setInputs(i);
      setLinkedinUrl(i.linkedin_url);
      setHandshakeText(i.handshake_text);
      setGithubUrl(i.github_url);
      setPortfolioUrl(i.portfolio_url);
      const p = i.preferences || {};
      setFreeText(p.free_text ?? "");
      setRoles((p.target_roles ?? []).join(", "));
      setIndustry(p.industry ?? "");
      setJobType(p.job_type ?? "either");
      setLocations((p.locations ?? []).join(", "));
      setRemoteOk(p.remote_ok ?? true);
      setGradTerm(p.grad_term ?? "");
    }).catch((e) => toast.error(errorMessage(e)));
  }, [qs]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    for (const [label, v] of [["GitHub", githubUrl], ["Portfolio", portfolioUrl], ["LinkedIn", linkedinUrl]] as const) {
      if (!urlOk(v)) return toast.error(`${label} URL doesn't look valid.`);
    }
    if (!resume && !inputs?.resume_uploaded && !linkedinPdf && !inputs?.linkedin_uploaded) {
      return toast.error("Upload at least a resume or a LinkedIn PDF.");
    }
    const prefs: Preferences = {
      free_text: freeText, target_roles: splitList(roles), industry, job_type: jobType,
      locations: splitList(locations), remote_ok: remoteOk, grad_term: gradTerm,
    };
    const fd = new FormData();
    if (studentId) fd.set("student_id", String(studentId));
    fd.set("linkedin_url", linkedinUrl);
    fd.set("handshake_text", handshakeText);
    fd.set("github_url", githubUrl);
    fd.set("portfolio_url", portfolioUrl);
    fd.set("preferences", JSON.stringify(prefs));
    if (resume) fd.set("resume", resume);
    if (linkedinPdf) fd.set("linkedin_pdf", linkedinPdf);
    if (handshakePdf) fd.set("handshake_pdf", handshakePdf);
    setSaving(true);
    try {
      await api("/api/students/inputs", { method: "PUT", body: fd });
      toast.success("Saved. Run the AI agent from your dashboard.");
      router.push(studentId ? `/advisor/students/${studentId}` : "/student");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  if (!inputs) return <Loader2 className="mx-auto mt-10 size-6 animate-spin text-muted-foreground" />;

  return (
    <form onSubmit={save} className="grid gap-5 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Profile materials</CardTitle>
          <CardDescription>PDFs are parsed locally on the backend and never shared.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <FileField id="resume" label="Resume (PDF)" hint="Your master resume — the source of truth for tailoring."
            uploaded={inputs.resume_uploaded} file={resume} onFile={setResume} />
          <FileField id="linkedin" label="LinkedIn profile (PDF export)" hint="LinkedIn → your profile → More → Save to PDF."
            uploaded={inputs.linkedin_uploaded} file={linkedinPdf} onFile={setLinkedinPdf} />
          <div className="space-y-1.5">
            <Label htmlFor="li-url">LinkedIn URL <span className="text-muted-foreground">(optional)</span></Label>
            <Input id="li-url" placeholder="linkedin.com/in/your-name" value={linkedinUrl} onChange={(e) => setLinkedinUrl(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="hs">Handshake profile / saved jobs <span className="text-muted-foreground">(paste)</span></Label>
            <Textarea id="hs" rows={4} placeholder="Paste text from your Handshake profile or saved jobs. We never log in to Handshake."
              value={handshakeText} onChange={(e) => setHandshakeText(e.target.value)} />
          </div>
          <FileField id="handshake" label="…or Handshake PDF export (optional)" hint="Print your Handshake profile to PDF."
            uploaded={inputs.handshake_pdf_uploaded} file={handshakePdf} onFile={setHandshakePdf} />
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="gh">GitHub URL</Label>
              <Input id="gh" placeholder="github.com/username" value={githubUrl} onChange={(e) => setGithubUrl(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="pf">Portfolio URL</Label>
              <Input id="pf" placeholder="yourname.dev" value={portfolioUrl} onChange={(e) => setPortfolioUrl(e.target.value)} />
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What are you looking for?</CardTitle>
          <CardDescription>Used to search and rank live postings.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="ft">In your own words</Label>
            <Textarea id="ft" rows={3} placeholder="e.g. Backend or data engineering co-op, ideally in Cincinnati, interested in healthcare tech."
              value={freeText} onChange={(e) => setFreeText(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="roles">Target roles <span className="text-muted-foreground">(comma-separated)</span></Label>
            <Input id="roles" placeholder="Software Engineer, Data Analyst" value={roles} onChange={(e) => setRoles(e.target.value)} />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="ind">Target industry</Label>
              <Input id="ind" placeholder="Fintech, Healthcare, Consumer goods…" value={industry} onChange={(e) => setIndustry(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Internship or co-op</Label>
              <Select value={jobType} onValueChange={(v) => setJobType(v as Preferences["job_type"])}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="either">Either</SelectItem>
                  <SelectItem value="internship">Internship</SelectItem>
                  <SelectItem value="co-op">Co-op</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="loc">Preferred locations <span className="text-muted-foreground">(comma-separated, blank = anywhere)</span></Label>
            <Input id="loc" placeholder="Cincinnati, OH; Columbus, OH; Chicago, IL" value={locations} onChange={(e) => setLocations(e.target.value)} />
          </div>
          <div className="flex items-center justify-between rounded-lg border p-3">
            <Label htmlFor="remote">Include remote roles</Label>
            <Switch id="remote" checked={remoteOk} onCheckedChange={setRemoteOk} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="grad">Expected graduation term</Label>
            <Input id="grad" placeholder="May 2027" value={gradTerm} onChange={(e) => setGradTerm(e.target.value)} />
          </div>
          <Button type="submit" className="w-full" disabled={saving}>
            {saving && <Loader2 className="size-4 animate-spin" />} Save materials
          </Button>
        </CardContent>
      </Card>
    </form>
  );
}
