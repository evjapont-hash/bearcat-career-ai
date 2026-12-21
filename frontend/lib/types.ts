export type Role = "student" | "advisor";
export type Plan = "free" | "pro";
export type Severity = "HIGH" | "MEDIUM" | "LOW";

export interface PlanLimits {
  job_matches_per_run: number | null;
  resumes_per_month: number | null;
  contacts_per_company: number;
  deep_footprint_audit: boolean;
  apollo_enrichment: boolean;
  advisor_max_students: number | null;
  advisor_csv_export: boolean;
}

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  plan: Plan;
  usage: { resumes_generated: number; runs_this_month: number; period: string };
  limits: PlanLimits;
  advisor_id: number | null;
}

export interface Preferences {
  free_text: string;
  target_roles: string[];
  industry: string;
  job_type: "internship" | "co-op" | "either";
  locations: string[];
  remote_ok: boolean;
  grad_term: string;
}

export interface Inputs {
  resume_uploaded: boolean;
  linkedin_uploaded: boolean;
  handshake_pdf_uploaded: boolean;
  linkedin_url: string;
  handshake_text: string;
  github_url: string;
  portfolio_url: string;
  preferences: Partial<Preferences>;
  updated_at?: string;
}

export interface RunEvent {
  ts: string;
  step: string;
  level: "info" | "warning" | "error" | "success";
  message: string;
}

export interface Run {
  id: number;
  user_id: number;
  status: "queued" | "running" | "completed" | "failed";
  current_step: string;
  progress: number;
  events: RunEvent[];
  plan_at_run: Plan;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface Flag {
  id: number;
  category: string;
  severity: Severity;
  title: string;
  detail: string;
  evidence: string;
  fix: string;
  dismissed: boolean;
}

export interface Match {
  id: number;
  source: string;
  title: string;
  company: string;
  location: string;
  url: string;
  description: string;
  job_type: string;
  posted_at: string | null;
  fit_score: number;
  ai_fit_score: number;
  rationale: string;
  matched_skills: string[];
  missing_skills: string[];
  advisor_score_override: number | null;
  advisor_note: string | null;
  resume_id: number | null;
}

export interface Contact {
  id: number;
  job_match_id: number | null;
  company: string;
  name: string;
  headline: string;
  linkedin_url: string;
  contact_type: "uc_alumni" | "recruiter" | "hiring_manager" | "other";
  email: string | null;
  email_verified: boolean;
  message: string;
  message_length: number;
}

export interface ResumeInfo {
  id: number;
  job_match_id: number;
  job: { id: number; title: string; company: string } | null;
  method: string;
  guardrail: { rejected: { text: string; reason: string }[]; rewritten: number } | null;
  render: { engine: string; pages: number } | null;
  created_at: string;
  pdf_url: string;
}

export interface Profile {
  identity: { name: string; emails: string[]; phone: string; location: string; links: string[] };
  summary: string;
  education: { school: string; degree: string; major: string; gpa: string; grad_term: string; start: string; end: string }[];
  experience: { id: string; org: string; title: string; start: string; end: string; bullets: string[]; source: string }[];
  projects: { id: string; name: string; description: string; bullets: string[]; tech: string[]; url: string; source: string }[];
  skills: { languages: string[]; frameworks: string[]; tools: string[]; other: string[] };
  certifications: string[];
  github: { username: string; bio: string; url: string; public_repos: number; repos: { name: string; url: string; language: string; stars: number }[] } | null;
  portfolio: { url: string; title: string; reachable: boolean; links_broken: string[] } | null;
  handshake: { saved_jobs: string[]; interests: string[] } | null;
}

export interface StudentData {
  student: User;
  inputs: Inputs;
  profile: Profile | null;
  source_summary: Record<string, { ok: boolean; message?: string; method?: string }>;
  readiness_score: number | null;
  latest_run: Run | null;
  flags: Flag[];
  high_flag_count: number;
  matches: Match[];
  contacts: Contact[];
  resumes: ResumeInfo[];
}

export interface AdvisorStudentRow {
  id: number;
  name: string;
  email: string;
  plan: Plan;
  advisor_id: number | null;
  readiness_score: number | null;
  high_flags: number;
  medium_flags: number;
  low_flags: number;
  match_count: number;
  top_match: { title: string; company: string; fit_score: number } | null;
  resumes: number;
  last_run: { id: number; status: string; progress: number; started_at: string } | null;
}

export interface UpgradeDetail {
  error: "upgrade_required";
  feature: string;
  limit: number | null;
  used: number | null;
  plan: Plan;
  message: string;
  upgrade_url: string;
}

export interface Integrations {
  llm: { configured: boolean; provider: string; message: string };
  serpapi: { configured: boolean; message: string };
  search: { configured: boolean; provider: string; message: string };
  github: { configured: boolean; message: string };
  apollo: { configured: boolean };
  stripe: { configured: boolean; webhook: boolean };
  dev_mode: boolean;
  plans: Record<Plan, PlanLimits>;
}
