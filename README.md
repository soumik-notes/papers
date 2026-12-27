# New papers

The new papers of five arXiv fields as plain JSON, fetched once a day: cond-mat.mes-hall, cond-mat.supr-con, cond-mat.mtrl-sci, cond-mat.str-el and quant-ph.

- `list.json`: when it was last checked, and which days there are
- `days/<day>.json`: number, title, authors, abstract and fields of the papers announced that day, for four months

- `archive/`: the papers of the past two years, made once from arXiv's bulk list, for finding papers that fit a topic
  - `map.json`: 400 named topics in 22 areas, each with its direction and typical words
  - `a1/<topic>.json`: the papers of one topic: number, title, authors, abstract, where it came out
  - `words-1.bin`: 24,000 words with how rare they are and which words stand near the same others

Everybody gets the same files; what somebody looks for is decided on their own device. Corrected versions of older papers are left out of the daily lists. The papers themselves are not here, only at [arXiv](https://arxiv.org).

Titles, authors and abstracts are descriptive metadata from arXiv, available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) ([terms](https://info.arxiv.org/help/api/tou.html)). Thank you to arXiv for use of its open access interoperability. This is not a service of arXiv and is not endorsed by it.
