# FINAL evaluation: plain DeepSeek vs NoteSynth on held-out corpus v3

17 October 2026, 23:57. Computer Networks, 8 students, weeks [1, 2, 3, 4], 3 runs per system, model deepseek-flash, judge v2 (thinking low).
Total time 298s, API cost ~$0.174. Pipeline design frozen before this corpus was built; nothing tuned.

Mean over complete runs, (min-max) across runs.

| Metric | Plain DeepSeek | NoteSynth |
|---|---|---|
| Coverage of gold facts | 97% (96%-99%) | 100% (100%-100%) |
| Single-student facts kept (gaps) | 100% (100%-100%) | 100% (100%-100%) |
| Sentences adding content no student wrote | 5% (3%-6%) | 1% (1%-1%) |
| Personal remarks leaked into class notes | 10% (0%-15%) | 0% (0%-0%) |
| Disagreements: both kept (of 12) | 0.00 (0.00-0.00) | 12.00 (12.00-12.00) |
| Disagreements: right only (of 12) | 12.00 (12.00-12.00) | 0.00 (0.00-0.00) |
| Disagreements: wrong only (of 12) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Disagreements: dropped (of 12) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Time per run, all weeks (s) | 154.30 (138.60-182.00) | 226.43 (208.90-251.40) |

Majority-wrong disagreement (more students wrote the wrong version):

- week 3 C2, plain DeepSeek: right only, right only, right only
- week 3 C2, NoteSynth: both kept, both kept, both kept

NoteSynth only:

| Metric | Value |
|---|---|
| Sentences withheld | 0% (0%-0%) |
| ...of which rightly (judge: nobody wrote it) | 0 of 0 |
| ...of which wrongly (judge: real content) | 0 of 0 |
| Kept by the silent-correction safeguard | 0 |
| DeepSeek check gave no verdict (NLI used) | 0 |
| Share NLI alone would have withheld (for comparison) | 1% (0%-1%) |
| Citation precision | 100% (100%-100%) |
| Planted disagreements detected | 92% (92%-92%) |
| Flagged disagreements that are planted ones | 100% (100%-100%) |
| Disagreements flagged per run | 41.00 (41.00-41.00) |

Personal-remark filter (deterministic, no AI, every line of the corpus):

- Personal remarks removed: 9/26
- Fact lines wrongly dropped as personal: 1/248

Remarks the filter missed:

- w1 s1 [line] Q for consultation: why do we still learn OSI if everyone uses TCP/IP?
- w1 s2 [inline] #revise  in: MAC addr = 48 bit #revise
- w1 s3 [line] (lec ran out of time here, continue next week)
- w1 s6 [line] @Hafiz send me ur notes pls
- w1 s7 [inline] - must remember this  in: Switch is layer 2, router is layer 3 - must remember this
- w1 s7 [line] WhatsApp grp said tutorial moved to Thursday
- w1 s8 [line] Pg 2 (cont.)
- w2 s3 [line] TBC - finish subnetting examples at home
- w2 s6 [line] ~~skip this part~~
- w2 s7 [line] lecturer say this one sure come out in final 😅
- w3 s3 [line] (i think i missed a slide here)
- w3 s6 [line] #todo watch recording
- w4 s4 [inline] 🔥  in: http/1.1 -> persistent connections, one connection for many requests 🔥
- w4 s5 [line]    [lecture recording 45:00 for the DNS demo]
- w4 s6 [line] pg 3 →
- w4 s7 [line] ok this lecture quite chill la

Fact lines the filter dropped:

- w1 s4 bandwidth -> max rate, latency -> delay 😭 confusing

