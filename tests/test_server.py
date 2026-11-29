"""Tests for scripts/server.py with Kokoro stubbed out: no model, no audio, no uv.

Run: python3 -m unittest discover tests
"""

import contextlib
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# server.py imports numpy and kokoro_onnx at the top; stub them when absent so
# the tests run on a bare python3 like the client's.
for name in ("numpy", "kokoro_onnx"):
    try:
        __import__(name)
    except ImportError:
        stub = types.ModuleType(name)
        stub.Kokoro = object
        stub.ndarray = object
        sys.modules[name] = stub

import claude_speak  # noqa: E402  (stdlib only; its unix-socket HTTP connection)
import server  # noqa: E402


class SplitChunksTest(unittest.TestCase):
    def test_short_text_is_one_chunk(self):
        self.assertEqual(server.split_chunks("One. Two!"), ["One. Two!"])

    def test_first_alone_keeps_the_first_sentence_in_its_own_chunk(self):  # US-006: urgent starts sooner
        line = "Claude wants to run a command. Claude describes it as: Create a file. Approve?"
        self.assertEqual(server.split_chunks(line, first_alone=True),
                         ["Claude wants to run a command.", "Claude describes it as: Create a file. Approve?"])
        self.assertEqual(server.split_chunks(line), [line])  # other speech is packed as before
        self.assertEqual(server.split_chunks("Claude wants to use Edit.", first_alone=True),
                         ["Claude wants to use Edit."])
        self.assertEqual(server.split_chunks("  ", first_alone=True), [])

    def test_long_text_splits_at_sentences_under_the_limit(self):
        sentence = "This is a sentence of moderate length."
        chunks = server.split_chunks(" ".join([sentence] * 20))
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), server.CHUNK_CHARS)
            self.assertTrue(chunk.endswith("."))

    def test_newlines_split_and_blanks_vanish(self):
        self.assertEqual(server.split_chunks("\n  a\n\n b  \n"), ["a b"])

    def test_empty(self):
        self.assertEqual(server.split_chunks("   "), [])

    def test_a_long_sentence_splits_at_commas_and_semicolons_not_colons(self):
        clause = "reading the server code and its tests"
        long = ", ".join([clause] * 3) + "; " + ", ".join([clause] * 3) + "."
        chunks = server.split_chunks(f"claude speak: {long}")
        self.assertEqual(" ".join(chunks), f"claude speak: {long}")  # nothing lost or reordered
        self.assertGreater(len(chunks), 2)
        self.assertTrue(chunks[0].startswith("claude speak: "))  # a label is never a chunk alone
        for chunk in chunks:
            self.assertLessEqual(len(chunk), server.CHUNK_CHARS + 1)  # _pack's joining space

    def test_a_long_piece_with_no_break_stays_whole(self):
        self.assertEqual(server.split_chunks("x" * 100 + ". Next."), ["x" * 100 + ".", "Next."])


def speaker() -> "server.Speaker":
    """A Speaker with queue state only: no Kokoro, player or playback thread."""
    sp = server.Speaker.__new__(server.Speaker)
    sp.state_lock = threading.Lock()
    sp.wake = threading.Condition(sp.state_lock)
    sp.queue, sp.current, sp.proc, sp.warm_proc = [], None, None, None
    sp.last_seen, sp.busy_until = {}, 0.0
    sp.clips, sp.last_clip = {}, ""
    sp.voices = {"af_heart", "bm_george"}
    return sp


class SpeakerQueueTest(unittest.TestCase):
    def test_newer_speech_from_a_session_replaces_its_queued_speech(self):
        sp = speaker()
        sp.speak("old", "bm_george", 1.0, session="a")
        sp.speak("other", "bm_george", 1.0, session="b")
        sp.speak("new", "bm_george", 1.0, session="a")
        self.assertEqual([(j.session, j.text.split(": ")[-1]) for j in sp.queue],
                         [("b", "other"), ("a", "new")])

    def test_newer_speech_cancels_the_session_s_current_job(self):
        sp = speaker()
        sp.current = server.Job("a", "playing", "bm_george", 1.0)
        sp.speak("new", "bm_george", 1.0, session="a")
        self.assertTrue(sp.current.cancelled)

    def test_label_prefix_only_when_another_session_is_active(self):
        sp = speaker()
        sp.speak("alone", "bm_george", 1.0, session="a", label="claude-speak")
        self.assertEqual(sp.queue[-1].text, "alone")
        sp.speak("hello", "bm_george", 1.0, session="b", label="agent_avatar")
        self.assertEqual(sp.queue[-1].text, "agent avatar: hello")

    def test_stop_clears_everything(self):
        sp = speaker()
        sp.speak("one", "bm_george", 1.0, session="a")
        sp.speak("two", "bm_george", 1.0, session="b")
        jobs = list(sp.queue)
        sp.stop()
        self.assertEqual(sp.queue, [])
        self.assertTrue(all(j.cancelled for j in jobs))

    def test_stop_with_session_leaves_other_sessions(self):
        sp = speaker()
        sp.current = server.Job("a", "playing", "bm_george", 1.0)
        sp.speak("b talks", "bm_george", 1.0, session="b")
        sp.queue.append(server.Job("a", "queued", "bm_george", 1.0))
        sp.stop("a")
        self.assertTrue(sp.current.cancelled)
        self.assertEqual([j.session for j in sp.queue], ["b"])
        self.assertFalse(sp.queue[0].cancelled)

    def test_unknown_voice_falls_back(self):
        sp = speaker()
        self.assertEqual(sp.resolve_voice("bm_george"), "bm_george")
        self.assertEqual(sp.resolve_voice("xx_nobody"), "af_heart")


@contextlib.contextmanager
def private_tmp():
    """Temp WAVs go to a fresh dir, so a real claude-speak server writing to /tmp can't interfere."""
    tmp = Path(tempfile.mkdtemp())
    with mock.patch.object(tempfile, "tempdir", str(tmp)):
        yield tmp


