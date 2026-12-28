"""Check the viewer against real Village turns. Pass --window for native input and save tests."""
import sys
import tempfile
import unittest
from pathlib import Path
from time import monotonic
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_simulation import main, run_years
from village import config
from village.viewer import Playback, snapshot
from village.world import Village, FOREST

WINDOW = "--window" in sys.argv
if WINDOW:
    sys.argv.remove("--window")


class LiveView(unittest.TestCase):
    def test_snapshots_and_reused_slot(self):
        v = Village(config, seed=1)
        initial = snapshot(v)
        v.step()
        person = snapshot(v).people[0]
        self.assertEqual(person.place, v.loc[0])
        self.assertEqual(person.hunger, v.hunger()[0])
        self.assertTrue(person.mode)
        self.assertEqual(initial.people[0].action, "Settling in")
        v._kill(0, "illness or accident")
        self.assertEqual(v._spawn(0, 0, -1, -1, 1, 1, FOREST, 0), 0)
        child = snapshot(v).people[0]
        self.assertNotEqual(child.pid, person.pid)
        self.assertEqual(child.action, "Dependent child")

    def test_deadline_while_paused(self):
        view = Playback(Village(config, seed=2))
        view.control("step")
        view.wait_for_turn(None)
        self.assertTrue(view.paused)
        self.assertEqual(view.steps, 0)
        view.wait_for_turn(monotonic()-1)
        self.assertTrue(view.stopping)

    def test_same_history(self):
        with patch.object(config, "TICKS_PER_YEAR", 48):
            v = Village(config, seed=5)
            view = Playback(v)
            view.control(0)
            list(run_years(v, 1, None, view=view))
            reference = Village(config, seed=5)
            list(run_years(reference, 1, None))
            self.assertEqual(snapshot(v), snapshot(reference))
            np.testing.assert_array_equal(v.history.ring, reference.history.ring)
            self.assertEqual(v.rng.bit_generator.state, reference.rng.bit_generator.state)

    def test_stop_between_years(self):
        with patch.object(config, "TICKS_PER_YEAR", 8):
            v = Village(config, seed=3)
            view = Playback(v)
            view.control(0)
            years = run_years(v, None, None, view=view)
            next(years)
            self.assertEqual(view.frame.tick, 8)
            view.control("pause")
            with patch.object(view.changed, "wait", side_effect=lambda delay: view.control("finish")):
                self.assertIsNone(next(years, None))
            self.assertEqual(v.tick, 8)

    @unittest.skipUnless(WINDOW, "pass --window to open the graphics window")
    def test_menu_unlimited_stop_and_continue(self):
        from panda3d.core import Event, EventQueue, MouseButton
        from village.viewer.window import Window
        original_render, original_publish = Window.render, Playback.publish
        start = monotonic()
        stage = 0

        def publish(view, v, force=False):
            # Pause partway through the second year, beyond the batch cap.
            if v.tick in (29, 49):
                view.control("pause")
            original_publish(view, v, force)

        def render(app, *args, **kwargs):
            nonlocal stage
            original_render(app, *args, **kwargs)
            self.assertLess(monotonic()-start, 90)

            def click(cmd):
                x,y,w,h,_ = next(b for b in app.hud.buttons if b[-1] == cmd)
                device = app.win.get_input_device(0)
                device.button_down(MouseButton.one(), 0)
                device.button_up(MouseButton.one(), 0)
                self.assertEqual(app.handle_input(x+w/2,y+h/2,device.get_button_events()), cmd)

            if stage==0 and app.in_menu:
                self.assertEqual(app.seed, 2)
                self.assertEqual(app.view.frame.tick, 0)
                self.assertFalse((folder / "live_seed2.html").exists())
                click("speed")
                self.assertEqual(app.view.speed, 8)
                click(0)
                click("start")
                stage = 1
            elif stage in (1,4) and app.view.paused and not app.in_menu:
                self.assertEqual(app.view.frame.tick, 29 if stage==1 else 49)
                click("finish")
                self.assertTrue(app.view.stopping)
                stage += 1
            elif stage in (2,5) and app.can_continue:
                v = Village.load(str(folder / "world_seed2.sav"), config)
                self.assertEqual(v.tick, 48 if stage==2 else 72)
                self.assertEqual(app.view.frame.tick, v.tick)
                if stage==2:
                    click("menu")
                else:
                    EventQueue.get_global_event_queue().queue_event(Event("finish-year"))
                stage += 1
            elif stage==3 and app.in_menu:
                self.assertEqual(app.view.frame.tick, 48)
                click("start")
                stage = 4

        with tempfile.TemporaryDirectory() as temp, patch.object(config,"TICKS_PER_YEAR",24), \
                patch.object(config,"YEARS",1), patch.object(Window,"render",render), \
                patch.object(Playback,"publish",publish):
            folder = Path(temp)
            (folder / "world_seed1.sav").write_bytes(b"existing")
            main(["--live", "--out", temp])
            self.assertEqual(stage, 6)
            self.assertEqual((folder / "world_seed1.sav").read_bytes(), b"existing")
            self.assertTrue((folder / "report_seed2.html").exists())
            self.assertIn("Stopped at the end", (folder / "live_seed2.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(WINDOW, "pass --window to open the graphics window")
    def test_native_input_close_save_and_resume(self):
        from panda3d.core import Event, EventQueue, KeyboardButton, MouseButton
        from village.viewer.window import Window
        original = Window.render
        start = monotonic()
        stage = 0

        def test_frame(app, *args):
            nonlocal stage
            original(app, *args)
            self.assertLess(monotonic()-start, 90)
            device = app.win.get_input_device(0)

            def press(button):
                device.button_down(button, 0)
                device.button_up(button, 0)
                app.input()

            if stage == 0:
                press(KeyboardButton.space())
                self.assertTrue(app.view.paused)
                press(KeyboardButton.tab())
                self.assertEqual(app.selected, 0)
                a = app.actors[0]
                self.assertEqual(app.pick(*app.project(a.x, a.y, .74)), 0)
                previous = app.zoom
                press(MouseButton.wheel_up())
                self.assertGreater(app.zoom, previous)
                x,y = app.label_positions()[0]
                self.assertEqual(app.hud.hit(x,y), ("place",0))
                app.command(("place",0))
                self.assertEqual(app.selected, 1)
                press(KeyboardButton.right())
                stage = 1
            elif stage == 1 and app.view.frame.tick:
                self.assertEqual(app.view.frame.tick, 1)
                self.assertTrue(app.view.paused)
                press(KeyboardButton.ascii_key("4"))
                self.assertEqual(app.view.speed, 0)
                EventQueue.get_global_event_queue().queue_event(Event("finish-year"))
                stage = 2

        with tempfile.TemporaryDirectory() as folder, patch.object(config, "TICKS_PER_YEAR", 96):
            args = ["--out", folder, "--years", "2"]
            with patch.object(Window, "render", test_frame):
                main(args + ["--live"])
            self.assertEqual(stage, 2)
            path = str(Path(folder) / "world_seed1.sav")
            self.assertEqual(Village.load(path, config).tick, 96)
            self.assertTrue((Path(folder) / "report_seed1.html").exists())
            main(args + ["--resume", "--no-report"])
            self.assertEqual(Village.load(path, config).tick, 288)


if __name__ == "__main__":
    unittest.main(verbosity=2)
