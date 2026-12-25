# EU261 rule tables

Phase 0, checklist item 3. Plain data, so the rules are versioned in git and read by code; the AI only explains them.

| File | Applies to | Status |
|---|---|---|
| `v1_current.yaml` | scheduled departure **before 23 Oct 2027** (Reg. 261/2004 + CJEU case law) | draft, needs a human check |
| `v2_2027_TODO.yaml` | scheduled departure **from 23 Oct 2027** (as amended by Reg. (EU) 2026/2202) | not started |
| `test_cases.yaml` | 17 situations with expected results | draft |

## Before marking v1 "verified"
1. Open each source in `v1_current.yaml` (EUR-Lex for articles, curia.europa.eu for case numbers) and check the wording.
2. Resolve every line marked `verify`.
3. Recalculate the test-case distances you care about with a great-circle calculator.
4. Change `status: draft` to `status: verified` and note the date.

## Sources
- Regulation (EC) No 261/2004: https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32004R0261
- Regulation (EU) 2026/2202 (amendment, applies from 23 Oct 2027): https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32026R2202
- Council press release, 13 Jul 2026: https://www.consilium.europa.eu/en/press/press-releases/2026/07/13/council-gives-final-clearance-for-stronger-air-passenger-rights/
- CJEU case law: search by case number at https://curia.europa.eu
