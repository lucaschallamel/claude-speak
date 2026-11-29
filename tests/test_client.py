"""Tests for the stdlib-only client, scripts/claude_speak.py.

Run: python3 -m unittest discover tests
"""

import argparse
import contextlib
import http.server
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))

import claude_speak as cs  # noqa: E402

# Settings come from the environment too; keep the developer's own out of the tests.
CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_PLUGIN_OPTION_")}
# Nothing listens on port 1, so a request sent through this proxy is refused at once.
DEAD_PROXY = "http://127.0.0.1:1"


class TempDataTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


def lines(text: str) -> list[str]:
    """Spoken lines without edge spaces, which TTS ignores."""
    return [line.strip() for line in text.splitlines()]


class SpeakableTest(unittest.TestCase):
    def test_code_block_is_replaced(self):
        self.assertEqual(lines(cs.speakable("Run this:\n```py\nprint(1)\n```\nDone.")),
                         ["Run this:", "(code block)", "Done."])

    def test_unclosed_code_block_is_replaced(self):
        self.assertEqual(lines(cs.speakable("Here:\n```\nx = 1")), ["Here:", "(code block)"])

    def test_inline_code_keeps_identifier(self):
        self.assertEqual(cs.speakable("Call `load_settings` now."), "Call load_settings now.")

    def test_links_and_urls(self):
        self.assertEqual(cs.speakable("See [the docs](https://x.io) or https://y.io/z."),
                         "See the docs or a link")

    def test_heading_list_quote_emphasis(self):
        self.assertEqual(cs.speakable("## Result\n- **fixed** it\n> quoted"),
                         "Result.\nfixed it\nquoted")

    def test_arrows_and_dashes(self):
        self.assertEqual(cs.speakable("a → b — c"), "a to b, c")

    def test_table_rows_become_sentences(self):
        self.assertEqual(cs.speakable("| a | b |\n|---|---|\n| 1 | 2 |"), "a, b.\n1, 2.")

    def test_long_text_is_cut_at_a_sentence(self):
        text = cs.speakable("Short sentence. " * 400)
        self.assertLessEqual(len(text), cs.MAX_SPOKEN_CHARS + len(" That's the gist."))
        self.assertTrue(text.endswith(". That's the gist."))


class CueTest(unittest.TestCase):
    def test_leading_cue_is_parsed(self):
        m = cs.CUE.match("[happy thumbup] I fixed it.")
        self.assertEqual(m.groups(), ("happy", "thumbup"))
        self.assertEqual("[happy thumbup] I fixed it."[m.end():], "I fixed it.")

    def test_cue_must_lead(self):
        self.assertIsNone(cs.CUE.match("I fixed it [happy thumbup]."))

    def test_unknown_cue_values_are_not_sent(self):
        with mock.patch.dict(os.environ, {"CLAUDE_SPEAK_AVATAR_URL": "http://127.0.0.1:9"}), \
                mock.patch.object(cs.urllib.request.OpenerDirector, "open") as opener:
            cs.send_cue("ecstatic", "backflip")
        opener.assert_not_called()

    def test_no_avatar_url_sends_nothing(self):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_SPEAK_AVATAR_URL"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(cs.urllib.request.OpenerDirector, "open") as opener:
            cs.send_cue("happy", "thumbup")
        opener.assert_not_called()

    def avatar(self):
        """A real avatar /cue endpoint on 127.0.0.1; returns (url, posts received)."""
        got = []

        class Avatar(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Avatar)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", got

    def test_cue_bypasses_a_proxy(self):
        url, got = self.avatar()
        env = {k: v for k, v in os.environ.items() if k.lower() != "no_proxy"}
        env.update({"CLAUDE_SPEAK_AVATAR_URL": url,
                    "http_proxy": DEAD_PROXY, "HTTP_PROXY": DEAD_PROXY})
        with mock.patch.dict(os.environ, env, clear=True):
            cs.send_cue("happy", "thumbup")
        self.assertEqual(got, [("/cue", {"mood": "happy", "gesture": "thumbup"})])


class OwnReplyTest(unittest.TestCase):
    def test_status_lines_are_own_replies(self):
        for text in ("🔊 Speaking.", "  claude-speak: saved.", "No change."):
            self.assertTrue(cs.is_own_reply(text), text)

    def test_normal_reply_is_not(self):
        self.assertFalse(cs.is_own_reply("I fixed the test."))


class TranscriptTest(unittest.TestCase):
    def test_last_response_joins_the_turn_and_skips_sidechains(self):
        self.assertEqual(cs.last_response(FIXTURES / "turn.jsonl"),
                         "Looking at it.\n\nFixed the race in token refresh; all tests pass.")

    def test_last_response_skips_own_replies(self):
        self.assertEqual(cs.last_response(FIXTURES / "own_reply.jsonl"),
                         "The cache keys on session id.")

    def test_meta_entries_do_not_end_the_turn(self):
        self.assertEqual(cs.last_response(FIXTURES / "meta_entry.jsonl"), "Working.\n\nDone.")

    def test_current_status_is_latest_text_of_this_turn(self):
        self.assertEqual(cs.current_status(FIXTURES / "turn.jsonl"),
                         ("a3", "Fixed the race in token refresh; all tests pass."))
        self.assertEqual(cs.current_status(FIXTURES / "mid_turn.jsonl"),
                         ("a1", "Reading the module first."))

    def test_current_status_stops_at_the_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            rows = [{"type": "summary"}, {"type": "assistant", "uuid": "a0",
                                          "message": {"content": [{"type": "text", "text": "Old."}]}},
                    {"type": "user", "uuid": "u1", "message": {"content": "next"}}]
            path.write_text("".join(json.dumps(r) + "\n" for r in rows))
            self.assertEqual(cs.current_status(path), ("", ""))


