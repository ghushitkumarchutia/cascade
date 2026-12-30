# Google Workspace checks

**2026-12-30 · Live integration unverified.** The repository contains the [pilot requirements](Cascade-Phase-1-Development-Plan.md#4-google-integration). Organization approval and test resources are pending confirmation. Local setup uses synthetic data.

| Gate                     | Status  | Evidence needed                                                                                                                                                                                                         |
| ------------------------ | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Organization and project | Pending | Administrator approval for one organization-owned internal OAuth project, an eligible reviewer, Drive v3 and optional Admin SDK Directory.                                                                              |
| Test drive               | Pending | One allowlisted disposable shared drive, harmless test folders and a reviewer with direct Manager membership.                                                                                                           |
| Identity and consent     | Pending | Exact origin and callback, verified hosted domain, matching sign-in and consent subject, denial, expiry, reconnect and revocation.                                                                                      |
| Drive scope              | Pending | Confirm actual online grants for `openid email` and `https://www.googleapis.com/auth/drive.metadata.readonly`.                                                                                                          |
| Directory scope          | Pending | Check optional `https://www.googleapis.com/auth/admin.directory.group.member.readonly` and delegated group visibility separately.                                                                                       |
| Live storage             | Blocked | Administrator confirmation of permitted use, verification or exception, Limited Use, caching, privacy, retention, revocation and deletion. Retention defaults to disabled. The approved lifetime is capped at 24 hours. |
| Live acceptance          | Blocked | Requires approved access and storage. Record each case below with its date, result and sanitized evidence.                                                                                                              |

The live checks cover exact grants, callback identity, returned field masks, direct Manager proof, denied Directory access, nested and hidden groups, external members, a second access path, the Manager exception, a metadata-only folder and a fresh scan after a manual edit. Each case is currently unavailable. Record synthetic and mocked results separately.

Keep identifiers, credentials, raw responses and real Workspace content out of this log.
