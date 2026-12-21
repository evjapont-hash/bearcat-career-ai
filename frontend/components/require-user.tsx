"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import type { Role, User } from "@/lib/types";
import { useUser } from "@/lib/user-context";

/** Client-side gate: redirects to /login when signed out, or to the right home for the role. */
export function RequireUser({ role, children }: { role?: Role; children: (user: User) => React.ReactNode }) {
  const { user, loading } = useUser();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (!user) router.replace("/login");
    else if (role && user.role !== role) router.replace(user.role === "advisor" ? "/advisor" : "/student");
  }, [user, loading, role, router]);

  if (loading || !user || (role && user.role !== role)) {
    return <div className="space-y-3"><Skeleton className="h-10 w-64" /><Skeleton className="h-40" /></div>;
  }
  return <>{children(user)}</>;
}