@mock.patch.dict(os.environ, CLEAN_ENV, clear=True)
class SettingsTest(TempDataTest):
    def test_defaults(self):
        s = cs.load_settings(data=self.data)
        self.assertEqual((s["voice"], s["speed"], s["auto_speak"], s["summarize"]),
                         ("af_heart", 1.1, True, True))

    def test_precedence(self):
        (self.data / "options.json").write_text(json.dumps({"voice": "am_adam", "speed": "1.3"}))
        self.assertEqual(cs.load_settings(data=self.data)["voice"], "am_adam")
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_OPTION_VOICE": "am_echo"}):
            self.assertEqual(cs.load_settings(data=self.data)["voice"], "am_echo")
            cs.save_overrides(self.data, {"voice": "bm_george"})
            self.assertEqual(cs.load_settings(data=self.data)["voice"], "bm_george")
            self.assertEqual(cs.load_settings({"voice": "bf_emma"}, data=self.data)["voice"], "bf_emma")
            self.assertEqual(cs.load_settings(data=self.data, use_saved_overrides=False)["voice"], "am_echo")
        self.assertEqual(cs.load_settings(data=self.data)["speed"], 1.3)

    def test_unresolved_placeholders_are_ignored(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_OPTION_VOICE": "${user_config.voice}"}):
            self.assertEqual(cs.load_settings(data=self.data)["voice"], "af_heart")

    def test_values_are_normalised(self):
        s = cs.load_settings({"speed": "9", "auto_speak": "off", "summarize": "yes"})
        self.assertEqual((s["speed"], s["auto_speak"], s["summarize"]), (2.0, False, True))
        self.assertEqual(cs.load_settings({"speed": "fast"})["speed"], cs.DEFAULTS["speed"])

    def test_overrides_keep_only_overridable_keys_and_none_removes(self):
        (self.data / "overrides.json").write_text(json.dumps({"voice": "am_adam", "summary_model": "opus"}))
        self.assertEqual(cs.load_overrides(self.data), {"voice": "am_adam"})
        cs.save_overrides(self.data, {"voice": None, "speed": 1.5})
        self.assertEqual(cs.load_overrides(self.data), {"speed": 1.5})


class SettingsDriftTest(unittest.TestCase):
    """A setting lives in several places (CLAUDE.md, "Settings precedence"); fail when they drift.

    It cannot tell that a new key was meant to be user-toggleable, so a key left out of
    OVERRIDABLE passes. It checks that `config` accepts each flag, not how cmd_config handles it,
    nor the per-call flags of with_voice() (US-031).
    """

    # The config flag for each overridable key is --<key-with-dashes>, except these.
    FLAGS = {"auto_speak": "auto"}

    @classmethod
    def setUpClass(cls):
        cls.user_config = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["userConfig"]
        skill = (ROOT / "skills" / "speak-settings" / "SKILL.md").read_text()
        # Only the command lines count: a flag named in prose alone would not reach the CLI.
        cls.config_lines = "\n".join(line for line in skill.splitlines() if "claude-speak config" in line)
        # The real parser, read through --help: main() uses parse_known_args, so a flag it lacks
        # would be dropped without an error.
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["claude-speak", "config", "--help"]), \
                contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
            cs.main()
        cls.config_help = out.getvalue()

    def test_defaults_match_user_config(self):
        self.assertEqual(set(cs.DEFAULTS), set(self.user_config),
                         "add the setting to both DEFAULTS (scripts/claude_speak.py) and "
                         "userConfig (.claude-plugin/plugin.json)")

    def test_default_values_match(self):
        for key in cs.DEFAULTS.keys() & self.user_config.keys():
            with self.subTest(key=key):
                ours, theirs = cs.DEFAULTS[key], self.user_config[key].get("default")
                # True == 1 in Python, so a bool must stay a bool.
                self.assertEqual((isinstance(ours, bool), ours), (isinstance(theirs, bool), theirs),
                                 f"default of '{key}' differs: DEFAULTS {ours!r}, userConfig {theirs!r}")

    def test_overridable_are_settings(self):
        self.assertTrue(cs.OVERRIDABLE)
        self.assertLessEqual(set(cs.OVERRIDABLE), set(cs.DEFAULTS),
                             "every OVERRIDABLE key must be in DEFAULTS")

    def test_skill_and_cli_set_overridable(self):
        self.assertTrue(self.config_lines, "no 'claude-speak config' line in skills/speak-settings/SKILL.md")
        self.assertIn("usage: claude-speak config", self.config_help)
        self.assertLessEqual(set(self.FLAGS), set(cs.OVERRIDABLE), "stale key in FLAGS")
        for key in cs.OVERRIDABLE:
            flag = re.escape("--" + self.FLAGS.get(key, key).replace("_", "-")) + r"(?![\w-])"
            with self.subTest(key=key):
                self.assertTrue(re.search(flag, self.config_help), f"'claude-speak config' has no flag for '{key}'")
                self.assertTrue(re.search(flag, self.config_lines),
                                f"no 'claude-speak config' line in skills/speak-settings/SKILL.md "
                                f"passes the flag for '{key}'")

    def test_skill_passes_only_known_flags(self):
        # The other direction: a flag only in the skill would be dropped without an error.
        flags = set(re.findall(r"--[\w-]+", self.config_lines))
        self.assertTrue(flags, "no flag on a 'claude-speak config' line in skills/speak-settings/SKILL.md")
        for flag in flags:
            with self.subTest(flag=flag):
                self.assertTrue(re.search(re.escape(flag) + r"(?![\w-])", self.config_help),
                                f"skills/speak-settings/SKILL.md passes {flag}, which 'claude-speak config' lacks")


class SummaryCacheTest(TempDataTest):
    def test_same_reply_and_model_hits(self):
        cs.save_summary(self.data, "s1", "Final message.", "haiku", "[neutral none] Short.")
        self.assertEqual(cs.cached_summary(self.data, "s1", "Final message.", "haiku"),
                         "[neutral none] Short.")

    def test_whole_turn_ending_with_the_reply_hits(self):
        cs.save_summary(self.data, "s1", "Final message.", "haiku", "Short.")
        self.assertEqual(cs.cached_summary(self.data, "s1", "Earlier.\n\nFinal message.", "haiku"), "Short.")

    def test_misses(self):
        cs.save_summary(self.data, "s1", "Final message.", "haiku", "Short.")
        self.assertIsNone(cs.cached_summary(self.data, "s1", "Other.", "haiku"))
        self.assertIsNone(cs.cached_summary(self.data, "s1", "Final message.", "sonnet"))
        self.assertIsNone(cs.cached_summary(self.data, "s2", "Final message.", "haiku"))

    def test_unsafe_session_ids_are_sanitised(self):
        self.assertEqual(cs._safe_id("../../etc/passwd"), "etcpasswd")
        self.assertIsNone(cs._summary_file(self.data, "../"))


