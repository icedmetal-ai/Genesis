import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from observatory.dispatch import publish as pub
from observatory.dispatch.config import load_config
from observatory.dispatch.drafter import DraftError, build_request, draft_event
from observatory.dispatch.lint import lint_bodies, lint_rendered, weighted_length
from observatory.dispatch.queue import link_for, load, operator_draft, render, save, seen_items
from observatory.dispatch.sources import SourceError, note_event, parse_bias_rows, parse_decisions, scan_events

DECISIONS = """# Decision Log

## D1 — First thing
**Date:** 2026-11-24 · **Status:** accepted

We decided the first thing.

## D2 — Second thing
**Date:** 2026-11-24 · **Status:** accepted

We decided the second thing.

---

## Open decisions

- Something open.
"""

BIAS = """| ID | Choice |
|---|---|
| B1 | Pretrained model | x |
| B2 | Glyphs | y |
"""


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "test")
    (tmp_path / "research").mkdir()
    (tmp_path / "research/decisions.md").write_text(DECISIONS)
    (tmp_path / "research/bias-register.md").write_text(BIAS)
    (tmp_path / "posts").mkdir()
    (tmp_path / "posts/STYLE.md").write_text("Be plain.")
    (tmp_path / "posts/config.json").write_text(json.dumps({
        "repo_url": "https://github.com/example/genesis", "x_handle": "genesis_test",
        "model": "claude-opus-5-5", "effort": "medium", "max_thread_posts": 4,
    }))
    (tmp_path / "README.md").write_text("# Genesis\nA test project.")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def fake_client(payload=None, stop_reason="end_turn"):
    text = json.dumps(payload) if payload is not None else None
    content = [SimpleNamespace(type="text", text=text)] if text else []
    response = SimpleNamespace(
        stop_reason=stop_reason, stop_details=None, content=content,
        model="claude-opus-5-5", _request_id="req_test",
    )
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return response

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    client.calls = calls
    return client


class FakePoster:
    def __init__(self, fail_at=None):
        self.posts, self.fail_at, self.n = [], fail_at, 100

    def create_post(self, text, reply_to=None):
        if self.fail_at is not None and len(self.posts) == self.fail_at:
            raise RuntimeError("network down")
        self.n += 1
        self.posts.append((text, reply_to))
        return str(self.n)


# --- sources ---------------------------------------------------------------

def test_parse_decisions_stops_before_open_decisions():
    parsed = parse_decisions(DECISIONS)
    assert [d[0] for d in parsed] == ["D1", "D2"]
    assert "Open decisions" not in parsed[1][2]
    assert "Something open" not in parsed[1][2]


def test_parse_bias_rows():
    assert [b for b, _ in parse_bias_rows(BIAS)] == ["B1", "B2"]


def test_scan_ignores_uncommitted_edits(repo):
    (repo / "research/decisions.md").write_text(DECISIONS + "\n## D3 — Uncommitted\nNot yet.\n")
    ids = [e.id for e in scan_events(repo, set())]
    assert "decision:D3" not in ids
    assert ids == ["decision:D1", "decision:D2", "bias:B1..B2"]


def test_scan_skips_seen_and_groups_new_bias(repo):
    events = scan_events(repo, {"D1", "B1"})
    assert [e.id for e in events] == ["decision:D2", "bias:B2"]
    assert events[0].source_sha and events[0].source_path == "research/decisions.md"


def test_milestone_tags_become_events(repo):
    git(repo, "tag", "-a", "m1-inference", "-m", "M1 complete")
    ids = [e.id for e in scan_events(repo, set())]
    assert "milestone:m1-inference" in ids


# --- drafting --------------------------------------------------------------

def test_request_uses_structured_output_and_fallback(repo):
    cfg = load_config(repo)
    req = build_request(scan_events(repo, set())[0], cfg)
    assert req["model"] == "claude-opus-5-5"
    assert req["output_config"]["format"]["type"] == "json_schema"
    assert req["fallbacks"] == "default"
    assert "Be plain." in req["system"]
    assert "We decided the first thing." in req["messages"][0]["content"]


def test_draft_event_builds_draft(repo):
    cfg = load_config(repo)
    event = scan_events(repo, set())[0]
    client = fake_client({"skip": False, "skip_reason": "", "label": "decision",
                          "posts": ["We decided the first thing, and here's why."]})
    draft = draft_event(event, cfg, client=client)
    assert draft.status == "draft" and draft.label == "decision"
    assert draft.covers == ["D1"] and draft.request_id == "req_test"


def test_skipped_draft(repo):
    cfg = load_config(repo)
    client = fake_client({"skip": True, "skip_reason": "Not post-worthy.", "label": "decision", "posts": []})
    draft = draft_event(scan_events(repo, set())[0], cfg, client=client)
    assert draft.status == "skipped" and draft.posts == []


