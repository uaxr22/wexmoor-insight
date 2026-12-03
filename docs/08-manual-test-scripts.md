# 8. Manual test scripts (Power BI Desktop and Service)

Record the result (Pass/Fail), the tester, the date and screenshot evidence for every step. Store the evidence with the CD run that deployed the build.

### MS-00: Open the project in Power BI Desktop (prerequisite)
1. Install a recent Power BI Desktop. If your version needs it, enable *File → Options → Preview features → Power BI Project (.pbip) save option*.
2. Run `make build`, or the Python commands in the README, so that `powerbi/data/*.csv` exist.
3. Open `powerbi/WexmoorInsight.pbip`. Go to *Transform data → Edit parameters* and set **DataFolder** to the full path of `powerbi\data\`, ending with a backslash.
4. Select **Refresh**. **Expected:** all 10 tables load with no errors, and 5 report pages display. If a visual fails to render, record it as a defect and rebuild it from the spec in `powerbi/build_pbip.py`.

### MS-01: Card values match the SQL snapshot (TC-RPT-004)
Clear all slicers. On the Executive Overview, compare each card with the KPI snapshot query in `sql/tsql/02_validation_and_reconciliation.sql`, or with `tests/baselines/kpi_baseline.json`. **Expected:**
- ED attendances 70,361
- 4-hour performance 75.8%
- RTT waiting list 2,046
- 52+ week waiters 61
- Admissions 30,516
- 30-day readmissions 10.9%

### MS-02: Slicers and cross-filtering (TC-RPT-005)
1. ED page: select Site = Ashby Vale Hospital. All cards and charts change, and the site table shows one row. Compare with DAX-002 for WX02 (25,873 attendances).
2. Select FY 2025/26. The monthly chart shows Apr 2025 to Mar 2026. Compare with DAX-003.
3. Click a column in "Attendances by month". Other visuals cross-filter to that month.
4. RTT page: Division = Surgery. The specialty bars show Surgery specialties only.

### MS-03: Accessibility and usability (TC-RPT-006)
- Tab through each page. The focus order is logical, and *Ctrl+Right arrow* reaches the visuals.
- Every visual has a meaningful title. Add alt text where it is missing, and log the gap.
- Text and chart colours meet WCAG 2.2 AA contrast. Use a contrast checker on the theme.
- Meaning is never carried by colour alone. Check the target line against the performance line.
- The report works at 100%, 150% and 200% zoom, and the screen reader announces visual titles and values.

### MS-04: Assurance page reflects the latest batch (TC-RPT-007)
Compare the cards and tables with `SELECT * FROM audit.etl_control` for the latest batch. **Expected:** 4 tables reconciled, 187 rows quarantined, 170 duplicates removed, data as at 31/10/2026.

### MS-05: RLS "Test as role" in the Service (TC-SEC-005)
Workspace → dataset → *Security*:
1. Assign test users.
2. *Test as role* → Site Manager → *Other user* = wexmoor.gm@…: ED shows WX01 only.
3. Test as ashby.gm@…: ED shows WX02 only.
4. Test as an unmapped user: no site data.
5. Test as Trust-wide: all sites.

Then confirm that RTT pages show trust-level figures for every role, as designed (DEF-007).

### MS-06: Business walkthrough (TC-E2E-004)
Run the 5 scenarios in Section 4.4 with an operational manager. Record their answers, the time taken and their confidence (1–5).

### MS-07: Page performance (TC-PERF-002)
In Desktop, open *Optimize → Performance analyzer*. Clear the cache and refresh visuals on each page. **Expected:** every visual takes less than 5 seconds. Record the DAX query time of the slowest visual. Expect the RTT month-end trend to be the heaviest.