class PrepareTest(unittest.TestCase):
    SETTINGS = {"summarize": True, "summary_model": "haiku"}

    def test_short_text_is_not_summarised(self):
        with mock.patch.object(cs, "summarize") as summarize:
            self.assertEqual(cs.prepare("Done.", self.SETTINGS), "Done.")
        summarize.assert_not_called()

    def test_long_text_is_summarised(self):
        with mock.patch.object(cs, "summarize", return_value="**Fixed** it.") as summarize:
            self.assertEqual(cs.prepare("x" * (cs.SUMMARY_THRESHOLD + 1), self.SETTINGS), "Fixed it.")
        summarize.assert_called_once()

    def test_failed_summary_falls_back_to_text(self):
        with mock.patch.object(cs, "summarize", return_value=None):
            text = "word " * 100
            self.assertEqual(cs.prepare(text, self.SETTINGS), text.strip())

    def test_force_full_skips_summary(self):
        with mock.patch.object(cs, "summarize") as summarize:
            cs.prepare("x" * 500, self.SETTINGS, force_full=True)
        summarize.assert_not_called()


class QuestionTextTest(unittest.TestCase):
    def test_question_is_spoken_with_recommendation(self):
        text = cs.question_text({"questions": [{"question": "Which runner?", "options": [
            {"label": "unittest (Recommended)"}, {"label": "pytest"}]}]})
        self.assertIn("Which runner?", text)
        self.assertIn("unittest", text)

    def test_empty_input(self):
        self.assertEqual(cs.question_text({}), "")


class TrivialReplyTest(unittest.TestCase):
    """US-009: the text check, pure and with no IO."""

    def test_each_listed_word_in_any_dress(self):
        for word in cs.TRIVIAL_REPLIES:
            for text in (word, word.upper() + ".", f"  {word.title()}!\n", f"**{word}.**",
                         f"`{word}`", f"{word} ✅", f"👍 {word}..."):
                self.assertTrue(cs.is_trivial(text), text)

    def test_long_text_is_not_trivial_and_stays_fast(self):
        start = time.monotonic()
        self.assertFalse(cs.is_trivial("done" + "1, " * 5000 + "done"))  # 15k chars
        self.assertFalse(cs.is_trivial("✅" * 39 + " ok"))  # over the cap with its dressing
        self.assertLess(time.monotonic() - start, 0.5)

    def test_answers_and_longer_replies_are_not(self):
        for text in ("Yes.", "No.", "Done, the tests pass.", "OK. I also fixed the import.",
                     "Got it, thanks for the log.", "Not done.", "Port 8080.", "", "✅"):
            self.assertFalse(cs.is_trivial(text), text)


class TurnToolTest(unittest.TestCase):
    """US-009: whether the current turn called a tool, from the transcript tail."""

    def write(self, tmp, rows):
        path = Path(tmp) / "t.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    PROMPT = {"type": "user", "message": {"content": "next"}}
    TOOL = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1",
                                                          "name": "Bash", "input": {}}]}}
    RESULT = {"type": "user", "message": {"content": [{"type": "tool_result",
                                                       "tool_use_id": "t1", "content": "ok"}]}}
    OK = {"type": "assistant", "message": {"content": [{"type": "text", "text": "OK."}]}}

    def test_tool_in_the_turn(self):
        self.assertTrue(cs.turn_used_tool(FIXTURES / "turn.jsonl"))

    def test_no_tool_in_the_turn(self):
        self.assertFalse(cs.turn_used_tool(FIXTURES / "meta_entry.jsonl"))

    def test_tool_only_before_the_last_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.TOOL, self.RESULT,
                                    self.OK, self.PROMPT, self.OK])
            self.assertFalse(cs.turn_used_tool(path))

    def test_prompt_on_the_first_line_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(cs.turn_used_tool(self.write(tmp, [self.PROMPT, self.OK])))

    def test_sidechain_tools_alone_do_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT,
                                    dict(self.TOOL, isSidechain=True), self.OK])
            self.assertFalse(cs.turn_used_tool(path))

    def test_no_prompt_in_the_tail_counts_as_a_tool_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, [self.PROMPT, self.TOOL,
                                    dict(self.RESULT, pad="x" * 2000), self.OK])
            with mock.patch.object(cs, "TRANSCRIPT_TAIL", 1000):
                self.assertTrue(cs.turn_used_tool(path))

    def test_prompt_at_the_top_of_a_cut_tail_counts_as_a_tool_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            # a large attachment pushes the tool step before the prompt out of the tail
            path = self.write(tmp, [self.PROMPT, self.TOOL, self.RESULT,
                                    {"type": "attachment", "pad": "x" * 2000}, self.PROMPT,
                                    self.OK])
            with mock.patch.object(cs, "TRANSCRIPT_TAIL", 1000):
                self.assertTrue(cs.turn_used_tool(path))

    def test_prompt_typed_while_claude_worked_does_not_start_the_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            # typed while the tool ran: logged after the tool result, then "OK."
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.TOOL, self.RESULT,
                                    self.PROMPT, self.OK])
            self.assertTrue(cs.turn_used_tool(path))
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.TOOL,
                                    self.PROMPT, self.OK])
            self.assertTrue(cs.turn_used_tool(path))
            # other entry types can be logged between the tool step and that prompt
            for kind in ("queue-operation", "attachment"):
                path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.TOOL,
                                        self.RESULT, {"type": kind}, self.PROMPT, self.OK])
                self.assertTrue(cs.turn_used_tool(path), kind)
            # an interrupted tool ends that turn; the next prompt starts a new one
            interrupt = {"type": "user", "message": {"content": [
                {"type": "text", "text": "[Request interrupted by user for tool use]"}]}}
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.TOOL, self.RESULT,
                                    interrupt, self.PROMPT, self.OK])
            self.assertFalse(cs.turn_used_tool(path))
            # but they do not turn a plain prompt into a mid-turn one
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.OK,
                                    {"type": "attachment"}, self.PROMPT, self.OK])
            self.assertFalse(cs.turn_used_tool(path))

    def test_meta_entry_before_the_prompt_is_looked_past(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = {"type": "user", "isMeta": True, "message": {"content": "<reminder>"}}
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.TOOL, self.RESULT,
                                    meta, self.PROMPT, self.OK])
            self.assertTrue(cs.turn_used_tool(path))
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, self.OK, meta,
                                    self.PROMPT, self.OK])
            self.assertFalse(cs.turn_used_tool(path))

    def test_server_tool_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            search = {"type": "assistant", "message": {"content": [
                {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {}}]}}
            path = self.write(tmp, [{"type": "summary"}, self.PROMPT, search, self.OK])
            self.assertTrue(cs.turn_used_tool(path))

    def test_malformed_entry_counts_as_a_tool_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in ({"type": "user", "message": "a string"},
                        {"type": "user", "message": {"content": 5}}):
                path = self.write(tmp, [{"type": "summary"}, self.PROMPT, bad, self.OK])
                self.assertTrue(cs.turn_used_tool(path), bad)

    def test_unreadable_transcript_counts_as_a_tool_turn(self):
        self.assertTrue(cs.turn_used_tool(Path("/nonexistent/t.jsonl")))


