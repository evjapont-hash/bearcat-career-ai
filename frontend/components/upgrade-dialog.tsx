"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { UPGRADE_EVENT } from "@/lib/api";
import type { UpgradeDetail } from "@/lib/types";

/** Global listener: any 402/403 `upgrade_required` response opens this dialog. */
export function UpgradeDialog() {
  const [detail, setDetail] = useState<UpgradeDetail | null>(null);

  useEffect(() => {
    const on = (e: Event) => setDetail((e as CustomEvent<UpgradeDetail>).detail);
    window.addEventListener(UPGRADE_EVENT, on);
    return () => window.removeEventListener(UPGRADE_EVENT, on);
  }, []);

  return (
    <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><Sparkles className="size-4 text-primary" /> Upgrade to Pro</DialogTitle>
          <DialogDescription>{detail?.message}</DialogDescription>
        </DialogHeader>
        {detail?.limit != null && (
          <p className="text-sm text-muted-foreground">Used {detail.used ?? 0} of {detail.limit} on the Free plan.</p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => setDetail(null)}>Not now</Button>
          <Button asChild onClick={() => setDetail(null)}><Link href={detail?.upgrade_url || "/pricing"}>See Pro plans</Link></Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
