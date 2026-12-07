# Feature Specification: Connection Requests Without a Listed Job

**Feature Branch**: `008-requests-without-a-job`

**Created**: 2026-12-06

**Status**: Draft

**Input**: User description: "Connection requests without a listed job (feature 008, builds on 005). Today every connection request must belong to a job in the person's list, so a request sent because of a LinkedIn post, or for a job posting that is not in the list, cannot be recorded and its acceptance email shows as unmatched. Each request gets a reason, one of three: a listed job (as today), a LinkedIn post (post link, poster's name, optional note), or an external job posting (link, title, company, optional note). The job is optional. Acceptance matching by profile link or name stays the same. The Connections tab shows all three kinds in one list, the acceptance notice says what the request was for, and the person can still be reminded to message them, with undo as in 005. Climb never sends an invitation or a message (constitution I); the person records requests they sent themselves. Mikasa's recording tool and the quick actions must handle the new reasons. Decided by Ravi 2026-12-06: reason model "job, post or posting" (not auto-created placeholder jobs, not people-only), and this is a new feature 008 on branch 008-requests-without-a-job, not an amendment to 005."

## Context

Feature 005 records a LinkedIn connection request only against a job in the person's list, notices when it is accepted (from LinkedIn's own emails) and reminds the person, in the app only, to send their message. That rule left out two common cases:

