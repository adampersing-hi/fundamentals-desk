# Refresh report 2026-12-15

**The refresh stopped with an error, so nothing was published.**
**Publishing:** HELD: the live site still shows the last good version.

## End of the log

```
tickers.txt: 614 tickers; added 0, renamed 0, registration changes 0, not found 1, problems 0
done 614 bad: []
```

## End of supp_last.log

```
EVRG 10-Q 2026-08-06, 10-Q 2026-11-05 added from filing data
EXC 10-Q 2026-07-30, 10-Q 2026-10-30 added from filing data
FE 10-Q 2026-07-28, 10-Q 2026-10-28 added from filing data
FRT 10-Q 2026-07-31, 10-Q 2026-10-30 added from filing data
IDA 10-Q 2026-04-30, 10-Q 2026-07-30 added from filing data
KIM 10-Q 2026-10-29 added from filing data
LNT 10-Q 2026-07-31, 10-Q 2026-10-30 added from filing data
MAA 10-Q 2026-07-30, 10-Q 2026-10-29 added from filing data
NEE 10-Q 2026-07-24, 10-Q 2026-10-21 added from filing data
NNN 10-Q 2026-04-30 added from filing data
OGE 10-Q 2026-07-29, 10-Q 2026-10-28 added from filing data
PCG 10-Q 2026-10-22 added from filing data
PEG 10-Q 2026-11-02 added from filing data
PLD 10-Q 2026-07-29, 10-Q 2026-10-28 added from filing data
PPL 10-Q 2026-08-07, 10-Q 2026-11-06 added from filing data
REG 10-Q 2026-08-03, 10-Q 2026-11-06 added from filing data
ROST 10-Q 2026-12-07 added from filing data
RRC 10-Q 2021-04-26 added from filing data
SO 10-Q 2026-07-30, 10-Q 2026-11-05 added from filing data
SPGI 10-K 2025-02-11 added from filing data
SRE 10-Q 2026-08-06, 10-Q 2026-11-05 added from filing data
SWX 10-Q 2026-11-04 added from filing data
URI 10-Q 2026-07-22 added from filing data
VMRK 10-Q 2026-11-09 added from filing data
WMB 10-Q 2026-11-02 added from filing data
```

## End of ext_last.log

```
AXP ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
AZO ok ['FY2022', 'FY2023', 'FY2024', 'FY2025', 'FY2026']
BA ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BAC ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BALL ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BAX ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BBY ok ['FY2022', 'FY2023', 'FY2024', 'FY2025', 'FY2026', 'TTM Oct 2026']
BDX ok ['FY2022', 'FY2023', 'FY2024', 'FY2025', 'FY2026']
BE ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BEN ok ['FY2022', 'FY2023', 'FY2024', 'FY2025', 'FY2026']
BF.B ok ['FY2022', 'FY2023', 'FY2024', 'FY2025', 'FY2026', 'TTM Oct 2026']
BG ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BIIB ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BILL ok ['FY2022', 'FY2023', 'FY2024', 'FY2025', 'FY2026', 'TTM Sep 2026']
BKNG ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BKR ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
BLDR ok ['FY2021', 'FY2022', 'FY2023', 'FY2024', 'FY2025', 'TTM Sep 2026']
Traceback (most recent call last):
  File "/home/runner/work/fundamentals-desk/fundamentals-desk/pipeline/extract.py", line 1328, in <module>
    data = build(t.upper(), cik, sub)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/runner/work/fundamentals-desk/fundamentals-desk/pipeline/extract.py", line 221, in build
    old = json.load(open(f"raw/CIK{pc}.json"))["facts"].get("us-gaap", {})
                    ^^^^^^^^^^^^^^^^^^^^^^^^^
FileNotFoundError: [Errno 2] No such file or directory: 'raw/CIK0001364742.json'
```
