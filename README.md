# Zaby Python SDK

Python SDK for creating, configuring, testing, publishing, deploying and invoking
agents on Zaby. Requires Python 3.11 or newer.

## Configure a client

Create a human-issued workspace API key with the scopes you need. To create and
manage an agent, grant `agents.create`, `agents.read`, `agents.write`,
`agents.test`, `agents.publish`, `agents.deploy` and `agents.invoke`.
Additional status and run-control operations require their corresponding scopes.
Skill and knowledge selections require `agents.attach` and the issuer's named
resource grants.

Set `ZABY_API_KEY`, `ZABY_API_URL` (the API origin) and `ZABY_WORKSPACE_ID`,
or pass the settings explicitly to either client. Keep credentials server-side.
Remote origins use HTTPS by default; a trusted development origin can be explicitly
allowed with `allow_insecure=True`. Loopback HTTP is supported for local development.

```python
from zaby_sdk import AgentConfig, ExecutionConfig, Zaby

with Zaby() as client:
    agent = client.agents.create(
        AgentConfig(
            name="Customer Support",
            instructions="Help customers resolve their questions.",
            execution=ExecutionConfig(model_profile="gpa-text"),
        )
    )
    validation = client.agents.validate(agent.id, expected_revision=agent.revision)
    validation.raise_for_errors()

    test = client.agents.test(
        agent.id, input="How can I contact support?", expected_revision=agent.revision
    ).wait()
    test.raise_for_failure()
    version = client.agents.publish(agent.id, expected_revision=agent.revision)
    deployment = client.deployments.create(
        agent.id,
        version=version.version,
        environment="production",
        expected_revision=version.agent_revision,
    )
    result = client.runs.create(deployment.id, input="Where is my order?").wait()
    result.raise_for_failure()
    print(result.text, result.usage)
```

The deployment uses an exact immutable version. If the server is starting a
worker, bounded automatic retries reuse the same request key. If retries are
exhausted, an API or transport error exposes `request_key` for retrying the same
operation with `idempotency_key=error.request_key`. Keep the other arguments
unchanged.

Attached skills and knowledge bases can be configured through `Attachments` and
`Attachment` or via `client.agents.attach()`. Attachments are selected by exact
resource UUID. Replace the example attachment UUID with the ID of a resource granted to your key.
Other capability families become available after their separate
runtime authorization and provider qualification.

```python
from zaby_sdk import Attachment, Attachments, Zaby

with Zaby() as client:
    agent = client.agents.get_by_slug("customer-support")
    updated = client.agents.attach(
        agent.id,
        Attachments(
            skills=[
                Attachment(id="00000000-0000-0000-0000-000000000001", name="Procedure")
            ]
        ),
        expected_revision=agent.revision,
    )
```

Use the last observed agent revision for mutations. Published versions are
immutable. A paused or failed run is still observable through `runs.get()` and
`runs.events()`.

## Asynchronous and OpenAI-compatible calls

```python
import asyncio

from zaby_sdk import AsyncZaby


async def main():
    async with AsyncZaby() as client:
        results = await client.agents.list()
        print(results.items)


asyncio.run(main())
```

Existing deployed-agent models support stateless chat and text streaming via the
OpenAI-compatible routes, including when only an invocation key is available.

```python
with Zaby() as client:
    answer = client.chat.create("agent:customer-support", "Hello!")
    print(answer.text)
    with client.chat.stream("agent:customer-support", "Tell me more.") as chunks:
        for chunk in chunks:
            print(chunk.text, end="", flush=True)
```

For environment-specific native execution, use `deployments` and `runs`. The
`agents.invoke(..., environment=...)` convenience method also needs `agents.read`
to resolve the target; an invocation-only key can use `runs.create(deployment_id, ...)`.
The `wait(timeout=...)` timeout bounds polling and retry delays. Async I/O also
enforces an absolute request deadline. Sync HTTP uses HTTPX phase timeouts and
can return control after the observation deadline if an in-flight response is
slow; the handle retains any result it observed.
Native lifecycle events are cursor-paginated. The `AsyncZaby` client also supports
`async with client.chat.stream(...)` and asynchronous iteration.

