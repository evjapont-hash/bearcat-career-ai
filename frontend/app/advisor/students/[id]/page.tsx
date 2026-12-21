"use client";

import Link from "next/link";
import { use } from "react";
import { ArrowLeft } from "lucide-react";

import { RequireUser } from "@/components/require-user";
import { StudentWorkspace } from "@/components/student-workspace";

export default function AdvisorStudentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <RequireUser role="advisor">
      {() => (
        <div className="space-y-4">
          <Link href="/advisor" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft className="size-3.5" /> All students
          </Link>
          <StudentWorkspace studentId={Number(id)} advisorMode />
        </div>
      )}
    </RequireUser>
  );
}
