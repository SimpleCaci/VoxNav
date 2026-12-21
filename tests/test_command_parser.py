import io
import unittest
from contextlib import redirect_stdout

import main
from command_parser import CommandParser
from config import FAST_MOUSE_STEP_PX
from state import AppState


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def record(*args):
            self.calls.append((name, *args))
        return record

    def handle_special_dictation_command(self, text):
        return False

    def launch_application(self, app_name):
        self.calls.append(("launch_application", app_name))
        return app_name == "notepad"


class CommandParserTests(unittest.TestCase):
    def make_parser(self):
        self.state = AppState()
        self.executor = FakeExecutor()
        self.events = []
        return CommandParser(
            self.state,
            self.executor,
            event_sink=lambda stage, message: self.events.append((stage, message)),
        )

    def test_exact_command_reports_pipeline(self):
        parser = self.make_parser()

        parser.handle_transcript("  COPY  ")

        self.assertEqual(self.executor.calls, [("send_hotkey", "ctrl+c")])
        self.assertEqual(
            [stage for stage, _ in self.events],
            ["heard", "matched", "executed"],
        )
        self.assertEqual(self.events[0][1], "copy")

    def test_start_dictation_enables_text_mode(self):
        parser = self.make_parser()
        self.assertFalse(self.state.dictation_mode_enabled)

        parser.handle_transcript("start dictation")

        self.assertTrue(self.state.dictation_mode_enabled)
        self.assertEqual(self.executor.calls, [])
        self.assertEqual(
            self.events,
            [
                ("heard", "start dictation"),
                ("matched", "dictation mode"),
                ("executed", "dictation mode enabled"),
            ],
        )

    def test_dictation_types_text_even_when_it_matches_a_command(self):
        parser = self.make_parser()
        parser.handle_transcript("dictate")

        parser.handle_transcript("take a note")
        parser.handle_transcript("copy")

        self.assertTrue(self.state.dictation_mode_enabled)
        self.assertEqual(
            self.executor.calls,
            [("type_text", "take a note"), ("type_text", "copy")],
        )
        self.assertEqual(self.events[-2], ("matched", "dictation text"))

    def test_dictation_exit_consumes_both_kinds_of_stop_phrase(self):
        for phrase in ("stop dictation", "stop"):
            with self.subTest(phrase=phrase):
                parser = self.make_parser()
                parser.handle_transcript("dictate")
                self.assertTrue(self.state.dictation_mode_enabled)

                parser.handle_transcript(phrase)

                self.assertFalse(self.state.dictation_mode_enabled)
                self.assertEqual(self.executor.calls, [])
                self.assertEqual(
                    self.events[-3:],
                    [
                        ("heard", phrase),
                        ("matched", "leave dictation mode"),
                        ("executed", "dictation mode disabled"),
                    ],
                )
                parser.handle_transcript("copy")
                self.assertEqual(self.executor.calls, [("send_hotkey", "ctrl+c")])

    def test_movement_modifier_uses_fast_step(self):
        parser = self.make_parser()

        parser.handle_transcript("move right faster")

        self.assertEqual(
            self.executor.calls,
            [("move_mouse", FAST_MOUSE_STEP_PX, 0)],
        )
        self.assertIn(
            ("executed", f"moved pointer by ({FAST_MOUSE_STEP_PX}, 0)"),
            self.events,
        )

    def test_unknown_application_is_explained(self):
        parser = self.make_parser()

        parser.handle_transcript("open mystery app")

        self.assertEqual(
            [stage for stage, _ in self.events],
            ["heard", "matched", "ignored"],
        )
        self.assertIn("allowlist", self.events[-1][1])


class PreviewModeTests(unittest.TestCase):
    def test_text_mode_runs_without_desktop_actions(self):
        output = io.StringIO()

        with redirect_stdout(output):
            exit_code = main.main(["--text", "copy"])

        self.assertEqual(exit_code, 0)
        self.assertIn("safe command preview", output.getvalue())
        self.assertIn("HEARD", output.getvalue())
        self.assertIn("EXECUTED", output.getvalue())


if __name__ == "__main__":
    unittest.main()