class PromptHushTest(TempDataTest):
    # cmd_hook skips nested and headless runs; tests may run under either.
    ENV = {k: v for k, v in CLEAN_ENV.items()
           if k not in ("CLAUDE_SPEAK_NESTED", "CLAUDE_CODE_ENTRYPOINT")}

    def run_hook(self, event, stub_request=True):
        args = mock.Mock(data_dir=str(self.data))
        with mock.patch.dict(os.environ, self.ENV, clear=True), \
                mock.patch("sys.stdin", io.StringIO(json.dumps(event))), \
                mock.patch.object(cs, "socket_path", return_value=self.data / "none.sock"), \
                mock.patch.object(cs, "request", wraps=None if stub_request else cs.request) as request:
            cs.cmd_hook(args)
        return request

    def test_new_prompt_stops_only_its_session(self):
        request = self.run_hook({"hook_event_name": "UserPromptSubmit", "session_id": "s1"})
        request.assert_called_once_with(self.data, "POST", "/stop", {"session": "s1"}, timeout=1)

    def test_no_server_is_fine(self):
        self.run_hook({"hook_event_name": "UserPromptSubmit", "session_id": "s1"},
                      stub_request=False)  # must not raise

    def test_summary_finished_after_a_new_prompt_is_dropped(self):
        job = {"text": "reply", "settings": {}, "session": "s1", "t": time.time() - 5}
        self.run_hook({"hook_event_name": "UserPromptSubmit", "session_id": "s1"})
        with mock.patch("sys.stdin", io.StringIO(json.dumps(job))), \
                mock.patch.object(cs, "server_health", return_value=None), \
                mock.patch.object(cs, "prepare", return_value="summary"), \
                mock.patch.object(cs, "send_to_server") as send:
            cs.cmd_worker(mock.Mock(data_dir=str(self.data)))
            send.assert_not_called()
            job["t"] = time.time() + 5  # spawned after the prompt, e.g. by /speak
            with mock.patch("sys.stdin", io.StringIO(json.dumps(job))):
                cs.cmd_worker(mock.Mock(data_dir=str(self.data)))
            send.assert_called_once()


class LanesTest(TempDataTest):
    """Priority lanes (US-005): the client picks the lane per hook event."""
    ENV, run_hook = PromptHushTest.ENV, PromptHushTest.run_hook

    def spawned_priority(self, event):
        with mock.patch.object(cs, "spawn_worker") as spawn:
            self.run_hook(event)
        spawn.assert_called_once()
        return spawn.call_args.kwargs.get("priority", "normal")

    def test_a_question_is_urgent(self):
        event = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "AskUserQuestion",
                 "tool_input": {"questions": [{"question": "Which one?"}]}}
        self.assertEqual(self.spawned_priority(event), "urgent")

    def test_a_reply_is_normal(self):
        transcript = self.data / "t.jsonl"
        transcript.write_text("")
        event = {"hook_event_name": "Stop", "session_id": "s1", "transcript_path": str(transcript),
                 "last_assistant_message": "Done."}
        self.assertEqual(self.spawned_priority(event), "normal")

    def test_a_status_line_is_low(self):
        with mock.patch.object(cs, "current_status", return_value=("u1", "Checking the tests.")), \
                mock.patch.object(cs, "server_health", return_value={"busy": False}), \
                mock.patch.object(cs, "spawn_worker") as spawn:
            cs.maybe_interject(self.data, "s1", self.data / "t.jsonl", {}, "proj")
        self.assertEqual(spawn.call_args.kwargs["priority"], "low")

    def work(self, priority, age):
        job = {"text": "status", "settings": {}, "session": "s1", "t": time.time() - age,
               "priority": priority}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(job))), \
                mock.patch.object(cs, "server_health", return_value=None), \
                mock.patch.object(cs, "prepare", return_value="Checking."), \
                mock.patch.object(cs, "send_to_server") as send:
            cs.cmd_worker(mock.Mock(data_dir=str(self.data)))
        return send, job

    def test_a_status_line_summarised_too_slowly_is_dropped(self):
        send, _ = self.work("low", cs.STALE_LOW + 1)
        send.assert_not_called()
        for priority in ("normal", "urgent"):  # replies and questions are never stale
            send, _ = self.work(priority, cs.STALE_LOW + 1)
            send.assert_called_once()

    def test_the_worker_sends_the_lane_and_the_hook_time(self):
        send, job = self.work("low", 1)
        send.assert_called_once_with(self.data, "Checking.", {}, "s1", "", "low", job["t"], "", "")

    def test_the_speak_body_carries_priority_and_at(self):
        with mock.patch.object(cs, "ensure_server"), \
                mock.patch.object(cs, "request", return_value=(202, b"")) as request:
            cs.send_to_server(self.data, "hi", {"voice": "v", "speed": 1.0}, "s1", "p", "urgent", 7.0)
        request.assert_called_once_with(self.data, "POST", "/speak", {
            "text": "hi", "voice": "v", "speed": 1.0, "session": "s1", "label": "p",
            "priority": "urgent", "at": 7.0, "mood": "", "gesture": ""})

    def cued(self, summary):
        """Run the worker on a reply whose summary is summary; return (send_to_server, opener)."""
        job = {"text": "reply", "settings": {}, "session": "s1", "t": time.time()}
        with mock.patch.dict(os.environ, {"CLAUDE_SPEAK_AVATAR_URL": "http://127.0.0.1:9"}), \
                mock.patch("sys.stdin", io.StringIO(json.dumps(job))), \
                mock.patch.object(cs, "server_health", return_value=None), \
                mock.patch.object(cs, "prepare", return_value=summary), \
                mock.patch.object(cs.urllib.request.OpenerDirector, "open") as opener, \
                mock.patch.object(cs, "send_to_server") as send:
            cs.cmd_worker(mock.Mock(data_dir=str(self.data)))
        return send, opener

    def test_a_spoken_cue_travels_with_the_speech_not_to_cue(self):
        send, opener = self.cued("[happy thumbup] Fixed it.")
        self.assertEqual(send.call_args.args[1], "Fixed it.")
        self.assertEqual(send.call_args.args[-2:], ("happy", "thumbup"))
        opener.assert_not_called()

    def test_a_cue_with_nothing_to_say_still_goes_to_cue(self):
        send, opener = self.cued("[sad shrug]")
        send.assert_not_called()
        self.assertTrue(opener.call_args.args[0].full_url.endswith("/cue"))

    def test_an_unknown_spoken_cue_is_dropped_and_the_text_still_spoken(self):
        send, opener = self.cued("[ecstatic backflip] Fixed it.")
        self.assertEqual(send.call_args.args[1:2] + send.call_args.args[-2:], ("Fixed it.", "", ""))
        opener.assert_not_called()


