# Hand review of agent answers

Model: nvidia/nemotron-3.5-lightning:free. Partial run (21 of 64), so these are not final results.
Only answers flagged by the automatic scorer were reviewed. `questions.jsonl` is unchanged.

| Question | Verdict | Notes |
|---|---|---|
| q05 | Right | Scorer wording too strict. One loose claim: evaluation metrics do not themselves limit invention. |
| q06 | Right | Scorer wording too strict ("refusal" does not match "refuse"). |
| q09 | Right in substance | Poor Arabic mixed with English words. Cites page 5, not the expected page 4. |
| q10 | Mostly right, with errors | Calls HNSW a tree as well as a graph. Suggests more lists improves recall. |
| q16 | Refused an answerable question | Retrieval did not return the passage, so refusing was correct behaviour. |

Final reporting: give the automatic score and the hand-checked score separately, each labelled.
