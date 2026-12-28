# Reference check, 28 December 2026

**Every entry of `docs/paper/references.bib` checked against its source. $0, no LLM call.**
30 of the 32 against the arXiv export API (`export.arxiv.org/api/query`), one against its ACL
Anthology page, and **one could not be checked at all**.

## The result, in one line

**23 of 32 entries were wrong, and in 21 of them the error was the same thing: invented given
names.** Surnames were right almost everywhere; first names were plausible-looking substitutes —
*Zhu, Kaiyu* for **Kunlun**, *Jin, Wei* for **Weilin**, *Chen, Zhi* for **Zhuangbin**, *Lei, Jun*
for **Ji'an**. Two titles were wrong, one of them changing what the paper is about
(*"Causal Graphs"* where the paper says **"Dependency Graphs"**), and one entry had **no author
field at all**.

**No claim changed.** Every figure quoted from these papers in `draft.md` and `submission.md` was
taken from the papers themselves and is untouched; what was wrong is how they are credited. But
a bibliography that misnames two dozen authors is not a small defect — it is the part of the paper
a reader checks first, and it would have gone to a supervisor as it stood.

**Why it was not caught before.** `reports/reference_check.md` (17 December) verified that all 26
arXiv identifiers **resolve**. They do. It did not compare the title or the authors against what
they resolve *to*, which is the check that finds this.

## What was done

* Author lists rewritten from the API's own ordering and spelling, for the 22 entries where they
  differed. Where the entry used `and others`, the named authors before it were corrected and the
  `and others` kept.
* Two titles corrected, one author field added.
* **Years were not changed.** Four entries carry a venue year later than the arXiv submission
  (AgenTracer ICLR 2026 / arXiv 2025, AgentDebug ICML 2026 workshop / 2025, RouteLLM ICLR 2025 /
  2024, FrugalGPT TMLR 2024 / 2023). Each names its venue in the note, so the venue year is
  correct BibTeX and not an error.

## Every entry

