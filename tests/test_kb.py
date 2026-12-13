"""Knowledge base and CLI encoding tests."""
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from um import kb  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def test_unicode_output_on_cp1252_console(tmp_path):
    # `um kb show` must not UnicodeEncodeError when stdout isn't UTF-8
    kb_dir = tmp_path / "kb"
    (kb_dir / "games/x").mkdir(parents=True)
    (kb_dir / "games/x/n.md").write_text("---\ntitle: LÖVE → test\n---\n# LÖVE →\n", encoding="utf-8")
    env = dict(os.environ, PYTHONIOENCODING="cp1252", UM_KB=str(kb_dir),
               PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    r = subprocess.run([sys.executable, "-m", "um", "kb", "show", "n.md"],
                       capture_output=True, encoding="utf-8", env=env)
    assert r.returncode == 0 and "LÖVE →" in r.stdout


def test_cli_prints_text_a_legacy_console_cannot_encode(tmp_path, monkeypatch):
    # a Windows console defaults to cp1252, which has no "≥" or "→"; a note can hold anything
    root = tmp_path / "knowledge" / "games" / "x"
    root.mkdir(parents=True)
    (root / "a.md").write_text("---\nkind: game\ntitle: Boon\ngame: X\n---\n# Boon\n\nThe boon pool ≥ 3 → cached\n",
                               encoding="utf-8")
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)
    from um import cli
    cli.main(["kb", "search", "boon", "--root", str(tmp_path / "knowledge")])
    console.flush()
    assert "The boon pool ≥ 3 → cached" in raw.getvalue().decode("utf-8")


def test_kb_check_fails_without_a_knowledge_root(monkeypatch, capsys):
    # a wheel install outside a clone has no knowledge/; "PASS: 0 notes checked" would turn a CI gate green
    from um import cli
    monkeypatch.setattr(kb, "local_root", lambda: None)
    with pytest.raises(SystemExit) as e:
        cli.main(["kb", "check", "--index"])
    assert e.value.code != 0
    assert "PASS" not in capsys.readouterr().out


def _kb_check(*args) -> int:
    from um import cli
    with pytest.raises(SystemExit) as e:
        cli.main(["kb", "check", *args])
    return e.value.code


def test_kb_check_fails_on_a_root_with_no_notes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(kb, "local_root", lambda: None)
    (tmp_path / "empty").mkdir()
    for root in ("missing", "empty"):
        assert _kb_check("--root", str(tmp_path / root)) == 1, root
        out, err = capsys.readouterr()
        assert "PASS" not in out and "um: " in err, root


def test_kb_check_index_is_not_skipped_when_notes_are_named(tmp_path, monkeypatch, capsys):
    # named notes are still checked without a knowledge folder, but --index can't pass without one, and with one
    # it checks the index
    root = tmp_path / "knowledge"
    note = root / "techniques" / "t.md"
    note.parent.mkdir(parents=True)
    note.write_text("---\nkind: technique\ntitle: t\ntags: [x]\ndate: 2026-10-10\nagents: [a]\n---\n# t\n", encoding="utf-8")
    monkeypatch.setattr(kb, "local_root", lambda: None)
    assert _kb_check(str(note)) == 0 and "PASS: 1 notes checked" in capsys.readouterr().out
    assert _kb_check(str(note), "--index") == 1
    assert "FAIL --index" in capsys.readouterr().out
    assert _kb_check(str(note), "--index", "--root", str(root)) == 1
    assert "INDEX.md is out of date" in capsys.readouterr().out
    (root / "INDEX.md").write_text(kb.build_index(root)[0], **kb.TEXT)
    assert _kb_check(str(note), "--index", "--root", str(root)) == 0
    assert _kb_check("--index", "--root", str(root)) == 0


def test_repo_knowledge_is_valid():
    root = REPO / "knowledge"
    for p, _, _ in kb.notes(root):
        fails, _ = kb.check_note(p, root)
        assert not fails, (p, fails)
    idx, rows = kb.build_index(root)
    assert (root / "INDEX.md").read_text(encoding="utf-8") == idx, "run `um kb index`"
    assert len(rows) >= 7


