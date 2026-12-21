"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { CheckCircle2, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, errorMessage } from "@/lib/api";
import type { User } from "@/lib/types";
import { useUser } from "@/lib/user-context";

function Success() {
  const sp = useSearchParams();
  const { user, refresh } = useUser();
  const [state, setState] = useState<"checking" | "ok" | "pending" | "error">("checking");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    const sid = sp.get("session_id");
    if (!sid || !user) return;
    // Confirms with Stripe server-side — works even if `stripe listen` isn't running for the webhook.
    api<User>("/api/billing/confirm", { method: "POST", json: { session_id: sid } })
      .then(async (u) => { await refresh(); setState(u.plan === "pro" ? "ok" : "pending"); })
      .catch((e) => { setMsg(errorMessage(e)); setState("error"); });
  }, [sp, user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <Card className="mx-auto max-w-md text-center">
      <CardHeader><CardTitle>Checkout</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {state === "checking" && <Loader2 className="mx-auto size-6 animate-spin" />}
        {state === "ok" && <p className="flex items-center justify-center gap-2"><CheckCircle2 className="size-5 text-green-600" /> You&apos;re on Pro. Thanks!</p>}
        {state === "pending" && <p>Payment is still processing — refresh in a moment.</p>}
        {state === "error" && <p className="text-destructive">{msg}</p>}
        <Button asChild><Link href={user?.role === "advisor" ? "/advisor" : "/student"}>Back to dashboard</Link></Button>
      </CardContent>
    </Card>
  );
}

export default function SuccessPage() {
  return <Suspense><Success /></Suspense>;
}
