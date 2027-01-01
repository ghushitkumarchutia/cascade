# Cascade — Phase 1 development plan

**One developer · 10–15 working days · 72 estimated hours for all 15 days · Research reviewed 25 December 2026**

Use this document as the implementation plan for the first release. The [earlier plan](Cascade-Development-Plan.md) remains a reference for future work. Its larger infrastructure and background-processing design are outside this release.

**Start here.** Build the example below in plain Python. Make its predictions pass automated tests. Then put a database, an API and a browser around that working model. The first milestone is a complete review using fictional data. The second is the same review using authorized Google metadata.

| If you need to understand…      | Read                                                                                                                                     |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| What the user actually does     | [The case](#1-the-case-to-solve) and [seven pages](#2-seven-pages-one-review)                                                            |
| Why the prediction is correct   | [Permission rules](#3-permission-rules) and [Google evidence](#4-google-integration)                                                     |
| How to organize the code        | [Design](#5-design-and-module-boundaries), [file tree](#6-complete-proposed-file-tree) and [database](#7-database-and-worker)            |
| How the browser talks to Python | [HTTP contract](#8-http-contract)                                                                                                        |
| What to build today             | [Setup and checks](#9-setup-and-checks), [daily plan](#10-daily-plan) and [day-by-day file contracts](Cascade-Phase-1-File-Contracts.md) |
| How to present and extend it    | [Deployment](#11-small-deployment), [change examples](#12-adding-features-safely) and [acceptance](#13-final-review)                     |

## 1. The case to solve

A research lab shares its department drive with collaborators. Before restricting **Participant Records**, the coordinator wants to know which people will lose useful access and which sensitive files will remain shared.

[DriveGroups, pp. 7–8](https://sarahmorrisonsmith.com/wp-content/uploads/2025/05/Group.pdf) reports that 32 participants described a need to limit sharing and 15 raised visibility difficulties. In [Forgotten But Not Gone, p. 9](https://www.blaseur.com/papers/chi18retrospectivecloud.pdf), participants wanted sharing stopped in 11% of the 447 file-recipient pairs examined. These studies motivate the problem. [Google’s own guidance](https://support.google.com/drive/answer/14254362?hl=en) confirms why the sharing dialog can surprise users. An apparently removed person may still have access through a group or general sharing.

### The first fixture doubles as the interview demonstration

```text
Lab shared drive                         Mina is Manager
└── Department                          Lab Team is Contributor. Arun and Bea belong to it.
    └── Participant Records             selected folder, initially unrestricted
        ├── Consent.xlsx                Arun also has a direct Viewer grant
        └── Notes.docx                  Alumni group has Viewer access
                                        Sam belongs to Alumni through Class of 2025
```

The administrator wants Arun and Sam to lose content access, and Bea to retain editing throughout Participant Records. Enable limited access on the selected folder in the preview.

| Person | Expected result from this proposal                    | What Cascade must explain                                                                                     |
| ------ | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Arun   | Loses inherited editing, keeps Viewer on Consent.xlsx | The grant starts at the file. The parent change cannot remove it.                                             |
| Bea    | Loses editing on both files                           | Her only grant starts above the new boundary. Add a proposed direct Contributor grant at Participant Records. |
| Sam    | Keeps Viewer on Notes.docx                            | Show Sam → Class of 2025 → Alumni → Notes.docx.                                                               |
| Mina   | Keeps Manager access                                  | Drive managers retain access through limited folders.                                                         |

**What makes the demo useful.** Fix Bea’s proposed access. The two file-level violations must remain visible. Give the administrator a checklist of the exact grant sources to inspect. Keep file-level changes outside the folder simulator. If the administrator also removes those file grants in Drive, the new configuration can differ from the prediction while satisfying every requirement. Show both facts.

**Author the demo observations independently.** Write all four fixture files by hand. Never use the prediction to manufacture its own verification.

| Fixture              | What the second scan sees after proposing limited access and a direct Bea grant                                                   |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `before.json`        | Original evidence for starting a review. The proposed changes are absent.                                                         |
| `as_planned.json`    | Folder restricted and Bea added. Both child grants remain. The prediction matches and two requirements fail.                      |
| `extra_changes.json` | Same folder change plus both child grants removed. The comparison detects drift and the three rules pass with complete evidence.  |
| `incomplete.json`    | Same state as planned but Alumni membership is hidden. Sam’s individual access is uncertain. Arun’s known violation still stands. |

Include a second, ordinary **Training Materials** folder in the same fixtures for the positive test. It inherits the Lab Team grant and contains one document with no independent grants. Require Bea to retain editing and Arun to lose content. The independently authored limited folder with a direct Bea grant satisfies both and matches the plan. This gives a genuine verified example.

### Scope decisions

| Build in phase 1                                                                                                         | Leave for a later, demonstrated need                                                             |
| ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ |
| One Workspace organization, approved shared drives, one folder subtree per review, read-only delegated access            | Personal drives, multi-organization administration and other providers                           |
| Folder URL validation, metadata and permission discovery, accessible group expansion, versioned evidence                 | Drive-wide inventory, live synchronization service and scheduled rescans                         |
| Limited-access preview, direct root grants, six simple requirement types, conflicts, explanations and fresh verification | Automated edits, child-level proposal editor, arbitrary policy language and animated graphs      |
| Seven pages, persisted drafts, dashboard history, progress, retry, basic settings, CSV and browser print                 | Separate activity center, session-management dashboard, server PDF generator and complex reports |
| React, FastAPI, PostgreSQL, one worker, tests, Compose, one CI workflow and a small optional AWS exercise                | ECS, RDS, load balancers, distributed tracing, message brokers and automatic deployment          |

**Scope limits are visible.** Start with 100 in-scope items, 20 evaluated people, 20 groups and 500 direct membership edges. These are adjustable project limits for a small review. Count files and folders, include the selected root, and count context ancestors separately. If a cap stops discovery, mark the affected scope incomplete. Offer a smaller folder or cohort. Never silently drop a group member or advertise complete coverage.

**Delivery standard.** Day 10 should support the whole workflow with synthetic data. Days 11–15 address the live adapter, access checks and deployment. Label every result by source. A working demo proves the application flow. A live integration claim requires the Google checks in section 4. No live test, installation, benchmark or deployment was performed in preparing this plan.

## 2. Seven pages, one review

A **browser route** is an address a person can bookmark. An **API endpoint** is a request that the page sends to FastAPI. One page may make several requests. A tab, wizard step, dialog, loading state or failed scan does not require a new page.

| Browser address | What belongs on this page                                                                                                                          | Next action                                         |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| `/`             | Product example, how it works, privacy, limitations, real contact/repository links when available, sign-in or demo                                 | Open demo or sign in                                |
| `/demo`         | Explain synthetic data and start or reset an isolated session                                                                                      | Continue to the same dashboard                      |
| `/dashboard`    | First-use connection card, recent reviews, saved drafts, violations, pending checks, current jobs and simple history filters                       | New review or resume                                |
| `/explorer`     | Choose a permitted scan. Browse its folder tree, filter grants and search people. Show why each route exists.                                      | Start a review on an observed folder                |
| `/reviews/new`  | Paste a shared-drive folder URL or select an authorized folder. Confirm identity, location, capabilities and scope.                                | Create a review, then navigate to its permanent URL |
| `/reviews/:id`  | One review page with **Analyze**, **Configure**, **Results** and **Verify** tabs. Configure includes rules. Results includes the manual checklist. | Edit, save, rescan, verify or export                |
| `/settings`     | Account, connection scopes, group visibility, reconnect, disconnect, delete retained data/account, theme and logout                                | Return to dashboard                                 |

For example, `/reviews/42?tab=results` displays one review. The same page can request `GET /api/v1/reviews/42` for the data. The number is illustrative. Production identifiers are UUIDs. The OAuth callback terminates on the server and redirects to the dashboard. It is never a React page.

```mermaid
flowchart LR
    A[Landing] --> B[Demo]
    A --> C[Google sign-in]
    B --> D[Dashboard]
    C --> D
    D --> E[New review]
    D --> F[Explorer]
    F --> E
    E --> G[Analyze]
    G --> H[Configure and set rules]
    H --> I[Results and checklist]
    I -->|Revise| H
    I --> J[Manual change in Drive or demo scenario]
    J --> K[Verify with fresh evidence]
    K -->|Retry| K
    D -->|Resume an active scan| G
```

**Keep the UI predictable.** Use a shared header, sidebar, status banner and accessible table. Make New review the primary dashboard action. Show per-file evidence in expandable rows. Indicate partial analysis with a sentence such as “Two groups could not be inspected. Sam’s access is unresolved.” Keep a visible last-scan time. Loading, no data, no matches, denied access and incomplete evidence need different messages. Preserve edits on recoverable errors. Clear sensitive state on logout. Use labels in addition to color, keyboard-operable controls, visible focus, responsive tables and system/light/dark themes.

## 3. Permission rules

### 3.1 The small model

A **snapshot** is a dated collection of observed facts. A **proposal** is a few hypothetical edits. A **path** explains how a person reaches an item. A **rule** describes what the administrator wants. A **verification** compares a saved prediction with a second observation.

Keep these as plain typed Python values. Write one function for each decision. Pass the evaluation time explicitly. No HTTP, database calls, system clock or application configuration inside the engine.

| Value      | Fields the engine needs                                                                                                           |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Item       | Drive ID, item ID, parent ID, kind, label, limited state, inspection coverage                                                     |
| Principal  | Typed identity for user, group, domain or anyone, stable provider reference when known, organization status                       |
| Grant      | Origin, principal, permission ID, source kind, role, view, expiry, discovery status, direct/inherited detail and evidence quality |
| Membership | Group, member, member kind and identity or visibility uncertainty                                                                 |
| Proposal   | Root, enable-limited flag, explicit add/change/remove operations on direct user or group grants                                   |
| Rule       | ID, kind, subject if applicable, root or entire subtree, optional role threshold                                                  |
| Result     | Person, item, strongest proven role, possible stronger role, metadata visibility, supporting paths, blocked paths and gaps        |

### 3.2 Evaluate by following the path

Google documents [shared-drive roles](https://developers.google.com/workspace/drive/api/guides/ref-roles), [membership versus item grants](https://developers.google.com/workspace/drive/api/guides/about-shareddrives), [grant origins](https://developers.google.com/workspace/drive/api/guides/manage-sharing) and [limited folders](https://developers.google.com/workspace/drive/api/guides/limited-expansive-access). Translate these facts into the following algorithm.

1. **Prepare once.** Include the drive root, ancestors of the selected folder, and the selected subtree. Build dictionaries for children, grants by origin and direct group members. Ancestors explain inheritance. They are outside the reported target set.
2. **Resolve origins.** Seed drive membership at the drive and direct item permissions at their source. Preserve each permission detail. Reconcile inherited rows against those sources. Counting an inherited row as a second direct grant would incorrectly preserve access after restriction. If the source or role cannot be reconciled, keep a gap.
3. **Resolve the person.** Match direct users by stable IDs within the same API. Follow direct membership edges through groups. Remember the current recursion stack to catch cycles. A group found by two routes can supply two valid explanations. Keep direct membership paths distinct from drive membership and item grants. Treat inaccessible or ambiguous membership as possible access. Never equate a Directory ID, Drive permission ID and Google login subject. When matching across systems, require a unique consistent typed identity. Treat aliases and uncertain matches as unresolved.
4. **Walk from parent to child.** On ordinary items carry active parent paths. On a limited folder block inherited paths except proven drive managers, then add the folder’s own direct paths. Record each blocked origin. Apply the same decision at every nested boundary. Start new direct paths on a child even when its parent is inaccessible to the evaluated person.
5. **Keep evidence.** Choose the strongest surviving applicable role for comparison. Keep other paths for explanations. Use shared references to source edges and expand paths only when requested. A cycle, missing parent, unsupported role or evaluation limit creates a gap wherever it can change the answer.
6. **Run twice.** Evaluate the unchanged snapshot, then apply the proposed root edits to a copy and evaluate with the same people, scope and time. Compare by person **and item**. A single accessible child defeats a requirement to lose all content access.

| Case                            | Required treatment                                                                                                                                                                                                                                                   |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ordinary roles                  | Use 0 for no content, 1 Viewer (`reader`), 2 Commenter, 3 Contributor (`writer`), 4 Content Manager (`fileOrganizer`), 5 Manager (`organizer`). Rank is for content thresholds only.                                                                                 |
| Manager or Content Manager      | A Manager survives a limited boundary. A Content Manager has no such automatic exception. A group’s membership role does not grant a Drive management role.                                                                                                          |
| Folder visible but closed       | `view=metadata` on a reader path gives folder metadata only. An ordinary manual restriction can leave a visible folder name. Do not propagate metadata access to children or assume every restricted folder is discoverable.                                         |
| Anyone or domain access         | Keep an audience grant even when no individual is known. Link-only access is still exposure. Unknown link possession or a required [resource key](https://developers.google.com/workspace/drive/api/guides/resource-keys) can make an individual’s access uncertain. |
| Published view                  | A published copy can expose information independently. Keep the exposure separate from access to the source file.                                                                                                                                                    |
| Expired, deleted or unclear     | Exclude a clearly expired path at the evaluation time. Flag deleted or ambiguous identity matches and unknown audience membership. Never count missing identity evidence as proof of removal.                                                                        |
| Inaccessible directory or child | An unreadable group can hide another path. A folder with `canListChildren=false` is uninspected even when the returned list is empty.                                                                                                                                |

**A simple way to represent uncertainty.** Track the best confirmed role and the highest role still possible. For example, a direct Viewer plus an unreadable Contributor group gives [1,3]. This proves some content access, while “at most Viewer” remains unresolved. Use [0,5] if nothing tighter is defensible. Display **none** only when both bounds are zero and metadata absence is known. Display **metadata only** when content is ruled out and metadata is known. Otherwise explain what remains unknown. Keep coverage warnings even when one rule has a definite answer.

### 3.3 Proposal and rules

Only edit the chosen root. Support enabling limited access, preserving existing state, adding an already identified person or group, changing a supported direct role and removing a direct grant. Omitted grants stay. Reject inherited edits, membership changes, unsupported roles, duplicate edits, new arbitrary addresses and edits to a child. Hide unconfirmed Google role combinations until tested. Reset restores the original inputs. Never issue Google writes.

For the table, L is the strongest confirmed rank and U the highest plausible rank. Apply rules to every requested person and item. A group rule expands to its members. Check a prohibited group’s own grant too.

| Requirement        | Pass when                                                       | Fail when                                                                          |
| ------------------ | --------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Retain content     | L ≥ 1                                                           | U = 0                                                                              |
| Lose content       | U = 0 and no relevant alternate exposure                        | L ≥ 1 or a definite prohibited content exposure remains                            |
| Minimum rank r     | L ≥ r                                                           | U < r                                                                              |
| Maximum rank r     | U ≤ r                                                           | L > r                                                                              |
| No external access | All relevant principals and audiences are resolved and internal | A known external grant, external member or anyone exposure remains                 |
| No public exposure | All covered items exclude public paths                          | An applicable anyone or public published view remains, including a link-only grant |

If neither column is proved, return **unresolved**. A known violation remains a violation even with other missing facts. Missing branches prevent universal success. Do not pass an empty or inaccessible group expansion by default. For thresholds on the same person and overlapping items, take the highest required minimum and lowest permitted maximum. If minimum exceeds maximum, show both rule IDs and the membership witness. Block contradictory inputs. A valid rule that the proposal fails belongs in Results. Include the person, file, required level, predicted level, exact source and one manual next step for every finding.

### 3.4 Verification must answer two questions

Save the baseline ID, proposal, people, rules, engine version, predicted access and path evidence together. The administrator uses Google Drive for all edits. Verify starts a new scan, including groups. Match stable IDs across the union of old and new items. Preserve the original evaluation cohort even when a person disappears from the new ACL. Re-evaluate group rules against fresh membership and flag membership changes. A changed name alone is insufficient evidence of a new identity. Compare the limited flag, grant sources, roles, views, audience, group paths and access. Show new, moved or missing items. A missing record alone cannot prove deletion or loss of access.

| Comparison against prediction | Requirements on fresh evidence                                    | Display                                                                      |
| ----------------------------- | ----------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Match                         | All requested rules pass, both observations sufficiently complete | Verified for this scope and time                                             |
| Match                         | A prohibited user still has access                                | Matched · requirement failed                                                 |
| Different                     | All pass                                                          | Mismatch · requirements passed                                               |
| Different                     | Any fail                                                          | Mismatch · show failed rules                                                 |
| Insufficient evidence         | Any                                                               | Inconclusive for affected checks. Preserve known discrepancies and failures. |

No rules means “requirements not evaluated”. A stale preview can still be the historical prediction used for verification. If the proposal changes after saving, show both the saved and draft revisions. Require an explicit saved simulation ID for verification. Re-running a preview needs current evidence. Each new verification is a separate attempt. Never label the entire folder safe or promise that a person can open a document.

## 4. Google integration

### 4.1 What must be available

Use one organization-owned OAuth project configured for eligible internal use and approved by the organization. Register exact origins and callback URLs. Enable Drive v3 and, if available, Admin SDK Directory. Start with one authorized reviewer and one disposable shared drive. For the first live pilot require positive evidence that the reviewer is a **direct Manager** of the allowlisted drive. This is a Cascade limit that simplifies access checks. Directory administrator privileges are separate. Expand reviewer eligibility later only with equivalent authorization tests.

| Operation                             | Documented interface                                                                                                                                                                                                                                     | Required scope or authority                                                                                                                               |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sign in                               | [Google Identity Services](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)                                                                                                                                                 | ID credential. Verify issuer, signature, audience, expiry, nonce, verified email, allowed hosted domain and reviewer identity. Key by issuer and subject. |
| Connect or reconnect                  | [OAuth web server flow](https://developers.google.com/identity/protocols/oauth2/web-server)                                                                                                                                                              | Separate authorization code request for `openid email` and D. Optionally add G in context. Verify the same subject and actual scopes after exchange.      |
| Confirm identity and drive role       | [about.get](https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get) with `fields=user(permissionId)` and [permissions.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions/list) on the drive ID | D. Match the acting user’s Drive permission ID to direct organizer membership.                                                                            |
| Validate folder and parents           | [files.get](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/get)                                                                                                                                                               | D. Confirm folder MIME type, allowlisted drive, non-root, untrashed, readable children and actual capabilities.                                           |
| List descendants                      | [files.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list)                                                                                                                                                             | D. Restrict to one drive and one parent at a time. Read every page.                                                                                       |
| Read each ACL                         | [permissions.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions/list) for the ancestors, selected root and descendants                                                                                                | D. Keep the view and individual source details.                                                                                                           |
| Expand groups                         | [Directory members.list](https://developers.google.com/workspace/admin/directory/reference/rest/v1/members/list)                                                                                                                                         | G plus delegated group-read privileges. Direct edges with `includeDerivedMembership=false`, up to 200 per page.                                           |
| Detect relevant changes during a scan | [changes.getStartPageToken](https://developers.google.com/workspace/drive/api/reference/rest/v3/changes/getStartPageToken) and [changes.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/changes/list)                          | D. Use the selected shared drive’s stream and recheck the reviewer separately. No continuous monitor.                                                     |
| Disconnect                            | POST to [Google’s revocation endpoint](https://developers.google.com/identity/protocols/oauth2/web-server#tokenrevoke)                                                                                                                                   | Existing token. Warn about combined grants for that user and project. Invalidate locally even if Google is unavailable.                                   |

- **D** is `https://www.googleapis.com/auth/drive.metadata.readonly`. It is restricted and wider than the selected subtree. The app must constrain every request. [drives.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/drives/list) requires broader scopes. Use validated folder URLs and previously authorized items instead.
- **G** is `https://www.googleapis.com/auth/admin.directory.group.member.readonly`. Missing G, hidden groups, nested external groups and ambiguous identities leave relevant paths unresolved. An internal group address does not establish that all members are internal. [Group updates may take time to propagate](https://developers.google.com/workspace/admin/directory/v1/guides/manage-group-members).
- Enable live storage only after the administrator confirms the applicable [scope and permitted-use rules](https://developers.google.com/workspace/drive/api/guides/api-specific-auth), [verification or exception](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification), [Google API data policy](https://developers.google.com/terms/api-services-user-data-policy), [Workspace Limited Use requirements](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) and [caching terms](https://developers.google.com/terms). Include accurate privacy, retention, revocation and deletion information. Internal status alone settles none of the data-handling questions.

### 4.2 A bounded live scan

- Accept standard HTTPS `drive.google.com/drive/folders/{id}` links. Parse the ID without requesting the submitted URL. Reject lookalike hosts, shortcuts as roots, unsupported link shapes and resource-key-dependent links. Generate the manual Drive link from a validated ID.
- Use `supportsAllDrives=true` on applicable Drive calls. List with `corpora=drive`, `driveId`, `includeItemsFromAllDrives=true` and the validated parent in `parents` with `trashed=false`. Follow `nextPageToken` even after an empty page. Record `incompleteSearch`, token failure, denied children and caps. Leave shortcut targets outside the scan.
- Request only [file metadata](https://developers.google.com/workspace/drive/api/reference/rest/v3/files) needed for IDs, names, MIME type, parent, drive, version, trash, `inheritedPermissionsDisabled` and the caller’s list/share/limit capabilities. Shared-drive `files.permissions` is unpopulated. Fetch [permissions](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions) separately with `includePermissionsForView=published`. Read ID, type, role, email/domain where available, view, discovery flag, deleted flag, expiration and each detail’s role, type, inheritance and origin. No download, file export, preview, thumbnail or content endpoints.
- Capture a drive change token before scanning. Drain changes after collection. On relevant changes or uncertainty about affected ancestors, mark the result unstable and offer a new scan. Recheck drive authority before publication. Use a short freshness deadline, initially 10 minutes from collection start or earlier grant expiry. Block simulation on unstable input. Allow a partial but stable input only with uncertainty preserved. Refresh on demand. Show the observation window. This cannot detect every concurrent or delayed group change. A fresh verification always reads Google again.
- The first version runs only user-requested jobs while a valid authorized session exists. Request online access, keep the short-lived access token encrypted server-side and require reconnection on expiry. Do not request offline access or store refresh tokens. Leaving the page is fine. Logout, revoked consent or token expiry stops live work.

### 4.3 Live acceptance gate

An administrator creates harmless test folders and makes the edits manually. Check the exact scopes, callback identity, returned masks, direct Manager proof, denied G, nested group, second access path, manager exception, metadata-only folder and fresh scan after an edit. Record each case as passed, failed or unavailable, with sanitized notes. Test with the supported organizational policies. Never upload real Google data to Codex or commit raw responses. Without the required access, continue with synthetic data and mocked transport tests. Label the live adapter **unverified**.

## 5. Design and module boundaries

Use one Python application with two entry points. FastAPI answers requests. A worker picks up slow scan jobs. Both use the same modules and PostgreSQL. The browser never calls Drive directly.

```mermaid
flowchart LR
    UI[React] -->|HTTP| A[FastAPI routes]
    A --> S[Review services]
    A --> I[Identity and owner checks]
    S --> P[Pure permission functions]
    S --> DB[(PostgreSQL)]
    I --> DB
    W[Worker] -->|Claim a scan| DB
    W --> C[Collect evidence]
    C --> D[Demo fixtures]
    C --> G[Google read adapter]
    C --> DB
    W --> V[Compare a verification]
    V --> P
    V --> DB
```

### 5.1 Small functions with clear owners

| Responsibility | Contract in plain language                                                                                                | What stays outside                               |
| -------------- | ------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| HTTP routes    | Validate request fields, obtain the current actor, call one service, translate its result into HTTP                       | SQL and access calculations                      |
| Identity       | Resolve the session, authorize the action and recheck live disclosure                                                     | The permissions being simulated                  |
| Collection     | Given an authorized folder, return a snapshot with coverage gaps. Supply either the fixture reader or the Google reader.  | Policy and presentation                          |
| Engine         | Evaluate a snapshot and selected people at a given time. Apply a proposal to a copy. Check requirements and return paths. | I/O, mutable global state and UI labels          |
| Review service | Load authorized inputs, call the engine, check the revision and save the result                                           | Google-specific field names                      |
| Verification   | Compare a frozen prediction with the new observation and check observed policy                                            | Mutation of the saved prediction                 |
| Storage        | Use a short SQLAlchemy session for each request or worker transaction. Keep queries beside the records they load.         | Provider calls inside a transaction              |
| React          | Render server facts, manage unsaved form fields and request the next action                                               | Duplicating policy or calculating who has access |

**The first useful design patterns**

- **Adapter.** Both sources produce the same `Snapshot` shape. Start with one small interface, `read_snapshot(folder, limits)`. Give each reader the actor-bound credentials or fictional scenario when constructing it. Choose the implementation once on the server. This is the only required interchangeable dependency.
- **Pure functions and composition.** `simulate` calls `evaluate` on the original and proposed facts, then `compare` and `check_rules`. Each can be understood and tested independently. Verification reuses `evaluate` and `check_rules` on observed facts.
- **Explicit state transitions.** A single module owns allowed review actions. A running scan disables a second start. A completed scan enables configuration. A saved prediction enables verification. A failed verification leaves the original prediction available.
- **Transaction per change.** The service controls the commit. Helper functions never commit halfway through an operation. Check authorization, revision and current job ownership before publishing.

A dependency check worth writing early is to import the engine in a test with no database, environment variables or network access. Keep provider types out of its public inputs. Use Pydantic for external inputs and stored document validation, plain frozen Python dataclasses for engine values and SQLAlchemy classes for tables. A small mapping function at each boundary is enough. Avoid generic repositories, base service classes, dependency-injection frameworks, event buses and a class for every permission rule.

### 5.2 One request traced through the code

When the user clicks Preview, `Configure.tsx` submits the proposal. `api/reviews.py` validates the request. `auth/access.py` checks the reviewer and resource. `reviews/simulate.py` loads the sealed facts through `db/snapshots.py`. The engine produces pair changes and rule outcomes. The service saves the result only if the review revision and baseline still match. `Results.tsx` renders the server’s answer. A changed draft or stale baseline returns a conflict with a recovery action.

**Frontend state.** Use React Router in library mode, a single typed `fetch` helper, feature hooks for loading and polling, and a local reducer for the wizard. Keep the review ID and tab in the URL. Save draft input at step boundaries. Cancel obsolete requests with `AbortController` and ignore late responses after a review or actor change. Keep credentials, permissions and results out of browser storage. No Redux or second permission engine.

## 6. Complete proposed file tree

The 126 planned paths include the two plans and the [file contracts](Cascade-Phase-1-File-Contracts.md). The remaining 123 paths are future work. Create each file on its first assigned day. Use the later Edit rows for additions. Track generated lockfiles.

```text
cascade/
├── .dockerignore
├── .env.example
├── .gitignore
├── .nvmrc
├── .python-version
├── AGENTS.md
├── README.md
├── compose.yaml
├── compose.host.yaml
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── Cascade-Development-Plan.md
│   ├── Cascade-Phase-1-Development-Plan.md
│   ├── Cascade-Phase-1-File-Contracts.md
│   ├── decisions.md
│   ├── progress.md
│   ├── google-checks.md
│   └── demo.md
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── alembic.ini
│   ├── migrations/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       ├── 0001_sessions_and_reviews.py
│   │       ├── 0002_jobs_and_snapshots.py
│   │       └── 0003_simulations_and_checks.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── worker.py
│   │   ├── settings.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── session.py
│   │   │   ├── reviews.py
│   │   │   ├── explorer.py
│   │   │   ├── schemas.py
│   │   │   └── errors.py
│   │   ├── auth/
│   │   │   ├── __init__.py
│   │   │   ├── sessions.py
│   │   │   ├── access.py
│   │   │   └── google.py
│   │   ├── engine/
│   │   │   ├── __init__.py
│   │   │   ├── types.py
│   │   │   ├── groups.py
│   │   │   ├── evaluate.py
│   │   │   ├── proposal.py
│   │   │   ├── rules.py
│   │   │   └── compare.py
│   │   ├── sources/
│   │   │   ├── __init__.py
│   │   │   ├── reader.py
│   │   │   ├── demo.py
│   │   │   ├── drive.py
│   │   │   ├── directory.py
│   │   │   ├── normalize.py
│   │   │   └── fixtures/
│   │   │       ├── before.json
│   │   │       ├── as_planned.json
│   │   │       ├── extra_changes.json
│   │   │       └── incomplete.json
│   │   ├── reviews/
│   │   │   ├── __init__.py
│   │   │   ├── lifecycle.py
│   │   │   ├── scan.py
│   │   │   ├── simulate.py
│   │   │   ├── verify.py
│   │   │   └── export.py
│   │   └── db/
│   │       ├── __init__.py
│   │       ├── session.py
│   │       ├── models.py
│   │       ├── reviews.py
│   │       ├── snapshots.py
│   │       └── jobs.py
│   └── tests/
│       ├── conftest.py
│       ├── test_evaluate.py
│       ├── test_groups.py
│       ├── test_proposal.py
│       ├── test_rules.py
│       ├── test_compare.py
│       ├── test_sources.py
│       ├── test_database.py
│       ├── test_worker.py
│       ├── test_reviews.py
│       ├── test_auth.py
│       ├── test_google.py
│       ├── test_explorer.py
│       └── test_export.py
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── playwright.config.ts
│   ├── src/
│   │   ├── main.tsx
│   │   ├── router.tsx
│   │   ├── vite-env.d.ts
│   │   ├── api/
│   │   │   ├── http.ts
│   │   │   ├── types.ts
│   │   │   ├── session.ts
│   │   │   └── reviews.ts
│   │   ├── pages/
│   │   │   ├── Landing.tsx
│   │   │   ├── Demo.tsx
│   │   │   ├── Dashboard.tsx
│   │   │   ├── Explorer.tsx
│   │   │   ├── NewReview.tsx
│   │   │   ├── Review.tsx
│   │   │   └── Settings.tsx
│   │   ├── review/
│   │   │   ├── Analyze.tsx
│   │   │   ├── Configure.tsx
│   │   │   ├── RuleEditor.tsx
│   │   │   ├── Results.tsx
│   │   │   ├── Verify.tsx
│   │   │   ├── draft.ts
│   │   │   └── useReview.ts
│   │   ├── components/
│   │   │   ├── Layout.tsx
│   │   │   ├── GoogleSignIn.tsx
│   │   │   ├── AccessPath.tsx
│   │   │   └── StatusBanner.tsx
│   │   └── styles/
│   │       ├── base.css
│   │       └── review.css
│   └── e2e/
│       ├── review.spec.ts
│       └── recovery.spec.ts
└── deploy/
    ├── Caddyfile
    ├── Dockerfile
    ├── README.md
    └── terraform/
        ├── main.tf
        ├── variables.tf
        ├── outputs.tf
        ├── terraform.tfvars.example
        └── .terraform.lock.hcl
```

Use the repository root as the Docker build context so the single root `.dockerignore` can exclude secrets and unrelated files. The backend Dockerfile builds the shared Python image. The deployment Dockerfile builds the Vite assets and copies them into Caddy. Keep `.env`, virtual environments, dependencies, build output, browser results, credential material, Terraform state, real variables and plan files untracked. A new feature can add files. Update this inventory when responsibilities change.

## 7. Database and worker

### 7.1 Ten tables, three migrations

Use PostgreSQL with SQLAlchemy and Alembic. UUIDs identify application records, text holds opaque provider IDs, UTC timestamps record dates and integer revisions protect edits. All tables carry a creation time. Fields ending in `?` are nullable. The default primary key is `id` unless a composite key is specified.

| Migration and table | Important fields                                                                                                                                                                                                    | Constraint or access pattern                                                                                                                        |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 · `actors`        | mode, issuer?, subject?, display_name?, expires_at?                                                                                                                                                                 | Unique real issuer and subject. Demo actors expire and cannot hold Google identity.                                                                 |
| 1 · `sessions`      | actor_id?, cookie_hash, csrf_binding, nonce_hash?, state_hash?, verifier_ciphertext?, consent_deadline?, access_ciphertext?, token_expiry?, scopes, generation, authenticated_at?, last_seen_at, expires_at         | Unique cookie hash. A pre-login session has no actor. Allow one pending OAuth transaction per session.                                              |
| 1 · `reviews`       | actor_id, drive_id, root_id, title, draft JSONB, revision, updated_at, expires_at                                                                                                                                   | Index actor and update time. Draft contains proposed grants, rules, selected subjects, baseline ID and current step.                                |
| 2 · `jobs`          | review_id, session_id, session_generation, kind, request_key, state, phase, counts JSONB, started_at?, deadline?, error_code?, simulation_id?, demo_case?                                                           | Unique review and request key. One pending or running job per review through a partial unique index. Add the simulation foreign key in migration 3. |
| 2 · `snapshots`     | review_id, job_id, sequence, purpose, started_at, observed_at, fresh_until, status, gaps JSONB, schema_version                                                                                                      | Unique job and unique review/sequence. Only completed collections are inserted. Status is complete or partial.                                      |
| 2 · `items`         | snapshot_id, item_key, parent_key?, name, kind, limited?, in_scope, inspected, provider_version?                                                                                                                    | Primary key (snapshot_id, item_key). Index snapshot and parent. Keep ancestor context out of totals.                                                |
| 2 · `grants`        | snapshot_id, item_key, permission_key, detail_index, principal_key, principal_kind, label?, domain?, affiliation, role, detail_role?, origin_key?, inherited?, source_kind, view?, discoverable?, deleted?, expiry? | Unique item, permission and detail within snapshot. Composite foreign key to item. Index snapshot and principal.                                    |
| 2 · `memberships`   | snapshot_id, group_key, member_key, member_kind, label?, affiliation, status?                                                                                                                                       | Primary key (snapshot_id, group_key, member_key). A denied group requires an explicit snapshot gap.                                                 |
| 3 · `simulations`   | review_id, baseline_id, revision, proposal JSONB, rules JSONB, subjects JSONB, prediction JSONB, engine_version                                                                                                     | Unique review and input revision. Store immutable comparison and path references. Saving picks a prediction for verification.                       |
| 3 · `verifications` | review_id, simulation_id, observed_id, agreement, policy, differences JSONB                                                                                                                                         | Unique simulation and observation. Both belong to this review. Preserve prior attempts.                                                             |

Store the selected saved simulation ID on `reviews` in migration 3. Prefer composite foreign keys for same-review references by adding unique (review_id, id) on snapshots and simulations. Infer the current baseline from the most recent baseline sequence, never from verification observations. For each new baseline clear obsolete draft references and require confirmation before reusing inputs. Retain the previous saved prediction as history. Derive dashboard status from jobs and saved records in one place. Deny updates to published facts through the storage API. Use foreign keys for every parent link. For deletion, clear saved pointers, stop active jobs, remove dependent checks and job references, then delete simulations and their source observations in one transaction.

**Why a mix of tables and JSON?** People need to search grants and navigate items, so those rows are relational. A small proposal and a frozen result are read together, so a validated, versioned document keeps the schema easy to change. Never persist an entire raw Google response. A gap about a whole collection must survive even when the collection has zero rows.

### 7.2 One worker, one job at a time

1. FastAPI commits a pending job and returns its ID. A repeated request with the same key and same input returns the original job. Reusing that key with another intent returns a conflict. Check ownership before replay. Each manual retry creates a new job ID. That ID distinguishes it from any earlier worker still finishing the previous attempt.
2. One worker polls PostgreSQL. In a short transaction select the oldest pending job using [row locking with SKIP LOCKED](https://www.postgresql.org/docs/17/sql-select.html). Move it to running and set a deadline. Commit before contacting Google.
3. Read pages sequentially into bounded memory. Save only the phase and counts for progress. Retry rate errors and temporary failures at most three times with bounded exponential backoff and random jitter. Respect Retry-After. Treat revoked access and most permission denials separately from [Drive throttling](https://developers.google.com/workspace/drive/api/guides/handle-errors).
4. At the end, lock the relevant session, review and job in that order. Recheck the actor, session generation, deadline and running state for this exact job ID. Use the same order for cancellation and deletion. Publish the entire snapshot, verification if applicable, and completion state in **one transaction**. If any check fails, discard the result. A cancelled or deleted job cannot be recreated by a late worker.
5. When a worker starts or polls, mark overdue running jobs interrupted. The user can retry from the beginning. Start with a five-minute job deadline, bounded HTTP timeouts and a ten-minute freshness window. A small folder makes restarting reasonable. Add page checkpoints only if measured restart costs justify them.

Show “Reading permissions for 23 items” while the total is unknown. Never fabricate a percentage. A fatal failure leaves the last usable snapshot intact. A successful partial scan is visibly incomplete. A failed verification preserves the saved proposal. The API process can restart without losing a queued job.

## 8. HTTP contract

Use `/api/v1` for every operation below. In this table, `R` means `/reviews/{reviewId}`. The seven React pages stay unchanged. Use FastAPI request and response models, reject extra input fields and document the endpoints in generated OpenAPI. React keeps the small set of matching DTOs in `api/types.ts`. A change to either side requires a response test and a type check.

| Operation                                            | Input → result                                                                                                                                   |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| GET `/session`                                       | Login state, source mode, CSRF token, one-use sign-in nonce and authorized capabilities                                                          |
| POST `/demo`                                         | Start or reset an isolated actor. Return the allowed fictional folder references.                                                                |
| POST `/session/google`, DELETE `/session`            | GIS credential → rotated session, or logout and clear sensitive state                                                                            |
| POST `/workspace/connect`, GET `/workspace/callback` | Requested capability → Google authorization URL. Callback consumes state, validates the exchange and redirects.                                  |
| DELETE `/workspace`, DELETE `/account`               | Disconnect and purge session-granted data, or erase account. Return revocation status.                                                           |
| POST `/folders/resolve`                              | One URL or authorized reference → name, drive, breadcrumb, limited state, capabilities and warnings                                              |
| GET `/reviews`, POST `/reviews`                      | Paged history including progress and summary counts, or validated folder reference → created review                                              |
| GET `R`, PATCH `R`, DELETE `R`                       | Read review with latest job, draft, baseline and saved result references, save draft with expected revision, or delete it and dependent data     |
| POST `R/scans`, GET `R/jobs/{jobId}`                 | Start or refresh baseline → 202 and job ID. Poll for phase, error, snapshot and verification references.                                         |
| POST `R/jobs/{jobId}/cancel`                         | Stop further work and reject late writes. Retry starts a new scan or verification with a new request key.                                        |
| GET `R/items`                                        | Snapshot, parent, person and source filters → authorized items, grants, known subjects, paths and coverage. Use the selected review in Explorer. |
| POST `R/simulations`                                 | Baseline ID and saved draft revision → comparison, explanation references, conflicts, rule status, coverage and simulation ID                    |
| GET `R/simulations/{simulationId}`                   | Reload the saved comparison, requirement outcomes, limitations and witness paths for the authorized review                                       |
| POST `R/save`                                        | Simulation ID and revision → frozen selection and manual checklist                                                                               |
| POST `R/verifications`                               | Saved simulation ID, plus a fixture case only in demo → 202 and job ID                                                                           |
| GET `R/verifications/{checkId}`                      | Original, predicted and observed evidence, two verdicts and discrepancies                                                                        |
| GET `R/export.csv`                                   | Selected simulation and optional check → authorized attachment with scope and limitations                                                        |
| GET `/health`                                        | Minimal API and database status. Never return stack traces or configuration.                                                                     |

**Wire rules**

- List responses contain `items`, `page`, `pageSize` and `total`, with a stable sort and a maximum of 50 rows per page. For email search use all authorized pages of the bounded snapshot, or mark coverage incomplete. Do not include raw email addresses or bearer credentials in URLs.
- A draft has `baselineId`, `subjectKeys`, `limited`, `changes` and `rules`. A change carries `action` and a grant or principal reference, plus a supported role where needed. A rule carries `id`, `kind`, `scope` and any required subject/threshold. Store only identifiers present in the authorized snapshot.
- A comparison row has `itemKey`, `subjectKey`, `before`, `after`, `change`, `paths`, `blockedPaths` and `gaps`. Access carries `state`, `lowerRank`, `upperRank` and `metadata`. Do not interpret null as zero. Distinguish fully removed, partially retained, upgraded, downgraded, gained and unresolved access. Count people separately from person-item pairs.
- For writes, verify actor ownership before returning any data. Use an `Idempotency-Key` for job starts. Reject outdated revisions with 409. Re-read the current revision and freshness immediately before committing a simulation. Keep DB calls outside the pure computation.
- Return `code`, `detail`, `requestId` and optional `fields` for errors. Use 401 for a missing session, 403 for ineligibility, 404 for foreign or missing resources, 409 for conflicting intent or stale state, 422 for invalid data and 429 for excessive requests. Poll active jobs every two seconds, stop at a terminal state and resume on return. The UI can retry network failures without duplicating a job. Never retry a permanent denial in a loop.

### Security is part of the first feature

- **Isolation.** Run the public deployment in `demo` mode with no Google credentials. Generate a fresh actor for every visitor. Keep its ID in a server-side session. In a separate approved `workspace` installation reject demo fixture inputs on every live API. The browser cannot decide which provider handles a job. A demo accepts only known fixture references and scenario IDs. A workspace installation uses Google sign-in and can link to the separate public demo.
- **Authorization.** Scope every query through the signed-in actor, including history, jobs, items and CSV. Revalidate current live authority for the drive, root and sensitive evidence before disclosure. Recheck group visibility for group-derived results. If authorization or continuing scope cannot be proved, withhold that result. Clear cached views after logout, disconnect or 401.
- **Session.** Use a random opaque session cookie with HttpOnly, SameSite=Lax, Path=/ and Secure on HTTPS. Store a hash server-side. Check Origin and a session-bound CSRF token on unsafe requests. Rotate after authentication, limit idle and absolute lifetimes, and require a recent matching sign-in before deletion. Follow [OWASP session guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
- **OAuth.** Use an exact redirect, single-use state, nonce and PKCE S256 bound to the session, consumed even on denial. Verify the second ID token against the signed-in subject. Use an established authenticated-encryption library and a separate protected server key for short-lived token material. Never log tokens, consent query strings or provider responses. See [OAuth security best practice](https://www.rfc-editor.org/rfc/rfc9700.html).
- **Data.** Demo rows expire after 30 minutes. Live retention defaults to disabled. If approved, apply the shorter of the permitted lifetime and a 24-hour application ceiling. Enforce expiry on read and delete via the worker. Erase expired tokens promptly. Provide per-review deletion, disconnect and full account erasure. Purge jobs and dependent observations together. Never keep a backup beyond permitted retention.
- **Output.** Use bound SQL parameters, React’s normal text escaping, a restrictive content security policy compatible with [GIS](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid), private responses with `no-store` and rate limits on demo creation, authentication and scan starts. Generate CSV in memory. Quote fields and neutralize formula-leading characters, including after whitespace, with a visible text prefix. Test [spreadsheet injection](https://owasp.org/www-community/attacks/CSV_Injection). Browser print uses the same results view.
- **Diagnostics.** Log request ID, route template, duration, job phase, retry count and safe error code. Show last scan, incomplete-group count, failed jobs and mismatches. Never log addresses, names, file IDs, session cookies or search values. A terminal-friendly log and a health endpoint are enough for the demonstration.

## 9. Setup and checks

These commands are for future implementation sessions. The application files and scripts do not exist yet. At inspection the workspace was not a Git repository. Verify the directory before initializing Git. Do not reinitialize a repository someone has already created.

### Minimal toolchain

Use compatible stable versions from the [original dependency research](Cascade-Development-Plan.md#4-reproducible-toolchain) as starting points. Recheck advisories, release metadata and actual lock resolution on day 1. Avoid copying that plan’s entire dependency list.

| Area           | Starting choice and reason                                                                                                                                                                                                                                     |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Browser        | [Node 24 LTS](https://nodejs.org/en/about/previous-releases), React and React DOM 19.3, [Vite 8.4](https://vite.dev/releases), React plugin 6.4, React Router 8, TypeScript 5.9 in strict mode. Use matching Node and React types. Plain CSS and native fetch. |
| Server         | Python 3.14, FastAPI 0.168, Pydantic 2, Uvicorn, SQLAlchemy 2.1, psycopg 3 and Alembic 1.x. Use synchronous SQLAlchemy and ordinary FastAPI handlers.                                                                                                          |
| Provider       | Google Auth for ID verification, Requests for fixed provider endpoints, cryptography for token protection. Keep all three inside the backend.                                                                                                                  |
| Data and tests | [PostgreSQL 17](https://www.postgresql.org/support/versioning/), pytest, Ruff, [Starlette TestClient’s supported HTTP client](https://starlette.dev/testclient/), Playwright with Chromium. Use real PostgreSQL in integration tests.                          |
| Delivery       | Docker with Compose, [Caddy 2](https://github.com/caddyserver/caddy/releases/tag/v2.11.9), Terraform 1.x and the AWS provider 6.x only for the optional host. Pin verified releases and image digests before deployment.                                       |

Check licenses before publication, particularly psycopg’s LGPL terms, Docker Desktop eligibility and Terraform’s [license conditions](https://www.hashicorp.com/en/license-faq). Record the chosen versions and notices in the README. Pin Python and Node in the root version files. Commit `backend/uv.lock`, `frontend/package-lock.json` and the Terraform lock when that stage is reached. Never solve a dependency conflict by disabling peer checks.

**Environment.** Define `APP_MODE`, `APP_ORIGIN`, `DATABASE_URL`, `TEST_DATABASE_URL`, `SESSION_SECRET` and scan limits in `.env.example`. Workspace mode also requires `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `ALLOWED_DOMAIN`, `ALLOWED_REVIEWERS`, `ALLOWED_DRIVE_IDS`, `TOKEN_KEY` and documented live-retention approval. Fail closed for missing configuration. Never pass secrets to Vite. Use one untracked local environment file, ignored by Git and Docker builds.

### Commands by directory

1. **Root.** During implementation, if still uninitialized, run `git init -b main`. Create manifests, configuration and the PostgreSQL Compose service first. Check `docker compose config --quiet`, then `docker compose up -d db`. Use a separate disposable PostgreSQL database for tests. Ensure no test can drop a development or live database.
2. **From `backend/`.** Configure a non-packaged uv project. Create the first lock with `uv lock`. Use `uv sync --locked`, `uv run --locked alembic upgrade head` and `uv run --locked alembic check`. Start `uv run --locked uvicorn app.main:app --reload --port 8000` and `uv run --locked python -m app.worker` in separate terminals after their files exist.
3. **From `frontend/`.** Resolve the first npm lock after creating the manifest. Subsequent clean installs use `npm ci`. Define `dev` for Vite on localhost:5173, `build` for `tsc --noEmit` followed by `vite build`, and `e2e` for `playwright test`. Run `npm run dev`. Proxy `/api` unchanged to the backend. Use `npm exec -- playwright install chromium` after locking Playwright. Point browser tests at an isolated local demo.
4. **Regression checks.** From backend run `uv run --locked ruff check .` and `uv run --locked pytest -q`. From frontend run `npm run build` and `npm run e2e`. From root run `git diff --check` and `git status --short`. Review the actual changes, including untracked files.

### 10 essential test cases

| ID  | Action                                                                         | Required evidence                                                                                       |
| --- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| P1  | Enable limited access with only an inherited grant                             | Bea loses content. The folder’s metadata is separate from its contents.                                 |
| P2  | Keep a direct grant on a child                                                 | Arun still sees Consent.xlsx. Report partial loss, never full removal.                                  |
| P3  | Compare a Manager, a Content Manager and a nested limited folder               | Only the Manager has the unconditional management exception. Evaluate the nested boundary again.        |
| P4  | Reach one person by two groups, then remove one path                           | The other path survives. A cycle terminates. A hidden subgroup creates uncertainty.                     |
| P5  | Use link-only anyone, published and external-domain paths                      | Exposure rules fail appropriately. Published access does not give a source-file role.                   |
| P6  | Require Viewer and cap at Viewer with a possible Contributor route             | Minimum passes and maximum remains unresolved. Opposing rules on the same person produce a conflict.    |
| P7  | Compare two frozen scenarios and one unreadable observation                    | Show match with failed policy, mismatch with passed policy and inconclusive verification independently. |
| P8  | Reorder or duplicate equivalent grants and try an empty proposal               | Same decisions. Original snapshot remains unchanged. Expired paths do not grant access.                 |
| P9  | Kill a worker, retry, then attempt late publication                            | One committed snapshot for the successful job. Stale attempt cannot publish or undo deletion.           |
| P10 | Open another actor’s result, retry after logout and export a formula-like name | No cross-user disclosure, no stale session access and no executable formula prefix.                     |

## 10. Daily plan

Budget approximately five focused hours per day plus a short review. Spend buffer time fixing defects and explaining the work aloud. Select the day number below to open its exact file list. Use one session per day or resume at the next unfinished file. Each day builds on the preceding checkpoint. The Google and hosting tracks can be blocked without blocking the local demo.

In the last column, a test filename means run `uv run --locked pytest -q tests/<filename>` from `backend/` with the named file substituted. **Database check**, **UI build** and **browser check** refer to the migration commands, `npm run build` and `npm run e2e` in section 9. Run the available regression checks before committing.

| Day and effort                                      | Files and responsibility                                                                                                                                   | Finish when this works · suggested commit                                                                                                                                                    |
| --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [01 · 4h](Cascade-Phase-1-File-Contracts.md#day-01) | Root config, README, AGENTS, manifests, DB service, `docs/google-checks.md`. Check Workspace availability and record blocked gates early.                  | Clean locked setup, healthy local PostgreSQL, no secrets tracked. `build: set up local tools and data boundaries`                                                                            |
| [02 · 5h](Cascade-Phase-1-File-Contracts.md#day-02) | `engine/types.py`, `groups.py`, `evaluate.py` and `before.json`. Model the case by hand, then implement propagation.                                       | P1–P4 pass in `test_evaluate.py` and `test_groups.py`. Explain both Arun paths. `feat: trace folder and file access`                                                                         |
| [03 · 5h](Cascade-Phase-1-File-Contracts.md#day-03) | `proposal.py`, `rules.py`, `compare.py` and three observation fixtures. Model supported edits, all six rules, contradictions and two independent verdicts. | Extend the engine import guard with the three Day 03 dependency lists. P5–P8 pass in `test_proposal.py`, `test_rules.py` and `test_compare.py`. `feat: predict and explain permission changes`                                                                      |
| [04 · 5h](Cascade-Phase-1-File-Contracts.md#day-04) | `db/`, migrations and sessions. Create tables in dependency order, owner-scoped queries and demo login.                                                    | Database check from an empty DB. `test_database.py` rejects duplicate keys and cross-review references. `test_auth.py` rejects foreign access. `feat: store owned review evidence`           |
| [05 · 5h](Cascade-Phase-1-File-Contracts.md#day-05) | `sources/reader.py`, `demo.py`, `worker.py` and `reviews/scan.py`. Queue a scan, collect a fixture, publish once and handle cancellation.                  | P9 in `test_worker.py`. `test_sources.py` confirms the demo needs no network or live credential. `feat: process small scans safely`                                                          |
| [06 · 5h](Cascade-Phase-1-File-Contracts.md#day-06) | `api/` and `reviews/` lifecycle, simulation and verification services. Connect draft revisions, snapshots and owner checks.                                | `test_reviews.py` runs create → scan → configure → preview → save → verify, including stale input and a missing item. `feat: complete review API`                                            |
| [07 · 5h](Cascade-Phase-1-File-Contracts.md#day-07) | React entry, router, API helper, layout, landing, demo, dashboard and new-review pages.                                                                    | UI build. Open the demo, start a review and reload its permanent URL. Handle empty and failed states. `feat: connect review navigation`                                                      |
| [08 · 5h](Cascade-Phase-1-File-Contracts.md#day-08) | `Review.tsx`, four tabs, role editor, draft reducer and access-path component.                                                                             | UI build and `review.spec.ts`. Repair Bea’s access and still see the two prohibited paths. Verify an independent observation. `feat: complete the interactive review`                        |
| [09 · 5h](Cascade-Phase-1-File-Contracts.md#day-09) | Explorer, settings, history filters and CSV. Add deletion, denied states, logout and reset.                                                                | P10 through `test_explorer.py`, `test_export.py`, `test_auth.py` and `recovery.spec.ts`. `feat: inspect and manage retained results`                                                         |
| [10 · 4h](Cascade-Phase-1-File-Contracts.md#day-10) | `ci.yml`, README, `docs/demo.md`. Repeat the walkthrough from clean fixtures. Check mobile width, keyboard navigation and UI errors.                       | Full backend, database, UI and browser checks. Record any incomplete case. `ci: test the end-to-end demo`                                                                                    |
| [11 · 5h](Cascade-Phase-1-File-Contracts.md#day-11) | `auth/google.py`, `auth/access.py`, session endpoints, Google button and connection card. Implement sign-in, consent, mismatch rejection and disconnect.   | `test_auth.py` covers replay, invalid domain, wrong subject, missing group scope and expiry. Record real consent separately. `feat: authorize an approved Workspace session`                 |
| [12 · 5h](Cascade-Phase-1-File-Contracts.md#day-12) | `drive.py`, `normalize.py` and reader selection. Check URL, drive membership, hierarchy, ACL details and change window.                                    | `test_google.py` covers masks, pagination, forbidden write methods, inaccessible children and throttling. Run authorized metadata probes if available. `feat: collect shared-drive metadata` |
| [13 · 5h](Cascade-Phase-1-File-Contracts.md#day-13) | `directory.py`, group normalization, live verification and protected result reads. Record actual and blocked cases in `google-checks.md`.                  | Repeat P1–P8 using simulated HTTP responses. Check real membership and manual edits if approved. A hidden group cannot yield green verification. `feat: resolve authorized group paths`      |
| [14 · 5h](Cascade-Phase-1-File-Contracts.md#day-14) | Dockerfiles, Compose host override, Caddyfile and `deploy/README.md`. Build the demo from one clean checkout.                                              | Validate Caddy and Compose, restart the worker, refresh a review deep link, verify API errors remain JSON. `build: serve Cascade through Caddy`                                              |
| [15 · 4h](Cascade-Phase-1-File-Contracts.md#day-15) | `deploy/terraform/`, rollout rehearsal, README, decisions and evidence. Deploy only with time, account approval and budget.                                | Terraform format and validation, local smoke test and interview walkthrough. Record actual hosted status. `docs: record deployment and verification evidence`                                |

**If time ends at day 10**, present the working synthetic application and list the live and AWS tasks as pending. If days 11–13 are blocked, complete the adapters against authored responses and spend remaining time on security, usability and recovery. Defer hosting, extra filters or CSV polish before weakening permission or isolation checks. A day estimate never substitutes for passing a test.

### Keep Codex sessions small

On day 01 put the [session rules](Cascade-Phase-1-File-Contracts.md#session-rules) and links to both Phase 1 documents in `AGENTS.md`. Apply the same rules on every resume or context reset.

1. Read `AGENTS.md`, `docs/progress.md` and `docs/decisions.md` where present. Inspect the current diff, relevant tests and the active day’s file contracts.
2. Search each target by its full path. Use its first entry plus changes through the active day. Reuse the named owners, imports and interfaces. Implement only the current change. Preserve completed work.
3. Keep private implementation details local. Get explicit approval before deviating from the locked boundaries or adding a dependency, tracked file or feature beyond the plan. Record approved changes in `docs/decisions.md` and update both Phase 1 documents together.
4. Run the named checks and affected regressions. Append the day, completed paths, actual results, blockers and next unfinished path to `docs/progress.md`. Leave unverified items open. Never upload Workspace data or credentials. No automatic pushes, deployments or permission changes.

> Example session request — Resume day 02 using [its file contracts](Cascade-Phase-1-File-Contracts.md#day-02). Inspect the current code and tests. Complete only the remaining day 02 rows. Run P1–P4 and record the handoff.

## 11. Small deployment

**Use Caddy for the hosted demo.** Vite already serves development files and proxies API calls locally. On a server, Caddy has three concrete jobs. Serve the compiled frontend, forward API calls and manage HTTPS for a configured public hostname. This keeps the React app and API on one origin.

```mermaid
flowchart TB
    U[Browser] -->|HTTPS| C
    subgraph EC2[One EC2 instance running Docker Compose]
        C[Caddy] -->|Static files| F[Compiled React assets]
        C -->|API prefix preserved| A[FastAPI]
        A --> P[(PostgreSQL)]
        W[Python worker] --> P
        W --> D[Read-only synthetic fixtures]
    end
```

### 11.1 Docker and Caddy

- Base `compose.yaml` runs PostgreSQL with a named volume, health check and loopback-only port for local development. The host override adds `api`, `worker` and `caddy`. API and worker share the same built backend image and use different commands. Connect to `db` by [Compose service name](https://docs.docker.com/compose/how-tos/networking/). Wait for database health and migrate once before starting the two processes.
- Give only Caddy public ports 80 and 443. The API stays internal at `api:8000`. Keep the database private. Never expose the Caddy admin API. Persist Caddy data so certificates survive restarts. Store no Google secrets in the public demo.
- Follow the [Caddy SPA pattern](https://caddyserver.com/docs/caddyfile/patterns). Match `/api/*` first and forward the full path. Use [handle](https://caddyserver.com/docs/caddyfile/directives/handle), since `handle_path` strips the prefix. For other browser routes serve existing static files or the React entry point. A request for a missing API route must return an API 404.
- For local rehearsal choose an explicit HTTP site address and a loopback-only published port. For a public hostname configure DNS, reachable ports, persistent storage and [automatic HTTPS](https://caddyserver.com/docs/automatic-https). Verify the actual certificate and redirect. Keep Caddy optional when there is no host or domain.

Future release rehearsal from root, after configuration and build files exist. The server must have Docker and Compose. Supply environment-specific host values outside Git.

| Check                                                                                                 | Command using both Compose files                                                                                                                             |
| ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Validate merged configuration                                                                         | `docker compose -f compose.yaml -f compose.host.yaml config --quiet`                                                                                         |
| Build images                                                                                          | `docker compose -f compose.yaml -f compose.host.yaml build`                                                                                                  |
| Validate [Caddy configuration](https://caddyserver.com/docs/command-line#caddy-validate) in the image | `docker compose -f compose.yaml -f compose.host.yaml run --rm --no-deps --entrypoint caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile` |
| Start storage                                                                                         | `docker compose -f compose.yaml -f compose.host.yaml up -d db`                                                                                               |
| Migrate after DB is healthy                                                                           | `docker compose -f compose.yaml -f compose.host.yaml run --rm api alembic upgrade head`                                                                      |
| Start and inspect                                                                                     | `docker compose -f compose.yaml -f compose.host.yaml up -d` followed by `docker compose -f compose.yaml -f compose.host.yaml ps`                             |

### 11.2 One CI workflow, a manual release

One [GitHub Actions workflow](https://docs.github.com/en/actions/tutorials/build-and-test-code/python) runs on pull requests and pushes to main. Give it read-only repository permissions, pin official actions to reviewed full commit SHAs and use no Google or AWS credentials. Start a disposable PostgreSQL service. Run the locked backend setup, migration check, Ruff and pytest. Run `npm ci` and the frontend build. Once browser tests exist, start the synthetic API, worker and Vite with isolated configuration, wait for readiness and run Playwright. Fail on any failed check. Never print private configuration.

This demonstrates continuous integration. **Deployment stays manual.** On the authorized demo host use a reviewed passing commit, record the previous commit and image tags, run the rehearsal above and smoke-test the landing page, deep link, scan and verification. If a release breaks, restore the previous compatible images. Keep migrations additive. Use a disposable synthetic database for recovery practice. Never assume reverting the application also reverses a migration.

### 11.3 Terraform exercise

Use a single Terraform root with one EC2 instance and one [security group](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-security-groups.html). Supply an existing public subnet and its VPC, a verified Linux AMI for the region, a key-pair name and the operator’s own IP range. Enable encrypted root storage, require [IMDSv2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html), publish only web ports and restrict SSH to the operator’s IP. Use a key held outside the repository. Never open the database to the internet. No AWS role is needed by the synthetic application.

- Use `terraform fmt -check`, `terraform init -backend=false` and `terraform validate` in `deploy/terraform/` for a configuration check. Review the lockfile. Validation does not create resources or prove that the chosen AMI and subnet work.
- For an approved deployment, use the intended AWS profile and verify identity with `aws sts get-caller-identity`. Initialize the working directory for local state, inspect [`terraform plan`](https://developer.hashicorp.com/terraform/cli/commands/plan) and apply only the reviewed changes. Protect local state on an encrypted disk. Never store passwords or private keys in Terraform. Install Docker and Compose using the chosen OS’s documented instructions. Point the owned hostname to the server before testing public HTTPS.
- **Cost example.** The [T3 price table](https://aws.amazon.com/ec2/instance-types/t3/) listed Linux t3.small in US East (N. Virginia) at $0.0209/hour. One [public IPv4](https://aws.amazon.com/vpc/pricing/) at $0.005/hour brings 24 hours of those two charges to about $0.62. Add [EBS storage](https://aws.amazon.com/ebs/pricing/), traffic, CPU credits if applicable, DNS, domain and taxes. Size and price are starting assumptions. A 2 GiB machine may struggle during builds. Measure or build elsewhere. Recheck pricing before spending.
- After the demo, review `terraform plan -destroy` and remove only the approved disposable resources. Check for retained volumes, addresses and snapshots. [Stopping EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html) can change its public address and leave storage charges. Verify billing. This single host has no redundancy or managed backup guarantees. Keep real Workspace data off it.

## 12. Adding features safely

Aim for predictable, local changes. No directory structure can guarantee that every future feature will be effortless. The following examples specify what should stay untouched and how to notice a regression.

| Future request                    | Where the change belongs                                                                                                                          | Regression check                                                                                                      |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| “Warn when a grant expires soon”  | Add a rule to `engine/rules.py` using the existing expiry fact, update the rule DTO and `RuleEditor.tsx`.                                         | Re-run the six original rules at a fixed time. Review stored rule versions. No changes to Google login or the worker. |
| “Download a server-generated PDF” | Extract the existing CSV report’s common data projection in `reviews/export.py`, then add a PDF writer, one API format choice and a button.       | Both reports must show the same people, verdicts and missing evidence. Keep the evaluator untouched.                  |
| “Add a second login provider”     | Add a verifier next to `auth/google.py`, resolve accounts by issuer and subject and reuse session creation.                                       | Equal email addresses must not merge actors. Drive still requires Google consent.                                     |
| “Support another storage system”  | Add a reader next to `sources/drive.py`. Identify which provider semantics actually match. Introduce separate evaluation logic where they differ. | Run common reader tests and new provider-specific cases. Preserve the Google oracle.                                  |
| “Resume an expensive scan midway” | Introduce a checkpoint table and a migration only when full restarts become costly. Change the worker and reader paging contract.                 | Kill and restart after a committed page. Preserve the snapshot shape and existing UI job status.                      |

**Change rules**

1. Keep HTTP v1 changes additive. Maintain compatibility for saved drafts, snapshots and predictions by recording format and engine versions. Never silently reinterpret a historical access claim under a different rule set. Ask for a new scan when a version cannot be read safely.
2. Introduce a new Alembic revision for every schema change. Review generated SQL. Test an empty database and an upgrade from the last release. Add nullable fields, populate them, then tighten constraints. Do not rewrite applied migrations.
3. Add a failing test for the new behavior and run the existing lab example after each change. A new permission rule should rarely affect authentication, queue handling or deployment. Investigate those dependencies before editing many modules.
4. Keep a module together while it has one responsibility. Split it when two independent features repeatedly change different parts. Prefer a few readable functions over speculative frameworks.

## 13. Final review

### Coverage and decision checks

| User need                                                | Implementation days | Demonstration or test                                                                            |
| -------------------------------------------------------- | ------------------- | ------------------------------------------------------------------------------------------------ |
| See current access and the consequences of a restriction | 02–03, 06, 08       | P1–P4, trace the blocked and surviving paths                                                     |
| State who should retain or lose access                   | 03, 08              | P5–P6, fix a contradictory rule and retain warnings                                              |
| Verify what actually changed                             | 03, 06, 08, 13      | P7, two independent verdicts and fresh evidence                                                  |
| Run a review without granting Google access              | 04–10               | Anonymous demo → dashboard → review → verification → reset                                       |
| Inspect, resume, export and delete                       | 05, 07–09           | P8–P10, history, explorer, download and erasure                                                  |
| Connect to authorized Workspace data                     | 11–13               | Scope and identity tests plus dated live evidence when available                                 |
| Explain failures, delivery and costs                     | 05, 10, 14–15       | Worker interruption, CI result, Caddy routing, Terraform validation and actual deployment status |

The design review identified four places where shortcuts would undermine the project. Keep direct and inherited sources separate. Never convert an unreadable group into an empty group. Compare verification against a separately collected observation. Enforce authorization at the point where data is returned. These checks matter more than adding secondary pages or cloud services.

### Five-minute interview walkthrough

1. **Problem.** Use the lab case and ask which file remains exposed after restricting the parent.
2. **Algorithm.** Trace Arun’s two paths. Explain why Bea loses editing and why a Manager survives. Show one unknown group.
3. **Design.** Follow a request from React to the pure evaluator. Explain why a worker handles slow reads, why snapshots are immutable and why a direct grant on a child is preserved.
4. **Failure.** Show the test that interrupts a scan or denies another actor’s review. Explain how a matching configuration can still violate policy and why Cascade withholds the Verified label in that case.
5. **Engineering evidence.** Show one meaningful test, the actual CI result and the hosting design. State exactly what ran on fixtures, Google and AWS. If measuring speed, report the fixture size, machine and timing method. Do not claim an unmeasured latency target.

[HENNGE’s Full-Stack Pathway](https://recruit.hennge.com/en/gip/) emphasizes fundamental API, UI, security, state, testing and basic DevOps skills. Treat Cascade as an independent portfolio project. Follow HENNGE’s separate restrictions on AI-generated code for its training assignments and solutions.

### Definition of done

- [ ] A new developer can start the synthetic application from the README and complete the lab review without a cloud account.
- [ ] The first prediction correctly identifies the three unmet requirements from section 1. Revising the proposal updates the reasons.
- [ ] A correct prediction can fail policy. An unexpected manual change can pass policy. Missing evidence never gives a green verification.
- [ ] All ten cases have test evidence. Another visitor cannot read the review. Reset, logout, expiration and deletion work.
- [ ] The developer can explain every module, name its inputs and outputs, and add one small rule without modifying the worker or Google adapter.
- [ ] The README and progress log distinguish completed, deferred and unverified features. Google and AWS successes are claimed only with actual evidence.