## Local development

```bash
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright --pythonpath .venv/bin/python src/zaby_sdk
uv run --locked pytest
uv build
```

The distribution is `zaby-python-sdk`; the Python import is `zaby_sdk`. The
package includes the curated P0 developer OpenAPI contract used to test both
clients.

## Workspace tables

Use a workspace API key with `tables.read`, `tables.write` and
`tables.schema.manage`, and set `ZABY_ORGANIZATION_ID` or pass
`organization_id` to the client. Bulk import and export require their dedicated
`tables.import` and `tables.export` scopes. These methods require the P1 table API.

```python
from zaby_sdk import TableFieldInput, ViewConfig, ViewFilter, Zaby

with Zaby() as client:
    table = client.tables.create(
        name="Tickets",
        slug="tickets",
        fields=[TableFieldInput(name="Title", field_type="text", required=True)],
    )
    title = table.fields[0].id
    row = client.tables.rows.create(table.id, {title: "New request"})
    row = client.tables.rows.update(
        table.id, row.id, {title: "Reviewed"}, expected_version=row.version
    )
    view = client.tables.views.create(
        table.id,
        ViewConfig(
            name="Reviewed",
            filter=ViewFilter(field_id=title, op="eq", value="Reviewed"),
        ),
    )
    print(client.tables.views.rows(table.id, view.id, view_version=view.version).rows)
```

Table fields and rows are addressed by their UUIDs. Use current schema and row
versions for edits. For an authorized table assigned to a Base, retrieve
`client.tables.base_context(table.id)` and supply its current `generation` as
`base_generation` for writes. Private Base access follows server policy.

`client.tables.bulk` manages staged uploads, imports, exports, job status and
result downloads. `client.tables.attachments` reserves, uploads, commits,
attaches, lists and downloads verified files. Upload the exact declared bytes and
SHA-256 digest, and supply the declared MIME type to attachment `put_upload`.
The asynchronous client exposes the same methods.

### Attach a Base to a native agent

A Base owner grants the workspace key named Base attachment access. The key
needs `agents.attach` and `tables.read`, plus `tables.write` for record edits.
Choose the Base and exact permitted table and field IDs:

```python
from zaby_sdk import AgentConfig, Attachments, BaseAttachment, Zaby

with Zaby() as client:
    agent = client.agents.create(
        AgentConfig(
            name="Records assistant",
            instructions="Query the selected records before recording changes.",
            attachments=Attachments(
                bases=[
                    BaseAttachment(
                        id=base_id,
                        name="Customer records",
                        access="EDIT",
                        table_ids=[table_id],
                        field_ids=[title_field_id],
                    )
                ]
            ),
        )
    )
```

Native Base attachments support `READ` (queries) and `EDIT` (queries, record
creation and patching). Live authority remains checked during execution. Use a
qualified function-tool worker profile and a dedicated agent without
knowledge or MCP egress.

## Skills

Give a workspace key `skills.create`, `skills.read`, `skills.write` and
`skills.publish`. Existing skills require a named management grant from the
issuer. A key-created private skill gains that grant automatically.

```python
from zaby_sdk import SkillConfig, SkillFileInput, Zaby

with Zaby() as client:
    skill = client.skills.create(SkillConfig(name="Procedure", slug="procedure"))
    draft = client.skills.draft(skill.id, expected_revision=skill.revision)
    version_id = draft.draft_version_id
    assert version_id is not None
    edited = client.skills.save_file(
        skill.id,
        version_id,
        SkillFileInput(
            path="SKILL.md",
            kind="SKILL_MD",
            content_text="---\nname: Procedure\ndescription: Support instructions\n---\nFollow the support policy.",
        ),
        expected_revision=draft.revision,
    )
    report = client.skills.validate(
        skill.id, version_id, expected_revision=edited.revision
    )
    if report.valid:
        skill = client.skills.publish(
            skill.id, version_id, report, expected_revision=edited.revision
        )
```

Published skill versions remain immutable. To attach the skill to an agent, use its
ID in `Attachments(skills=[Attachment(id=skill.id, name=skill.name)])` and
grant the key the separate `agents.attach` scope and attachment authority.

## Knowledge