| Ref | Key | Checked against | Verdict | Detail |
|---:|---|---|---|---|
| 1 | `zhang2025whowhen` | arXiv:2505.00212 | **fixed** | **authors** — was `Zhang, Shaokun and Yin, Ming and Zhang, Jieyu and Liu, Jiale and Han, Zhiguang and Zhang, Jingyang and Li, Beibin and Wang, Chi and Wang, Haojun and Chen, Yexin and Wu, Qingyun`, now `Zhang, Shaokun and Yin, Ming and Zhang, Jieyu and Liu, Jiale and Han, Zhiguang and Zhang, Jingyang and Li, Beibin and Wang, Chi and Wang, Huazheng and Chen, Yiran and Wu, Qingyun` |
| 2 | `liu2026whowhenpro` | arXiv:2607.09996 | **fixed** | **authors** — was `Liu, Jiale and Xi, Haoyang and Zhang, Shaokun and Zeng, Yiran and Yue, Tong and Wang, Chi and Kang, Jiayi and Wang, Haojun and Wu, Qingyun`, now `Liu, Jiale and Xi, Huajun and Zhang, Shaokun and Zeng, Yifan and Yue, Tianwei and Wang, Chi and Kang, Jian and Wu, Qingyun and Wang, Huazheng` |
| 3 | `chen2026traceelephant` | ACL Anthology | **fixed** | **authors** — was `Chen, Mingyue and Wang, Jian and Mu, Fanjiang and Wang, Yan and Liu, Zhen and Feng, Hao and Wang, Qing`, now `Chen, Mengzhuo and Wang, Junjie and Mu, Fangwen and Wang, Yawen and Liu, Zhe and Feng, Huanxiang and Wang, Qing` |
| 4 | `cemri2025mast` | arXiv:2503.13657 | ok | title, authors and ID all match |
| 5 | `deshpande2025trail` | arXiv:2505.08638 | ok | title, authors and ID all match |
| 6 | `zhang2026longrca` | arXiv:2608.15242 | **fixed** | **authors** — was `Zhang, Yu and Feng, Bo and Pei, Changhua and others`, now `Zhang, Yunfei and Feng, Boyu and Pei, Changhua and others` |
| 7 | `in2026mpbench` | arXiv:2603.25001 | **fixed** | **authors** — was `In, Yeonjun and Tanjim, Md Mehrab and Subramanian, Jayakumar and others`, now `In, Yeonjun and Tanjim, Mehrab and Subramanian, Jayakumar and others` |
| 8 | `wang2026chief` | arXiv:2602.23701 | **fixed** | **title** — was *"From Flat Logs to Causal Graphs: Hierarchical Failure Attribution for {LLM}-based Multi-Agent Systems"*, now *"From Flat Logs to Dependency Graphs: Hierarchical Failure Attribution for {LLM"*<br>**authors** — was `Wang, Yan and Wu, Wei and Wang, Jian and Wang, Qing`, now `Wang, Yawen and Wu, Wenjie and Wang, Junjie and Wang, Qing` |
| 9 | `bakish2026influence` | arXiv:2608.24361 | **fixed** | **authors** — was `Bakish, Yuval and Dudai, Amit and Ganz, Roy and Nuriel, Oren and Ben Avraham, Elad and Shpigel Nacson, Mor and Litman, Ron`, now `Bakish, Yarden and Dudai, Amir and Ganz, Roy and Nuriel, Oren and Ben Avraham, Elad and Shpigel Nacson, Mor and Litman, Ron` |
| 10 | `rafi2026falat` | arXiv:2606.00765 | **fixed** | **authors** — was `Rafi, Md Nakhla and Ahasanuzzaman, Mohammed and Kim, Dong Jae and Wang, Zhen and Chen, Tse-Hsun`, now `Rafi, Md Nakhla and Ahasanuzzaman, Md and Kim, Dong Jae and Wang, Zhijie and Chen, Tse-Hsun` |
| 11 | `ge2025famas` | arXiv:2509.13782 | **fixed** | **authors** — was `Ge, Yu and Xie, Lei and Li, Zhen and Pei, Yang and Zhang, Tao`, now `Ge, Yu and Xie, Linna and Li, Zhong and Pei, Yu and Zhang, Tian` |
| 12 | `zhang2026agentracer` | arXiv:2509.03312 | **fixed** | **authors** — was `Zhang, Guibin and Wang, Junhao and Chen, Junjie and Zhou, Wei and Wang, Kun and Yan, Shuicheng`, now `Zhang, Guibin and Wang, Junhao and Chen, Junjie and Zhou, Wangchunshu and Wang, Kun and Yan, Shuicheng` |
| 13 | `zhu2026stepfinder` | arXiv:2606.03467 | **fixed** | **authors** — was `Zhu, Tong and Wu, Yifan and Jin, Wei and Li, Yang and Huang, Gang`, now `Zhu, Taiyu and Wu, Yifan and Jin, Weilin and Li, Ying and Huang, Gang` |
| 14 | `li2026afanet` | arXiv:2608.18575 | **fixed** | **authors** — was `Li, Tian-Wei and Bei, Yuanchen and Lin, Xiao and Tong, Hanghang`, now `Li, Ting-Wei and Bei, Yuanchen and Lin, Xiao and Tong, Hanghang` |
| 15 | `jin2026recast` | arXiv:2610.11334 | **fixed** | **authors** — was `Jin, Wei and Wang, Ming and Zhu, Tong and others`, now `Jin, Weilin and Wang, Mingyu and Zhu, Taiyu and others` |
| 16 | `liu2026masprism` | arXiv:2605.07509 | **fixed** | **authors** — was `Liu, Yang and Feng, Hao and Pu, Jian and Chen, Zhi`, now `Liu, Yang and Feng, Hongjiang and Pu, Junsong and Chen, Zhuangbin` |
| 17 | `zhang2026duotrace` | arXiv:2608.29646 | **fixed** | **authors** — was `Zhang, Jie and Wang, Zhen and Sun, Dan and Pei, Changhua and Sun, Fei and Xie, Gaogang and Li, Jing`, now `Zhang, Jiayi and Wang, Zexin and Sun, Degang and Pei, Changhua and Sun, Fei and Xie, Gaogang and Li, Jingjing` |
| 18 | `luo2026colfa` | arXiv:2611.14980 | ok | title, authors and ID all match |
| 19 | `wang2026triage` | ACL Anthology | **could not check** | the anthology's AACL 2026 index (16 volumes, 781 papers) and its search both returned nothing for this title, and the entry records no anthology ID to fetch directly |
| 20 | `naagarajan2026structural` | arXiv:2610.16661 | **fixed** | **authors** — was `Naagarajan, Ram Anand and Streif, Stefan`, now `Naagarajan, Ramesh Arvind and Streif, Stefan` |
| 21 | `xu2026auditing` | arXiv:2610.17747 | **fixed** | **authors** — was `Xu, Tian and Gao, Jing`, now `Xu, Tianyang and Gao, Jing` |
| 22 | `zhu2026agentdebug` | arXiv:2509.25370 | **fixed** | **authors** — was `Zhu, Kaiyu and Tian, Mengyu and Li, Beibin and others`, now `Zhu, Kunlun and Liu, Zijia and Li, Bingxuan and others` |
| 23 | `zhu2026agentdebugx` | arXiv:2607.18754 | **fixed** | **authors** — was `Zhu, Kaiyu and Ye, Xi and Han, Zhiguang and others`, now `Zhu, Kunlun and Ye, Xuyan and Han, Zhiguang and others` |
| 24 | `luan2026repair` | arXiv:2608.25920 | **fixed** | **authors** — was `Luan, Zhiyuan and Zhang, Xin and Hu, Ming and Yang, Yu and Yu, Jie and Chen, Xin`, now `Luan, Zhongwen and Zhang, Xiaoyu and Hu, Ming and Yang, Yue and Yu, Jiongchi and Chen, Xiaohong` |
| 25 | `ong2025routellm` | arXiv:2406.18665 | ok | title, authors and ID all match; **year 2024 on arXiv, kept as the venue year** — the note names a published venue, and a venue year is not an error |
| 26 | `chen2023frugalgpt` | arXiv:2305.05176 | ok | title, authors and ID all match; **year 2023 on arXiv, kept as the venue year** — the note names a published venue, and a venue year is not an error |
| 27 | `lei2026tacitswitch` | arXiv:2608.27911 | **fixed** | **authors** — was `Lei, Jun and Huang, Jian`, now `Lei, Ji'an and Huang, Jian` |
| 28 | `pishehvar2026escalation` | arXiv:2610.07354 | **fixed** | **authors** — was `Pishehvar, Reza and Morandi, Alessandro and Viswanathan, Mahesh`, now `Pishehvar, Ramin and Morandi, Andrea and Viswanathan, Mahesh` |
| 34 | `nair2026judgegate` | arXiv:2612.08485 | ok | title, authors and ID all match |
| 35 | `samequestion2026` | arXiv:2612.30344 | **fixed** | **title** — was *"Same Question, Different Fault"*, now *"Same Question, Different Fault: Testing Agent Failure Attribution on Matched Traces"*<br>**authors** — was `(none at all)`, now `Huyut, Mehmet Murat` |
| 36 | `peng2026modcue` | arXiv:2612.26013 | ok | title, authors and ID all match |
| 37 | `wang2026trajsurvey` | arXiv:2612.05702 | ok | title, authors and ID all match |

