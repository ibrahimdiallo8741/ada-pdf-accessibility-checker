import logging
import time
import uuid
from html.parser import HTMLParser
from typing import Any

from core.ai_evaluator import evaluate_ai_heuristics
from core.models import Finding, ScanResult, ScanSummary
from core.web_checks import (
    check_web_bypass_blocks,
    check_web_contrast,
    check_web_focus_order,
    check_web_form_labels,
    check_web_headings,
    check_web_images,
    check_web_input_instructions,
    check_web_input_purpose,
    check_web_label_in_name,
    check_web_lang_parts,
    check_web_language,
    check_web_link_purpose,
    check_web_lists,
    check_web_tables,
    check_web_title,
)

logger = logging.getLogger("adacheck.web")


class WebDOMExtractor(HTMLParser):
    """Streaming, zero-disk in-memory HTML parser extracting accessibility landmarks and elements."""

    def __init__(self) -> None:
        super().__init__()
        self.html_lang: str | None = None
        self.title_text: str | None = None
        self._in_title: bool = False
        self._current_title_chunks: list[str] = []

        self.images: list[dict[str, Any]] = []
        self.headings: list[tuple[int, str]] = []
        self._in_heading: int = 0
        self._current_heading_chunks: list[str] = []

        # Form controls & labels
        self.controls: list[dict[str, Any]] = []
        self._labels_for: set[str] = set()
        self._in_label: bool = False

        # Bypass blocks
        self.has_skip_link: bool = False
        self.has_main_landmark: bool = False

        # Tables & Lists (WCAG 1.3.1 Parity)
        self.tables: list[dict[str, Any]] = []
        self._current_table: dict[str, Any] | None = None
        self.lists: list[dict[str, Any]] = []
        self._list_stack: list[dict[str, Any]] = []

        # Styled Elements (WCAG 1.4.3 Contrast Parity)
        self.styled_elements: list[dict[str, Any]] = []

        # Additional Static WCAG Checks (1.3.5, 2.4.3, 2.4.4, 2.5.3, 3.1.2, 3.3.2)
        self.positive_tabindex_count: int = 0
        self.links: list[dict[str, str]] = []
        self._in_a: bool = False
        self._current_a_chunks: list[str] = []
        self._current_a_attrs: dict[str, str] = {}
        self.lang_parts: list[str] = []
        self._in_button: bool = False
        self._current_button_chunks: list[str] = []
        self._current_button_aria: str = ""
        self.label_in_name_elements: list[dict[str, str]] = []
        self._current_label_chunks: list[str] = []
        self._current_label_for: str = ""
        self._label_texts_by_for: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = {k.lower(): (v or "") for k, v in attrs}
        tag_lower = tag.lower()

        # Capture elements with inline style declarations for contrast analysis
        style_val = attr_dict.get("style", "").strip()
        if style_val:
            s_lower = style_val.lower()
            if "color" in s_lower or "background" in s_lower:
                self.styled_elements.append({
                    "tag": tag_lower,
                    "style": style_val,
                })

        # Track positive tabindex (WCAG 2.4.3)
        if "tabindex" in attr_dict:
            try:
                if int(attr_dict["tabindex"].strip()) > 0:
                    self.positive_tabindex_count += 1
            except ValueError:
                pass

        if tag_lower == "html":
            self.html_lang = attr_dict.get("lang")
        elif "lang" in attr_dict:
            self.lang_parts.append(attr_dict.get("lang", ""))

        elif tag_lower == "title":
            self._in_title = True
            self._current_title_chunks = []

        elif tag_lower in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._in_heading = int(tag_lower[1])
            self._current_heading_chunks = []

        elif tag_lower == "img":
            has_alt = "alt" in attr_dict
            self.images.append({
                "src": attr_dict.get("src", ""),
                "alt": attr_dict.get("alt", ""),
                "has_alt": has_alt,
            })

        elif tag_lower == "table":
            self._current_table = {"has_th": False, "th_count": 0, "td_count": 0, "row_count": 0}

        elif tag_lower == "tr":
            if self._current_table is not None:
                self._current_table["row_count"] += 1

        elif tag_lower == "th":
            if self._current_table is not None:
                self._current_table["has_th"] = True
                self._current_table["th_count"] += 1

        elif tag_lower == "td":
            if self._current_table is not None:
                self._current_table["td_count"] += 1

        elif tag_lower in ("ul", "ol"):
            self._list_stack.append({"tag": tag_lower, "li_count": 0})

        elif tag_lower == "li":
            if self._list_stack:
                self._list_stack[-1]["li_count"] += 1

        elif tag_lower == "label":
            self._in_label = True
            self._current_label_chunks = []
            target_for = (attr_dict.get("for") or "").strip()
            self._current_label_for = target_for
            if target_for:
                self._labels_for.add(target_for)

        elif tag_lower == "button":
            self._in_button = True
            self._current_button_chunks = []
            self._current_button_aria = attr_dict.get("aria-label", "").strip()

        elif tag_lower in ("input", "select", "textarea"):
            control_type = attr_dict.get("type", "").lower()
            # Ignore hidden inputs and submit/button inputs that have intrinsic labels
            if control_type not in ("hidden", "submit", "button", "reset", "image"):
                cid = attr_dict.get("id", "").strip()
                aria_label = attr_dict.get("aria-label", "").strip()
                has_aria = bool(aria_label or attr_dict.get("aria-labelledby"))
                has_instr = bool(
                    attr_dict.get("placeholder", "").strip()
                    or attr_dict.get("title", "").strip()
                    or attr_dict.get("aria-describedby", "").strip()
                )
                self.controls.append({
                    "tag": tag_lower,
                    "type": control_type,
                    "id": cid,
                    "name": attr_dict.get("name", "").strip(),
                    "autocomplete": attr_dict.get("autocomplete", "").strip(),
                    "aria_label": aria_label,
                    "required": "required" in attr_dict or attr_dict.get("aria-required", "").lower() == "true",
                    "has_pattern": bool(attr_dict.get("pattern", "").strip()),
                    "has_instruction": has_instr,
                    "has_aria": has_aria,
                    "in_label": self._in_label,
                })

        elif tag_lower == "main" or attr_dict.get("role") == "main":
            self.has_main_landmark = True

        elif tag_lower == "a":
            href = attr_dict.get("href", "").strip().lower()
            if href.startswith("#") and len(href) > 1:
                # Potential skip link
                self.has_skip_link = True
            self._in_a = True
            self._current_a_chunks = []
            self._current_a_attrs = {
                "aria_label": attr_dict.get("aria-label", "").strip(),
                "title": attr_dict.get("title", "").strip(),
            }

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower == "title":
            self._in_title = False
            self.title_text = "".join(self._current_title_chunks).strip()

        elif tag_lower in ("h1", "h2", "h3", "h4", "h5", "h6"):
            text = "".join(self._current_heading_chunks).strip()
            if self._in_heading > 0:
                self.headings.append((self._in_heading, text))
            self._in_heading = 0

        elif tag_lower == "label":
            self._in_label = False
            lbl_text = " ".join("".join(self._current_label_chunks).split())
            if self._current_label_for and lbl_text:
                self._label_texts_by_for[self._current_label_for] = lbl_text
            self._current_label_for = ""

        elif tag_lower == "button":
            self._in_button = False
            btn_text = " ".join("".join(self._current_button_chunks).split())
            if btn_text and self._current_button_aria:
                self.label_in_name_elements.append({
                    "visible_text": btn_text,
                    "aria_label": self._current_button_aria,
                })
            self._current_button_aria = ""

        elif tag_lower == "a":
            self._in_a = False
            a_text = " ".join("".join(self._current_a_chunks).split())
            self.links.append({
                "text": a_text,
                "aria_label": self._current_a_attrs.get("aria_label", ""),
                "title": self._current_a_attrs.get("title", ""),
            })
            if a_text and self._current_a_attrs.get("aria_label"):
                self.label_in_name_elements.append({
                    "visible_text": a_text,
                    "aria_label": self._current_a_attrs["aria_label"],
                })

        elif tag_lower == "table":
            if self._current_table is not None:
                self.tables.append(self._current_table)
                self._current_table = None

        elif tag_lower in ("ul", "ol"):
            if self._list_stack:
                self.lists.append(self._list_stack.pop())

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._current_title_chunks.append(data)
        if self._in_heading > 0:
            self._current_heading_chunks.append(data)
        if self._in_label:
            self._current_label_chunks.append(data)
        if self._in_button:
            self._current_button_chunks.append(data)
        if self._in_a:
            self._current_a_chunks.append(data)

    def finalize(self) -> None:
        """Post-process relationships such as explicit label 'for' associations."""
        for c in self.controls:
            c_id = c.get("id")
            c["has_label"] = (
                c.get("in_label", False)
                or c.get("has_aria", False)
                or (bool(c_id) and c_id in self._labels_for)
            )
            if c_id and c_id in self._label_texts_by_for and c.get("aria_label"):
                self.label_in_name_elements.append({
                    "visible_text": self._label_texts_by_for[c_id],
                    "aria_label": c["aria_label"],
                })