def test_refusal_raises(repo):
    cfg = load_config(repo)
    with pytest.raises(DraftError, match="declined"):
        draft_event(scan_events(repo, set())[0], cfg, client=fake_client(stop_reason="refusal"))


def test_bad_json_raises(repo):
    cfg = load_config(repo)
    client = fake_client({"skip": False})  # missing fields
    with pytest.raises(DraftError, match="Unparseable"):
        draft_event(scan_events(repo, set())[0], cfg, client=client)


def test_drafted_events_are_not_rescanned(repo):
    cfg = load_config(repo)
    client = fake_client({"skip": False, "skip_reason": "", "label": "decision", "posts": ["A post."]})
    save(draft_event(scan_events(repo, set())[0], cfg, client=client), cfg)
    assert "D1" in seen_items(cfg)
    assert [e.id for e in scan_events(repo, seen_items(cfg))] == ["decision:D2", "bias:B1..B2"]


# --- lint ------------------------------------------------------------------

def test_weighted_length_counts_urls_as_23():
    assert weighted_length("abc https://example.com/a/very/long/path/that/is/long") == 4 + 23


def test_weighted_length_counts_cjk_double():
    assert weighted_length("日本") == 4


def test_lint_bodies_rejects_urls_and_long_threads():
    r = lint_bodies(["see https://x.com", "b", "c", "d", "e"], max_posts=4)
    assert any("URL" in e for e in r.errors) and any("max is 4" in e for e in r.errors)


def test_lint_rendered_errors_and_flags():
    r = lint_rendered(["[decision] A breakthrough for Chase #AI", "It wants to live."], has_link=True)
    joined = " ".join(r.errors)
    assert "hype" in joined and "inhabitant name" in joined and "hashtag" in joined
    assert any("mind language" in f for f in r.flags)


def test_lint_rendered_requires_link_and_length():
    r = lint_rendered(["x" * 281], has_link=False)
    assert any("no link" in e for e in r.errors) and any("281" in e for e in r.errors)


# --- approval and publishing -------------------------------------------------

def make_draft(repo, posts):
    cfg = load_config(repo)
    client = fake_client({"skip": False, "skip_reason": "", "label": "decision", "posts": posts})
    draft = draft_event(scan_events(repo, set())[0], cfg, client=client)
    save(draft, cfg)
    return cfg, draft


def test_render_adds_label_and_link(repo):
    cfg, draft = make_draft(repo, ["First.", "Second."])
    texts = render(draft, cfg)
    assert texts[0] == "[decision] First."
    assert texts[1].startswith("Second.\n\nhttps://github.com/example/genesis/blob/")
    assert texts[1].endswith("/research/decisions.md")


def test_note_links_to_readme_at_head(repo):
    cfg = load_config(repo)
    client = fake_client({"skip": False, "skip_reason": "", "label": "method", "posts": ["Hello."]})
    draft = draft_event(note_event(repo, "n1", "Introduce the project."), cfg, client=client)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    assert render(draft, cfg)[-1].endswith(f"https://github.com/example/genesis/blob/{head}/README.md")


def test_event_without_document_links_to_tree_not_diff(repo):
    cfg = load_config(repo)
    git(repo, "tag", "-a", "m1-inference", "-m", "M1 complete")
    event = next(e for e in scan_events(repo, set()) if e.kind == "milestone")
    client = fake_client({"skip": False, "skip_reason": "", "label": "build", "posts": ["M1 done."]})
    link = render(draft_event(event, cfg, client=client), cfg)[-1].split("\n\n")[-1]
    assert "/tree/" in link and "/commit/" not in link