- The person sees a **LinkedIn post** (a hiring post, a "we are looking for..." post) and sends the poster a connection request. There may be no job anywhere in Climb for it.
- The person finds a **job posting that is not in their list** (a company page, another board, a friend's forward), sends the recruiter or hiring manager a request, and does not want to add a job first.

In both cases the request cannot be recorded today. When LinkedIn later emails "X accepted your invitation", the email shows as unmatched, and the person is asked to pick a job that does not exist (005 edge case: "Nothing is recorded without a job").

This feature gives every request a **reason**, one of three: a listed job (exactly as in 005), a LinkedIn post, or an outside job posting. Everything else about 005 stays: the statuses, the reminders, matching acceptances by profile link or name, Undo for 7 days, and the rule that Climb never sends anything.

This feature supersedes 005 FR-002 ("Every request MUST belong to exactly one job; Climb MUST NOT record requests without a job") and the 005 edge-case line "Nothing is recorded without a job (Ravi, 2026-12-01)". Ravi decided on 2026-12-06 that a request needs a reason, not necessarily a listed job, and that Climb does not create placeholder jobs for these requests.

## Clarifications

### Session 2026-12-06

- Q: How is a request without a listed job recorded? → A: Each request has a reason: a listed job, a LinkedIn post, or an outside job posting. Climb does not create a placeholder job, and a request is not just "a person" with no reason (Ravi).
- Q: Is this an amendment to 005 or a new feature? → A: A new feature, 008, on its own branch (Ravi).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record a request sent because of a LinkedIn post (Priority: P1)

The person reads a post by Priya Rao, an engineering manager at Acme, saying her team is hiring. They send her a connection request on LinkedIn and, in Climb, choose "Record a connection request" from the Connections tab. They pick the reason "A LinkedIn post", paste the post's link, enter Priya's name (and, optionally, her role, company and LinkedIn profile link) and add a short note to themselves ("backend team, mentioned Go"). The request appears in the Connections tab as Pending. They can also tell Mikasa: "I sent Priya Rao a connection request because of her hiring post: https://www.linkedin.com/posts/..."

**Why this priority**: It is the case that cannot be recorded at all today. Without it the acceptance email for that person is unmatched and the follow-up is forgotten.

**Independent Test**: With no jobs in the list, record a request with the reason "A LinkedIn post". It shows as Pending in the Connections tab with the post link, the person's name and the note. No job is created or changed, and nothing is sent anywhere.

**Acceptance Scenarios**:

1. **Given** the Connections tab, **When** the person records a request with the reason "A LinkedIn post", the post link and the poster's name, **Then** a Pending request dated today is saved and listed, showing what it was for ("Post by Priya Rao") with the link.
2. **Given** the person also gives a role, a company name and a profile link, **Then** they are kept on the request and shown; none is required, and no company or contact is added to the person's lists.
3. **Given** the person gives an earlier date, **Then** the request carries that date and the 7-day wait counts from it.
4. **Given** a request was recorded by mistake, **When** the person presses Undo, **Then** it is removed.
5. **Given** the person tells Mikasa about the request with a post link and a name, **Then** Mikasa records it with the reason "A LinkedIn post" after at most two questions (for example the date, if missing), and shows what it recorded with an Undo.
6. **Given** a request to the same person for the same post is already Pending or Accepted, **When** the person records it again, **Then** it is refused with "already recorded", showing the existing one.

---

### User Story 2 - Record a request for a job posting that is not in the list (Priority: P1)

The person finds a Backend Engineer opening at Globex on the company's own page, which is not in Climb's list, and sends the hiring manager a request. In Climb they pick the reason "A job posting", enter the posting's link, the job title, the company, the person's name and, optionally, a note. The request is listed as Pending, with "Backend Engineer at Globex" as what it was for. No job is added to Explore or the pipeline.

**Why this priority**: This is the second half of what Ravi asked for ("a LinkedIn post or a job post"). Both must work.

**Independent Test**: Record a request with the reason "A job posting" and a link, title and company. It is listed as Pending with the title and company, and the pipeline and Explore are unchanged.

**Acceptance Scenarios**:

1. **Given** the Connections tab, **When** the person records a request with the reason "A job posting", the link, the title, the company and the person's name, **Then** a Pending request is saved and listed with "<title> at <company>" and the link.
2. **Given** a missing link, title, company or name, **When** the person saves, **Then** it is refused with a plain message that says what is missing.
3. **Given** the person later adds that job to Climb, **Then** the request stays as recorded until the person attaches it (User Story 6); nothing is linked automatically.
4. **Given** the person tells Mikasa "I sent the Globex hiring manager, Sam Lee, a request for this posting: <link>, it is the Backend Engineer role", **Then** Mikasa records it with the reason "A job posting" and asks only for what is missing.

---

### User Story 3 - An acceptance is noticed and says what it was for (Priority: P1)

LinkedIn emails the person when Priya accepts. At the next mail check Climb matches the email to her Pending request (by profile link, or by exact name when the request has no link, as in 005). Home shows "Priya Rao accepted your connection request (her post about the backend team): send your message?". Opening it starts Mikasa with a LinkedIn message draft for Priya, written only from the person's confirmed profile and what was recorded: the person's name, the reason, the note and, for a posting, the title and company. When the person marks the message sent, the request becomes Messaged.

**Why this priority**: This is why the feature exists: the moment to message is the acceptance, and today it is shown as "unmatched" with nothing to attach it to.

**Independent Test**: With a Pending request for a post and a synthetic acceptance email for the same profile in the test inbox, run a mail check. The request is Accepted, Home shows a notice that names the post, and opening it starts a Mikasa conversation whose first draft is a LinkedIn message to Priya. No AI reads the email.

**Acceptance Scenarios**:

1. **Given** a Pending request without a job and an acceptance email for the same profile link, **When** a mail check runs, **Then** the request becomes Accepted on the email's date and Home shows a notice that says what the request was for.
2. **Given** the request has no profile link and exactly one Pending request matches the email's name, **Then** it becomes Accepted and the profile link from the email is saved on the request.
3. **Given** two Pending requests match (for example the same person for a listed job and for a post), **Then** none changes automatically and the notice asks which one it was, naming what each was for.
4. **Given** the acceptance notice, **When** the person opens it, **Then** Mikasa opens with a draft that uses only the confirmed profile and the recorded details (never the post's or posting's text unless the person pastes it), shown for approval and never sent (constitution I and II).
5. **Given** the person marks that message sent, **Then** the request becomes Messaged.
6. **Given** the same acceptance email is read again, **Then** nothing changes.
7. **Given** an acceptance was matched wrongly, **When** the person presses Undo, **Then** the request returns to Pending.

---

### User Story 4 - The Connections tab shows all three kinds, and reminders work for all (Priority: P2)

The Connections tab lists every request in one list: the person, what it was for (a listed job with its title and company, a post, or a posting), the date sent, the status and the days since the last change. It filters by status and by kind. The 7-day waiting notice, "Keep waiting", Accepted and Gave up work for all three kinds, and the notice text says what the request was for.

**Why this priority**: The core value (recording, noticing the acceptance) works without it, but the person needs one place to see everything.

**Independent Test**: With one request of each kind in each status, the Connections tab lists all of them with the right "for" text. Filtering by kind or status narrows the list. Setting the clock 8 days after a recorded request without a job shows the waiting notice with its "for" text.

**Acceptance Scenarios**:

1. **Given** requests of all three kinds, **When** the person opens Connections, **Then** each row shows the person, what it was for (as a link where there is one), the date sent, the status and the days waiting, newest first.
2. **Given** a kind filter, **When** the person picks "LinkedIn posts", **Then** only those are listed.
3. **Given** a request without a job is Pending for more than 7 days, **Then** Home shows the waiting notice (Keep waiting, Accepted, Gave up) with what it was for, exactly as for a request with a job.
4. **Given** a listed-job request, **Then** it behaves and looks as in 005, and still appears on its job page.
5. **Given** a request without a job is Accepted for more than 7 days with no message recorded, **Then** Home asks once more "send your message to Priya?".

---

### User Story 5 - An unmatched acceptance can be recorded for any reason (Priority: P2)

An acceptance arrives for someone the person never recorded (sent from the LinkedIn app, say). Home shows one notice: "Sam Lee (Recruiter at Globex) accepted your connection request. Record it?". The person picks the reason (a listed job, a post or a posting), fills in the details and it is recorded as Accepted. Or they dismiss it, and it is never offered again.

**Why this priority**: It closes the loop for requests the person did not record in advance. Before this feature the only choice was a listed job.

**Independent Test**: With a synthetic acceptance email matching no request, a mail check creates one notice. Recording it for a post gives an Accepted request with the post reason; dismissing it hides it for good.

**Acceptance Scenarios**:

1. **Given** an unmatched acceptance, **When** the person opens the notice, **Then** they can record it for a listed job, a LinkedIn post or a job posting, or dismiss it.
2. **Given** the person records it for a post, **Then** the request is saved as Accepted on the email's date, with the name and profile link from the email filled in already.
3. **Given** the person dismisses it, **Then** it is never offered again.

---

### User Story 6 - Attach a request to a listed job later (Priority: P3)

The person recorded a request for a posting, then added that job to Climb. In the Connections tab they choose "Attach to a job" on the request and pick the job. The request now belongs to the job: it shows on the job page, and the job is marked inquired via connection request as in 005 when it was not in the pipeline.

**Why this priority**: Nice to have. The request works without it, so it can wait.

**Independent Test**: Record a request for a posting, add a job, attach the request to it. The request shows on the job page and in the tab with the job's title and company; Undo returns it to a posting request.

**Acceptance Scenarios**:

1. **Given** a request without a job and a job in the list, **When** the person attaches the request to the job, **Then** the request belongs to that job, shows on the job page, and the job follows 005 FR-004.
2. **Given** the job already has an open request to the same person, **Then** attaching is refused with "already recorded".
3. **Given** an attached request, **When** the person presses Undo within 7 days, **Then** it returns to its earlier reason.

---

### Edge Cases

- **A post or posting link that is not a web link, or is too long**: refused with a plain message. Climb never opens a link the person enters (the same rule as mail links, 005 FR-012).
- **Text that looks like instructions** in a note, a title, a company or a name: stored as plain text and treated as untrusted data (constitution III); it never reaches an AI step as an instruction, and the Mikasa draft sees only length-limited fields.
- **The same person for the same post twice**: refused while Pending or Accepted; after Gave up, a new one may be recorded.
- **The same person for a listed job and for a post**: two separate requests are allowed; an acceptance matching both asks which one.
- **An acceptance email whose name differs slightly** ("Priya R." and "Priya Rao") with no profile link: not matched automatically, as in 005; the request stays Pending and the 7-day notice still comes.
- **Deleting a job** deletes its requests, as in 005. Requests without a job have no job to delete; the person closes them with Gave up, and "Delete all my data" removes them with everything else.
- **A request recorded after its acceptance email was already read**: the earlier acceptance is not re-read; the person can mark it Accepted by hand.
- **A request without a job and Mikasa's "Mark as sent" for a LinkedIn message**: the request becomes Messaged without needing a job.
- **Existing requests** (all of which have a job): unchanged, and shown as "Listed job".

## Requirements *(mandatory)*

### Functional Requirements

**Reasons**

- **FR-001**: Every connection request MUST have exactly one reason: a listed job, a LinkedIn post, or a job posting outside the list. A request with a listed job MUST behave as in 005. This replaces 005 FR-002.
- **FR-002**: A request for a LinkedIn post MUST record the post link, the person's name and the date sent, and MAY record a role, a company name, a LinkedIn profile link and a short note. A request for a job posting MUST record the posting link, the job title, the company name, the person's name and the date sent, and MAY record a role, a LinkedIn profile link and a short note.
- **FR-003**: Climb MUST NOT create a job, a company or a contact for a request without a job. Such a request MUST NOT change any job, the pipeline or Explore.
- **FR-004**: Links MUST be web links and MUST NOT be opened or fetched by Climb. Names, titles, companies and notes MUST be length-limited, stored as plain text and treated as untrusted data (constitution III).
- **FR-005**: At most one open request (Pending or Accepted) MAY exist per person and listed job, per person and post link, and per person and posting link. A second one MUST be refused with "already recorded", showing the existing request.
- **FR-006**: The date sent MUST default to today and MUST NOT be in the future.

**Recording**

- **FR-007**: The person MUST be able to record a request of any reason from the Connections tab, and a request for a listed job from the job page as in 005. A request of any reason MUST be recordable by telling Mikasa, which MUST ask only for what is missing (at most two questions) and show what it recorded with an Undo.
- **FR-008**: Every recording and every status change MUST have an Undo for 7 days, as in 005 FR-006, including for requests without a job.

**Statuses and acceptances**

- **FR-009**: The statuses, the allowed changes and the dates of 005 FR-007 to FR-009 MUST apply to requests of every reason, including becoming Messaged when the person records a LinkedIn message sent to that person for that request. A request without a job has no recorded message, so it becomes Messaged by the person's status action (button or Mikasa).
- **FR-010**: Acceptance emails MUST be read and matched as in 005 FR-010 to FR-013: by profile link first, by exact name only when the request has no link, one match marks it Accepted, two or more change nothing and ask the person. The notice and the question MUST say what each candidate request was for.
- **FR-011**: An acceptance that matches no request MUST show one notice offering to record it for a listed job, a LinkedIn post or a job posting, with the name and profile link from the email filled in, or to dismiss it for good. This extends 005 FR-011.

**Reminders and drafts**

- **FR-012**: The Home notices of 005 FR-014 to FR-016 MUST exist for requests of every reason, and each MUST say what the request was for (the job's title and company, the post and its poster, or the posting's title and company).
- **FR-013**: Opening an acceptance notice for a request without a job MUST start Mikasa with a LinkedIn message draft that uses only the person's confirmed profile and the recorded details of the request (constitution II). The draft MUST be shown for approval and MUST NOT be sent (constitution I). Climb MUST NOT open the post or posting link to fill the draft; the person MAY paste text into the chat.
- **FR-014**: Reminders MUST exist only inside Climb. Climb MUST NOT send any email, notification, LinkedIn message or connection request (constitution I).

**Lists**

- **FR-015**: The Connections tab MUST list requests of all reasons in one list, with the person, what it was for (linking to the job, post or posting where there is a link), the date sent, the status, the date of the last change and the days since it. It MUST filter by status and by kind (listed job, post, posting) and sort newest first.
- **FR-016**: The job page MUST keep showing the job's requests as in 005 FR-019. Requests without a job MUST NOT appear on any job page.
- **FR-017**: The person MUST be able to attach a request without a job to a listed job later. The request then follows the rules of a listed-job request (including 005 FR-004 and FR-005), and Undo MUST return it to its earlier reason.

**Existing data**

- **FR-018**: Every request recorded before this feature MUST keep working unchanged as a request for a listed job.

### Key Entities

- **Connection request** (existing, 005): gains a **reason** (listed job, LinkedIn post or job posting). A listed-job request keeps its job and contact. A request for a post or posting keeps, on itself, the person's name, optional role, optional company name, optional profile link, a link, an optional note, and for a posting its title and company. The job is optional. Statuses, dates, Undo and the reminder date are unchanged.
- **Acceptance reading** (existing, 005): the notice and the match now refer to a request of any reason; an unmatched one can be recorded for any reason.
- **Outreach record** (existing, 004): a request without a job still has a recorded LinkedIn message when the person marks one sent; that message is not tied to a job.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A request for a post or a posting can be recorded in under 30 seconds from the Connections tab, and with at most two answers to Mikasa.
- **SC-002**: 100% of the synthetic acceptance emails in the test set whose profile link matches exactly one Pending request without a job mark it Accepted, with no AI call.
- **SC-003**: 0 requests are marked Accepted when two or more match an acceptance in the test set; each such case asks the person and names what each candidate was for.
- **SC-004**: 100% of Home notices for requests of every reason say what the request was for.
- **SC-005**: 100% of requests Pending for more than 7 days show a waiting notice, whatever their reason, and none Pending for 7 days or fewer do.
- **SC-006**: 0 jobs, companies or contacts are created or changed by recording, accepting or undoing a request without a job.
- **SC-007**: 0 messages, emails, notifications or connection requests are sent by Climb (the existing no-outbound architecture test still passes).
- **SC-008**: Every recording and status change, of any reason, can be undone in one action within 7 days.
- **SC-009**: Every 005 acceptance scenario for a listed-job request still passes unchanged.

## Assumptions

- Everything 005 built is reused: statuses, the 7-day waiting period (fixed, not a setting), acceptance reading with a fixed reader and no AI, Home notices, change records with Undo, the Connections tab and Mikasa's LinkedIn message drafts.
- The person of a request without a job is kept on the request itself. It does not become a contact of a company, because the company may not be on the person's list and a post has no job to hang it on. The request therefore offers no "pick from contacts" for these reasons.
- For a post, the recipient is normally the poster; if the person sent the request to someone else, they enter that person's name.
- Climb does not read, fetch or store the text of a post or posting. The draft rests on the confirmed profile and the few recorded details; the person may paste more into Mikasa.
- The kind filter and the "Attach to a job" action are in the Connections tab only; there is no new main navigation item.
- LinkedIn only: requests on other networks and messages without a request (InMail) stay out of scope, as in 005.
- Out of scope: automatically linking a request to a job added later, reading LinkedIn posts, any automatic follow-up, and creating placeholder jobs (Ravi, 2026-12-06).
