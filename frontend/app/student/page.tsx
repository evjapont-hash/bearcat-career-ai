"use client";

import { RequireUser } from "@/components/require-user";
import { StudentWorkspace } from "@/components/student-workspace";

export default function StudentPage() {
  return <RequireUser role="student">{() => <StudentWorkspace />}</RequireUser>;
}
