"""Invoke a published no-auth MCP read attachment using installed SDK chat."""

import os

from zaby_sdk import Zaby

with Zaby() as client:
    result = client.chat.create(
        os.environ["SDK_MCP_CHAT_MODEL"],
        "Use the lookup_value tool with value 7 and return only the numeric value from the tool result. Do not calculate it.",
    )
    assert result.choices[0]["message"]["content"].strip() == "741923", result