## The one that could not be checked

**[19] `wang2026triage`** — *TRIAGE: Severity-Ranked Multi-Agent Failure Attribution*, recorded as
AACL-IJCNLP 2026 short papers, pages 376–397. The ACL Anthology's AACL 2026 index lists 16 volumes
and 781 papers and does not show this title; its search returns nothing for it; and the entry
records no anthology ID or DOI to fetch directly. **It is not asserted here to be wrong** — a
fetched index page can be incomplete, and the fetch is not proof of absence. It is asserted to be
**unverified**, and the entry now says so in its own note.

It is cited once, in `draft.md` §2.4, for *"TRIAGE cuts replay calls by more than 80%"*, and once
in the Who&When comparison table for 42.4% top-1 / 73.9% top-5 at about $0.09 a trace.
**Find its anthology ID before submission, or drop the citation.**

## For Rehman

1. **This needs your eye on one thing I cannot settle:** where did the wrong given names come
   from? They are consistent in shape — a real surname with a short, common Chinese or Western
   given name attached — which is what a language model does when it is asked to expand an
   author list it does not have. If that is what happened, the other places names appear
   (`reports/novelty_check_2026-12-24.md`, `reports/proposal/build_proposal.py`, the supervisor
   reports) were built from the same source and should be swept the same way.
   **I checked the one that was quick to check.** `reports/proposal/build_proposal.py`'s
   reference list uses **initials only**, which happens to hide the defect — *Y. Luo*, *K. Zhu*,
   *R. A. Naagarajan*, *T. Xu*, *J. Lei* and *R. Pishehvar* are all correct for the real names.
   **One line there is still wrong:** line 503 lists AgentDebug as *"K. Zhu, M. Tian, B. Li et
   al."* where the order is **Kunlun Zhu, Zijia Liu, Bingxuan Li** — Muxin Tian is the fourth
   author, not the second. I have **not** edited it: `reports/proposal/` is the advisor's,
   committed as delivered and excluded from this repository's linting, so changing it is your
   call rather than a side effect of a reference sweep.
