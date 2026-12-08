import unittest

from specialist_router import parse

PAGE = """---
license: apache-2.0
base_model: org/base
language: [en, fr]
tags:
  - audio
---
# Thing

Thing turns speech into text. See [the paper](https://example.org/p).

## Installation

```bash
pip install thing
```

## Usage

```python
import thing
thing.run()
```

## Limitations

It struggles with noisy audio.

## Citation

```bibtex
@misc{thing}
```
"""


class Parse(unittest.TestCase):
    P = parse.page(PAGE)

    def test_front_matter_gives_facts_without_reading_prose(self):
        self.assertEqual((self.P["meta"]["license"], self.P["meta"]["base_model"], self.P["meta"]["language"]),
                         ("apache-2.0", "org/base", ["en", "fr"]))

    def test_the_install_command_and_the_first_usage_example_are_quoted(self):
        self.assertEqual(self.P["install"], "pip install thing")
        self.assertEqual(self.P["example"], "import thing\nthing.run()")

    def test_stated_limitations_are_quoted(self):
        self.assertEqual(self.P["limitations"], "It struggles with noisy audio.")

    def test_links_are_collected(self):
        self.assertIn("https://example.org/p", self.P["links"])

    def test_broken_front_matter_and_no_headings_do_not_fail(self):
        got = parse.page("---\n: [\n---\njust words")
        self.assertEqual((got["meta"], got["install"], got["example"], got["limitations"]), ({}, "", "", ""))

    def test_a_code_fence_with_a_blank_language_does_not_fail(self):
        self.assertEqual(parse.page("## Install\n``` \u00a0\npip install x\n```\n")["install"], "pip install x")

    def test_a_citation_block_is_never_an_example(self):
        self.assertEqual(parse.page("## Usage\n```bibtex\n@misc{x}\n```\n")["example"], "")


if __name__ == "__main__":
    unittest.main()
