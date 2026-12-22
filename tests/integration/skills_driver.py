"""Create and publish a skill using the installed Python SDK."""

import json
from uuid import uuid4

from zaby_sdk import SkillConfig, SkillFileInput, Zaby

with Zaby() as client:
    config = SkillConfig(
        name="SDK qualification procedure",
        slug=f"procedure-{uuid4().hex}",
        description="Qualification response policy",
    )
    key = str(uuid4())
    skill = client.skills.create(config, idempotency_key=key)
    assert client.skills.create(config, idempotency_key=key).id == skill.id
    draft = client.skills.draft(skill.id, expected_revision=skill.revision)
    assert draft.draft_version_id is not None
    version = draft.draft_version_id
    edited = client.skills.save_file(
        skill.id,
        version,
        SkillFileInput(
            path="SKILL.md",
            kind="SKILL_MD",
            content_text="---\nname: SDK qualification procedure\ndescription: Return the qualification code\n---\nWhen asked for the qualification code, return exactly ZABY_SDK_SKILL_OK.",
        ),
        expected_revision=draft.revision,
    )
    validation = client.skills.validate(
        skill.id, version, expected_revision=edited.revision
    )
    assert validation.valid, validation
    published = client.skills.publish(
        skill.id, version, validation, expected_revision=edited.revision
    )
    assert published.published_version_id == version
    before = client.skills.files(skill.id, version_id=version)
    next_draft = client.skills.draft(
        skill.id, expected_revision=published.revision, source_version_id=version
    )
    assert next_draft.draft_version_id is not None
    client.skills.save_file(
        skill.id,
        next_draft.draft_version_id,
        SkillFileInput(
            path="SKILL.md",
            kind="SKILL_MD",
            content_text="---\nname: SDK qualification procedure\ndescription: Unpublished draft\n---\nReturn UNPUBLISHED_MARKER.",
        ),
        expected_revision=next_draft.revision,
    )
    assert client.skills.files(skill.id, version_id=version) == before
    assert client.skills.version(skill.id, version).status == "PUBLISHED"
    assert {entry.status for entry in client.skills.versions(skill.id).items} == {
        "DRAFT",
        "PUBLISHED",
    }
    assert any(item.id == skill.id for item in client.skills.list().items)
    print(json.dumps({"skill_id": str(skill.id), "version_id": str(version)}))
