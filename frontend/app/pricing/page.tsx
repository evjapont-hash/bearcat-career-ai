"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Check, Loader2, Minus } from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import { useUser } from "@/lib/user-context";

const ROWS: [string, string | boolean, string | boolean][] = [
  ["Job matches per run", "Top 5", "Unlimited"],
  ["Tailored PDF resumes", "2 / month", "Unlimited"],
  ["Networking contacts per company", "3", "5"],
  ["Verified work emails (Apollo, if configured)", false, true],
  ["Background check: consistency + GitHub scan", true, true],
  ["Background check: deep digital-footprint search", false, true],
  ["Advisor view: students", "Up to 5", "Unlimited"],
  ["Advisor view: CSV export", false, true],
];

function Cell({ v }: { v: string | boolean }) {
  if (v === true) return <Check className="size-4 text-green-600" />;
  if (v === false) return <Minus className="size-4 text-muted-foreground" />;
  return <span>{v}</span>;
}

function Pricing() {
  const { user, integrations, refresh } = useUser();
  const router = useRouter();
  const sp = useSearchParams();
  const [busy, setBusy] = useState(false);

  async function upgrade() {
    if (!user) return router.push("/login");
    setBusy(true);
    try {
      const { url } = await api<{ url: string }>("/api/billing/checkout", { method: "POST" });
      window.location.href = url;
    } catch (e) {
      toast.error(errorMessage(e));
      setBusy(false);
    }
  }

  async function devToggle(plan: "free" | "pro") {
    try {
      await api("/api/dev/plan", { method: "POST", json: { plan } });
      await refresh();
      toast.success(`Dev mode: you're on ${plan.toUpperCase()}`);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const stripeReady = integrations?.stripe.configured;

  return (
    <div className="space-y-6">
      <div className="text-center">
        <h1 className="text-3xl font-semibold">Plans</h1>
        <p className="text-muted-foreground">Start free. Upgrade when you&apos;re applying seriously.</p>
      </div>
      {sp.get("canceled") && <Alert><AlertDescription>Checkout canceled — you&apos;re still on {user?.plan ?? "Free"}.</AlertDescription></Alert>}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">Free {user?.plan === "free" && <Badge variant="secondary">Current</Badge>}</CardTitle>
            <CardDescription><span className="text-3xl font-semibold text-foreground">$0</span> / month</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {ROWS.map(([label, free]) => (
              <div key={label} className="flex items-center justify-between gap-3 border-b py-1.5 last:border-0">
                <span className="text-muted-foreground">{label}</span><Cell v={free} />
              </div>
            ))}
          </CardContent>
          <CardFooter>
            {user?.plan === "pro" && integrations?.dev_mode && <Button variant="outline" className="w-full" onClick={() => devToggle("free")}>Switch to Free (dev)</Button>}
          </CardFooter>
        </Card>
        <Card className="border-primary ring-1 ring-primary/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">Pro {user?.plan === "pro" && <Badge>Current</Badge>}</CardTitle>
            <CardDescription><span className="text-3xl font-semibold text-foreground">$9</span> / month · Stripe test mode</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {ROWS.map(([label, , pro]) => (
              <div key={label} className="flex items-center justify-between gap-3 border-b py-1.5 last:border-0">
                <span className="text-muted-foreground">{label}</span><Cell v={pro} />
              </div>
            ))}
          </CardContent>
          <CardFooter className="flex-col gap-2">
            <Button className="w-full" onClick={upgrade} disabled={busy || user?.plan === "pro" || !stripeReady}>
              {busy && <Loader2 className="size-4 animate-spin" />}
              {user?.plan === "pro" ? "You're on Pro" : stripeReady ? "Upgrade with Stripe (test)" : "Stripe not configured"}
            </Button>
            {!stripeReady && (
              <p className="text-center text-xs text-muted-foreground">
                Add <code>STRIPE_SECRET_KEY=sk_test_…</code> to <code>backend/.env</code> to enable checkout.
                {integrations?.dev_mode && " Or use the dev toggle:"}
              </p>
            )}
            {integrations?.dev_mode && user?.plan !== "pro" && (
              <Button variant="outline" className="w-full" onClick={() => devToggle("pro")}>Switch to Pro (dev mode)</Button>
            )}
            {stripeReady && <p className="text-xs text-muted-foreground">Test card: 4242 4242 4242 4242, any future date, any CVC.</p>}
          </CardFooter>
        </Card>
      </div>
    </div>
  );
}

export default function PricingPage() {
  return <Suspense><Pricing /></Suspense>;
}
