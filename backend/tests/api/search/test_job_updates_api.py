"""007 T021 (FR-013): a job's "Updates from email" history."""

from __future__ import annotations

import pytest
from tests.api.mail.test_applications_api import Env as MailEnv
from tests.api.mail.test_applications_api import applied_job, read_update
from tests.api.mail.test_applications_api import env as mail_env  # noqa: F401


@pytest.fixture
def env(mail_env: MailEnv) -> MailEnv:  # noqa: F811
    return mail_env


async def test_FR013_a_job_lists_the_emails_that_changed_it_both_listed(env: MailEnv) -> None:
    job_id = await applied_job(env)
    await read_update(env, "m1", "under_review")
    await read_update(env, "m2", "rejected")

    page = (await env.client.get(f"/api/v1/jobs/{job_id}/updates")).json()

    assert {i["event"] for i in page["items"]} == {"under_review", "rejected"}
    assert {i["job_id"] for i in page["items"]} == {str(job_id)}


async def test_FR013_a_job_with_no_email_has_an_empty_history(env: MailEnv) -> None:
    job_id = await applied_job(env)

    page = (await env.client.get(f"/api/v1/jobs/{job_id}/updates")).json()

    assert page == {"items": []}
