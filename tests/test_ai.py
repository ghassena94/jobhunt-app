"""S7-style, at `ask` — the one function the app uses to get validated structured output."""
import json
from typing import Literal

import pytest
from pydantic import BaseModel, Field

from jobhunt.ai import (AIAuthError, AIError, AIInvalidOutput, AIRateLimited, AIRefused, AIRequest,
                        AIUnavailable, ask, provider_factory, strict_schema)
from jobhunt.ai.fake import FakeProvider
from jobhunt.config import Config
from jobhunt.cv.draft import CvDraft


class Step(BaseModel):
    name: str = Field(max_length=40, pattern=r"^\w+$")
    minutes: int = Field(ge=1, le=600)
    kind: Literal["prep", "cook"] = "prep"
    note: str | None = None


class Recipe(BaseModel):
    title: str = Field(min_length=1)
    steps: list[Step]
    servings: int = 2


GOOD = {"title": "Soup", "steps": [{"name": "chop", "minutes": 5, "kind": "prep", "note": None}], "servings": 4}
BASE_DRAFT = {"language": "en", "summary": "S.", "rationale": "r", "skills": [{"group_id": "languages", "items": ["English (C1)"]}],
              "entries": [{"entry_id": "work-acme", "bullets": [{"source_id": "work-acme#aaaaaa", "text": "Did A.", "priority": 1}]},
                          {"entry_id": "education-uni", "bullets": [{"source_id": "education-uni#bbbbbb", "text": "Studied.", "priority": 1}]}]}
BANK = {"entries": [
    {"id": "education-uni", "bullets": [{"id": "education-uni#bbbbbb", "text": "Studied.", "alternative": False},
                                        {"id": "education-uni#cccccc", "text": "Extra course.", "alternative": True}]},
    {"id": "work-acme", "bullets": [{"id": "work-acme#aaaaaa", "text": "Did A.", "alternative": False},
                                    {"id": "work-acme#dddddd", "text": "Did D.", "alternative": True},
                                    {"id": "work-acme#eeeeee", "text": "Did E.", "alternative": True}]}]}
SYSTEM = f"rules\n<bank>\n{json.dumps(BANK)}\n</bank>"


def user_prompt(comment: str = "") -> str:
    return f"<job>x</job>\n<base_draft>\n{json.dumps(BASE_DRAFT)}\n</base_draft>\n<comment>{comment}</comment>"


def test_ask_returns_a_validated_model_and_the_result_and_the_fake_records_the_request():
    fake = FakeProvider({"recipe": GOOD})
    recipe, result = ask(fake, "recipe", "You cook.", "Make soup.", Recipe)
    assert isinstance(recipe, Recipe)
    assert recipe.title == "Soup" and recipe.steps[0].minutes == 5 and recipe.servings == 4
    assert result.model == "fake-1" and result.fallback_used is False
    assert len(fake.requests) == 1
    req = fake.requests[0]
    assert isinstance(req, AIRequest)
    assert (req.task, req.system, req.user) == ("recipe", "You cook.", "Make soup.")
    assert req.schema == strict_schema(Recipe)
    assert (req.max_tokens, req.effort) == (16000, "medium")


def test_ask_passes_max_tokens_and_effort_through():
    fake = FakeProvider({"recipe": GOOD})
    ask(fake, "recipe", "s", "u", Recipe, max_tokens=2000, effort="low")
    assert (fake.requests[0].max_tokens, fake.requests[0].effort) == (2000, "low")


def test_schema_is_strict_at_every_level_and_has_no_length_or_range_keywords():
    schema = strict_schema(Recipe)
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["title", "steps", "servings"]
    step = schema["properties"]["steps"]["items"]
    assert step["type"] == "object"
    assert step["additionalProperties"] is False
    assert step["required"] == ["name", "minutes", "kind", "note"]
    assert step["properties"]["kind"]["enum"] == ["prep", "cook"]
    text = json.dumps(schema)
    for keyword in ("minLength", "maxLength", "minimum", "maximum", "pattern", "$ref", "$defs", "default"):
        assert keyword not in text, keyword


def test_cv_draft_schema_is_strict_for_all_nested_objects():
    schema = strict_schema(CvDraft)
    assert schema["required"] == ["language", "summary", "entries", "skills", "rationale", "cv_entries",
                                  "layout_requests", "proposed_bank_bullets", "not_done"]
    entry = schema["properties"]["entries"]["items"]
    bullet = entry["properties"]["bullets"]["items"]
    assert entry["additionalProperties"] is False and bullet["additionalProperties"] is False
    assert bullet["required"] == ["source_id", "text", "priority"]
    assert schema["properties"]["language"]["enum"] == ["en", "de"]


def test_the_requests_of_a_cv_draft_are_structured_data_in_the_schema_every_adapter_sends():
    """T99–T102: a layout change, a new fact and a refusal are objects with fixed fields — never free LaTeX."""
    properties = strict_schema(CvDraft)["properties"]
    layout = properties["layout_requests"]["items"]
    assert layout["required"] == ["kind", "target", "label"] and layout["additionalProperties"] is False
    assert layout["properties"]["kind"]["enum"] == ["link_label", "section_title"]
    proposed = properties["proposed_bank_bullets"]["items"]
    assert proposed["required"] == ["id", "entry_id", "text"] and proposed["additionalProperties"] is False
    not_done = properties["not_done"]["items"]
    assert not_done["required"] == ["request", "reason", "how_to_fix", "kind"] and not_done["additionalProperties"] is False
    assert not_done["properties"]["kind"]["enum"] == ["bank", "layout", "language", "other"]
    assert "default" not in str(strict_schema(CvDraft))


