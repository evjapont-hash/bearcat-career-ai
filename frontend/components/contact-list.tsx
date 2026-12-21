"use client";

import { Copy, ExternalLink, Mail, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Contact } from "@/lib/types";
import { cn } from "@/lib/utils";

const TYPE_LABEL: Record<Contact["contact_type"], string> = {
  uc_alumni: "UC alum",
  recruiter: "Recruiter",
  hiring_manager: "Hiring manager",
  other: "Contact",
};

export function ContactList({ contacts }: { contacts: Contact[] }) {
  if (!contacts.length) {
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        No contacts yet. After a run, real people found via public LinkedIn search results appear here, grouped by company.
      </p>
    );
  }
  const byCompany = contacts.reduce<Record<string, Contact[]>>((acc, c) => {
    (acc[c.company] ||= []).push(c);
    return acc;
  }, {});

  return (
    <div className="space-y-4">
      <p className="text-xs text-muted-foreground">
        People are found from public search results — verify each profile before reaching out. LinkedIn notes are limited to 300 characters.
      </p>
      {Object.entries(byCompany).map(([company, list]) => (
        <Card key={company} className="gap-3">
          <CardHeader><CardTitle className="text-base">{company}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {list.map((c) => (
              <div key={c.id} className="rounded-lg border p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{c.name}</span>
                  <Badge variant={c.contact_type === "uc_alumni" ? "default" : "secondary"}>{TYPE_LABEL[c.contact_type]}</Badge>
                  <Button size="xs" variant="ghost" asChild className="ml-auto">
                    <a href={c.linkedin_url} target="_blank" rel="noreferrer"><ExternalLink className="size-3" /> LinkedIn</a>
                  </Button>
                </div>
                <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{c.headline}</p>
                {c.email && (
                  <p className="mt-1 flex items-center gap-1 text-xs">
                    <Mail className="size-3" /> {c.email}
                    {c.email_verified && <ShieldCheck className="size-3 text-green-600" aria-label="verified" />}
                  </p>
                )}
                <div className="mt-2 rounded-md bg-muted/50 p-2 text-sm">{c.message}</div>
                <div className="mt-1.5 flex items-center justify-between">
                  <span className={cn("text-xs tabular-nums", c.message_length > 300 ? "text-destructive" : "text-muted-foreground")}>
                    {c.message_length}/300
                  </span>
                  <Button size="xs" variant="outline" onClick={() => navigator.clipboard.writeText(c.message).then(() => toast.success("Message copied"))}>
                    <Copy className="size-3" /> Copy message
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