Create a private knowledge base using a key with `knowledge.create`,
`knowledge.read` and `knowledge.write`. Named resource management and agent
attachment grants follow the same issuer policy as skills.

```python
from zaby_sdk import KnowledgeConfig, Zaby

with Zaby() as client:
    base = client.knowledge.create(KnowledgeConfig(name="Support policy"))
    base = client.knowledge.status(base.id, "ACTIVE", expected_revision=base.revision)
    upload = client.knowledge.upload(
        base.id, "policy.md", b"# Support policy\nResolve requests within ten days."
    )
    run = client.knowledge.ingestion(base.id, upload.ingestion.id)
    if run.status == "SUCCEEDED":
        for result in client.knowledge.search(base.id, "requests").results:
            print(result.excerpt, result.citation_label)
```

Ingestion can continue after an upload completes. Use the returned run ID to
observe readiness, retry failed ingestions, and read the current document,
chunks, citations and preview. Manual and upload sources are supported.

With the additional `knowledge.sync` scope, a key can create, configure and
manually synchronize a public HTTPS website source:

```python
created = client.knowledge.create_source(
    base.id,
    "Documentation",
    connector="WEB",
    root_url="https://docs.example.com",
    expected_revision=base.revision,
)
source = created.source
assert source is not None
queued = client.knowledge.sync_source(
    base.id,
    source.id,
    expected_revision=created.revision,
)
print(queued.crawl_run)
```

Inspect the exact returned run using `client.knowledge.crawl_run(base.id, source.id, queued.crawl_run.id)`. The source list also reports the latest run. Observe ingestion readiness before using cited search results.

### Synchronize a GitHub repository

A repository source refers to a selected repository, ref and optional
directory. The knowledge base owner must approve an existing read-only GitHub
credential in Vault using the human credential-binding endpoint. The workspace
key requires `knowledge.write` and `knowledge.sync`.

```python
from zaby_sdk import GithubRepositoryConfig, Zaby

with Zaby() as client:
    base = client.knowledge.get(base_id)
    created = client.knowledge.create_github_source(
        base.id,
        "Repository documentation",
        GithubRepositoryConfig(
            owner="example", repo="private-docs", ref="main", root_path="docs"
        ),
        expected_revision=base.revision,
    )
    assert created.source is not None
    source_id = created.source.id
```

After the owner approves the Vault binding for that source, fetch the latest
knowledge base revision and use `sync_source`. Observe the exact crawl receipt
and then the document ingestion status before searching. Updating the repository
selection through `configure_github_source` requires a fresh human binding.
Each synchronized document records the immutable repository commit and blob
identity.

## MCP installations

With `mcp.register`, `mcp.view` and `mcp.manage`, a workspace key can register
a no-auth MCP server on an operator-approved endpoint and manage its discovery
and tool policies. Existing installations require a named management grant.

```python
from zaby_sdk import McpConfig, Zaby

with Zaby() as client:
    installation = client.mcp.register(
        McpConfig(endpoint="https://mcp.example.com/mcp")
    )
    catalog = client.mcp.discover(
        installation.id, expected_revision=installation.revision
    )
    for tool in catalog.tools:
        print(tool.name, tool.input_schema)
    snapshot = client.mcp.policies(installation.id)
    for policy in snapshot.policies:
        print(policy.tool_id, policy.enabled, policy.approval_required)
```

Developer-enabled tools require approval. An installation owner can configure a
credential-backed server and select its Vault probe credential in Zaby. A named
management grant then permits the existing `discover`, `health`, and `resume`
methods to use that selection. Credential material stays in Zaby.

### Attach a no-auth MCP read tool

A human-authorized automatic read policy and named MCP attachment grant are
required for the agent's key. The agent creator and key issuer must match.
The attached automatic read can be used in a draft test, a native deployment run or compatibility chat.