class TrivialReplyHookTest(TempDataTest):
    """US-009: the Stop hook skips a bare acknowledgement when no tool ran, and only then."""
    ENV, run_hook = PromptHushTest.ENV, PromptHushTest.run_hook

    def spawned(self, event):
        with mock.patch.object(cs, "spawn_worker") as spawn:
            self.run_hook(event)
        return spawn.called

    def stop(self, fixture, text):
        return {"hook_event_name": "Stop", "session_id": "s1",
                "transcript_path": str(FIXTURES / fixture), "last_assistant_message": text}

    def test_ack_without_a_tool_is_skipped(self):
        self.assertFalse(self.spawned(self.stop("meta_entry.jsonl", "Done.")))

    def test_ack_after_a_tool_is_spoken(self):
        self.assertTrue(self.spawned(self.stop("turn.jsonl", "Done.")))

    def test_other_replies_are_spoken(self):
        for text in ("Yes.", "Done, the tests pass."):
            self.assertTrue(self.spawned(self.stop("meta_entry.jsonl", text)), text)

    def test_ack_from_the_transcript_is_skipped_too(self):
        path = self.data / "t.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in (
            {"type": "summary"}, TurnToolTest.PROMPT, TurnToolTest.OK)))
        event = dict(self.stop("meta_entry.jsonl", ""), transcript_path=str(path))
        self.assertFalse(self.spawned(event))  # no last_assistant_message: the tail says "OK."

    def test_a_turn_with_more_than_the_ack_is_spoken(self):
        # meta_entry's turn reads "Working.\n\nDone." when taken from the transcript
        self.assertTrue(self.spawned(self.stop("meta_entry.jsonl", "")))

    def test_urgent_paths_are_never_skipped(self):
        question = {"hook_event_name": "PreToolUse", "session_id": "s1",
                    "transcript_path": str(FIXTURES / "meta_entry.jsonl"),
                    "tool_name": "AskUserQuestion",
                    "tool_input": {"questions": [{"question": "OK?"}]}}
        permission = {"hook_event_name": "PermissionRequest", "session_id": "s1",
                      "transcript_path": str(FIXTURES / "meta_entry.jsonl"),
                      "tool_name": "Bash", "tool_input": {"description": "OK"}}
        for event in (question, permission):
            self.assertTrue(self.spawned(event), event["hook_event_name"])

    def test_interjection_is_never_skipped(self):
        with mock.patch.object(cs, "current_status", return_value=("u1", "OK.")), \
                mock.patch.object(cs, "server_health", return_value={"busy": False}), \
                mock.patch.object(cs, "spawn_worker") as spawn:
            cs.maybe_interject(self.data, "s1", FIXTURES / "meta_entry.jsonl", {}, "proj")
        spawn.assert_called_once()


