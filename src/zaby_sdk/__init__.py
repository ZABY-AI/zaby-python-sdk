"""Python SDK for the Zaby developer platform."""

from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files

from .client import AsyncZaby, Zaby
from .models import (
    Agent,
    AgentConfig,
    AgentVersion,
    Attachment,
    Attachments,
    ChatChunk,
    ChatCompletion,
    CommandReceipt,
    Deployment,
    ExecutionConfig,
    ModelProfile,
    Page,
    Pause,
    Resume,
    Run,
    RunEvent,
    RunEventPage,
    Steer,
    Usage,
    ValidationResult,
)
from .resources import AsyncRunHandle, RunHandle

__version__ = version("zaby-python-sdk")
__contract_sha256__ = sha256(
    files("zaby_sdk").joinpath("developer-sdk.json").read_bytes()
).hexdigest()

__all__ = [
    "Agent",
    "AgentConfig",
    "AgentVersion",
    "AsyncRunHandle",
    "AsyncZaby",
    "Attachment",
    "Attachments",
    "ChatChunk",
    "ChatCompletion",
    "CommandReceipt",
    "Deployment",
    "ExecutionConfig",
    "ModelProfile",
    "Page",
    "Pause",
    "Resume",
    "Run",
    "RunEvent",
    "RunEventPage",
    "RunHandle",
    "Steer",
    "Usage",
    "ValidationResult",
    "Zaby",
]
