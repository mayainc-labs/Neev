# Document Lifecycle

All transaction documents use this status flow.

```
draft → pending_approval → approved → posted
             ↓                              ↓
    returned / rejected              reversed (by a new document)
```

| Status | Who | Effect |
|---|---|---|
| `draft` | Creator | No effect on stock or accounts. Saved on the server |
| `pending_approval` | Creator submits | Appears in the approval queue |
| `returned` | Approver | Goes back to the creator with a reason |
| `rejected` | Approver | Closed. Never posts |
| `approved` | Approver (single or bulk) | Ready to post |
| `posted` | Posting engine | Stock and journal written in one database transaction. Immutable |
| `reversed` | Reversal document | The original stays. The reversal links to it |

Rules:

- The audit trail records each status change with user, time, and reason.
- Bulk approval validates and posts each document separately (decision D7).
- A document number is allocated once. A cancelled number is never reused.