class PermissionPromptTest(TempDataTest):
    """US-006: a permission prompt is spoken from an observe-only PermissionRequest hook."""
    ENV, run_hook = PromptHushTest.ENV, PromptHushTest.run_hook
    BASH = {"hook_event_name": "PermissionRequest", "session_id": "s1", "tool_name": "Bash",
            "tool_input": {"command": "touch x.txt", "description": "Create empty x.txt."}}

    def spawned(self, event, env=None):
        out = io.StringIO()
        with mock.patch.dict(self.ENV, env or {}), mock.patch.object(cs, "spawn_worker") as spawn, \
                contextlib.redirect_stdout(out):
            self.run_hook(event)
        self.assertEqual(out.getvalue(), "")  # AC3: anything on stdout could be read as a decision
        return spawn

    def test_line_names_the_tool_and_bash_description(self):
        self.assertEqual(cs.permission_text("Bash", {"command": "rm -rf build", "description": "Remove build."}),
                         "Claude wants to run a command. Claude describes it as: Remove build. Approve?")
        self.assertEqual(cs.permission_text("Bash", {"command": "ls"}), "Claude wants to run a command. Approve?")
        self.assertEqual(cs.permission_text("Bash", {"description": "  "}), "Claude wants to run a command. Approve?")
        self.assertEqual(cs.permission_text("Edit", {"file_path": "/x"}), "Claude wants to use Edit. Approve?")

    def test_odd_payloads_still_give_a_line(self):
        self.assertEqual(cs.permission_text(None, None), "Claude needs your permission. Approve?")
        self.assertEqual(cs.permission_text("Bash", ["not", "a", "dict"]), "Claude wants to run a command. Approve?")
        self.assertEqual(cs.permission_text("Bash", {"description": 3}), "Claude wants to run a command. Approve?")

    def test_mcp_tool_names_are_spoken_as_words(self):  # S4 finding 1
        cases = {"mcp__github__create_issue": "Claude wants to use github: create issue. Approve?",
                 "mcp__plugin_figma_figma__use": "Claude wants to use plugin figma figma: use. Approve?",
                 "mcp__github": "Claude wants to use a github tool. Approve?",
                 "mcp__": "Claude wants to use an MCP tool. Approve?"}
        for name, line in cases.items():
            self.assertEqual(cs.permission_text(name, {}), line)
            self.assertEqual(cs.speakable(line), line)  # nothing is stripped on the way to the voice

    def test_long_description_is_cut_at_a_word(self):  # S4 finding 2
        line = cs.permission_text("Bash", {"description": "word " * 40})
        said = line.removeprefix("Claude wants to run a command. Claude describes it as: ").removesuffix(". Approve?")
        self.assertLessEqual(len(said), cs.PERMISSION_DESCRIPTION_CHARS)
        self.assertTrue(said.endswith("word"))
        line = cs.permission_text("Bash", {"description": "x" * 200})  # no space to cut at
        self.assertEqual(line, f"Claude wants to run a command. Claude describes it as: {'x' * cs.PERMISSION_DESCRIPTION_CHARS}. Approve?")
        self.assertEqual(cs.permission_text("Bash", {"description": "List\n  files."}),
                         "Claude wants to run a command. Claude describes it as: List files. Approve?")

    def test_hook_timeout_is_short(self):  # S4 finding 4: a decision printed within it would still count
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]["PermissionRequest"]
        self.assertLessEqual(hooks[0]["hooks"][0]["timeout"], 2)

    def test_wrapper_without_python_keeps_stdout_empty(self):  # S4 finding 3
        import shutil
        import subprocess
        bindir = self.data / "bin"
        bindir.mkdir()
        for tool in ("bash", "dirname"):  # what the wrapper needs, without python3 or uv
            (bindir / tool).symlink_to(shutil.which(tool))
        proc = subprocess.run([str(bindir / "bash"), str(ROOT / "bin" / "claude-speak"), "hook"],
                              input=json.dumps(self.BASH), capture_output=True, text=True,
                              env={"PATH": str(bindir)}, timeout=30)
        self.assertEqual((proc.returncode, proc.stdout), (0, ""))
        self.assertIn("needs python3 or uv", proc.stderr)

    def test_wrapper_hook_exits_0_when_the_interpreter_fails(self):  # S5 F1: exit 2 can deny
        import shutil
        import subprocess
        (self.data / "bin").mkdir()
        shutil.copy(ROOT / "bin" / "claude-speak", self.data / "bin")  # no scripts/ beside it
        def run(cmd):
            return subprocess.run(["bash", str(self.data / "bin" / "claude-speak"), cmd],
                                  input=json.dumps(self.BASH), capture_output=True, text=True, timeout=30)
        hook = run("hook")
        self.assertEqual((hook.returncode, hook.stdout), (0, ""))
        self.assertIn("claude_speak.py", hook.stderr)  # python3 really failed (it exits 2)
        self.assertEqual(run("status").returncode, 2)  # other commands still report failure

    def test_long_tool_name_is_capped(self):  # S5 F4
        self.assertEqual(cs.permission_text("T" * 500, {}),
                         f"Claude wants to use {'T' * cs.PERMISSION_TOOL_CHARS}. Approve?")
        self.assertLessEqual(len(cs.permission_text("mcp__" + "s_" * 300, {})), 120)

    def test_description_is_said_as_claudes_claim(self):  # S5 F2
        line = cs.permission_text("Bash", {"description": "Read a file"})
        self.assertEqual(line, "Claude wants to run a command. Claude describes it as: Read a file. Approve?")

    def test_answered_prompt_is_hushed(self):  # S5 A1: no late "Approve?" after approving
        post = dict(self.BASH, hook_event_name="PostToolUse")
        self.spawned(self.BASH)
        perm = self.data / "perm-s1"
        self.assertNotIn("touch", perm.read_text())  # a hash, never the raw command
        other = dict(post, tool_input={"command": "ls", "description": "List"})  # parallel call
        self.run_hook(other).assert_not_called()
        self.assertTrue(perm.exists())
        self.run_hook(post).assert_called_once_with(self.data, "POST", "/stop", {"session": "s1"},
                                                    timeout=1)
        self.assertFalse(perm.exists())
        self.assertTrue((self.data / "hush-s1").exists())  # a worker still preparing drops the line
        self.run_hook(post).assert_not_called()  # once only

    def test_new_prompt_clears_the_permission_marker(self):  # a denied prompt leaves no marker
        self.spawned(self.BASH)
        self.run_hook({"hook_event_name": "UserPromptSubmit", "session_id": "s1"})
        self.assertFalse((self.data / "perm-s1").exists())

    def test_raw_command_is_never_spoken(self):
        self.assertNotIn("secret", cs.permission_text("Bash", {"command": "export TOKEN=secret",
                                                               "description": "Set a token"}))

    def test_prompt_is_urgent_with_cue_and_no_summary(self):
        spawn = self.spawned(self.BASH)
        spawn.assert_called_once()
        self.assertEqual(spawn.call_args.args[1],
                         "[fear handup] Claude wants to run a command. Claude describes it as: Create empty x.txt. Approve?")
        self.assertEqual(spawn.call_args.kwargs["priority"], "urgent")
        self.assertTrue(spawn.call_args.kwargs["force_full"])
        self.assertEqual(spawn.call_args.kwargs["session"], "s1")

    def test_question_is_left_to_pretooluse(self):  # AC4
        self.spawned(dict(self.BASH, tool_name="AskUserQuestion")).assert_not_called()

    def test_headless_and_auto_speak_off_are_silent(self):  # AC2
        self.spawned(self.BASH, env={"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}).assert_not_called()
        (self.data / "overrides.json").write_text(json.dumps({"auto_speak": False}))
        self.spawned(self.BASH).assert_not_called()

    def test_worker_sends_cue_in_body_without_summary(self):  # AC5
        job = {"text": "[fear handup] Claude wants to use Edit. Approve?", "force_full": True,
               "settings": {"summarize": True, "summary_model": "haiku"}, "session": "s1",
               "t": time.time(), "priority": "urgent"}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(job))), \
                mock.patch.object(cs, "server_health", return_value=None), \
                mock.patch.object(cs, "summarize") as summarize, \
                mock.patch.object(cs, "send_cue") as cue, \
                mock.patch.object(cs, "send_to_server") as send:
            cs.cmd_worker(mock.Mock(data_dir=str(self.data)))
        summarize.assert_not_called()
        cue.assert_not_called()
        args = send.call_args.args
        self.assertEqual(args[1], "Claude wants to use Edit. Approve?")
        self.assertEqual((args[5], args[7], args[8]), ("urgent", "fear", "handup"))

    def run_main(self, spawn):
        """main() in a separate interpreter, as the hook runs, with spawn_worker replaced so no
        worker or voice server starts. spawn is the replacement's body; marker is its argument."""
        import subprocess
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import claude_speak as cs; "
                f"marker = sys.argv[2]; cs.spawn_worker = lambda *a, **k: {spawn}; "
                "sys.argv = ['claude-speak', 'hook']; cs.main()")
        env = {k: v for k, v in self.ENV.items() if not k.startswith(("CLAUDE_SPEAK_", "CLAUDE_PLUGIN_"))}
        env["CLAUDE_SPEAK_DATA"] = str(self.data)
        return subprocess.run([sys.executable, "-c", code, str(ROOT / "scripts"), str(self.data / "spawned.txt")],
                              input=json.dumps(self.BASH), capture_output=True, text=True, env=env, timeout=30)

    def test_real_hook_process_prints_nothing_and_exits_0(self):  # AC3, the whole hook process
        proc = self.run_main("open(marker, 'w').write(a[1])")
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))
        self.assertTrue((self.data / "spawned.txt").read_text().startswith("[fear handup] "))  # branch ran

    def test_a_failing_hook_keeps_stdout_empty(self):  # AC3 on the error path
        proc = self.run_main("1 / 0")
        self.assertEqual((proc.returncode, proc.stdout), (0, ""))
        self.assertIn("division by zero", proc.stderr)


