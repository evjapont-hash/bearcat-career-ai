"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { GraduationCap, Loader2, Users } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, errorMessage } from "@/lib/api";
import type { Role, User } from "@/lib/types";
import { useUser } from "@/lib/user-context";
import { cn } from "@/lib/utils";

interface LocalUser { id: number; name: string; email: string; role: Role; plan: string }

export default function LoginPage() {
  const { signIn } = useUser();
  const router = useRouter();
  const [users, setUsers] = useState<LocalUser[]>([]);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("student");
  const [busy, setBusy] = useState(false);

  useEffect(() => { api<LocalUser[]>("/api/users").then(setUsers).catch(() => setUsers([])); }, []);

  async function go(id: number, r: Role) {
    await signIn(id);
    router.push(r === "advisor" ? "/advisor" : "/student");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const u = await api<User>("/api/auth/login", { method: "POST", json: { email, name, role } });
      await go(u.id, u.role);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto grid max-w-4xl gap-6 py-6 md:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Sign in or create an account</CardTitle>
          <CardDescription>Local MVP sign-in — no password. Use your UC email.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            <div className="grid grid-cols-2 gap-2">
              {(["student", "advisor"] as Role[]).map((r) => (
                <button key={r} type="button" onClick={() => setRole(r)}
                  className={cn("flex items-center justify-center gap-2 rounded-lg border p-3 text-sm capitalize",
                    role === r ? "border-primary bg-primary/5 font-medium" : "text-muted-foreground")}>
                  {r === "student" ? <GraduationCap className="size-4" /> : <Users className="size-4" />} {r}
                </button>
              ))}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" required placeholder="lastfm@mail.uc.edu" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="name">Name <span className="text-muted-foreground">(new accounts)</span></Label>
              <Input id="name" placeholder="Your name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <Button type="submit" className="w-full" disabled={busy}>
              {busy && <Loader2 className="size-4 animate-spin" />} Continue
            </Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Existing local accounts</CardTitle>
          <CardDescription>Switch between student and advisor views for testing.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {users.length === 0 && <p className="text-sm text-muted-foreground">No accounts yet — create one on the left.</p>}
          {users.map((u) => (
            <button key={u.id} onClick={() => go(u.id, u.role)}
              className="flex w-full items-center gap-3 rounded-lg border p-3 text-left text-sm hover:bg-muted">
              {u.role === "advisor" ? <Users className="size-4" /> : <GraduationCap className="size-4" />}
              <div className="min-w-0"><div className="truncate font-medium">{u.name}</div><div className="truncate text-xs text-muted-foreground">{u.email}</div></div>
              <span className="ml-auto text-xs uppercase text-muted-foreground">{u.role} · {u.plan}</span>
            </button>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
