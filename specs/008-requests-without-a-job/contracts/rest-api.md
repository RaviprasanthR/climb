# REST contract: Connection Requests Without a Listed Job (008)

Changes to the 005 endpoints (`specs/005-connection-tracking/contracts/rest-api.md`). Errors use the same problem document with a `reason`. Nothing here sends anything.

## `ConnectionOut` (changed)

```json
{
  "id": "uuid",
  "reason": "job | post | posting",
  "job": { "ref": "job:<id>", "title": "...", "company": "..." },
  "source": { "link": "https://...", "title": "...", "company": "..." },
  "recipient_role": "string | null",
  "recipient_profile_link": "string | null",
  "note": "string | null",
  "contact": { "ref": "contact:<id>", "name": "...", "role": "...", "linkedin_url": "..." },
  "contact_name": "string",
  "sent_on": "date", "status": "pending | accepted | messaged | gave_up",
  "accepted_on": "date | null", "messaged_on": "date | null", "closed_on": "date | null",
  "last_change_on": "date", "days_since_change": 0,
  "undo_until": "datetime | null", "outreach_record_id": "uuid | null"
}
```

- `job` is present only when `reason` is `job`; `source` only when it is `post` or `posting` (`title` and `company` present for `posting`; `company` optional for `post`).
- `contact` is `null` for a request without a job. `contact_name` is always the recipient's name.
- Existing clients keep working: a listed-job request has the same fields as before, plus `reason: "job"`.

## `POST /connections` (new)

Records a request **without** a listed job. (A request for a listed job is still `POST /jobs/{job_id}/connections`.)

Body:

```json
{
  "reason": "post | posting",
  "recipient_name": "Priya Rao",
  "recipient_role": "optional",
  "recipient_profile_link": "optional, a LinkedIn profile link",
  "source_link": "https://www.linkedin.com/posts/...",
  "source_title": "required for posting",
  "source_company": "required for posting, optional for post",
  "note": "optional",
  "sent_on": "optional date, default today"
}
```

- `201` with `ConnectionOut` (status `pending`).
- Errors: `422 missing_field` (names the field), `422 invalid_link` (not a web link, or longer than 2000 characters), `422 too_long` (names the field), `422 date_in_future`, `409 already_recorded` (carries the existing request's `id`).
- No job, company or contact is created or changed (FR-003).

## `GET /connections` (changed)

Query: `status` (as before) and **`kind`**: `job`, `post` or `posting` (omitted: all). Newest first by `sent_on`. Requests of a deleted job are hidden; requests without a job are always listed (FR-015).

## `POST /connections/{request_id}/status` (changed)

Body `status` is now `accepted`, `messaged` or `gave_up`.

- `messaged` is allowed for a request without a job once it is Accepted. For a listed-job request it is refused with `409 use_recorded_message` (the recorded LinkedIn message moves that one, as in 005 FR-008).
- Other rules and errors as in 005. The response carries a new Undo time.

## `POST /connections/{request_id}/undo` (changed)

- A request with a status change to undo: restores the previous status; `200` with `ConnectionOut` (as before).
- A request without a job, with no status change to undo, inside its recording Undo window: removes the request; `204`.
- Otherwise `409 nothing_to_undo` or `410 undo_expired` (as before).

## `POST /connections/{request_id}/attach` (new)

Body: `{ "job_ref": "job:<id>" }`. Attaches a request without a job to a listed job (FR-017).

- `200` with `ConnectionOut` (now `reason: "job"`); the job is marked inquired via connection request when it was not in the pipeline.
- Errors: `404 not_found` (request or job), `409 not_outside` (already for a job), `409 already_recorded` (the job already has an open request to that person).
- Undo is `POST /connections/{id}/undo` within 7 days: the request returns to its earlier reason and fields.

## `POST /connections/acceptances/{acceptance_id}/resolve` (changed)

Exactly one of `connection_id`, `job_ref` or **`outside`** (new):

```json
{
  "outside": {
    "reason": "post | posting",
    "source_link": "...", "source_title": "...", "source_company": "...",
    "recipient_role": "optional", "note": "optional"
  }
}
```

The name and profile link come from the acceptance email. The request is created as Accepted on the email's date, linked to the acceptance. `422 connection_or_job` becomes `422 one_of_required` when none or several are given. Errors as for `POST /connections`.

## `GET /connections/notices` (changed)

Each notice's `connection` and each acceptance candidate is a `ConnectionOut`, so the frontend can say what each was for. No new notice kinds.

## Unchanged

`POST /jobs/{job_id}/connections`, `GET /jobs/{job_id}/connections` (listed-job requests only), `keep-waiting`, `notice-answered`, `dismiss`.