def test_kb_new_check_search(tmp_path):
    root = tmp_path / "knowledge"
    root.mkdir()
    shutil.copy(REPO / "knowledge" / "TEMPLATE.md", root / "TEMPLATE.md")
    p = kb.new_note(root, "Hades II", "A new boon god", agent="Codex (gpt-6)", route="loader-api")
    fails, _ = kb.check_note(p, root)
    assert any("unfilled template text" in f for f in fails)          # a fresh scaffold must not pass
    good = p.read_text(encoding="utf-8")
    good = good.replace("FILL IN: exact build", "1.0.1 (Steam)").replace("anti_cheat: FILL IN", "anti_cheat: none")
    good = good.replace("> Two to four sentences: what you built", "> Added a boon god via a Lua mod loader")
    good = good.replace("The most valuable section. Numbered; each one symptom → cause → fix.", "")
    good = good.replace("1. **Symptom.** What you saw. **Cause:** what it really was. **Fix:** what worked.",
                        "1. **Boons never offered.** **Cause:** pool cached at load. **Fix:** register before the run starts.")
    p.write_text(good, encoding="utf-8")
    fails, _ = kb.check_note(p, root)
    assert not fails, fails
    res = kb.search(root, ["boon"])
    assert res and res[0]["path"].endswith("a-new-boon-god.md")
    assert kb.search(root, ["boon"], route="native-hook") == []


def test_kb_search_matches_word_starts(tmp_path):
    root = tmp_path / "knowledge" / "games" / "x"
    root.mkdir(parents=True)
    for name, title in [("a.md", "Trust and frustum culling"), ("b.md", "A Rust server plugin"), ("c.md", "Rusty Lake puzzles"),
                        ("d.md", "Patching plugin.esp")]:
        (root / name).write_text(f"---\nkind: game\ntitle: {title}\ngame: X\n---\n# {title}\n", encoding="utf-8")
    found = {r["title"] for r in kb.search(tmp_path / "knowledge", ["rust"])}
    assert found == {"A Rust server plugin", "Rusty Lake puzzles"}
    assert [r["title"] for r in kb.search(tmp_path / "knowledge", [".esp"])] == ["Patching plugin.esp"]   # punctuation-led terms match anywhere


def test_kb_check_warns_on_links_to_missing_notes(tmp_path):
    root = tmp_path / "knowledge"
    (root / "techniques").mkdir(parents=True)
    (root / "games" / "x").mkdir(parents=True)
    (root / "games" / "x" / "real.md").write_text("---\nkind: game\ntitle: Real\ngame: X\n---\n# Real\n", encoding="utf-8")
    note = root / "techniques" / "t.md"
    head = "---\nkind: technique\ntitle: t\ntags: [x]\ndate: 2026-10-10\nagents: [a]\n---\n# t\n"
    note.write_text(head + "See [real](../games/x/real.md), [its setup](../games/x/real.md#setup), "
                    "[a doc](https://example.com/docs/gone.md), `games/x/real.md` and `knowledge/games/x/real.md`.\n",
                    encoding="utf-8")
    _, warns = kb.check_note(note, root)
    assert not [w for w in warns if "does not exist" in w]
    note.write_text(head + "See [gone](../games/x/gone.md), [gone too](../games/x/gone.md#setup), "
                    "[root-relative](games/x/real.md) and `techniques/missing.md`.\n", encoding="utf-8")
    _, warns = kb.check_note(note, root)
    assert sum("does not exist" in w for w in warns) == 4
    # a note linking to the note next to it
    sib = root / "games" / "x" / "sib.md"
    sib.write_text(head + "Next to [real](real.md) and [gone](./gone.md).\n", encoding="utf-8")
    _, warns = kb.check_note(sib, root)
    assert [w for w in warns if "does not exist" in w] == [
        "link to a note that does not exist: ./gone.md (links are relative to this note's folder; "
        "if the file lives in another repo, link to it on GitHub instead)"]


def test_kb_check_counts_numbered_gotchas_written_as_subheadings(tmp_path):
    note = tmp_path / "n.md"
    head = ("---\nkind: game\ntitle: t\ngame: X\nengine: unity-mono\nroute: managed-patch\nstatus: working\n"
            "date: 2026-10-21\nagents: [a]\n---\n# t\n")
    note.write_text(head + "\n## Gotchas\n\n1. **Symptom.** **Cause:** **Fix:**\n", encoding="utf-8")
    _, warns = kb.check_note(note)
    assert not [w for w in warns if "Gotchas" in w]
    # a numbered subheading is a numbered item too
    note.write_text(head + "\n## Gotchas\n\n### 1. Symptom\n\nCause and fix.\n", encoding="utf-8")
    _, warns = kb.check_note(note)
    assert not [w for w in warns if "Gotchas" in w]
    # an unnumbered list still warns
    note.write_text(head + "\n## Gotchas\n\n- Symptom, cause, fix.\n", encoding="utf-8")
    _, warns = kb.check_note(note)
    assert [w for w in warns if "Gotchas" in w] == ["Gotchas section has no numbered items"]