def test_note_with_path_links_to_that_code(repo):
    cfg = load_config(repo)
    (repo / "substrate").mkdir()
    (repo / "substrate/engine.py").write_text("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "engine")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    d = note_event(repo, "n2", "Built the engine.", path="substrate/")
    f = note_event(repo, "n3", "Built the engine.", path="substrate/engine.py")
    draft_d = operator_draft(d, cfg, "build", "x")
    draft_f = operator_draft(f, cfg, "build", "x")
    assert link_for(draft_d, cfg) == f"https://github.com/example/genesis/tree/{head}/substrate"
    assert link_for(draft_f, cfg) == f"https://github.com/example/genesis/blob/{head}/substrate/engine.py"


def test_note_path_must_be_committed(repo):
    (repo / "uncommitted").mkdir()
    (repo / "uncommitted/a.py").write_text("")
    with pytest.raises(SourceError):
        note_event(repo, "n4", "x", path="uncommitted/")


def test_verbatim_note_is_exact_and_operator_marked(repo):
    cfg = load_config(repo)
    draft = operator_draft(note_event(repo, "n5", "hello, world"), cfg, "build", "hello, world")
    assert draft.model == "operator" and draft.status == "draft"
    texts = render(draft, cfg)
    assert texts[0].startswith("[build] hello, world\n\nhttps://github.com/example/genesis/blob/")
    assert pub.check(draft, cfg).ok


def test_publish_requires_approval(repo, monkeypatch):
    monkeypatch.setattr(pub, "commit_is_pushed", lambda root, sha: True)
    cfg, draft = make_draft(repo, ["One."])
    with pytest.raises(pub.PublishError, match="approve it first"):
        pub.publish(draft, cfg, FakePoster())


def test_edit_after_approval_blocks_publish(repo, monkeypatch):
    monkeypatch.setattr(pub, "commit_is_pushed", lambda root, sha: True)
    cfg, draft = make_draft(repo, ["One."])
    pub.approve(draft, cfg)
    draft = load(draft.id, cfg)
    draft.posts = ["One, edited."]
    save(draft, cfg)
    with pytest.raises(pub.PublishError, match="changed after approval"):
        pub.publish(load(draft.id, cfg), cfg, FakePoster())


def test_unpushed_commit_blocks_publish(repo, monkeypatch):
    monkeypatch.setattr(pub, "commit_is_pushed", lambda root, sha: False)
    cfg, draft = make_draft(repo, ["One."])
    pub.approve(draft, cfg)
    with pytest.raises(pub.PublishError, match="push before posting"):
        pub.publish(draft, cfg, FakePoster())


def test_lint_errors_block_approval(repo):
    cfg, draft = make_draft(repo, ["A breakthrough."])
    with pytest.raises(pub.PublishError, match="Cannot approve"):
        pub.approve(draft, cfg)


def test_publish_thread_and_archive(repo, monkeypatch):
    monkeypatch.setattr(pub, "commit_is_pushed", lambda root, sha: True)
    cfg, draft = make_draft(repo, ["One.", "Two."])
    pub.approve(draft, cfg)
    poster = FakePoster()
    pub.publish(draft, cfg, poster)
    assert [r for _, r in poster.posts] == [None, "101"]  # second post replies to the first
    saved = load(draft.id, cfg)
    assert saved.status == "published"
    assert saved.published[1].url == "https://x.com/genesis_test/status/102"
    assert (cfg.published_dir / f"{draft.id}.md").read_text().count("Posted ") == 2


def test_failed_thread_resumes_without_double_posting(repo, monkeypatch):
    monkeypatch.setattr(pub, "commit_is_pushed", lambda root, sha: True)
    cfg, draft = make_draft(repo, ["One.", "Two.", "Three."])
    pub.approve(draft, cfg)
    with pytest.raises(RuntimeError):
        pub.publish(draft, cfg, FakePoster(fail_at=1))
    partial = load(draft.id, cfg)
    assert partial.status == "partial" and len(partial.published) == 1
    poster = FakePoster()
    pub.publish(partial, cfg, poster)
    assert len(poster.posts) == 2 and poster.posts[0][1] == partial.published[0].tweet_id
    assert load(draft.id, cfg).status == "published"


# --- one-command publish -------------------------------------------------------

def _cli_publish(repo, monkeypatch, draft_id, answers):
    from observatory.dispatch import cli, xclient

    cfg = load_config(repo)
    poster = FakePoster()
    asked = []
    monkeypatch.setattr(pub, "commit_is_pushed", lambda root, sha: True)
    monkeypatch.setattr(xclient, "XClient", lambda cfg: poster)
    monkeypatch.setattr(cli, "_confirm", lambda prompt, expected: asked.append(prompt) or answers.pop(0) == expected)
    code = cli.cmd_publish(SimpleNamespace(draft_id=draft_id), cfg)
    return code, poster, asked, load(draft_id, cfg)


def test_publish_on_a_draft_asks_to_approve_then_to_post(repo, monkeypatch):
    _, draft = make_draft(repo, ["One."])
    code, poster, asked, saved = _cli_publish(repo, monkeypatch, draft.id, ["y", "post"])
    assert code == 0 and len(poster.posts) == 1 and saved.status == "published"
    assert "Approve" in asked[0] and "post" in asked[1]


def test_declining_approval_posts_nothing(repo, monkeypatch):
    _, draft = make_draft(repo, ["One."])
    code, poster, asked, saved = _cli_publish(repo, monkeypatch, draft.id, ["n"])
    assert code == 1 and poster.posts == [] and saved.status == "draft" and len(asked) == 1


def test_approved_but_not_posted_stays_approved(repo, monkeypatch):
    _, draft = make_draft(repo, ["One."])
    code, poster, _, saved = _cli_publish(repo, monkeypatch, draft.id, ["y", "no"])
    assert code == 1 and poster.posts == [] and saved.status == "approved"


def test_already_approved_draft_asks_only_to_post(repo, monkeypatch):
    cfg, draft = make_draft(repo, ["One."])
    pub.approve(draft, cfg)
    code, poster, asked, _ = _cli_publish(repo, monkeypatch, draft.id, ["post"])
    assert code == 0 and len(asked) == 1 and len(poster.posts) == 1
