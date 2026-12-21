"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Bot, FileText, Search, ShieldCheck, Users } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useUser } from "@/lib/user-context";

const FEATURES = [
  { icon: ShieldCheck, title: "Employer background check", body: "See the red flags a recruiter would find — leaked keys on GitHub, mismatched dates, dead portfolio links — with exact fixes." },
  { icon: Search, title: "Live internship discovery", body: "Searches Google Jobs and public Greenhouse, Lever and Ashby boards, then scores each posting 0–100 against your real profile." },
  { icon: FileText, title: "Tailored, honest resumes", body: "Rewrites and reorders your own bullets for each job. A guardrail blocks any invented metric or skill." },
  { icon: Users, title: "Warm outreach", body: "Finds UC alumni, recruiters and hiring managers and drafts LinkedIn notes under 300 characters." },
];

export default function Home() {
  const { user, loading } = useUser();
  const router = useRouter();
  useEffect(() => {
    if (!loading && user) router.replace(user.role === "advisor" ? "/advisor" : "/student");
  }, [user, loading, router]);

  return (
    <div className="space-y-10 py-8">
      <section className="space-y-4 text-center">
        <div className="mx-auto flex size-12 items-center justify-center rounded-xl bg-primary text-primary-foreground"><Bot /></div>
        <h1 className="text-4xl font-semibold tracking-tight">Bearcat Career AI</h1>
        <p className="mx-auto max-w-2xl text-muted-foreground">
          An AI career advisor and internship-hunting agent for University of Cincinnati students — and a readiness dashboard for UC career advisors.
        </p>
        <div className="flex justify-center gap-3">
          <Button size="lg" asChild><Link href="/login">Get started</Link></Button>
          <Button size="lg" variant="outline" asChild><Link href="/pricing">Pricing</Link></Button>
        </div>
      </section>
      <section className="grid gap-4 sm:grid-cols-2">
        {FEATURES.map((f) => (
          <Card key={f.title}>
            <CardContent className="flex gap-3">
              <f.icon className="mt-0.5 size-5 shrink-0 text-primary" />
              <div><div className="font-medium">{f.title}</div><p className="text-sm text-muted-foreground">{f.body}</p></div>
            </CardContent>
          </Card>
        ))}
      </section>
    </div>
  );
}