```python
from zaby_sdk import AgentConfig, Attachment, Attachments, Zaby

with Zaby() as client:
    installation = client.mcp.list().items[0]
    agent = client.agents.create(
        AgentConfig(
            name="Lookup assistant",
            instructions="Use the authorized lookup tool when requested.",
            attachments=Attachments(
                mcp=[Attachment(id=installation.id, name="Lookup")]
            ),
        )
    )
    published = client.agents.publish(agent.id, expected_revision=agent.revision)
    fresh = client.agents.get(agent.id)
    client.deployments.create(
        agent.id,
        version=published.version,
        environment="production",
        expected_revision=fresh.revision,
    )
    result = client.chat.create(f"agent:{agent.slug}", "Look up value 7.")
    print(result.choices[0]["message"]["content"])
```

Native execution requires a deployment worker with a qualified function-tool
model profile. For a draft test or deployed run, keep the same idempotency key
when retrying a pending worker admission. A credential-backed native read uses
the installation owner's existing human-approved Vault probe selection and a
named attachment grant. A changed credential selection requires republication.
The same native run methods apply. An enabled tool with `approval_required`
can propose an exact native write. Credential-backed writes also require the
owner's current tool-specific Vault selection for the published credential.
While a write awaits human review, the run reports `pending_approval=True` and `wait()` returns the pending record. After the review, call `run.get()` to refresh the state before waiting for the result.
The installation owner can review and approve the exact proposed arguments
through the human-session API at `/api/v1/mcp/developer-runs/{run_id}/approval`.
The same public run ID is returned by `client.runs.create` and `client.agents.test`.
The POST request takes `request_key`, the review's `request_digest`, and
`approved`. The approval expires at the native turn deadline. The workspace key
can observe pending status and final output.

```python
with Zaby() as client:
    draft = client.agents.get(agent.id)
    test = client.agents.test(
        agent.id, expected_revision=draft.revision, input="Look up value 7."
    )
    print(test.wait().output)
    deployment = client.agents.get(agent.id).deployment_id
    assert deployment is not None
    run = client.runs.create(deployment, input="Look up value 7.")
    print(run.wait().output)
```

## External App browser tokens

On your backend set `ZABY_API_URL` (HTTPS origin), `ZABY_APP_PUBLIC_KEY` and
`ZABY_PROVISIONING_CREDENTIAL`. Use the signed-in customer's stable ID and
the exact registered browser origin. Keep the provisioning credential server-side.

```python
from zaby_sdk import create_user_token

grant = create_user_token(
    str(current_user.id),
    origin="https://app.example.com",
    scopes=["runtime:run", "runtime:observe"],
)
browser_response = grant.model_dump(mode="json", include={"token", "expires_at"})
```

Send the token as a bearer on runtime requests. The grant also exposes
`family_id` and `customer_id` as UUIDs. The default scope is `runtime:run`.
The SDK generates one idempotency key per call and reuses it for automatic
retries. Pass `idempotency_key` to retry the same issuance across calls.

For a server-enabled external app, keep the runtime token on your backend.
Use the same authenticated user ID across agents and a separate
`external_session_id` for each agent conversation. Select the agent with
the published `use_case_key` on each run.

```python
grant = create_user_token(
    str(current_user.id),
    channel="SERVER",
    scopes=["runtime:run", "runtime:observe"],
)
```

Issuing a token does not allocate a usage pack, enroll a worker, or grant
access to attached resources.

Use the same grant with multiple published routes. Each call starts a fresh
session unless you provide an existing external session ID for that route.

```python
from zaby_sdk import ExternalApp

app = ExternalApp(grant)
for route in ("support", "research"):
    run = app.start_run(route, "How do I renew my access?")
    current = app.get_run(run.run_id)
    print(current.status, current.output)
```

Runs are asynchronous. Poll `get_run` with a bounded timeout until the run
completes, fails, pauses or is cancelled. To reconnect to a conversation,
pass its stable `external_session_id`. For a retry of the same submission,
reuse the original `idempotency_key` and session ID.

## Generated images

Completed developer runs and external app runs expose `generated_images`.
For a text-only result this tuple is empty. Each image includes its MIME type,
dimensions and SHA-256 digest. Call `read()` to decode and verify the bytes.

```python
for image in result.generated_images:
    data = image.read()
    print(image.mime_type, image.width, image.height, len(data))
```

Treat the bytes as private customer content. The SDK masks the encoded data in
model representations and JSON exports. Fetch the authenticated result again
if you need the bytes later.

