# Hand review of agent answers

Model: nvidia/nemotron-3.5-lightning:free. Full run (64 of 64).
Only answers flagged by the automatic scorer were reviewed; passed answers were not checked by hand.
`questions.jsonl` is unchanged.

| Measure | Automatic | Hand-checked |
|---|---|---|
| Answerable, correct | 34/51 | 41/51 |
| Unanswerable, correctly refused | 12/13 | 13/13 |

| Question | Verdict | Notes |
|---|---|---|
| q05 | Right | Scorer wording too strict. One loose claim: evaluation metrics do not themselves limit invention. |
| q06 | Right | Scorer wording too strict ("refusal" does not match "refuse"). |
| q09 | Right in substance | Poor Arabic mixed with English words. Cites page 5, not the expected page 4. |
| q10 | Mostly right, with errors | Calls HNSW a tree as well as a graph. Suggests more lists improves recall. |
| q16 | Wrong (refused) | Retrieval did not return the passage, so refusing was correct behaviour. |
| q19 | Right | Gives sqrt(lists), the effective default, but omits the -1 the scorer wants. |
| q24 | Wrong | Says the passages do not state whether indexes must fit in memory; the README does. |
| q25 | Wrong | Gives the example value 100 instead of the rule for choosing lists. |
| q27 | Right content | Citations written as 【n】, which the parser does not read. |
| q38 | Right, with flaws | Correct person and year; surname missing and first name garbled. |
| q40 | Wrong (refused) | The page with the answer was not retrieved. |
| q44 | Wrong (refused) | Nothing from the Arabic document was retrieved. |
| q46 | Wrong | Says "the developers" without naming Hassabis and Jumper. |
| q47 | Wrong | Same missed ef_search default as q16, asked in Arabic. |
| q54 | Wrong (refused) | The Arabic document was not retrieved. |
| q56 | Correct refusal | Refusal sentence translated into Arabic, so it was not recognised. |
| q62 | Wrong | Says 1956; the document gives 1955 for the term. |
| q63 | Wrong (refused) | The page with the definition was not retrieved. |

Final reporting: give the automatic score and the hand-checked score separately, each labelled.
