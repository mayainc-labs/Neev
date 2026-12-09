"use client";

import { Send } from "lucide-react";

import { Button } from "@/components/ui/button";

type Status = "not_sent" | "sent" | "failed";

/** The result of the last invitation email, and "Send again". The server allows it once a minute. */
export function EmailState({
  status,
  error,
  pending,
  onSend,
}: {
  status: Status;
  error: string;
  pending: boolean;
  onSend: () => void;
}) {
  return (
    <span className="inline-flex items-center gap-2">
      {status === "sent" ? (
        <span className="text-[13px] text-muted">Email sent</span>
      ) : status === "failed" ? (
        <span className="text-[13px] font-[650] text-critical" title={error || undefined}>
          Email not sent
        </span>
      ) : (
        <span className="text-[13px] text-caution">No email yet</span>
      )}
      <Button size="sm" variant="quiet" pending={pending} onClick={onSend}>
        <Send className="size-3.5" aria-hidden /> Send again
      </Button>
    </span>
  );
}