### Cross-session memory

For a deployed text agent, including one with authorized MCP reads and a knowledge base, start the input with `Remember: ` and a fact of at most 1,024 bytes. Use the same agent on later runs. Supply a stable, opaque `unique_id` from your authenticated backend for **every** request when serving multiple users. Omitting it shares the default memory for that agent and key. Use **Rotate** on the existing key to keep its memory across replacements. Creating an independent key starts a separate scope, even under the same name. The server still checks the current key and resource grants on each request. Keep save requests separate from tool requests. Include MCP argument values in the current message because saved facts cannot supply them. The JSON request field is `uniqueId`.

```python
client.runs.create(
    deployment_id, input="Remember: my preferred color is green", unique_id="user-42"
).wait()
reply = client.runs.create(
    deployment_id, input="What color do I prefer?", unique_id="user-42"
).wait()
```

External apps use the customer identity on the app grant across agents. A server grant on a write-enabled route can submit a consented field in the published schema with
`customer_report={"field": "qa_marker", "value": {"value": "CEDAR-7182", "unit": None}}`
on `start_run`. Later sessions on read-enabled routes can use that profile. A chat message alone does not write a field.

### Automatic customer profiles

Use a trusted backend to collect opt-in for the fields, retention and sharing
described below. Send `enable_persistent` once after opt-in. The choice and
learned fields have no automatic expiry. A new enable request resets the
profile. The legacy `enable` still covers only language, tone, verbosity and
format for 24 hours. Existing decisions are never extended automatically.

For a deployed agent, use an authenticated, stable `unique_id` on every call.
Profiles stay separate by workspace, agent, API key lineage and user.

```python
def turn(text, **options):
    return client.runs.create(
        deployment_id, input=text, unique_id="user-42", **options
    ).wait()


turn("Reply OK.", hot_profile="enable_persistent")
turn("I'm building a dashboard. I use Rust.")
reply = turn("What should I use for my next example?")
# On withdrawal
turn("Reply OK.", hot_profile="forget")
```

For an external app, use a SERVER grant with `runtime:memory`, `runtime:run`
and `runtime:observe`, active customer memory consent and a writable route.
All authorized routes in that app share a customer's profile. Read-only
routes automatically recall preferences and cannot update them. Wait for each run to finish before the next.

```python
run = app.start_run("writer", "Reply OK.", hot_profile="enable_persistent")
# After completion
run = app.start_run("writer", "I am learning SQL.")
# After completion
reply = app.start_run("reader", "Suggest an exercise.")
```

Persistent profiles include the four presentation fields plus role,
technology, project type, learning goal, experience level, example style
and measurement units. Learning uses a limited vocabulary of direct,
first-person English statements. For example, “I work as a teacher”,
“I prefer practical examples” and “I use metric units” are supported.
A new supported statement replaces the previous value for that field.
Ambiguous, temporary or quoted statements are skipped. No past messages,
tool outputs or unrestricted biographical text are mined for preferences.

After persistent opt-in, omit `hot_profile` on ordinary text turns. The server
recalls preferences and learns supported statements on eligible writable routes.
Pass `hot_profile="read"` to recall without learning. Omitting the field never
opts a user in or extends a legacy choice. Each call is an ordinary metered run.
Keep explicit `Remember:` turns separate. External app history excludes explicit
profile commands. Automatic turns stay in authorized same-session history for
the current consent and opt-in. `forget` disables the profile and clears
learned preferences. Explicit memories, app reports, chat history and
usage receipts are separate. A model acknowledgment is not proof that a
field was learned. Verify with a fresh read.

### Runtime MCP credentials

On a deployed agent configured for runtime bearer authentication, pass the
installation ID and the caller's raw token on each chat request. Keep your
Zaby API key separate. The same option works with async and streaming chat.

```python
import os

response = client.chat.create(
    "agent:my-agent",
    "Look up my learner context.",
    mcp_credentials={
        os.environ["MCP_INSTALLATION_ID"]: {"bearer_token": os.environ["MCP_TOKEN"]}
    },
)
```

Use this only for trusted installations. Never include tokens in prompts,
idempotency keys or logs.