def test_kb_check_rejects_secrets_and_dumps(tmp_path):
    note = tmp_path / "n.md"
    code = "\n".join(f"int x{i} = {i};" for i in range(160))
    note.write_text("---\nkind: technique\ntitle: t\ntags: [x]\ndate: 2026-09-30\nagents: [a]\n---\n# t\n"
                    f"```c\n{code}\n```\n" + "sk-" + "ant-abcdefghijklmnopqrstuvwxyz0123\n")
    fails, _ = kb.check_note(note)
    assert any("code block" in f for f in fails) and any("Anthropic key" in f for f in fails)


def test_kb_without_pyyaml_says_what_to_install(tmp_path, monkeypatch, capsys):
    # run from a clone without `pip install -e .`: a hint, not a ModuleNotFoundError traceback
    note = tmp_path / "n.md"
    note.write_text("---\ntitle: t\n---\n# t\n", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "yaml", None)
    with pytest.raises(SystemExit):
        kb.parse(note)
    assert "pip install pyyaml" in capsys.readouterr().err


def test_kb_impossible_date_is_reported_not_raised(tmp_path):
    # YAML turns an unquoted YYYY-MM-DD into a date; a day that doesn't exist raises ValueError, not YAMLError
    root = tmp_path / "knowledge"
    (root / "techniques").mkdir(parents=True)
    note = root / "techniques" / "t.md"
    note.write_text("---\nkind: technique\ntitle: t\ntags: [x]\ndate: 2026-09-31\nagents: [a]\n---\n# t\n", encoding="utf-8")
    fails, _ = kb.check_note(note, root)
    assert any("front matter is not valid YAML" in f for f in fails), fails   # the date error's wording varies by Python
    kb.search(root, ["t"])                                             # one bad note must not break search or index
    kb.build_index(root)


def test_kb_check_rejects_unquoted_list_items(tmp_path):
    # YAML reads `[Cataclysm: Dark Days Ahead]` as a dict and `2004` as an int, and splits `Python (a, b)` on the comma;
    # the dict reached the index as "{'Cataclysm': ...}" and `kb search --game` crashed on .lower()
    root = tmp_path / "knowledge"
    (root / "games" / "x").mkdir(parents=True)
    note = root / "games" / "x" / "n.md"
    front = "kind: game\ntitle: t\ngame: Project Zomboid\ngames_also: [Cataclysm: Dark Days Ahead]\ntools: [Python 3.12 (a, b), grep]\ntags: [rts, 2004]\n"
    note.write_text(f"---\n{front}---\n# t\n", encoding="utf-8")
    fails, _ = kb.check_note(note, root)
    for key in ("games_also", "tools", "tags"):
        assert any(f.startswith(key) and "quote" in f for f in fails), (key, fails)
    assert [r["path"] for r in kb.search(root, [], game="cataclysm")] == ["games/x/n.md"]
    assert kb.search(root, ["python"], game="zomboid")
    kb.build_index(root)
    for bare in ("Cataclysm: Dark Days Ahead", "Python 3.12 (a, b)", "2004"):
        front = front.replace(bare, f'"{bare}"')
    note.write_text(f"---\n{front}---\n# t\n", encoding="utf-8")
    fails, _ = kb.check_note(note, root)
    assert not [f for f in fails if f.startswith(("games_also", "tools", "tags"))], fails


@pytest.mark.parametrize("url", ["https://github.com/alice/universal-modder.git", "https://github.com/alice/universal-modder",
                                 "git@github.com:alice/universal-modder.git", "ssh://git@github.com/alice/universal-modder.git"])
def test_pr_head_from_fork(url):
    # gh looks a bare --head branch up in the base repo; a PR from a fork needs "<owner>:<branch>"
    assert kb.pr_head("kb/a-b", url) == "alice:kb/a-b"


def test_pr_head_same_repo():
    assert kb.pr_head("kb/a-b", None) == "kb/a-b"