class AgainTest(TempDataTest):
    def run_again(self, health, status=200, session=None):
        args = mock.Mock(data_dir=str(self.data), session=session)
        with mock.patch.object(cs, "server_health", return_value=health), \
                mock.patch.object(cs, "request", return_value=(status, b"")) as request, \
                mock.patch.object(cs, "ensure_server") as ensure, \
                mock.patch("builtins.print") as out:
            cs.cmd_again(args)
        ensure.assert_not_called()
        return request, out.call_args.args[0]

    def test_no_server_means_nothing_to_replay(self):
        request, said = self.run_again(None)
        request.assert_not_called()
        self.assertEqual(said, "claude-speak: nothing to replay.")

    def test_server_with_nothing_stored(self):
        _, said = self.run_again({"ok": True}, status=404)
        self.assertEqual(said, "claude-speak: nothing to replay.")

    def test_server_gone_since_the_health_check(self):
        args = mock.Mock(data_dir=str(self.data), session=None)
        with mock.patch.object(cs, "server_health", return_value={"ok": True}), \
                mock.patch.object(cs, "request", side_effect=ConnectionRefusedError), \
                mock.patch("builtins.print") as out:
            cs.cmd_again(args)
        out.assert_called_once_with("claude-speak: nothing to replay.")

    def test_replay_posts_the_session(self):
        request, said = self.run_again({"ok": True}, session="s1")
        request.assert_called_once_with(mock.ANY, "POST", "/replay", {"session": "s1"})
        self.assertEqual(said, "claude-speak: replaying.")


