import unittest

from specialist_router import llm


class LaneModel(unittest.TestCase):
    def capture(self, call):
        seen, real = {}, llm.post
        llm.post = lambda url, payload, timeout=0: seen.update(url=url, **payload) or {"choices": [{"message": {"content": "x"}, "logprobs": {"content": [{"top_logprobs": []}]}}]}
        try:
            try:
                call()
            except Exception:
                pass
        finally:
            llm.post = real
        return seen

    def test_a_lane_address_can_name_the_model_a_swapping_server_should_load(self):
        seen = self.capture(lambda: llm.complete("http://h:9292/#nine", "hi"))
        self.assertEqual((seen["url"], seen["model"]), ("http://h:9292/v1/chat/completions", "nine"))

    def test_the_judge_request_names_it_too(self):
        seen = self.capture(lambda: llm.supported("http://h:9292#nine", "T", "T does x.", "src"))
        self.assertEqual((seen["url"], seen["model"]), ("http://h:9292/v1/chat/completions", "nine"))

    def test_a_plain_address_sends_no_model(self):
        self.assertNotIn("model", self.capture(lambda: llm.complete("http://h:8197", "hi")))


if __name__ == "__main__":
    unittest.main()
