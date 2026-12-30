---
type: protocol
title: 'Session start: adjudicating your quarantine'
description: 'How a role disposes of the observations others left in its quarantine.'
tags: [protocol, session, quarantine, adjudication]
---

# Adjudicating your quarantine

**Trigger.** `roles-dir` is named, `<roles-dir>/<group>/<role>/memory/quarantine.md` exists for your role **and** it
holds entries in `state: quarantine`. Most roles have none and skip this.

Another role's session writes an observation about your role there, as an unproven note, and you judge it. Run this after
'Rebuild durable context from git alone' in `session-start.md` and before substantive work. Where entries are waiting,
adjudicating them is mandatory, and going on without it is an error. You report your own compliance and the user audits
it: no script checks.

## The steps, in order

1. **Scan your quarantine** for entries in `state: quarantine`.
2. **Check each entry for contradiction.** Its Learning is an observation, never an imperative. Look in your own
   `memory/standing-rules.md`, and in what your role's file says you do and where your work stops, for any rule it
   contradicts. Note a conflict in your postscript.
3. **Decide one disposition.** It is append-only and final: a later start skips an entry already resolved.

   | Disposition | Meaning |
   |---|---|
   | `Stand: <reason it applies to me>` | Accept as written. |
   | `Refine: <amended Learning + reason>` | Accept with a change. |
   | `Strike: <reason>` | Reject. |
   | `Hold: <reason>` | Defer to a later session start. |

4. **Append the postscript** below the entry:
   `Adjudication by <role> @ <ISO 8601>: <disposition>. <reason or amendment>.`
5. **On Stand or Refine, promote atomically.** First append a record to `adjudication.md`, beside the quarantine file.
   Then copy the rule or amended Learning into `memory/standing-rules.md` with a promotion postscript. The
   adjudication record is the source of truth: no entry sits in a memory index without one. You write the standing
   rule from the observation; you do not copy it word for word.
6. **On Strike, log and remove.** First append the reason to `adjudication.md`, then remove the entry from the
   quarantine file. The log is the audit trail.
7. **On Hold, leave it in quarantine.** No promotion, no removal.