def screen_html(
    html_content: str,
    url: str,
    scan_id: str | None = None,
) -> ScanResult:
    """Performs deterministic accessibility screening on raw HTML content in memory."""
    t0 = time.perf_counter()
    if scan_id is None:
        scan_id = f"W-{uuid.uuid4().hex[:8].upper()}"

    logger.info("Web scan [%s] started: url='%s', size=%d bytes HTML", scan_id, url, len(html_content or ""))

    extractor = WebDOMExtractor()
    try:
        extractor.feed(html_content or "")
        extractor.finalize()
    except Exception as exc:
        finding = Finding(
            finding_id="W001",
            input_location="HTML Document",
            issue_description=f"HTML parsing failure: {exc}",
            WCAG_criterion="General Accessibility",
            analysis_method="Deterministic",
            status="Could Not Evaluate",
            remediation_guidance="Ensure target webpage delivers valid, well-formed HTML syntax.",
        )
        return ScanResult(
            scan_id=scan_id,
            file_or_url=url,
            pages=1,
            summary=ScanSummary(checks=1, passed=0, issues=0, human_review=0, could_not_evaluate=1),
            findings=[finding],
        )

    findings: list[Finding] = []
    f_counter = 1

    # 1. Page Title Check (WCAG 2.4.2)
    findings.append(check_web_title(extractor.title_text, finding_id=f"W{f_counter:03d}"))
    f_counter += 1

    # 2. Page Language Check (WCAG 3.1.1)
    findings.append(check_web_language(extractor.html_lang, finding_id=f"W{f_counter:03d}"))
    f_counter += 1

    # 3. Image Alt Attributes (WCAG 1.1.1)
    findings.append(check_web_images(extractor.images, finding_id=f"W{f_counter:03d}"))
    f_counter += 1

    # 4. Heading Structure (WCAG 1.3.1)
    findings.append(check_web_headings(extractor.headings, finding_id=f"W{f_counter:03d}"))
    f_counter += 1

    # 5. Form Control Labels (WCAG 1.3.1 & 4.1.2)
    findings.append(check_web_form_labels(extractor.controls, finding_id=f"W{f_counter:03d}"))
    f_counter += 1

    # 6. Bypass Blocks (WCAG 2.4.1)
    findings.append(
        check_web_bypass_blocks(
            has_skip_link=extractor.has_skip_link,
            has_main_landmark=extractor.has_main_landmark,
            finding_id=f"W{f_counter:03d}",
        )
    )
    f_counter += 1

    # 7. Data Tables Check (WCAG 1.3.1 Parity) - evaluated when tables exist
    if extractor.tables:
        findings.append(check_web_tables(extractor.tables, finding_id=f"W{f_counter:03d}"))
        f_counter += 1

    # 8. List Structure Check (WCAG 1.3.1 Parity) - evaluated when lists exist
    if extractor.lists:
        findings.append(check_web_lists(extractor.lists, finding_id=f"W{f_counter:03d}"))
        f_counter += 1

    # 9. Contrast Ratio Check (WCAG 1.4.3 Visual Parity) - evaluated when styled elements exist
    if extractor.styled_elements:
        findings.append(check_web_contrast(extractor.styled_elements, finding_id=f"W{f_counter:03d}"))
        f_counter += 1

    # 10. Static WCAG Checks (1.3.5, 2.4.3, 2.4.4, 2.5.3, 3.1.2, 3.3.2)
    ip_finding = check_web_input_purpose(extractor.controls, finding_id=f"W{f_counter:03d}")
    if ip_finding:
        findings.append(ip_finding)
        f_counter += 1

    if extractor.links or extractor.controls or extractor.positive_tabindex_count > 0:
        findings.append(check_web_focus_order(extractor.positive_tabindex_count, finding_id=f"W{f_counter:03d}"))
        f_counter += 1

    lp_finding = check_web_link_purpose(extractor.links, finding_id=f"W{f_counter:03d}")
    if lp_finding:
        findings.append(lp_finding)
        f_counter += 1

    lin_finding = check_web_label_in_name(extractor.label_in_name_elements, finding_id=f"W{f_counter:03d}")
    if lin_finding:
        findings.append(lin_finding)
        f_counter += 1

    lparts_finding = check_web_lang_parts(extractor.lang_parts, finding_id=f"W{f_counter:03d}")
    if lparts_finding:
        findings.append(lparts_finding)
        f_counter += 1

    instr_finding = check_web_input_instructions(extractor.controls, finding_id=f"W{f_counter:03d}")
    if instr_finding:
        findings.append(instr_finding)
        f_counter += 1

    # 11. Contextual AI Heuristics (Milestone 8)
    html_title = (extractor.title_text or "").strip()
    ai_findings, f_counter = evaluate_ai_heuristics(
        title=html_title,
        content_items=[("HTML <body>", html_content)],
        start_counter=f_counter,
    )
    findings.extend(ai_findings)

    summary = ScanSummary(
        checks=len(findings),
        passed=sum(1 for f in findings if f.status == "Pass"),
        issues=sum(1 for f in findings if f.status == "Issue"),
        human_review=sum(1 for f in findings if f.status == "Needs Human Review"),
        could_not_evaluate=sum(1 for f in findings if f.status == "Could Not Evaluate"),
    )

    elapsed_ms = (time.perf_counter() - t0) * 1000
    logger.info(
        "Web scan [%s] completed in %.1fms: %d checks (Pass=%d, Issue=%d, Review=%d, CouldNotEval=%d)",
        scan_id,
        elapsed_ms,
        summary.checks,
        summary.passed,
        summary.issues,
        summary.human_review,
        summary.could_not_evaluate,
    )

    return ScanResult(
        scan_id=scan_id,
        file_or_url=url,
        pages=1,
        summary=summary,
        findings=findings,
    )

