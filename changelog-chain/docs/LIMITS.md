# Change-log chain: scope, limits and what has not been tested

Moved out of the README so it can stay short. Nothing here is hidden: this is the full list.

## Where the small chain loses

From the real run:

- **Changes with no ticket.** The chain is 13 points behind the large model (83% against 97%). A classic ranker is biased toward picking *some* ticket, and "none of these" is the hardest answer to learn.
- **Speed on a CPU.** The benchmark reads each ticket the first time a change needs it. Counting that, a typical change takes about 12 seconds and the slowest 5% about 33 (mean 14), against about 4 for one large-model call at an assumed API speed. Reading is about 6.7 seconds of the average; if tickets were read as they arrive, a typical change would take about 7 seconds and the slowest 5% about 15, still slower than the baseline. Fine for a change log, wrong for anything a person waits on.
- **Sentences can be wrong, not just clumsy.** 14 of the 290 small-model sentences talk about the commit message, several falsely or as nonsense. One passed every check: "Changed media-cdn service from updating replicas to 6 replicas, with a commit message of "media-cdn: update replicas"." Another says a change to an alert threshold was made "updating error rate pct commit message accordingly". Nothing scores this.
- **Cold start.** For the first 100 changes the classic models are rarely sure, so every change goes to the large model and the chain is slightly less accurate (86% against 88%). It was still cheaper here, because its large-model prompts are narrowed to a few options.
- **Trust takes a long time to earn, on purpose.** When the chain says "sure" it is right 95% of the time. Stringing 30 of those together takes hundreds of changes for common kinds and far more for rare ones. No kind reached the bar in 300 changes.
- **Checks only catch what they test.** A small model can be wrong in a way no check looks for, and that row goes out unflagged.

