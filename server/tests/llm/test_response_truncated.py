"""``LLMResponse.truncated``: the one rule for a reply its provider stopped at
the output limit, read by the setup writer and the compaction summarizer."""

import pytest

from services.llm.protocol import LLMResponse


@pytest.mark.parametrize("finish_reason", ["length", "max_tokens", "MAX_TOKENS", "max_output_tokens"])
def test_a_reply_stopped_at_the_output_limit_is_truncated(finish_reason):
    assert LLMResponse(content="half a reply", finish_reason=finish_reason).truncated is True


@pytest.mark.parametrize("finish_reason", ["stop", "tool_calls", "end_turn", ""])
def test_a_reply_that_ended_by_itself_is_not(finish_reason):
    assert LLMResponse(content="a whole reply", finish_reason=finish_reason).truncated is False
