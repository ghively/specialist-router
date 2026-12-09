import json
import tempfile
import unittest
from pathlib import Path

from specialist_router import engine

SEEN = []


def numbers(params):
    return [{"id": str(n), "n": n} for n in range(params["count"])]


def double(record, ctx):
    record["double"] = record["n"] * 2


def plus(record, ctx):
    record["total"] = record["double"] + ctx.params.get("add", 0)


def odd_only(record, ctx):
    record["odd"] = True


def explode(record, ctx):
    raise RuntimeError("boom")


def busy(record, ctx):
    if record["n"] == 1:
        record["retry"] = True


def ask(record, ctx):
    record["answer"] = ctx.worker("model", {"n": record["n"]})


ask.roles = ("model",)


def spec(stages, count=3, **extra):
    return {"name": "t", "source": {"use": f"{__name__}:numbers", "with": {"count": count}},
            "stage": [{"use": f"{__name__}:{s.pop('step')}", **s} for s in stages], **extra}


class Checks(unittest.TestCase):
    def bad(self, stages, message, lanes=None):
        with self.assertRaisesRegex(engine.SpecError, message):
            engine.build(spec(stages), lanes or {})

    def test_mistakes_in_a_pipeline_are_found_before_anything_runs(self):
        self.bad([{"id": "a", "step": "double"}, {"id": "a", "step": "double"}], "twice")
        self.bad([{"id": "a", "step": "double", "after": ["zz"]}], "unknown stage")
        self.bad([{"id": "a", "step": "double", "after": ["b"]}, {"id": "b", "step": "plus", "after": ["a"]}], "circle")
        self.bad([{"id": "a", "step": "missing"}], "no step")
        self.bad([{"id": "a", "step": "ask"}], "no lane")

    def test_a_role_can_be_pointed_at_another_lane(self):
        engine.build(spec([{"id": "a", "step": "ask", "lanes": {"model": "other"}}]), {"other": "http://x"})


class Runs(unittest.TestCase):
    def run_spec(self, s, lanes=None, out=None, **kw):
        pipeline = engine.build(s, lanes or {})
        engine.run(pipeline, out, **kw)
        log = Path(out) / "results.jsonl"
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    def test_stages_run_in_order_with_their_settings_and_are_timed(self):
        s = spec([{"id": "b", "step": "plus", "after": ["a"], "with": {"add": 1}}, {"id": "a", "step": "double"}], drop=["double"])
        with tempfile.TemporaryDirectory() as d:
            got = self.run_spec(s, out=d)
            speed = json.loads((Path(d) / "speed.json").read_text())
        self.assertEqual([r["total"] for r in got], [1, 3, 5])
        self.assertNotIn("double", got[0])
        self.assertEqual((speed["entries"], speed["stages"]["a"]["items"]), (3, 3))

    def test_conditions_choose_which_records_a_stage_sees(self):
        s = spec([{"id": "a", "step": "odd_only", "unless": "even"}])
        with tempfile.TemporaryDirectory() as d:
            got = self.run_spec(s, out=d)
        self.assertEqual([r.get("odd") for r in got], [True, True, True])
        s = spec([{"id": "a", "step": "odd_only", "when": "n"}])
        with tempfile.TemporaryDirectory() as d:
            got = self.run_spec(s, out=d)
        self.assertEqual([r.get("odd") for r in got], [None, True, True])

    def test_a_broken_step_is_recorded_and_the_rest_carries_on(self):
        with tempfile.TemporaryDirectory() as d:
            got = self.run_spec(spec([{"id": "a", "step": "explode"}, {"id": "b", "step": "double"}]), out=d)
        self.assertEqual((got[2]["errors"], got[2]["double"]), (["a: RuntimeError: boom"], 4))

    def test_finished_work_is_not_repeated_and_busy_records_are_left_for_later(self):
        s = spec([{"id": "a", "step": "busy"}])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual([r["id"] for r in self.run_spec(s, out=d)], ["0", "2"])
            self.assertEqual(len(self.run_spec(spec([{"id": "a", "step": "double"}]), out=d)), 3)

    def test_a_line_cut_off_by_a_crash_is_skipped_with_a_warning(self):
        s = spec([{"id": "a", "step": "double"}])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "results.jsonl").write_text('{"id": "0", "n": 0}\n{"id": "1", "n"')
            with self.assertWarnsRegex(UserWarning, "line 2"):
                engine.run(engine.build(s, {}), d)
            lines = (Path(d) / "results.jsonl").read_text().splitlines()
        # the cut line stays, and the records not yet done (1 and 2) were appended on lines of their own
        self.assertEqual(len(lines), 4)
        self.assertEqual(sorted(json.loads(x)["id"] for x in lines[2:]), ["1", "2"])

    def test_when_a_lane_is_wholly_down_nothing_is_marked_done(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(engine.Outage, "model"):
                self.run_spec(spec([{"id": "a", "step": "ask"}]), {"model": "http://127.0.0.1:9"}, out=d)
            self.assertFalse((Path(d) / "results.jsonl").exists())


class Lanes(unittest.TestCase):
    def test_calls_rotate_and_fail_over(self):
        used = []

        def post(url, payload, timeout=0):
            used.append(url)
            if "dead" in url:
                raise OSError("down")
            return {"result": url}
        team = engine.Team({"model": ["http://dead", "http://a", "http://b"]}, post)
        got = [team.worker("model", {}) for _ in range(3)]
        self.assertEqual(got, ["http://a/model", "http://a/model", "http://b/model"])
        self.assertIn("http://dead/model", used)


if __name__ == "__main__":
    unittest.main()
