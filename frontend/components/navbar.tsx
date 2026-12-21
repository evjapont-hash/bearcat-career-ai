"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronDown, GraduationCap, LogOut, Users } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Switch } from "@/components/ui/switch";
import { api, errorMessage } from "@/lib/api";
import { useUser } from "@/lib/user-context";
import { cn } from "@/lib/utils";

interface LocalUser { id: number; name: string; email: string; role: "student" | "advisor"; plan: string }

export function Navbar() {
  const { user, integrations, signIn, signOut, refresh } = useUser();
  const [users, setUsers] = useState<LocalUser[]>([]);
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (user) api<LocalUser[]>("/api/users").then(setUsers).catch(() => setUsers([]));
  }, [user]);

  const devMode = integrations?.dev_mode ?? process.env.NEXT_PUBLIC_DEV_MODE === "true";

  async function togglePlan(pro: boolean) {
    try {
      await api("/api/dev/plan", { method: "POST", json: { plan: pro ? "pro" : "free" } });
      await refresh();
      toast.success(`Dev mode: switched to ${pro ? "Pro" : "Free"}`);
      router.refresh();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  async function switchTo(u: LocalUser) {
    await signIn(u.id);
    router.push(u.role === "advisor" ? "/advisor" : "/student");
  }

  const links = user?.role === "advisor"
    ? [{ href: "/advisor", label: "Students" }, { href: "/pricing", label: "Pricing" }]
    : user
      ? [{ href: "/student", label: "Dashboard" }, { href: "/student/onboarding", label: "My materials" }, { href: "/pricing", label: "Pricing" }]
      : [{ href: "/pricing", label: "Pricing" }];

  return (
    <header className="sticky top-0 z-40 border-b bg-background/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground text-sm font-bold">B</span>
          <span>Bearcat Career AI</span>
        </Link>
        <nav className="hidden items-center gap-1 sm:flex">
          {links.map((l) => (
            <Link key={l.href} href={l.href}
              className={cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-muted hover:text-foreground",
                pathname === l.href && "bg-muted text-foreground")}>
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3">
          {user && devMode && (
            <label className="flex items-center gap-2 rounded-md border border-dashed px-2 py-1 text-xs text-muted-foreground"
              title="Dev mode only: flip your plan without Stripe">
              Dev: Free
              <Switch checked={user.plan === "pro"} onCheckedChange={togglePlan} aria-label="Toggle Free / Pro" />
              Pro
            </label>
          )}
          {user && <Badge variant={user.plan === "pro" ? "default" : "secondary"}>{user.plan.toUpperCase()}</Badge>}
          {user ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="sm" className="gap-1.5">
                  {user.role === "advisor" ? <Users className="size-3.5" /> : <GraduationCap className="size-3.5" />}
                  <span className="max-w-32 truncate">{user.name}</span>
                  <ChevronDown className="size-3.5" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-64">
                <DropdownMenuLabel>Switch account (local MVP)</DropdownMenuLabel>
                {users.filter((u) => u.id !== user.id).slice(0, 12).map((u) => (
                  <DropdownMenuItem key={u.id} onClick={() => switchTo(u)}>
                    {u.role === "advisor" ? <Users className="size-3.5" /> : <GraduationCap className="size-3.5" />}
                    <span className="truncate">{u.name}</span>
                    <span className="ml-auto text-xs text-muted-foreground">{u.role}</span>
                  </DropdownMenuItem>
                ))}
                <DropdownMenuItem onClick={() => router.push("/login")}>+ Add or sign in as another user</DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => { signOut(); router.push("/login"); }}>
                  <LogOut className="size-3.5" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : (
            <Button size="sm" asChild><Link href="/login">Sign in</Link></Button>
          )}
        </div>
      </div>
    </header>
  );
}