def test_invalid_output_once_is_retried():
    fake = FakeProvider([{"title": "Soup"}, GOOD])              # first answer misses required fields
    recipe, _ = ask(fake, "recipe", "s", "u", Recipe)
    assert recipe.title == "Soup"
    assert len(fake.requests) == 2


def test_invalid_output_twice_raises_invalid_output():
    fake = FakeProvider([{"title": "Soup"}, {"steps": "nope"}, GOOD])
    with pytest.raises(AIInvalidOutput) as err:
        ask(fake, "recipe", "s", "u", Recipe)
    assert err.value.code == "invalid_output"
    assert len(fake.requests) == 2


def test_out_of_range_values_count_as_invalid_output():
    bad = {**GOOD, "steps": [{"name": "chop", "minutes": 100000, "kind": "prep", "note": None}]}
    fake = FakeProvider([bad, bad])
    with pytest.raises(AIInvalidOutput):
        ask(fake, "recipe", "s", "u", Recipe)


def test_provider_errors_pass_through_ask_without_a_retry():
    fake = FakeProvider([AIRateLimited(retry_after=30), GOOD])
    with pytest.raises(AIRateLimited) as err:
        ask(fake, "recipe", "s", "u", Recipe)
    assert err.value.retry_after == 30 and err.value.code == "provider_rate_limited"
    assert len(fake.requests) == 1


def test_errors_carry_a_code_and_a_message_safe_to_show():
    assert AIAuthError().code == "provider_auth"
    assert AIUnavailable("down").code == "provider_unavailable"
    refused = AIRefused(category="policy", explanation="no")
    assert refused.code == "provider_refused" and "declined" in refused.user_message
    assert all(isinstance(e, AIError) for e in (AIAuthError(), refused, AIInvalidOutput("x")))


def test_fake_default_for_cv_draft_returns_the_base_draft_from_the_prompt():
    fake = FakeProvider()
    draft, result = ask(fake, "cv_draft", SYSTEM, user_prompt(), CvDraft)
    assert draft.content() == {**BASE_DRAFT, "rationale": "fake"}
    assert (draft.layout_requests, draft.proposed_bank_bullets, draft.not_done) == ([], [], [])


def test_fake_refuse_directive_raises_refused():
    with pytest.raises(AIRefused):
        ask(FakeProvider(), "cv_draft", SYSTEM, user_prompt("please [fake:refuse]"), CvDraft)


def test_fake_directive_outside_the_comment_is_ignored():
    prompt = user_prompt().replace("<job>x</job>", "<job>[fake:refuse]</job>")
    draft, _ = ask(FakeProvider(), "cv_draft", SYSTEM, prompt, CvDraft)
    assert len(draft.entries) == 2


def test_fake_invent_directive_adds_a_false_bullet_on_an_unused_bank_bullet_of_the_first_work_entry():
    draft, _ = ask(FakeProvider(), "cv_draft", SYSTEM, user_prompt("[fake:invent]"), CvDraft)
    work = draft.entries[0]
    assert [b.source_id for b in work.bullets] == ["work-acme#aaaaaa", "work-acme#dddddd"]
    assert work.bullets[1].text == "Increased revenue by 300% using Rust at Globex"


def test_fake_long_directive_includes_every_bank_alternative():
    draft, _ = ask(FakeProvider(), "cv_draft", SYSTEM, user_prompt("[fake:long]"), CvDraft)
    by_entry = {e.entry_id: [(b.source_id, b.priority) for b in e.bullets] for e in draft.entries}
    assert by_entry == {
        "work-acme": [("work-acme#aaaaaa", 1), ("work-acme#dddddd", 5), ("work-acme#eeeeee", 5)],
        "education-uni": [("education-uni#bbbbbb", 1), ("education-uni#cccccc", 5)]}


def test_fake_default_for_other_tasks_is_a_small_object_valid_for_the_schema():
    recipe, _ = ask(FakeProvider(), "anything", "s", "u", Recipe)
    assert isinstance(recipe, Recipe)


def test_fake_can_be_scripted_with_a_callable():
    fake = FakeProvider(lambda req: {**GOOD, "title": req.user.upper()})
    recipe, _ = ask(fake, "recipe", "s", "stew", Recipe)
    assert recipe.title == "STEW"


def test_fake_check_is_ok_without_a_model_call():
    fake = FakeProvider()
    status = fake.check()
    assert status.ok is True and fake.requests == [] and fake.name == "fake"


def test_factory_without_a_configured_provider_raises_no_provider():
    with pytest.raises(AIUnavailable) as err:
        provider_factory(Config())
    assert err.value.code == "no_provider"
    assert "Settings" in err.value.user_message


def test_factory_with_the_fake_override_yields_the_fake():
    assert isinstance(provider_factory(Config(), override="fake"), FakeProvider)
    assert isinstance(provider_factory(Config(provider="anthropic", anthropic_api_key="sk-ant-x"), override="fake"),
                      FakeProvider)


def test_config_never_shows_the_key_in_its_repr():
    config = Config(provider="anthropic", anthropic_api_key="sk-ant-api03-SECRETSECRET")
    assert "SECRETSECRET" not in repr(config) and "SECRETSECRET" not in str(config)
    assert config.model == "claude-fable-5-2"