2. **[19] TRIAGE** needs its anthology ID or the citation goes.
3. Nothing in the paper's claims moved, and both checkers are green.

---

## Addition, 28 December 2026 (later the same day)

**Nothing above is rewritten.** Three of its open items were answered by Rehman, and acting on
them turned up one thing the sweep above could not have found.

### 1. [19] TRIAGE — the author is right, the venue given to us is not

Rehman supplied: sole author **Wang, Xizhi** (not *Xingyu*), anthology ID `2026.aacl-short.27`,
pages 376–397.

**The author correction is confirmed at the source.** The paper's page gives one author, **Xizhi
Wang**, so both the surname and the given name above were wrong in the way the rest of the sweep
was wrong, and *sole author* is right.

🔴 **The short-paper ID does not exist, and the pages could not be confirmed.** Checked on
28 Dec 2026:

| URL | HTTP |
|---|---|
| `https://aclanthology.org/2026.aacl-short.27/` | **404** |
| `https://aclanthology.org/2026.aacl-short.27.bib` | **404** |
| `https://aclanthology.org/2026.aacl-long.287/` | **200** |
| `https://aclanthology.org/volumes/2026.aacl-short/` | **200** |

The short volume — *Proceedings of the 15th International Joint Conference on Natural Language
Processing and the 5th Conference of the Asia-Pacific Chapter of the Association for Computational
Linguistics (Volume 2: Short Papers)* — **does not list this paper**, and `short.26`, `short.28`
and `short.35` are 404 as well, so the short volume simply does not run to 27 resolvable papers.

**So `2026.aacl-long.287` is not a duplicate of a short version; on the evidence available it is
the only page there is.** It gives: sole author **Xizhi Wang**, *Volume 1: Long Papers*, pages
**6331–6352**, November 2026, Hengqin, China, ISBN 979-8-89176-439-2. Pages **376–397** appear
nowhere.

**What was done, and why it is not what was asked.** The entry now cites `2026.aacl-long.287`,
with the booktitle, editors, month, address, publisher, pages and ISBN copied from that page's
own BibTeX. Writing `2026.aacl-short.27` and pages 376–397 into the file would have put a 404 and
an unconfirmable page range into the bibliography, which is the defect this whole report is
about. **The `NOT VERIFIED` note is gone** — the entry is verified now — and replaced by a note
that records the 404 and says to move the entry if a short version appears.
**Rehman: this one needs your confirmation, because it contradicts what you sent.**

### 2. [8] CHIEF — the rename is real, and the entry now pins a version

`arXiv:2602.23701` has been retitled between versions. Both titles read off the export API on
28 Dec 2026:

| Version | Date | Title |
|---|---|---|
| **v1** | 27 Feb 2026 | From Flat Logs to **Causal Graphs**: Hierarchical Failure Attribution for **LLM-based** Multi-Agent Systems |
| **v3** (latest) | 19 Dec 2026 | From Flat Logs to **Dependency Graphs**: Hierarchical Failure Attribution for **LLM** Multi-Agent Systems |

So the sweep above was right that the paper now says *Dependency Graphs*, and the earlier entry
was not simply invented — it matched **v1**. The entry cites **v3**, the version the bare
identifier resolves to and the one whose title it carries, and `eprint` is now `2602.23701v3`:
the two versions do not share a title, so an unversioned citation names neither. The version and
both dates are recorded in the entry's own note. **No figure quoted from this paper changed.**

### 3. `reports/proposal/build_proposal.py` line 503 — corrected

Rehman's call, so it is done: *"K. Zhu, M. Tian, B. Li et al."* → **"K. Zhu, Z. Liu, B. Li et
al."**, confirmed against `arXiv:2509.25370`, whose order is **Kunlun Zhu, Zijia Liu, Bingxuan
Li**, with Muxin Tian fourth. **That one line and nothing else in that file**; the PDFs were not
rebuilt.
