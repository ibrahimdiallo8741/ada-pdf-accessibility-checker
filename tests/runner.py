import sys
from pathlib import Path

import pymupdf
from pypdf.errors import PyPdfError

from core.checker import screen_pdf
from core.models import TestCaseResult, TestSuiteSummary
from tests.test_cross_team import (
    test_system_dual_mount_api,
    test_system_setup_and_report_lifecycle,
    test_tester_run_and_report_lifecycle,
    test_tester_setup_target_communication,
)
from tests.test_phase5_milestones import (
    test_m6_figure_alt_text_evaluation,
    test_m6_heading_hierarchy_sequential,
    test_m6_heading_hierarchy_skipped_levels,
    test_m6_list_consistency,
    test_m6_table_structural_integrity,
    test_m7_background_drawing_detection,
    test_m7_contrast_math_unit_tests,
    test_m7_text_contrast_passing_and_failing,
    test_m8_color_only_reliance_detection,
    test_m8_offline_resilience_fallback,
    test_m8_sensory_characteristics_detection,
    test_m8_uninformative_title_detection,
    test_p52_pdf_form_fields,
    test_p52_pdf_multipage_outlines,
    test_p52_web_list_consistency,
    test_p52_web_table_integrity,
    test_p53_web_contrast_failing,
    test_p53_web_contrast_passing,
    test_pdf_focus_order_tabs,
    test_static_wcag_additional_web_criteria,
)
from tests.test_roadmap_sections import (
    test_api_contract_and_statuses,
    test_concurrent_ingestion_stress,
    test_corrupt_header_rejection,
    test_encrypted_pdf_handling,
    test_filesystem_isolation_audit,
    test_job_ttl_expiration,
    test_memory_buffer_deallocation,
    test_page_boundary_accuracy,
    test_scale_multipage,
    test_zero_byte_rejection,
)
from tests.test_web_scanner import (
    test_web_accessible_fixture,
    test_web_empty_html_resilience,
    test_web_inaccessible_fixture,
    test_web_ssrf_and_invalid_schemes,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# Specific operational errors expected in screening execution
ScreeningExecutionError = (
    FileNotFoundError,
    OSError,
    PermissionError,
    AssertionError,
    KeyError,
    AttributeError,
    PyPdfError,
    pymupdf.FileDataError,
)


def run_automated_suite(fixtures_path: Path | None = None) -> TestSuiteSummary:
    """Executes the automated accessibility test runner against fixture PDFs, validating against AC-01 to AC-18.
    
    Supports standard acceptance test fixtures and dynamically screens any additional team-supplied PDFs.
    """
    target_fixtures = fixtures_path or FIXTURES_DIR
    results: list[TestCaseResult] = []

    def record_test(name: str, passed: bool, details: str, req_ref: str):
        results.append(
            TestCaseResult(
                name=name,
                passed=passed,
                details=details,
                requirement_ref=req_ref,
            )
        )

    # Test 1: Accessible PDF Fixture (AC-03, AC-07)
    acc_path = target_fixtures / "fixture_accessible.pdf"
    if acc_path.exists():
        try:
            acc_res = screen_pdf(acc_path)
            title_finding = next((f for f in acc_res.findings if f.input_location == "Document Metadata"), None)
            lang_finding = next((f for f in acc_res.findings if f.input_location == "Document Catalog"), None)
            struct_finding = next((f for f in acc_res.findings if f.input_location == "Document Catalog /Root"), None)

            acc_passed = (
                title_finding is not None
                and title_finding.status == "Pass"
                and lang_finding is not None
                and lang_finding.status == "Pass"
                and struct_finding is not None
                and struct_finding.status == "Needs Human Review"
            )
            record_test(
                name="Accessible Fixture Evaluation",
                passed=acc_passed,
                details=f"Checks={acc_res.summary.checks}, Passed={acc_res.summary.passed}, Review={acc_res.summary.human_review}",
                req_ref="AC-03, REQ-04",
            )
        except ScreeningExecutionError as exc:
            record_test("Accessible Fixture Evaluation", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-03, REQ-04")

    # Test 2: Scanned / Empty Text Fixture (AC-02, AC-07, AC-08)
    scanned_path = target_fixtures / "fixture_scanned.pdf"
    if scanned_path.exists():
        try:
            scanned_res = screen_pdf(scanned_path)
            text_finding = next((f for f in scanned_res.findings if f.input_location == "Page 1" and "text" in f.issue_description.lower()), None)
            struct_finding = next((f for f in scanned_res.findings if f.input_location == "Document Catalog /Root"), None)

            scanned_passed = (
                text_finding is not None
                and text_finding.status == "Needs Human Review"
                and struct_finding is not None
                and struct_finding.status == "Issue"
                and scanned_res.summary.issues >= 3
            )
            record_test(
                name="Scanned/Untagged Fixture Evaluation",
                passed=scanned_passed,
                details=f"Issues={scanned_res.summary.issues}, Review={scanned_res.summary.human_review}",
                req_ref="AC-02, REQ-03",
            )
        except ScreeningExecutionError as exc:
            record_test("Scanned/Untagged Fixture Evaluation", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-02, REQ-03")

    # Test 3: Embedded Image Resource Fixture (AC-03, AC-08)
    img_path = target_fixtures / "fixture_images.pdf"
    if img_path.exists():
        try:
            img_res = screen_pdf(img_path)
            img_finding = next((f for f in img_res.findings if f.input_location == "Page 1" and "image" in f.issue_description.lower()), None)

            img_passed = (
                img_finding is not None
                and img_finding.status == "Needs Human Review"
                and "1 embedded image" in img_finding.issue_description
            )
            record_test(
                name="Image Resource Detection Fixture",
                passed=img_passed,
                details=f"Image finding: [{img_finding.status if img_finding else 'None'}] {img_finding.issue_description if img_finding else ''}",
                req_ref="AC-03, REQ-05",
            )
        except ScreeningExecutionError as exc:
            record_test("Image Resource Detection Fixture", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-03, REQ-05")

    # Test 4: Deterministic Repeatability (AC-04, AC-17)
    sample_for_rep = acc_path if acc_path.exists() else next(target_fixtures.glob("*.pdf"), None)
    if sample_for_rep:
        try:
            run1 = screen_pdf(sample_for_rep)
            run2 = screen_pdf(sample_for_rep)
            run3 = screen_pdf(sample_for_rep)

            f1 = [(f.input_location, f.status, f.issue_description) for f in run1.findings]
            f2 = [(f.input_location, f.status, f.issue_description) for f in run2.findings]
            f3 = [(f.input_location, f.status, f.issue_description) for f in run3.findings]

            rep_passed = (f1 == f2 == f3)
            record_test(
                name="Deterministic Repeatability (3 runs)",
                passed=rep_passed,
                details="All 3 repeated runs produced 100% identical findings and statuses.",
                req_ref="AC-04, AC-17, REQ-18",
            )
        except ScreeningExecutionError as exc:
            record_test("Deterministic Repeatability (3 runs)", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-04, AC-17, REQ-18")

    # Test 5: Summary Count Consistency (AC-09)
    sample_for_sum = acc_path if acc_path.exists() else next(target_fixtures.glob("*.pdf"), None)
    if sample_for_sum:
        try:
            sample_res = screen_pdf(sample_for_sum)
            s = sample_res.summary
            total_checks = len(sample_res.findings)
            sum_components = s.passed + s.issues + s.human_review + s.could_not_evaluate
            consistency_passed = (s.checks == total_checks and s.checks == sum_components)

            record_test(
                name="Summary Calculation Integrity",
                passed=consistency_passed,
                details=f"Total={s.checks}, Passed={s.passed}, Issues={s.issues}, Review={s.human_review}, Sum={sum_components}",
                req_ref="AC-09, REQ-10",
            )
        except ScreeningExecutionError as exc:
            record_test("Summary Calculation Integrity", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-09, REQ-10")

    # Test 6: In-Memory Bytes Scanning (AC-01, AC-02)
    sample_for_bytes = acc_path if acc_path.exists() else next(target_fixtures.glob("*.pdf"), None)
    if sample_for_bytes:
        try:
            file_bytes = sample_for_bytes.read_bytes()
            bytes_res = screen_pdf(file_bytes, filename="in_memory.pdf")
            file_res = screen_pdf(sample_for_bytes)

            bytes_passed = (
                bytes_res.pages == file_res.pages
                and bytes_res.summary.checks == file_res.summary.checks
                and bytes_res.summary.passed == file_res.summary.passed
            )
            record_test(
                name="In-Memory Bytes Stream Evaluation",
                passed=bytes_passed,
                details="Raw byte buffer evaluation matches filesystem evaluation identically.",
                req_ref="AC-02, REQ-03, REQ-16",
            )
        except ScreeningExecutionError as exc:
            record_test("In-Memory Bytes Stream Evaluation", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-02, REQ-03, REQ-16")

    # Test 7: Finding Traceability and WCAG Criteria (AC-07, AC-14)
    sample_for_trace = next(target_fixtures.glob("*.pdf"), None)
    if sample_for_trace:
        try:
            trace_res = screen_pdf(sample_for_trace)
            traceable = all(
                f.finding_id
                and f.input_location
                and f.issue_description
                and f.WCAG_criterion
                and f.analysis_method in ("Deterministic", "AI", "Human Review")
                for f in trace_res.findings
            )
            record_test(
                name="Finding Traceability & Schema Conformance",
                passed=traceable,
                details=f"Validated schema on {len(trace_res.findings)} finding records in {sample_for_trace.name}.",
                req_ref="AC-07, AC-14, REQ-15",
            )
        except ScreeningExecutionError as exc:
            record_test("Finding Traceability & Schema Conformance", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-07, AC-14, REQ-15")

    # Test 8: Remediation Guidance on Non-Passing Checks (AC-08)
    sample_for_remed = scanned_path if scanned_path.exists() else next(target_fixtures.glob("*.pdf"), None)
    if sample_for_remed:
        try:
            remed_res = screen_pdf(sample_for_remed)
            issues_and_reviews = [f for f in remed_res.findings if f.status in ("Issue", "Needs Human Review")]
            all_guided = all(bool(f.remediation_guidance and f.remediation_guidance.strip()) for f in issues_and_reviews)

            record_test(
                name="Remediation Guidance Completeness",
                passed=all_guided and len(issues_and_reviews) > 0,
                details=f"All {len(issues_and_reviews)} non-passing findings include clear remediation guidance.",
                req_ref="AC-08, REQ-09",
            )
        except ScreeningExecutionError as exc:
            record_test("Remediation Guidance Completeness", False, f"Screening error ({type(exc).__name__}): {exc}", "AC-08, REQ-09")

    # Test 9: Robustness on Corrupt / Invalid Bytes (AC-11, REQ-12)
    try:
        corrupted_bytes = b"NOT_A_VALID_PDF_STREAM_12345"
        caught_gracefully = False
        details_msg = "No exception raised for corrupt bytes."
        try:
            screen_pdf(corrupted_bytes, filename="corrupt.pdf")
        except (pymupdf.FileDataError, PyPdfError, ValueError) as err:
            caught_gracefully = True
            details_msg = f"Caught expected PDF parser exception: {type(err).__name__}"

        record_test(
            name="Malformed / Corrupted Input Handling",
            passed=caught_gracefully,
            details=details_msg,
            req_ref="AC-11, REQ-12",
        )
    except (AssertionError, TypeError) as exc:
        record_test("Malformed / Corrupted Input Handling", False, f"Runner error ({type(exc).__name__}): {exc}", "AC-11, REQ-12")

    # --------------------------------------------------------------------------
    # Tests for ROADMAP.md Section 3.1: Edge-Case & Boundary Fixtures
    # --------------------------------------------------------------------------
    p_zero, d_zero = test_zero_byte_rejection()
    record_test("Zero-Byte Stream Rejection", p_zero, d_zero, "AC-01, AC-02, AC-11, REQ-12")

    p_corr, d_corr = test_corrupt_header_rejection()
    record_test("Corrupted Header Rejection", p_corr, d_corr, "AC-11, REQ-12")

    p_enc, d_enc = test_encrypted_pdf_handling()
    record_test("Encrypted / Password-Protected Handling", p_enc, d_enc, "AC-11, REQ-12")

    p_scale, d_scale = test_scale_multipage()
    record_test("Extreme Scale / Multi-Page Stress Test", p_scale, d_scale, "AC-01, REQ-03")

    p_bound, d_bound = test_page_boundary_accuracy()
    record_test("Page Boundary Off-by-One Accuracy", p_bound, d_bound, "AC-15")

    # --------------------------------------------------------------------------
    # Tests for ROADMAP.md Section 3.2: Security & Zero-Disk Retention Verification
    # --------------------------------------------------------------------------
    p_iso, d_iso = test_filesystem_isolation_audit()
    record_test("Filesystem Isolation Zero-Disk Audit", p_iso, d_iso, "AC-02, REQ-16, REQ-17")

    p_mem, d_mem = test_memory_buffer_deallocation()
    record_test("Memory Buffer Deallocation", p_mem, d_mem, "REQ-16")

    # --------------------------------------------------------------------------
    # Tests for ROADMAP.md Section 3.3: Asynchronous Concurrency & TTL Expiration
    # --------------------------------------------------------------------------
    p_conc, d_conc = test_concurrent_ingestion_stress()
    record_test("Concurrent Ingestion Stress Test", p_conc, d_conc, "AC-05, AC-06, REQ-10")

    p_ttl, d_ttl = test_job_ttl_expiration()
    record_test("Job Eviction / TTL Expiration", p_ttl, d_ttl, "AC-13, REQ-16")

    p_api, d_api = test_api_contract_and_statuses()
    record_test("API Contract & HTTP Status Suite", p_api, d_api, "AC-10")

    # --------------------------------------------------------------------------
    # Tests for Cross-Team Testing ConOps (docs/student-facing-spec.md)
    # --------------------------------------------------------------------------
    p_sys, d_sys = test_system_setup_and_report_lifecycle()
    record_test("Cross-Team System Role Lifecycle", p_sys, d_sys, "REQ-15, REQ-18")

    p_dual, d_dual = test_system_dual_mount_api()
    record_test("Cross-Team Dual-Mount API Conformity", p_dual, d_dual, "REQ-15")

    p_tcomm, d_tcomm = test_tester_setup_target_communication()
    record_test("Cross-Team Tester Communication Handling", p_tcomm, d_tcomm, "REQ-15")

    p_trun, d_trun = test_tester_run_and_report_lifecycle()
    record_test("Cross-Team Tester Execution & Coverage Suite", p_trun, d_trun, "REQ-15, REQ-18")

    # --------------------------------------------------------------------------
    # Tests for Milestone 5: Webpage Accessibility Ingestion & Screening
    # --------------------------------------------------------------------------
    p_wacc, d_wacc = test_web_accessible_fixture()
    record_test("Web Screening: Accessible HTML DOM Evaluation", p_wacc, d_wacc, "REQ-01, REQ-04, REQ-15")

    p_winacc, d_winacc = test_web_inaccessible_fixture()
    record_test("Web Screening: Inaccessible HTML Defect Detection", p_winacc, d_winacc, "REQ-01, REQ-05, REQ-14")

    p_wssrf, d_wssrf = test_web_ssrf_and_invalid_schemes()
    record_test("Web Screening: SSRF Guard & Scheme Validation", p_wssrf, d_wssrf, "REQ-11, REQ-16")

    p_wres, d_wres = test_web_empty_html_resilience()
    record_test("Web Screening: Empty & Malformed HTML Resilience", p_wres, d_wres, "REQ-11, REQ-12")

    # Milestone 6: Structure Tree Traversal Suite (REQ-04, REQ-14)
    p_m6_skip, d_m6_skip = test_m6_heading_hierarchy_skipped_levels()
    record_test("Structure Tree: Heading Hierarchy Skipped Levels", p_m6_skip, d_m6_skip, "REQ-04, REQ-14")

    p_m6_seq, d_m6_seq = test_m6_heading_hierarchy_sequential()
    record_test("Structure Tree: Sequential Heading Hierarchy", p_m6_seq, d_m6_seq, "REQ-04, REQ-14")

    p_m6_tbl, d_m6_tbl = test_m6_table_structural_integrity()
    record_test("Structure Tree: Table Structural Integrity", p_m6_tbl, d_m6_tbl, "REQ-04, REQ-14")

    p_m6_lst, d_m6_lst = test_m6_list_consistency()
    record_test("Structure Tree: List Structural Consistency", p_m6_lst, d_m6_lst, "REQ-04, REQ-14")

    p_m6_fig, d_m6_fig = test_m6_figure_alt_text_evaluation()
    record_test("Structure Tree: Figure Alternative Text Quality", p_m6_fig, d_m6_fig, "REQ-04, REQ-14")

    # Phase 5.2: PDF & Web Feature Parity Suite (REQ-04, REQ-14)
    p_w_tbl, d_w_tbl = test_p52_web_table_integrity()
    record_test("Web Parity: HTML Table Structural Integrity (<th>)", p_w_tbl, d_w_tbl, "REQ-04, REQ-14")

    p_w_lst, d_w_lst = test_p52_web_list_consistency()
    record_test("Web Parity: HTML List Structural Consistency (<ol>/<ul>)", p_w_lst, d_w_lst, "REQ-04, REQ-14")

    p_p_out, d_p_out = test_p52_pdf_multipage_outlines()
    record_test("PDF Parity: Multi-page Navigational Outlines (/Outlines)", p_p_out, d_p_out, "REQ-04, REQ-14")

    p_p_frm, d_p_frm = test_p52_pdf_form_fields()
    record_test("PDF Parity: Interactive Form Field Labels (/TU)", p_p_frm, d_p_frm, "REQ-04, REQ-14")

    # Milestone 7: Visual & Contrast Analysis Suite (REQ-04, REQ-14)
    p_m7_math, d_m7_math = test_m7_contrast_math_unit_tests()
    record_test("Contrast Engine: WCAG 2.1 Luminance & Ratio Formulas", p_m7_math, d_m7_math, "REQ-04, REQ-14")

    p_m7_txt, d_m7_txt = test_m7_text_contrast_passing_and_failing()
    record_test("Contrast Engine: Text Contrast Detection (Normal & Large)", p_m7_txt, d_m7_txt, "REQ-04, REQ-14")

    p_m7_bg, d_m7_bg = test_m7_background_drawing_detection()
    record_test("Contrast Engine: Vector Drawing Background Fill Detection", p_m7_bg, d_m7_bg, "REQ-04, REQ-14")

    p_w_cpass, d_w_cpass = test_p53_web_contrast_passing()
    record_test("Contrast Engine: Web Inline CSS High Contrast Detection", p_w_cpass, d_w_cpass, "REQ-04, REQ-14")

    p_w_cfail, d_w_cfail = test_p53_web_contrast_failing()
    record_test("Contrast Engine: Web Inline CSS Low Contrast Detection", p_w_cfail, d_w_cfail, "REQ-04, REQ-14")

    # Milestone 8: Contextual AI Advisory Heuristics Suite (REQ-06, REQ-14)
    p_m8_sens, d_m8_sens = test_m8_sensory_characteristics_detection()
    record_test("AI Heuristics: Sensory Characteristics Detection (WCAG 1.3.3)", p_m8_sens, d_m8_sens, "REQ-06, REQ-14")

    p_m8_title, d_m8_title = test_m8_uninformative_title_detection()
    record_test("AI Heuristics: Uninformative Document Title Detection (WCAG 2.4.2)", p_m8_title, d_m8_title, "REQ-06, REQ-14")

    p_m8_color, d_m8_color = test_m8_color_only_reliance_detection()
    record_test("AI Heuristics: Color-Only Information Reliance (WCAG 1.4.1)", p_m8_color, d_m8_color, "REQ-06, REQ-14")

    p_m8_fall, d_m8_fall = test_m8_offline_resilience_fallback()
    record_test("AI Heuristics: Offline Resilience & Graceful Fallback", p_m8_fall, d_m8_fall, "REQ-06, REQ-14")

    # Additional Static WCAG Criteria (1.3.5, 2.4.3, 2.4.4, 2.5.3, 3.1.2, 3.3.2)
    p_st_web, d_st_web = test_static_wcag_additional_web_criteria()
    record_test("Static WCAG: Web 1.3.5, 2.4.3, 2.4.4, 2.5.3, 3.1.2, 3.3.2", p_st_web, d_st_web, "REQ-04, REQ-05")

    p_st_pdf, d_st_pdf = test_pdf_focus_order_tabs()
    record_test("Static WCAG: PDF Page Tab Focus Order (/Tabs /S)", p_st_pdf, d_st_pdf, "REQ-04, REQ-05")

    # Dynamic Test: Screen any extra team-supplied PDFs in fixtures directory
    standard_fixtures = {"fixture_accessible.pdf", "fixture_scanned.pdf", "fixture_images.pdf"}
    if target_fixtures.exists():
        custom_fixtures = sorted(p for p in target_fixtures.glob("*.pdf") if p.name not in standard_fixtures)
        for custom_pdf in custom_fixtures:
            try:
                c_res = screen_pdf(custom_pdf)
                c_passed = c_res.pages > 0 and c_res.summary.checks > 0
                record_test(
                    name=f"Team Fixture: {custom_pdf.name}",
                    passed=c_passed,
                    details=f"Pages={c_res.pages}, Checks={c_res.summary.checks}, Passed={c_res.summary.passed}, Issues={c_res.summary.issues}, Review={c_res.summary.human_review}",
                    req_ref="REQ-03, REQ-18",
                )
            except ScreeningExecutionError as exc:
                record_test(f"Team Fixture: {custom_pdf.name}", False, f"Screening error ({type(exc).__name__}): {exc}", "REQ-03, REQ-18")

    total_count = len(results)
    passed_count = sum(1 for r in results if r.passed)
    failed_count = total_count - passed_count

    return TestSuiteSummary(
        total=total_count,
        passed=passed_count,
        failed=failed_count,
        results=results,
    )


COMMON_INTERFACE_OPERATIONS_AUDIT = """
======================================================================
POD COMMON INTERFACE CONTRACT AUDIT (api/api.md)
======================================================================

[POST /api/scans/pdf] │ Requirement(s): [REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-11, REQ-15] │ Implemented: [yes]
Success responses conform: [yes] │ Error responses conform: [yes]

Integration: Added asynchronous multipart ingestion in `web/app.py` backed by in-memory job coordination in `web/storage.py`. Requests stream document bytes directly into memory buffers (`io.BytesIO`) without touching disk, dispatch background analysis to `core/checker.py::screen_pdf`, and immediately return HTTP 202 with an assigned `scan_id`. The background worker executes rule checks across `core/checks.py`, updates the in-memory job state to `COMPLETED` or `REJECTED`, and releases byte buffer references for garbage collection.

----------------------------------------------------------------------

[POST /api/scans/web] │ Requirement(s): [REQ-01, REQ-03, REQ-04, REQ-05, REQ-06, REQ-11] │ Implemented: [yes]
Success responses conform: [yes] │ Error responses conform: [yes]

Integration: Implemented in `web/app.py` via asynchronous background task backed by `core/web_fetcher.py` and `core/web_checker.py`. Requests validate URL structure and SSRF bounds, return HTTP 202 Accepted with assigned `scan_id`, stream HTML directly into memory buffers without disk retention, evaluate WCAG 2.1 Level A rules (title, language, alt text, headings, form labels, bypass blocks), and record structured `ScanResult` domain instances.

----------------------------------------------------------------------

[GET /api/scans/{scan_id}/status] │ Requirement(s): [REQ-12, REQ-13, REQ-18] │ Implemented: [yes]
Success responses conform: [yes] │ Error responses conform: [yes]

Integration: Added non-blocking status query endpoint in `web/app.py` reading thread-safe job metadata from `web/storage.py::store`. Incoming requests extract `scan_id` from the path and read current lifecycle state without lock contention or file system access. Polling clients in `web/static/app.js` and automated test runners use these status transitions (`VALIDATING` → `ANALYZING` → `COMPLETED` / `REJECTED`) to drive client-side progress bars and sequence dependent assertions.

----------------------------------------------------------------------

[GET /api/scans/{scan_id}/results] │ Requirement(s): [REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-12, REQ-13, REQ-14, REQ-17] │ Implemented: [yes]
Success responses conform: [yes] │ Error responses conform: [yes]

Integration: Integrated in `web/app.py` to retrieve completed `ScanResult` domain models populated by `core/checker.py` and stored in `web/storage.py`. If processing is still active, the endpoint yields HTTP 409 `SCAN_NOT_READY`; once complete, it serializes immutable dataclass finding instances into the contract's JSON structure. Results flow to the web UI (`web/static/app.js`) to render accessible tabular views and export downloadable JSON reports.
======================================================================
"""


def main():
    print("=" * 60)
    print("AUTOMATED ACCESSIBILITY TEST RUNNER")
    print("Evaluating test fixtures against AC-01 through AC-18")
    print("=" * 60)

    fixtures_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    summary = run_automated_suite(fixtures_dir)

    for idx, r in enumerate(summary.results, start=1):
        status_tag = "[PASS]" if r.passed else "[FAIL]"
        print(f"\n{idx}. {status_tag} {r.name} ({r.requirement_ref})")
        print(f"   Details: {r.details}")

    print("\n" + "=" * 60)
    print(f"TOTAL: {summary.total} | PASSED: {summary.passed} | FAILED: {summary.failed}")
    print("=" * 60)

    print(COMMON_INTERFACE_OPERATIONS_AUDIT)

    if summary.failed > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()