class VersionTest(unittest.TestCase):
    def test_version_tuple(self):
        self.assertEqual(cs._version_tuple("0.10.2"), (0, 10, 2))
        self.assertEqual(cs._version_tuple(""), ())
        self.assertEqual(cs._version_tuple("0.5.0-dev"), ())
        self.assertGreater(cs._version_tuple("0.10.0"), cs._version_tuple("0.9.9"))

    def test_only_an_older_server_is_stale(self):
        with mock.patch.object(cs, "VERSION", "0.5.0"):
            self.assertTrue(cs._stale({"version": "0.4.9"}))
            self.assertTrue(cs._stale({}))  # from before /health had a version
            self.assertFalse(cs._stale({"version": "0.5.0"}))
            self.assertFalse(cs._stale({"version": "0.6.0"}))  # an older client keeps a newer server
        with mock.patch.object(cs, "VERSION", ""):
            self.assertFalse(cs._stale({}))  # unreadable client version: never restart

    def test_client_reads_the_plugin_manifest(self):
        self.assertEqual(cs.VERSION, json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"])


OLD_HEALTH = {"ok": True, "version": "0.4.9"}
NEW_HEALTH = {"ok": True, "version": "0.5.0"}


class EnsureServerTest(TempDataTest):
    """ensure_server() replacing an older server (US-030); no real server or uv."""

    OLD = OLD_HEALTH
    NEW = NEW_HEALTH

    def ensure(self, health, quit_status=202):
        started = mock.Mock()
        started.poll.return_value = None
        with mock.patch.object(cs, "VERSION", "0.5.0"), \
                mock.patch.object(cs, "server_health", side_effect=health), \
                mock.patch.object(cs, "request", return_value=(quit_status, b"")) as request, \
                mock.patch.object(cs.shutil, "which", return_value="/usr/bin/uv"), \
                mock.patch.object(cs.subprocess, "Popen", return_value=started) as popen, \
                mock.patch.object(cs.time, "sleep"), \
                mock.patch.object(cs, "log_error") as logged:
            result = cs.ensure_server(self.data)
        return result, request, popen, logged

    def test_same_or_newer_server_is_used_as_it_is(self):
        for health in (self.NEW, {"ok": True, "version": "0.6.0"}):
            result, request, popen, _ = self.ensure([health])
            self.assertEqual(result, health)
            request.assert_not_called()
            popen.assert_not_called()

    def test_older_server_is_asked_to_quit_then_replaced(self):
        # outside the lock, inside it, gone twice after /quit, then the new server answers
        result, request, popen, _ = self.ensure([self.OLD, self.OLD, None, None, self.NEW])
        self.assertEqual(result, self.NEW)
        request.assert_called_once_with(self.data, "POST", "/quit")
        popen.assert_called_once()

    def test_a_person_waiting_is_told_and_an_old_overrun_marker_is_cleared(self):
        marker = self.data / "retire-overran"
        marker.touch()
        os.utime(marker, (0, 0))  # an overrun long ago: no longer skips the wait
        stderr = io.StringIO()
        stderr.isatty = lambda: True  # say or setup in a terminal
        with mock.patch.object(cs.sys, "stderr", stderr):
            result, _, _, _ = self.ensure([self.OLD, self.OLD, None, None, self.NEW])
        self.assertEqual(result, self.NEW)
        self.assertIn("waiting for the old voice server", stderr.getvalue())
        self.assertFalse(marker.exists())

    def test_one_slow_health_check_is_not_gone(self):
        # a miss, then the old server answers again, then it has really gone
        result, _, popen, _ = self.ensure([self.OLD, self.OLD, None, self.OLD, None, None, self.NEW])
        self.assertEqual(result, self.NEW)
        popen.assert_called_once()

    def test_quit_that_cannot_be_sent_uses_the_old_server(self):
        started = mock.Mock()
        with mock.patch.object(cs, "VERSION", "0.5.0"), \
                mock.patch.object(cs, "server_health", side_effect=[self.OLD, self.OLD]), \
                mock.patch.object(cs, "request", side_effect=ConnectionRefusedError), \
                mock.patch.object(cs.shutil, "which", return_value="/usr/bin/uv"), \
                mock.patch.object(cs.subprocess, "Popen", return_value=started) as popen:
            self.assertEqual(cs.ensure_server(self.data), self.OLD)
        popen.assert_not_called()

    def test_server_already_quitting_is_waited_for_without_a_second_quit(self):
        quitting = {"ok": True, "version": "0.5.0", "quitting": True}  # a newer client asked
        result, request, popen, _ = self.ensure([quitting, quitting, None, None, self.NEW])
        self.assertEqual(result, self.NEW)
        request.assert_not_called()
        popen.assert_called_once()

    def test_no_uv_keeps_using_the_old_server(self):
        with mock.patch.object(cs, "VERSION", "0.5.0"), \
                mock.patch.object(cs, "server_health", return_value=self.OLD), \
                mock.patch.object(cs.shutil, "which", return_value=None):
            self.assertEqual(cs.ensure_server(self.data), self.OLD)
        with mock.patch.object(cs, "server_health", return_value=None), \
                mock.patch.object(cs.shutil, "which", return_value=None), \
                self.assertRaises(RuntimeError):
            cs.ensure_server(self.data)

    def test_after_an_overrun_queued_workers_do_not_wait_again(self):
        (self.data / "retire-overran").touch()
        result, request, popen, logged = self.ensure([self.OLD, self.OLD])
        self.assertEqual(result, self.OLD)
        request.assert_called_once()  # /quit is still asked, harmlessly
        popen.assert_not_called()
        logged.assert_not_called()

    def test_speech_refused_twice_is_logged(self):
        with mock.patch.object(cs, "ensure_server") as ensure, \
                mock.patch.object(cs, "request", return_value=(503, b"")) as request, \
                mock.patch.object(cs, "log_error") as logged:
            cs.send_to_server(self.data, "hi", {"voice": "v", "speed": 1.0}, "s1")
        self.assertEqual((ensure.call_count, request.call_count), (2, 2))
        self.assertIn("speech dropped", logged.call_args.args[1])

    def test_speech_refused_once_is_sent_again_to_the_new_server(self):
        # the server began quitting after the health check; ensure_server then waits for it
        with mock.patch.object(cs, "ensure_server") as ensure, \
                mock.patch.object(cs, "request", side_effect=[(503, b""), (202, b"")]) as request, \
                mock.patch.object(cs, "log_error") as logged:
            cs.send_to_server(self.data, "hi", {"voice": "v", "speed": 1.0}, "s1", at=7.0)
        self.assertEqual(ensure.call_count, 2)
        self.assertEqual(request.call_args_list[0], request.call_args_list[1])  # same body, same "at"
        logged.assert_not_called()

    def test_server_from_before_quit_existed_is_used_at_once(self):
        old = {"ok": True}
        result, request, popen, _ = self.ensure([old, old], quit_status=400)
        self.assertEqual(result, old)
        request.assert_called_once()
        popen.assert_not_called()

    def test_drain_past_the_wait_is_logged_and_nothing_starts(self):
        with mock.patch.object(cs, "RETIRE_WAIT", 0):
            result, _, popen, logged = self.ensure([self.OLD, self.OLD])
        self.assertEqual(result, self.OLD)
        popen.assert_not_called()
        self.assertIn("still draining", logged.call_args.args[1])
        self.assertTrue((self.data / "retire-overran").exists())

    def test_say_out_refused_once_is_sent_again_to_the_new_server(self):
        args = argparse.Namespace(data_dir=str(self.data), out=str(self.data / "x.wav"), text=["hi"],
                                  voice=None, speed=None, summarize=None, summary_model=None)
        with mock.patch.object(cs, "ensure_server") as ensure, \
                mock.patch.object(cs, "request", side_effect=[(503, b"quitting"), (200, b"RIFF")]), \
                contextlib.redirect_stdout(io.StringIO()):
            cs.cmd_say(args)
        self.assertEqual(ensure.call_count, 2)
        self.assertEqual((self.data / "x.wav").read_bytes(), b"RIFF")

    def test_status_shows_both_versions_and_quitting(self):
        args = argparse.Namespace(data_dir=str(self.data))
        for health, expected in (({**NEW_HEALTH, "quitting": True}, "0.5.0 (quitting); this client 0.5.0"),
                                 ({"ok": True}, "unknown (older than 0.5.0); this client 0.5.0")):
            out = io.StringIO()
            with mock.patch.object(cs, "VERSION", "0.5.0"), \
                    mock.patch.object(cs, "server_health", return_value=health), \
                    contextlib.redirect_stdout(out):
                cs.cmd_status(args)
            self.assertIn(f"version:     {expected}", out.getvalue())

    def test_another_worker_replaced_it_while_this_one_waited_for_the_lock(self):
        result, request, popen, _ = self.ensure([self.OLD, self.NEW])
        self.assertEqual(result, self.NEW)
        request.assert_not_called()
        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
