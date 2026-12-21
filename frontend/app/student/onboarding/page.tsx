"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { OnboardingForm } from "@/components/onboarding-form";
import { RequireUser } from "@/components/require-user";

function Inner() {
  const sp = useSearchParams();
  const sid = sp.get("student_id");
  return (
    <RequireUser>
      {(user) => (
        <div className="space-y-5">
          <div>
            <h1 className="text-2xl font-semibold">{sid ? "Student materials" : "Your materials"}</h1>
            <p className="text-sm text-muted-foreground">
              {user.role === "advisor" ? "Editing on the student's behalf." : "Upload what you have — everything except the resume is optional."}
            </p>
          </div>
          <OnboardingForm studentId={sid ? Number(sid) : undefined} />
        </div>
      )}
    </RequireUser>
  );
}

export default function OnboardingPage() {
  return <Suspense><Inner /></Suspense>;
}
