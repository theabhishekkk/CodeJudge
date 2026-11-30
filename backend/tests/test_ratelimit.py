from __future__ import annotations

from uuid import uuid4

from codejudge.api.ratelimit import check_rate_limit


def test_submission_rate_limit_counts_repeated_requests() -> None:
    user_key = f"test-user-{uuid4()}"

    assert check_rate_limit(user_key, 1) == (True, 0)
    allowed, retry_after = check_rate_limit(user_key, 1)

    assert allowed is False
    assert retry_after > 0