def wait_until(cond, timeout: float = 5.0) -> bool:
    """Poll cond() until true or timeout; background cleanup takes a moment on a busy machine."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


class ReplayTest(unittest.TestCase):
    """Samples are opaque to the replay logic, so plain strings stand in for numpy arrays."""

    def remembered(self, sp, session, chunks=("c1", "c2")):
        sp._remember(server.Job(session, "text", "bm_george", 1.0), list(chunks), 24000)

    def test_replay_plays_stored_chunks_without_synthesis(self):
        sp = speaker()
        sp.synth = mock.Mock(side_effect=AssertionError("synthesised on replay"))
        self.remembered(sp, "a")
        self.assertTrue(sp.replay())
        self.assertEqual(list(sp._audio(sp.queue[0])), [("c1", 24000), ("c2", 24000)])

    def test_replay_goes_first_and_interrupts_the_current_clip(self):
        sp = speaker()
        self.remembered(sp, "a")
        sp.current = server.Job("b", "playing", "bm_george", 1.0)
        sp.speak("queued", "bm_george", 1.0, session="c")
        self.assertTrue(sp.replay("a"))
        self.assertTrue(sp.current.cancelled)
        self.assertEqual([(j.session, j.clip is not None) for j in sp.queue], [("a", True), ("c", False)])

    def test_nothing_stored_or_unknown_session(self):
        sp = speaker()
        self.assertFalse(sp.replay())
        self.remembered(sp, "a")
        self.assertFalse(sp.replay("b"))
        self.assertEqual(sp.queue, [])

    def test_default_is_the_most_recent_session(self):
        sp = speaker()
        self.remembered(sp, "a", ["a1"])
        self.remembered(sp, "b", ["b1"])
        sp.replay()
        self.assertEqual(sp.queue[0].clip.chunks, ["b1"])
        sp.replay("a")
        self.assertEqual(sp.queue[0].clip.chunks, ["a1"])

    def test_only_fully_made_speech_is_kept_even_if_stopped(self):
        sp = speaker()
        long_text = "One sentence of a longer reply, padded out to fill space. " * 10
        self.assertGreater(len(server.split_chunks(long_text)), 1)
        sp._remember(server.Job("a", long_text, "bm_george", 1.0, cancelled=True), ["x"], 24000)
        sp._remember(server.Job("a", "text", "bm_george", 1.0), [], 24000)
        self.assertEqual(sp.clips, {})
        stopped = server.Job("a", "Short reply.", "bm_george", 1.0, cancelled=True)
        sp._remember(stopped, ["whole"], 24000)
        self.assertEqual(sp.clips["a"].chunks, ["whole"])

    def test_speech_already_stopped_or_superseded_is_not_restarted(self):
        sp = speaker()
        self.remembered(sp, "a", ["stored"])
        sp.current = server.Job("a", "Outdated reply.", "bm_george", 1.0, cancelled=True, made=["old"])
        self.assertTrue(sp.replay())
        self.assertEqual(sp.queue[0].clip.chunks, ["stored"])

    def test_stale_sessions_are_dropped(self):
        sp = speaker()
        self.remembered(sp, "old")
        sp.clips["old"].stored_at -= server.REPLAY_KEEP + 1
        self.remembered(sp, "new")
        self.assertEqual(set(sp.clips), {"new"})

    def test_speech_still_being_made_restarts_from_the_top_not_an_older_clip(self):
        sp = speaker()
        self.remembered(sp, "a", ["older"])
        long_text = " ".join(f"Sentence {i} of a long question, padded out to fill space." for i in range(12))
        sp.current = server.Job("a", long_text, "bm_george", 1.2, made=["c1"], rate=24000)
        self.assertTrue(sp.replay())
        self.assertTrue(sp.current.cancelled)
        job = sp.queue[0]
        self.assertEqual((job.session, job.voice, job.speed, job.clip.chunks), ("a", "bm_george", 1.2, ["c1"]))
        sp.synth = mock.Mock(side_effect=lambda chunk, *_: (chunk, 24000))
        audio = list(sp._audio(job))
        chunks = server.split_chunks(long_text)
        self.assertGreater(len(chunks), 1)
        # The made chunk plays as is; only the rest is synthesised.
        self.assertEqual(audio, [("c1", 24000)] + [(c, 24000) for c in chunks[1:]])
        self.assertEqual(sp.synth.call_count, len(chunks) - 1)

    def test_fully_made_speech_restarts_without_synthesis(self):
        sp = speaker()
        sp.synth = mock.Mock(side_effect=AssertionError("synthesised on replay"))
        sp.current = server.Job("b", "Short.", "bm_george", 1.0, made=["b1"], rate=24000)
        self.assertTrue(sp.replay())
        self.assertEqual(list(sp._audio(sp.queue[0])), [("b1", 24000)])

    def test_a_replay_playing_restarts_with_all_its_chunks(self):
        sp = speaker()
        self.remembered(sp, "a", ["a1", "a2"])
        sp.replay()
        sp.current = sp.queue.pop(0)
        sp.current.made = ["a1"]  # only its first chunk has been produced so far
        sp.replay()
        self.assertEqual(sp.queue[0].clip.chunks, ["a1", "a2"])

    def test_a_finished_restart_is_kept_as_the_last_thing_said(self):
        sp = speaker()
        self.remembered(sp, "a", ["older"])
        restart = server.Job("a", "text", "bm_george", 1.0, clip=server.Clip(["c1"], 24000, 0), replay=True)
        sp._remember(restart, ["c1", "c2"], 24000)
        self.assertEqual(sp.clips["a"].chunks, ["c1", "c2"])

    def test_asking_for_another_session_ignores_the_current_speech(self):
        sp = speaker()
        self.remembered(sp, "a", ["a1"])
        sp.current = server.Job("b", "Now.", "bm_george", 1.0)
        self.assertTrue(sp.replay("a"))
        self.assertEqual(sp.queue[0].clip.chunks, ["a1"])

    def test_a_double_tap_plays_once(self):
        sp = speaker()
        self.remembered(sp, "a")
        sp.speak("queued", "bm_george", 1.0, session="c")
        sp.replay()
        sp.replay()
        self.assertEqual([j.replay for j in sp.queue], [True, False])

    def test_a_double_tap_after_the_replay_started_is_ignored(self):
        sp = speaker()
        self.remembered(sp, "a", ["a1", "a2"])
        sp.replay()
        sp.current = sp.queue.pop(0)
        sp.current.started = time.time()  # just picked up by the playback loop
        self.assertTrue(sp.replay())
        self.assertFalse(sp.current.cancelled)
        self.assertEqual(sp.queue, [])

    def test_a_later_press_restarts_the_replay(self):
        sp = speaker()
        self.remembered(sp, "a", ["a1", "a2"])
        sp.replay()
        sp.current = sp.queue.pop(0)
        sp.current.started = time.time() - server.DOUBLE_TAP - 0.1
        self.assertTrue(sp.replay())
        self.assertTrue(sp.current.cancelled)
        self.assertEqual(sp.queue[0].clip.chunks, ["a1", "a2"])

    def test_clips_older_than_the_keep_time_are_not_replayed(self):
        sp = speaker()
        self.remembered(sp, "a")
        sp.clips["a"].stored_at -= server.REPLAY_KEEP + 1
        self.assertFalse(sp.replay())

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_playback_stores_the_samples_without_the_lead_in(self):
        np = server.np
        sp = speaker()
        made = [np.ones(10, np.float32), np.full(5, 2, np.float32)]
        sp.player, sp.lead_in = ["true"], lambda: 0.5
        sp.synth = mock.Mock(side_effect=[(made[0], 24000), (made[1], 24000)])
        played = []
        sp._spawn = lambda path, fields=None: played.append(Path(path).stat().st_size)
        sp._reap = lambda proc: None
        sp._run(server.Job("a", "One sentence. " * 10, "bm_george", 1.0))  # two chunks
        self.assertEqual(len(played), 2)
        clip = sp.clips["a"]
        self.assertEqual((len(clip.chunks), clip.rate), (2, 24000))
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(clip.chunks, made)))

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_cancelled_job_does_not_wait_for_synthesis_in_flight(self):
        np = server.np
        sp = speaker()
        job = server.Job("a", "One sentence. " * 30, "bm_george", 1.0)
        release, first = threading.Event(), [True]

        def synth(*_):
            if not first[0]:
                release.wait(30)  # the second chunk is far slower than the join below
            first[0] = False
            return np.ones(10, np.float32), 24000

        def spawn(path, fields=None):
            job.cancelled = True  # stopped while its first chunk plays
        sp.player, sp.lead_in, sp.synth = ["true"], lambda: 0.0, synth
        sp._spawn, sp._reap = spawn, lambda proc: None
        with private_tmp() as tmp:
            runner = threading.Thread(target=sp._run, args=(job,))
            runner.start()
            runner.join(5)
            self.assertFalse(runner.is_alive(), "_run waited for the slow chunk")
            release.set()
            self.assertTrue(wait_until(lambda: not any(tmp.iterdir())), "leftover temp files")

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_playback_waits_for_a_slow_chunk_when_nothing_is_cancelled(self):
        np = server.np
        sp = speaker()
        job = server.Job("a", "One sentence of a longer reply, padded out. " * 12, "bm_george", 1.0)
        n = len(server.split_chunks(job.text))
        self.assertGreater(n, 1)
        calls = []

        def synth(*_):
            if calls:
                time.sleep(0.2)  # later chunks take several 50 ms polls to make
            calls.append(1)
            return np.ones(10, np.float32), 24000
        played = []
        sp.player, sp.lead_in, sp.synth = ["true"], lambda: 0.0, synth
        sp._spawn, sp._reap = lambda path, fields=None: played.append(path), lambda proc: None
        sp._run(job)
        self.assertEqual(len(played), n)

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_files_queued_by_a_cancelled_job_are_deleted(self):
        np = server.np
        sp = speaker()
        # Long enough that the producer blocks on the full queue before making every chunk.
        job = server.Job("a", "One sentence of a longer reply, padded out. " * 60, "bm_george", 1.0)
        self.assertGreater(len(server.split_chunks(job.text)), 6)
        spawned = []

        def spawn(path, fields=None):
            spawned.append(path)
            time.sleep(0.3)  # the producer fills the queue meanwhile
            job.cancelled = True
        sp.player, sp.lead_in = ["true"], lambda: 0.0
        sp.synth = lambda *_: (np.ones(10, np.float32), 24000)
        sp._spawn, sp._reap = spawn, lambda proc: None
        with private_tmp() as tmp:
            sp._run(job)
            self.assertEqual(len(spawned), 1)
            self.assertTrue(wait_until(lambda: not any(tmp.iterdir())), "leftover temp files")
        self.assertNotIn("a", sp.clips)  # cut off before all its chunks were made

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_fully_made_speech_stopped_while_queued_chunks_wait_is_kept(self):
        np = server.np
        sp = speaker()
        job = server.Job("a", "I am reading the server code and its tests now. " * 4, "bm_george", 1.0)
        n = len(server.split_chunks(job.text))
        self.assertEqual(n, 4)  # one playing, two queued, the last made and waiting to be queued

        def spawn(path, fields=None):
            time.sleep(0.3)
            job.cancelled = True
        sp.player, sp.lead_in = ["true"], lambda: 0.0
        sp.synth = lambda *_: (np.ones(10, np.float32), 24000)
        sp._spawn, sp._reap = spawn, lambda proc: None
        sp._run(job)
        self.assertEqual(len(sp.clips["a"].chunks), n)

    def test_at_most_the_session_cap_is_kept_oldest_first_out(self):
        sp = speaker()
        for i in range(server.REPLAY_SESSIONS + 2):
            self.remembered(sp, f"s{i}")
            sp.clips[f"s{i}"].stored_at -= server.REPLAY_SESSIONS + 2 - i  # s0 is the oldest
        self.assertEqual(len(sp.clips), server.REPLAY_SESSIONS)
        self.assertNotIn("s0", sp.clips)
        self.assertNotIn("s1", sp.clips)
        self.assertIn(f"s{server.REPLAY_SESSIONS + 1}", sp.clips)

    def test_synthesis_stops_when_the_job_is_cancelled(self):
        sp = speaker()
        job = server.Job("a", "One sentence. " * 40, "bm_george", 1.0)

        def synth(*_):
            job.cancelled = True
            return "s", 24000
        sp.synth = synth
        self.assertEqual(len(list(sp._audio(job))), 1)

    def test_synthesis_stops_when_the_job_is_preempted(self):
        sp = speaker()
        job = server.Job("a", "One sentence. " * 40, "bm_george", 1.0)

        def synth(*_):
            job.preempt = True  # a question arrived: don't hold the synth lock for more chunks
            return "s", 24000
        sp.synth = synth
        self.assertEqual(len(list(sp._audio(job))), 1)


THREE_CHUNKS = "One sentence. " * 15  # split_chunks: three chunks


class LanesTest(unittest.TestCase):
    """Priority lanes (US-005): order, preemption, resume and stale status lines."""

    def playing(self, sp, session, priority, **kw):
        sp.current = server.Job(session, "now", "bm_george", 1.0, priority=priority, **kw)
        sp.proc = mock.Mock(**{"poll.return_value": None})
        return sp.current

    def lanes(self, sp):
        return [(j.session, j.priority) for j in sp.queue]

    def test_unknown_or_missing_priority_is_normal(self):
        sp = speaker()
        for i, value in enumerate([None, "bogus", 7, ["urgent"], "low", "urgent"]):
            sp.speak("hi", "bm_george", 1.0, f"s{i}", priority=value)
        self.assertEqual([j.priority for j in sp.queue], [0, 1, 1, 1, 1, 2])

    def test_hook_time_falls_back_to_now(self):
        now = 1000.0
        for value in [None, "x", float("inf"), float("nan"), now + 60, [1], 10 ** 400]:
            self.assertEqual(server.hook_time(value, now), now, value)
        self.assertEqual(server.hook_time("990.5", now), 990.5)

    def test_a_huge_hook_time_is_queued_as_now_not_an_error(self):
        sp = speaker()
        sp.speak("hi", "bm_george", 1.0, "a", priority="low", at=10 ** 400)  # JSON can carry it
        self.assertEqual(len(sp.queue), 1)
        self.assertLess(abs(sp.queue[0].at - time.time()), 5)

    def test_lanes_in_order_first_come_first_served_within_a_lane(self):
        sp = speaker()
        self.playing(sp, "z", server.PRIORITIES["urgent"])
        for session, priority in [("a", "low"), ("b", "normal"), ("c", "urgent"), ("d", "normal")]:
            sp.speak("hi", "bm_george", 1.0, session, priority=priority)
        self.assertEqual(self.lanes(sp), [("c", 0), ("b", 1), ("d", 1), ("a", 2)])

    def test_a_replay_goes_before_questions(self):
        sp = speaker()
        sp.clips["a"], sp.last_clip = server.Clip(["s"], 24000, time.time()), "a"
        sp.speak("question", "bm_george", 1.0, "b", priority="urgent")
        self.assertTrue(sp.replay("a"))
        sp.speak("question", "bm_george", 1.0, "c", priority="urgent")
        self.assertEqual(self.lanes(sp), [("a", -1), ("b", 0), ("c", 0)])

    def test_another_session_cuts_a_status_line_at_once(self):
        for priority in ("urgent", "normal"):
            sp = speaker()
            cur = self.playing(sp, "a", server.LOW)
            sp.speak("hi", "bm_george", 1.0, "b", priority=priority)
            self.assertTrue(cur.cancelled, priority)
            sp.proc.terminate.assert_called_once()
            self.assertEqual(self.lanes(sp), [("b", server.PRIORITIES[priority])])

    def test_a_question_waits_for_the_reply_s_chunk_boundary(self):
        sp = speaker()
        cur = self.playing(sp, "a", server.NORMAL)
        sp.speak("question", "bm_george", 1.0, "b", priority="urgent")
        self.assertTrue(cur.preempt)
        self.assertFalse(cur.cancelled)
        sp.proc.terminate.assert_not_called()

    def test_a_question_s_first_chunk_is_made_while_the_reply_finishes_its_chunk(self):
        sp = speaker()
        self.playing(sp, "a", server.NORMAL)
        sp.synth = mock.Mock(side_effect=lambda chunk, *_, **__: (f"made {chunk}", 24000))
        sp.last_seen["b"] = sp.last_seen["c"] = time.time()  # others active: the label is spoken
        text = "Question from session B. Which option do you want, the first or the second?"
        sp.speak(text, "bf_emma", 1.0, "b", "my-proj", priority="urgent")
        sp.speak("And this one?", "bf_emma", 1.0, "c", priority="urgent")
        question, second = sp.queue[0], sp.queue[1]
        self.assertTrue(question.prefetched.wait(5), "prefetch did not finish")
        self.assertIsNone(second.prefetched)  # only the question that plays next is prefetched
        first, *rest = server.split_chunks(f"my proj: {text}", first_alone=True)  # urgent
        self.assertEqual(first, "my proj: Question from session B.")
        self.assertTrue(first.startswith("my proj: "))  # the label is part of the prefetched chunk
        self.assertEqual(question.clip.chunks, [f"made {first}"])
        # When the question plays, its first chunk is not synthesised again.
        self.assertEqual([c for c, _ in sp._audio(question)], [f"made {first}"] + [f"made {c}" for c in rest])
        self.assertEqual(sp.synth.call_count, 1 + len(rest))

    def test_a_question_that_starts_early_waits_for_its_prefetch(self):
        sp = speaker()
        self.playing(sp, "a", server.NORMAL)
        release = threading.Event()

        def synth(chunk, *_, **__):
            release.wait(5)  # the prefetch is still synthesising when the question starts
            return f"made {chunk}", 24000
        sp.synth = mock.Mock(side_effect=synth)
        sp.speak("Which option?", "bf_emma", 1.0, "b", priority="urgent")
        question = sp.queue[0]
        got = []
        runner = threading.Thread(target=lambda: got.extend(sp._audio(question)))
        runner.start()
        time.sleep(0.1)
        # Only the prefetch is synthesising: the question waits instead of making chunk 1 too.
        self.assertEqual(sp.synth.call_count, 1)
        release.set()
        runner.join(5)
        self.assertEqual(got, [("made Which option?", 24000)])
        self.assertEqual(sp.synth.call_count, 1)

    def test_no_prefetch_for_a_status_line_cut_or_a_question_cancelled_meanwhile(self):
        sp = speaker()
        self.playing(sp, "a", server.LOW)
        sp.speak("Which option?", "bf_emma", 1.0, "b", priority="urgent")
        self.assertIsNone(sp.queue[0].prefetched)  # the status line was cut: it plays at once
        for cancel_during_synth in (False, True):
            question = server.Job("b", "Which option?", "bf_emma", 1.0, priority=0,
                                  cancelled=not cancel_during_synth, prefetched=threading.Event())

            def synth(*_, **__):
                question.cancelled = True  # e.g. session B was hushed while chunk 1 was made
                return "s", 24000
            sp.synth = mock.Mock(side_effect=synth)
            sp._prefetch(question)
            self.assertIsNone(question.clip)
            self.assertTrue(question.prefetched.is_set())  # its producer never waits forever
            self.assertEqual(sp.synth.call_count, int(cancel_during_synth))

    def test_a_prefetch_that_cannot_start_never_leaves_its_question_waiting(self):
        sp = speaker()
        self.playing(sp, "a", server.NORMAL)
        with mock.patch.object(server.threading.Thread, "start", side_effect=RuntimeError("limit")):
            sp.speak("Which option?", "bf_emma", 1.0, "b", priority="urgent")
        question = sp.queue[0]
        self.assertTrue(question.prefetched.is_set())  # its producer won't wait forever
        self.assertIsNone(sp.prefetcher)
        sp.synth = mock.Mock(side_effect=lambda chunk, *_, **__: (chunk, 24000))
        self.assertEqual([c for c, _ in sp._audio(question)], ["Which option?"])  # makes it itself

    def test_one_prefetch_worker_at_a_time_which_takes_the_newest_question(self):
        sp = speaker()
        self.playing(sp, "a", server.NORMAL)
        release = threading.Event()

        def synth(chunk, *_, unless=None):
            release.wait(5)  # the first prefetch is slow
            return None if unless and unless() else (f"made {chunk}", 24000)
        sp.synth = mock.Mock(side_effect=synth)
        sp.speak("First question?", "bf_emma", 1.0, "b", priority="urgent")
        first = sp.queue[0]
        worker = sp.prefetcher
        sp.speak("Second question?", "bf_emma", 1.0, "b", priority="urgent")  # replaces the first
        second = sp.queue[0]
        sp.speak("Third question?", "bf_emma", 1.0, "b", priority="urgent")  # replaces the second
        third = sp.queue[0]
        self.assertIs(sp.prefetcher, worker)  # no second thread started
        self.assertTrue(second.prefetched.is_set())  # replaced before its turn: never waits
        release.set()
        self.assertTrue(third.prefetched.wait(5))
        self.assertTrue(wait_until(lambda: sp.prefetcher is None))
        self.assertIsNone(first.clip)  # cancelled while it was being made
        self.assertIsNone(second.clip)
        self.assertEqual(third.clip.chunks, ["made Third question?"])

    def test_a_job_splits_its_text_once_for_its_chunk_count(self):
        job = server.Job("a", "One sentence. " * 15, "bm_george", 1.0)
        with mock.patch.object(server, "split_chunks", wraps=server.split_chunks) as split:
            self.assertEqual((job.chunk_count(), job.chunk_count()), (3, 3))
        split.assert_called_once()

    def test_synth_skips_a_job_cancelled_while_it_waited_for_the_lock(self):
        sp = speaker()
        sp.synth_lock, sp.kokoro = threading.Lock(), mock.Mock()
        sp.kokoro.create.return_value = ("s", 24000)
        self.assertIsNone(sp.synth("hi", "af_heart", 1.0, unless=lambda: True))
        sp.kokoro.create.assert_not_called()
        self.assertEqual(sp.synth("hi", "af_heart", 1.0, unless=lambda: False), ("s", 24000))
        self.assertEqual(sp.synth("hi", "af_heart", 1.0), ("s", 24000))

    def test_questions_and_replays_are_never_preempted_nor_a_lane_by_its_own(self):
        for priority, newcomer in [(0, "urgent"), (server.REPLAY_PRIORITY, "urgent"), (1, "normal")]:
            sp = speaker()
            cur = self.playing(sp, "a", priority)
            sp.speak("hi", "bm_george", 1.0, "b", priority=newcomer)
            self.assertFalse(cur.cancelled or cur.preempt, (priority, newcomer))

    def test_a_status_line_never_replaces_its_session_s_question_or_reply(self):
        sp = speaker()
        cur = self.playing(sp, "a", server.PRIORITIES["urgent"])
        sp.speak("status", "bm_george", 1.0, "a", priority="low")
        self.assertFalse(cur.cancelled)
        self.assertEqual(sp.queue, [])
        sp = speaker()
        self.playing(sp, "z", server.PRIORITIES["urgent"])
        sp.speak("reply", "bm_george", 1.0, "a")
        sp.speak("status", "bm_george", 1.0, "a", priority="low")
        self.assertEqual(self.lanes(sp), [("a", 1)])

    def test_a_replay_of_speech_being_made_keeps_its_chunks_and_needs_all_to_be_kept(self):
        sp = speaker()
        sentence = "I am reading the server code and its tests now."
        text = " ".join([sentence] * 3)
        self.assertEqual(server.split_chunks(text), [sentence] * 3)  # three chunks at 80
        self.playing(sp, "a", server.LOW, made=["s1"], rate=24000).text = text
        self.assertTrue(sp.replay("a"))
        job = sp.queue[0]
        sp.synth = mock.Mock(side_effect=lambda chunk, *_: (chunk, 24000))
        # The made first chunk plays as is; only the two others are synthesised.
        self.assertEqual([c for c, _ in sp._audio(job)], ["s1", sentence, sentence])
        sp._remember(job, ["s1"], 24000)
        self.assertNotIn("a", sp.clips)  # stopped after one of three chunks: not whole, not kept
        sp._remember(job, ["s1", "s2", "s3"], 24000)
        self.assertIn("a", sp.clips)

    def test_only_urgent_speech_splits_off_its_first_sentence(self):  # US-006
        sp = speaker()
        for session, lane in (("u", "urgent"), ("n", "normal"), ("l", "low")):
            sp.speak("First. Second.", "bm_george", 1.0, session, priority=lane)
        self.assertEqual({j.session: j.chunks() for j in sp.queue},
                         {"u": ["First.", "Second."], "n": ["First. Second."], "l": ["First. Second."]})

    def test_a_replay_of_urgent_speech_being_made_keeps_its_chunks(self):  # US-006
        sp = speaker()
        cur = self.playing(sp, "a", server.PRIORITIES["urgent"], made=["s1"], rate=24000, first_alone=True)
        cur.text = "Claude wants to run a command. Claude describes it as: Create a file. Approve?"
        self.assertTrue(sp.replay("a"))
        sp.synth = mock.Mock(side_effect=lambda chunk, *_: (chunk, 24000))
        # Packed as one chunk, the replay would think s1 was all of it and drop the rest.
        self.assertEqual([c for c, _ in sp._audio(sp.queue[0])],
                         ["s1", "Claude describes it as: Create a file. Approve?"])

    def test_urgent_speech_stopped_after_its_first_sentence_is_not_kept(self):  # US-006
        sp = speaker()
        job = server.Job("a", "First. Second.", "v", 1.0, first_alone=True)
        sp._remember(job, ["c1"], 24000)
        self.assertNotIn("a", sp.clips)  # one of two chunks
        sp._remember(job, ["c1", "c2"], 24000)
        self.assertIn("a", sp.clips)

    def test_a_stored_urgent_clip_replays_with_the_same_chunks(self):  # US-006, S7 fresh review
        sp = speaker()
        sp._remember(server.Job("a", "First. Second.", "v", 1.0, first_alone=True), ["c1", "c2"], 24000)
        self.assertTrue(sp.replay("a"))
        replay = sp.queue[0]
        self.assertEqual(replay.chunks(), ["First.", "Second."])  # the player texts line up with c1, c2
        sp.clips.clear()
        sp._remember(replay, ["c1"], 24000)
        self.assertNotIn("a", sp.clips)  # a replay stopped after one of two chunks is not whole

    def test_a_resumed_urgent_job_keeps_its_chunks(self):  # latent today: urgent is never preempted
        job = server.Job("a", "First. Second.", "v", 1.0, first_alone=True, made=["c1"], rate=24000, played=1)
        self.assertEqual(server.Speaker._resumed(job).chunks(), ["First.", "Second."])

    def test_a_question_still_replaces_its_session_s_status_line(self):
        sp = speaker()
        cur = self.playing(sp, "a", server.LOW)
        sp.speak("question", "bm_george", 1.0, "a", priority="urgent")
        self.assertTrue(cur.cancelled)

    def test_stale_status_lines_are_dropped_when_their_turn_comes(self):
        sp = speaker()
        now = time.time()
        sp.queue = [server.Job("a", "old", "v", 1.0, priority=server.LOW, at=now - 6),
                    server.Job("b", "fresh", "v", 1.0, priority=server.LOW, at=now - 1),
                    server.Job("c", "old reply", "v", 1.0, priority=server.NORMAL, at=now - 60),
                    server.Job("d", "old question", "v", 1.0, priority=0, at=now - 60),
                    server.Job("e", "end", "v", 1.0, at=now)]
        taken = []
        with sp.state_lock:
            while not taken or taken[-1] != "end":  # stops at "end" even if too much is dropped
                taken.append(sp._next().text)
        # Only status lines go stale: a resumed reply keeps its original hook time.
        self.assertEqual(taken, ["fresh", "old reply", "old question", "end"])

    def test_dropping_the_last_job_ends_busy(self):
        sp = speaker()
        sp.busy_until = time.time() + 3600
        sp.queue = [server.Job("a", "old", "v", 1.0, priority=server.LOW, at=time.time() - 6)]

        def take():
            with sp.state_lock:
                sp._next()
        threading.Thread(target=take, daemon=True).start()
        self.assertTrue(wait_until(lambda: sp.busy_until < time.time() + 60), "still busy")
        with sp.state_lock:
            sp.queue.append(server.Job("b", "next", "v", 1.0))
            sp.wake.notify()

    def run_job(self, sp, job, on_spawn=None):
        """Run job through _run with a fake player; return the played chunks' sample counts."""
        played = []

        def spawn(path, fields=None):
            played.append((Path(path).stat().st_size - 44) // 2)  # 16-bit mono WAV
            if on_spawn:
                on_spawn(len(played))
        sp._spawn, sp._reap = spawn, lambda proc: None
        sp._run(job)
        return played

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_preempted_reply_resumes_after_its_played_chunks_reusing_made_ones(self):
        np = server.np
        sp = speaker()
        sizes = iter([10, 11, 12, 99])
        sp.synth = mock.Mock(side_effect=lambda *_: (np.ones(next(sizes), np.float32), 24000))
        sp.player, sp.lead_in = ["true"], lambda: 0.0
        job = server.Job("a", THREE_CHUNKS, "bm_george", 1.0)

        def preempt(n):
            self.assertTrue(wait_until(lambda: len(job.made) == 3), "chunks not made")
            job.preempt = True  # a question from another session, while chunk 1 plays
        with private_tmp() as tmp:
            self.assertEqual(self.run_job(sp, job, preempt), [10])
            self.assertEqual(self.lanes(sp), [("a", server.NORMAL)])
            rest = sp.queue.pop(0)
            self.assertEqual(self.run_job(sp, rest), [11, 12])
            self.assertTrue(wait_until(lambda: not any(tmp.iterdir())), "leftover temp files")
        self.assertEqual(sp.synth.call_count, 3)
        self.assertEqual([len(c) for c in sp.clips["a"].chunks], [10, 11, 12])

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_resume_synthesises_only_the_chunks_not_made(self):
        np = server.np
        sp = speaker()
        sp.synth = mock.Mock(side_effect=lambda *_: (np.ones(20, np.float32), 24000))
        sp.player, sp.lead_in = ["true"], lambda: 0.0
        job = server.Job("a", THREE_CHUNKS, "bm_george", 1.0, played=1,
                         clip=server.Clip([np.ones(10, np.float32)] * 2, 24000, time.time()))
        job.made = job.clip.chunks[:1]
        self.assertEqual(self.run_job(sp, job), [10, 20])
        self.assertEqual(sp.synth.call_count, 1)
        self.assertEqual(job.played, 3)

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_reply_resumes_when_its_producer_stopped_before_the_next_chunk(self):
        np = server.np
        sp = speaker()
        sp.player, sp.lead_in = ["true"], lambda: 0.0
        job = server.Job("a", THREE_CHUNKS, "bm_george", 1.0)
        stopped = threading.Event()

        def audio(j):  # the producer stops at the preempt check with nothing queued (_audio)
            try:
                yield np.ones(10, np.float32), 24000
                wait_until(lambda: j.preempt)
            finally:
                stopped.set()

        def preempt(n):
            job.preempt = True  # while chunk 1 plays, before the producer reaches chunk 2
            stopped.wait(5)
            time.sleep(0.05)  # the producer's end marker is queued before chunk 1 ends
        sp._audio = audio
        before = set(threading.enumerate())
        with private_tmp():
            self.assertEqual(self.run_job(sp, job, preempt), [10])
        self.assertEqual(self.lanes(sp), [("a", server.NORMAL)])  # the rest is not lost
        self.assertEqual(sp.queue[0].played, 1)
        self.assertTrue(wait_until(lambda: not [t for t in threading.enumerate()
                                                if t not in before and "drain" in t.name]),
                        "a drain thread was left waiting for an end marker it will never get")

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_no_resume_when_preempted_during_the_last_chunk_or_then_cancelled(self):
        np = server.np
        for text, cancel in [("One short sentence.", False), (THREE_CHUNKS, True)]:
            sp = speaker()
            sp.synth = mock.Mock(side_effect=lambda *_: (np.ones(10, np.float32), 24000))
            sp.player, sp.lead_in = ["true"], lambda: 0.0
            job = server.Job("a", text, "bm_george", 1.0)

            def preempt(n):
                job.preempt = True
                job.cancelled = cancel  # e.g. the same session spoke again before the boundary
            with private_tmp():
                self.assertEqual(len(self.run_job(sp, job, preempt)), 1)
            self.assertEqual(sp.queue, [], text[:10])


# Writes the CLAUDE_SPEAK_* variables of each run it is started for to <dir>/<n>.json.
FAKE_PLAYER = """
import json, os, sys
out = sys.argv[1]
fields = {k: v for k, v in os.environ.items() if k.startswith("CLAUDE_SPEAK_")}
with open(os.path.join(out, "%03d.json" % len(os.listdir(out))), "w") as fh:
    json.dump(fields, fh)
"""


class PlayerContractTest(unittest.TestCase):
    """What each player run carries (US-034, docs/avatar-interface.md), through a real process."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.runs = self.dir / "runs"
        self.runs.mkdir()
        fake = self.dir / "fake_player.py"
        fake.write_text(FAKE_PLAYER)
        self.sp = speaker()
        # The fake takes the output dir, then (like every player) the WAV as its last argument.
        self.sp.player = [sys.executable, "-I", str(fake), str(self.runs)]
        self.sp.playing, self.sp.awake_since, self.sp.quiet_since = 0, 0.0, 0.0
        self.sp.lead_in = lambda: 0.5

    def played(self) -> list[dict]:
        return [json.loads(p.read_text()) for p in sorted(self.runs.iterdir())]

    def run_job(self, job, synth=None):
        np = server.np
        self.sp.synth = synth or (lambda *_: (np.ones(10, np.float32), 24000))
        with mock.patch.dict(os.environ, {"CLAUDE_SPEAK_DATA": "/session/one"}), private_tmp():
            self.sp._run(job)
        return self.played()

    def test_the_environment_has_every_field_capped_and_nul_free(self):
        env = server.player_env({"PATH": "/bin", "CLAUDE_SPEAK_VOICE": "x"},
                                {"text": "a\0b" + "t" * 3000, "mood": "m" * 100, "chunk": 2})
        self.assertEqual(env["PATH"], "/bin")
        self.assertNotIn("CLAUDE_SPEAK_VOICE", env)
        self.assertEqual({k for k in env if k.startswith("CLAUDE_SPEAK_")},
                         {f"CLAUDE_SPEAK_{n.upper()}" for n in server.PLAYER_FIELDS})
        self.assertEqual(env["CLAUDE_SPEAK_TEXT"][:3], "abt")
        self.assertEqual(len(env["CLAUDE_SPEAK_TEXT"]), server.TEXT_CAP)
        self.assertEqual(len(env["CLAUDE_SPEAK_MOOD"]), server.FIELD_CAP)
        self.assertEqual((env["CLAUDE_SPEAK_CHUNK"], env["CLAUDE_SPEAK_GESTURE"]), ("2", ""))

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_each_chunk_run_carries_its_fields_and_the_cue_only_on_chunk_one(self):
        job = server.Job("s1", THREE_CHUNKS, "bm_george", 1.0, mood="happy", gesture="ok",
                         persona="ma\0tilda")  # a NUL would make Popen refuse the environment
        runs = self.run_job(job)
        pieces = server.split_chunks(THREE_CHUNKS)
        self.assertEqual(len(runs), 3)
        for n, run in enumerate(runs, 1):
            self.assertEqual(run, {
                "CLAUDE_SPEAK_KIND": "speech", "CLAUDE_SPEAK_UTTERANCE": job.utterance,
                "CLAUDE_SPEAK_CHUNK": str(n), "CLAUDE_SPEAK_CHUNKS": "3",
                "CLAUDE_SPEAK_SESSION": "s1", "CLAUDE_SPEAK_PERSONA": "matilda",
                "CLAUDE_SPEAK_TEXT": pieces[n - 1],
                "CLAUDE_SPEAK_MOOD": "happy" if n == 1 else "",
                "CLAUDE_SPEAK_GESTURE": "ok" if n == 1 else "",
                "CLAUDE_SPEAK_LEAD_IN_MS": "500" if n == 1 else "0",
            })  # and the server's own CLAUDE_SPEAK_DATA is not among them

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_urgent_speech_reaches_the_player_with_its_first_sentence_alone(self):  # US-006
        job = server.Job("s1", "Claude wants to use Edit. Approve?", "bm_george", 1.0, first_alone=True)
        runs = self.run_job(job)
        self.assertEqual([(r["CLAUDE_SPEAK_CHUNK"], r["CLAUDE_SPEAK_CHUNKS"], r["CLAUDE_SPEAK_TEXT"]) for r in runs],
                         [("1", "2", "Claude wants to use Edit."), ("2", "2", "Approve?")])

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_resumed_reply_keeps_its_utterance_and_numbering_without_the_cue(self):
        np = server.np
        job = server.Job("s1", THREE_CHUNKS, "bm_george", 1.0, mood="happy", gesture="ok")
        job.made, job.rate, job.played = [np.ones(10, np.float32)], 24000, 1  # chunk 1 played
        runs = self.run_job(server.Speaker._resumed(job))
        self.assertEqual([r["CLAUDE_SPEAK_CHUNK"] for r in runs], ["2", "3"])
        self.assertEqual({r["CLAUDE_SPEAK_UTTERANCE"] for r in runs}, {job.utterance})
        self.assertEqual({r["CLAUDE_SPEAK_MOOD"] + r["CLAUDE_SPEAK_GESTURE"] for r in runs}, {""})
        self.assertEqual([r["CLAUDE_SPEAK_LEAD_IN_MS"] for r in runs], ["500", "0"])  # a resume wakes the output too

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_reply_preempted_in_run_resumes_with_the_same_utterance(self):
        job = server.Job("s1", THREE_CHUNKS, "bm_george", 1.0, mood="happy", gesture="ok")
        spawn = self.sp._spawn

        def preempting_spawn(path, fields=server.WARM_FIELDS):
            if fields.get("chunk") == 1:
                job.preempt = True  # a question from another session, while chunk 1 plays
            return spawn(path, fields)
        self.sp._spawn = preempting_spawn
        self.run_job(job)
        self.assertEqual([(j.session, j.played) for j in self.sp.queue], [("s1", 1)])
        runs = self.run_job(self.sp.queue.pop(0))
        self.assertEqual([r["CLAUDE_SPEAK_CHUNK"] for r in runs], ["1", "2", "3"])
        self.assertEqual({r["CLAUDE_SPEAK_UTTERANCE"] for r in runs}, {job.utterance})
        self.assertEqual([r["CLAUDE_SPEAK_MOOD"] for r in runs], ["happy", "", ""])

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_lone_surrogate_from_json_reaches_the_player_replaced(self):
        persona = json.loads('"\\ud800x"')  # valid JSON, not encodable: Popen would raise
        [run] = self.run_job(server.Job("s1", "Hi.", "bm_george", 1.0, persona=persona))
        self.assertEqual(run["CLAUDE_SPEAK_PERSONA"], "?x")

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_player_that_fails_to_start_drops_the_utterance_cleanly(self):
        self.sp.player = [str(self.dir / "no-such-player")]
        with mock.patch.object(server, "log") as log, private_tmp() as tmp:
            self.sp.synth = lambda *_: (server.np.ones(10, server.np.float32), 24000)
            self.sp._run(server.Job("s1", THREE_CHUNKS, "bm_george", 1.0))  # must not raise
            self.assertTrue(wait_until(lambda: not any(tmp.iterdir())), "leftover temp files")
        self.assertEqual(self.sp.playing, 0)
        self.assertIn("player failed to start", log.call_args.args[0])

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_player_that_exits_with_an_error_does_not_stop_the_utterance(self):
        fake = self.dir / "failing_player.py"
        fake.write_text(FAKE_PLAYER + "sys.exit(1)\n")
        self.sp.player[2] = str(fake)
        runs = self.run_job(server.Job("s1", THREE_CHUNKS, "bm_george", 1.0))
        self.assertEqual([r["CLAUDE_SPEAK_CHUNK"] for r in runs], ["1", "2", "3"])

    def test_a_job_that_raises_does_not_stop_the_playback_loop(self):
        sp, ran = speaker(), []

        def run(job):
            ran.append(job.text)
            if job.text == "bad":
                raise RuntimeError("boom")
        sp._run = run
        with mock.patch.object(server, "log") as log:
            threading.Thread(target=sp._loop, daemon=True).start()
            sp.speak("bad", "bm_george", 1.0, session="a")
            self.assertTrue(wait_until(lambda: ran == ["bad"]), ran)
            sp.speak("good", "bm_george", 1.0, session="b")
            self.assertTrue(wait_until(lambda: ran == ["bad", "good"]), ran)
        self.assertIn("boom", log.call_args.args[0])

    def test_a_warm_run_is_marked_and_carries_nothing_else(self):
        self.sp.silence, self.sp.closed = self.dir / "silence.wav", False
        self.sp.silence.write_bytes(b"")
        with mock.patch.dict(os.environ, {"CLAUDE_SPEAK_DATA": "/session/one"}):
            self.sp.warm()
            self.sp.warm_proc.wait(10)
        [run] = self.played()
        self.assertEqual(run, {f"CLAUDE_SPEAK_{n.upper()}": "" for n in server.PLAYER_FIELDS}
                         | {"CLAUDE_SPEAK_KIND": "warm", "CLAUDE_SPEAK_LEAD_IN_MS": "0"})

    @unittest.skipIf(not hasattr(server.np, "zeros"), "needs numpy (the stub has none)")
    def test_a_replay_is_a_new_utterance_with_the_text_and_cue_it_replays(self):
        np = server.np
        said = server.Job("s1", "Short reply.", "bm_george", 1.0, mood="sad", gesture="shrug",
                          persona="julia")
        self.sp._remember(said, [np.ones(10, np.float32)], 24000)
        self.assertTrue(self.sp.replay())
        [run] = self.run_job(self.sp.queue.pop(0), synth=mock.Mock(side_effect=AssertionError("synthesised")))
        self.assertNotEqual(run["CLAUDE_SPEAK_UTTERANCE"], said.utterance)
        self.assertEqual((run["CLAUDE_SPEAK_TEXT"], run["CLAUDE_SPEAK_MOOD"], run["CLAUDE_SPEAK_GESTURE"],
                          run["CLAUDE_SPEAK_PERSONA"]), ("Short reply.", "sad", "shrug", "julia"))

    def test_a_replay_of_the_speech_playing_keeps_its_text_and_cue(self):
        cur = self.sp.current = server.Job("s1", "Now.", "bm_george", 1.0, made=["c1"], rate=24000,
                                           mood="happy", gesture="ok", persona="david")
        self.assertTrue(self.sp.replay())
        job = self.sp.queue[0]
        self.assertNotEqual(job.utterance, cur.utterance)
        self.assertEqual((job.text, job.mood, job.gesture, job.persona), ("Now.", "happy", "ok", "david"))


class ServerSocketTest(unittest.TestCase):
    def test_only_the_user_can_connect_whatever_the_umask(self):
        tmp = tempfile.mkdtemp()
        old = os.umask(0o000)  # the most permissive umask a /tmp fallback could see
        try:
            srv = server.Server(os.path.join(tmp, "s.sock"), None, "model")
        finally:
            os.umask(old)
        try:
            self.assertEqual(os.stat(srv.server_address).st_mode & 0o777, 0o600)
            self.assertEqual(os.umask(old), old, "umask restored after bind")
        finally:
            srv.server_close()


class ReplayEndpointTest(unittest.TestCase):
    """POST /replay over a real unix socket, with a stand-in speaker."""

    def post(self, has_clip, body, endpoint="/replay"):
        fake = mock.Mock()
        fake.replay.return_value = has_clip
        path = os.path.join(tempfile.mkdtemp(), "s.sock")
        srv = server.Server(path, fake, "model")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            conn = claude_speak._UnixConnection(Path(path), 5)
            conn.request("POST", endpoint, body=json.dumps(body),
                         headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read()), fake
        finally:
            srv.shutdown()
            srv.server_close()

    def test_replays_the_session_asked_for(self):
        status, body, fake = self.post(True, {"session": "s1"})
        self.assertEqual((status, body), (200, {"ok": True}))
        fake.replay.assert_called_once_with("s1")

    def test_nothing_to_replay_is_404(self):
        status, body, fake = self.post(False, {})
        self.assertEqual((status, body), (404, {"error": "nothing to replay"}))
        fake.replay.assert_called_once_with("")

    def test_speak_passes_priority_and_hook_time_through(self):
        status, _, fake = self.post(True, {"text": "hi", "session": "s1", "priority": "urgent",
                                           "at": 12.5}, "/speak")
        self.assertEqual(status, 202)
        fake.speak.assert_called_once_with("hi", "af_heart", 1.0, "s1", "", "urgent", 12.5,
                                           "", "", "")

    def test_speak_passes_the_cue_and_persona_through_as_strings(self):
        status, _, fake = self.post(True, {"text": "hi", "mood": "happy", "gesture": "ok",
                                           "persona": 7}, "/speak")
        self.assertEqual(status, 202)
        self.assertEqual(fake.speak.call_args.args[-3:], ("happy", "ok", "7"))


class QuitTest(unittest.TestCase):
    """/health's version, POST /quit and the refusals while quitting (US-030), over a real
    unix socket with a Speaker that has queue state only."""

    def setUp(self):
        self.sp = speaker()
        self.sp.player = ["pw-play"]
        path = os.path.join(tempfile.mkdtemp(), "s.sock")
        self.srv = server.Server(path, self.sp, "model")
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self, method, endpoint, body=None):
        conn = claude_speak._UnixConnection(Path(self.srv.server_address), 5)
        conn.request(method, endpoint, body=json.dumps(body) if body is not None else None,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())

    def test_plugin_version_read_from_the_manifest(self):
        manifest = Path(tempfile.mkdtemp()) / "plugin.json"
        manifest.write_text('{"name": "claude-speak", "version": "1.2.3"}')
        self.assertEqual(server.plugin_version(manifest), "1.2.3")
        self.assertEqual(server.plugin_version(manifest.with_name("missing.json")), "")
        self.assertEqual(server.VERSION, json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"])

    def test_health_reports_version_and_quitting(self):
        _, body = self.call("GET", "/health")
        self.assertEqual((body["version"], body["quitting"]), (server.VERSION, False))
        self.assertEqual(self.call("POST", "/quit", {}), (202, {"ok": True}))
        self.assertTrue(self.call("GET", "/health")[1]["quitting"])
        self.assertTrue(self.srv.quit.is_set())
        self.assertTrue(self.sp.closed)

    def test_quitting_server_refuses_new_speech_but_still_stops(self):
        self.call("POST", "/quit", {})
        for endpoint in ("/speak", "/replay", "/warm"):
            self.assertEqual(self.call("POST", endpoint, {"text": "hi", "session": "s1"}),
                             (503, {"error": "quitting"}), endpoint)
        self.assertEqual(self.sp.queue, [])
        self.assertEqual(self.call("POST", "/synth", {"text": "hi"}), (503, {"error": "quitting"}))
        self.assertEqual(self.call("POST", "/stop", {})[0], 200)

    def test_health_says_quitting_once_an_idle_exit_has_begun(self):
        # No /quit: watch_idle closed the speaker and shutdown() is under way, so a client
        # waits for this server to go instead of sending speech it would refuse.
        self.sp.closed = True
        self.assertTrue(self.call("GET", "/health")[1]["quitting"])
        self.assertEqual(self.call("POST", "/speak", {"text": "hi"})[0], 503)


def fake_speaker(busy_until):
    return mock.Mock(busy_until=busy_until, state_lock=threading.Lock(), closed=False, synths=0)


class WatchIdleTest(unittest.TestCase):
    def watch(self, srv, speaker, idle_timeout=3600, drain_cap=3600):
        t = threading.Thread(target=server.watch_idle, args=(srv, speaker, idle_timeout),
                             kwargs={"tick": 0.05, "drain_tick": 0.01, "drain_cap": drain_cap},
                             daemon=True)
        t.start()
        return t

    def test_quit_on_an_idle_server_exits_at_once(self):
        srv = mock.Mock(quit=threading.Event(), last_used=time.time())
        srv.quit.set()
        self.watch(srv, fake_speaker(0.0)).join(2)
        srv.shutdown.assert_called_once()

    def test_quit_on_a_busy_server_waits_for_its_speech(self):
        srv = mock.Mock(quit=threading.Event(), last_used=time.time())
        speaker = fake_speaker(time.time() + 3600)  # queued or playing
        srv.quit.set()
        t = self.watch(srv, speaker)
        time.sleep(0.2)
        srv.shutdown.assert_not_called()
        self.assertFalse(speaker.closed)
        speaker.busy_until = time.time()  # the queue emptied
        t.join(2)
        srv.shutdown.assert_called_once()
        self.assertTrue(speaker.closed)

    def test_a_drain_past_the_cap_stops_the_speech_and_exits(self):
        srv = mock.Mock(quit=threading.Event(), last_used=time.time())
        speaker = fake_speaker(time.time() + 3600)  # a hung player: never finishes
        srv.quit.set()
        self.watch(srv, speaker, drain_cap=0.1).join(2)
        speaker.stop.assert_called_once_with()
        srv.shutdown.assert_called_once()
        self.assertTrue(speaker.closed)

    def test_a_synth_reply_in_flight_holds_the_exit(self):
        srv = mock.Mock(quit=threading.Event(), last_used=time.time())
        sp = fake_speaker(0.0)
        sp.synths = 1
        srv.quit.set()
        t = self.watch(srv, sp)
        time.sleep(0.2)
        srv.shutdown.assert_not_called()
        sp.synths = 0
        t.join(2)
        srv.shutdown.assert_called_once()

    def test_synth_request_counts_and_is_refused_once_closed(self):
        sp = speaker()
        with sp.synth_request():
            self.assertEqual(sp.synths, 1)
        self.assertEqual(sp.synths, 0)
        sp.close()
        with self.assertRaises(server.Closed), sp.synth_request():
            pass
        self.assertEqual(sp.synths, 0)

    def test_socket_removed_only_while_it_is_ours(self):
        path = Path(tempfile.mkdtemp()) / "s.sock"
        path.write_text("")
        inode = path.stat().st_ino
        replacement = path.with_name("new")
        replacement.write_text("")
        replacement.replace(path)  # a newer server bound the same path
        server.remove_socket(path, inode)
        self.assertTrue(path.exists())
        server.remove_socket(path, path.stat().st_ino)
        self.assertFalse(path.exists())
        server.remove_socket(path, 0)  # already gone: no error

    def test_a_closed_speaker_refuses_speech_and_replay(self):
        sp = speaker()
        sp.closed = True
        with self.assertRaises(server.Closed):
            sp.speak("hi", "bm_george", 1.0, session="a")
        with self.assertRaises(server.Closed):
            sp.replay("a")
        self.assertEqual(sp.queue, [])

    def test_no_quit_and_recent_use_keeps_running(self):
        srv = mock.Mock(quit=threading.Event(), last_used=time.time())
        t = self.watch(srv, fake_speaker(0.0))
        time.sleep(0.2)
        srv.shutdown.assert_not_called()
        srv.last_used = 0.0  # idle past the timeout
        t.join(2)
        srv.shutdown.assert_called_once()


class WatchDictationTest(unittest.TestCase):
    def test_stops_once_per_press_and_ignores_missing_file(self):
        state = Path(tempfile.mkdtemp()) / "state"
        stops = []
        threading.Thread(target=server.watch_dictation,
                         args=(state, lambda: stops.append(1), 0.005), daemon=True).start()

        def settle(text):
            if text is None:
                state.unlink(missing_ok=True)
            else:
                state.write_text(text)
            time.sleep(0.05)

        settle(None)
        settle("idle\n")
        self.assertEqual(stops, [])
        settle("recording\n")
        settle("")  # a write caught halfway is not idle
        settle("transcribing\n")
        self.assertEqual(len(stops), 1)
        settle("idle\n")
        settle("recording")
        self.assertEqual(len(stops), 2)


if __name__ == "__main__":
    unittest.main()
