# WCAG Checks & Remediation Reference

> **Executive Summary**: This document specifies the 5 rule-based screening checks currently implemented in the ADA Compliance Checker. It defines the mapping to WCAG 2.1 Level AA and ADA Title II technical criteria, evaluation boundaries, status classification rules, and standard remediation guidance.

---

## 1. Non-Negotiable Screening Principles

1. **Preliminary Screening vs. Legal Certification**:
   Automated checks evaluate technical heuristics. They can detect common accessibility barriers, but **cannot guarantee or certify full ADA Title II or WCAG compliance**. Manual inspection by assistive technology users remains mandatory.
2. **Authorized Screening Statuses**:
   Every finding must be labeled with exactly one of four statuses:
   - `Pass`: Heuristic rule satisfied.
   - `Issue`: Concrete barrier detected requiring remediation.
   - `Needs Human Review`: Elements detected (e.g. images) whose accessibility requires human evaluation.
   - `Could Not Evaluate`: Parser exception or encrypted stream prevented evaluation.
3. **Mandatory Remediation Guidance**:
   Every finding that is not a `Pass` must provide actionable, plain-English remediation instructions to guide the document author.

---

## 2. Check Specifications

### Check 1: Document Title (`check_title`)
- **WCAG Success Criterion**: [WCAG 2.4.2 Page Titled (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/page-titled.html)
- **PDF Technique**: [PDF18: Specifying the document title using the Title entry in the document information dictionary](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF18)
- **Implementation**: Evaluates `doc.metadata.get("title")` and `reader.metadata.title`.
- **Status Classification**:
  - `Pass`: Title metadata exists, is a non-empty string, and contains more than whitespace.
  - `Issue`: Title metadata is missing, `None`, or empty.
- **Evaluation Boundaries**:
  - Validates presence of document metadata title string.
  - Does *not* evaluate whether the title is descriptively accurate or meaningful.
  - Does *not* verify whether the PDF viewer is configured to display the document title in its title bar (`/ViewerPreferences << /DisplayDocTitle true >>`).

### Check 2: Document Language (`check_language`)
- **WCAG Success Criterion**: [WCAG 3.1.1 Language of Page (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/language-of-page.html)
- **PDF Technique**: [PDF16: Setting the default language using the /Lang entry in the document catalog](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF16)
- **Implementation**: Inspects `reader.root_object.get("/Lang")`.
- **Status Classification**:
  - `Pass`: `/Lang` entry exists in the document catalog dictionary and contains a non-empty string.
  - `Issue`: `/Lang` entry is missing or empty.
- **Evaluation Boundaries**:
  - Confirms declaration of default document language.
  - Does *not* validate BCP 47 language subtag syntax (RFC 5646).
  - Does *not* detect passages or phrases written in a secondary language (`/Lang` attribute on structure elements).

### Check 3: Document Structure Tree (`check_structure`)
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html)
- **PDF Technique**: [PDF7: Using the PDF table of contents to provide navigational aids / Tagged PDF](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF7)
- **Implementation**: Inspects `reader.root_object.get("/StructTreeRoot")`.
- **Status Classification**:
  - `Pass`: `/StructTreeRoot` dictionary exists in the catalog.
  - `Issue`: `/StructTreeRoot` is absent (document is untagged).
- **Evaluation Boundaries**:
  - Proves the document contains a Tagged PDF root dictionary.
  - Does *not* verify semantic correctness of tags (e.g. `<H1>` through `<H6>`, `<Table>`, `<L>`).
  - Does *not* verify logical reading order or proper nesting of structural elements.

### Check 4: Page Text Layer (`check_page_text`)
- **WCAG Success Criterion**: [WCAG 1.4.5 Images of Text (Level AA)](https://www.w3.org/WAI/WCAG21/Understanding/images-of-text.html)
- **Implementation**: Evaluates `len(page.get_text().strip())` per page using PyMuPDF.
- **Status Classification**:
  - `Pass`: Extractable text layer contains 1 or more non-whitespace characters.
  - `Issue`: Page contains 0 extractable text characters (indicates scanned bitmap, pure raster graphic, or outlined glyphs).
- **Evaluation Boundaries**:
  - Verifies presence of digitally selectable and searchable text stream.
  - Does *not* guarantee reading order, character encoding fidelity, or screen-reader usability.
  - Does *not* perform OCR on scanned pages.

### Check 5: Embedded Image Resources (`check_page_images`)
- **WCAG Success Criterion**: [WCAG 1.1.1 Non-text Content (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/non-text-content.html)
- **PDF Technique**: [PDF1: Applying text alternatives to images using the Alt entry](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF1)
- **Implementation**: Calls `page.get_images(full=True)` per page using PyMuPDF.
- **Status Classification**:
  - `Pass`: Page contains 0 image resources.
  - `Needs Human Review`: Page contains 1 or more embedded image resources.
- **Evaluation Boundaries**:
  - Detects raster image XObjects referenced in the page resource dictionary.
  - Does *not* evaluate whether image structure tags contain `/Alt` alternative text.
  - Does *not* evaluate whether images are marked as decorative artifacts (`/Artifact`).
  - Does *not* detect visual diagrams rendered via vector path drawing operations.

---

## 2.1 Milestone 6: Deep Semantic Structure Tree Checks (`core/pdf_struct_parser.py`)

### Check 6: Heading Hierarchy Nesting
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html) & [2.4.6 Headings and Labels (Level AA)](https://www.w3.org/WAI/WCAG21/Understanding/headings-and-labels.html)
- **PDF Technique**: [PDF9: Providing headings by marking content with heading tags in PDF documents](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF9)
- **Implementation**: Recursively inspects `/StructTreeRoot` `/K` elements; resolves custom tags via `/RoleMap`. Evaluates sequence of `/H1` through `/H6`.
- **Status Classification**:
  - `Pass`: All heading tags are sequential without skipping levels.
  - `Issue`: Non-sequential heading hierarchy detected (e.g. `<H1>` immediately followed by `<H3>`).

### Check 7: Data Table Structural Integrity
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html)
- **PDF Technique**: [PDF6: Using table elements for table markup in PDF documents](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF6)
- **Implementation**: Inspects `/Table` structural elements for rows (`/TR`) containing header cells (`/TH`) and data cells (`/TD`).
- **Status Classification**:
  - `Pass`: Table contains row elements with associated header cell (`/TH`) definitions.
  - `Issue`: Table lacks header cells (`/TH`) or data cells are declared without associated headers.

### Check 8: List Structural Consistency
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html)
- **PDF Technique**: [PDF21: Using List tags for lists in PDF documents](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF21)
- **Implementation**: Inspects `/L` (List) structural elements and child `/LI` item containers.
- **Status Classification**:
  - `Pass`: List items are properly encapsulated in `/LI` with label (`/Lbl`) and body (`/LBody`) tags.
  - `Issue`: List contains non-`/LI` children or `/LI` elements lack label/body structure.

### Check 9: Figure Alternative Text Quality
- **WCAG Success Criterion**: [WCAG 1.1.1 Non-text Content (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/non-text-content.html)
- **PDF Technique**: [PDF1: Applying text alternatives to images with the Alt entry in PDF documents](https://www.w3.org/WAI/WCAG21/Techniques/pdf/PDF1)
- **Implementation**: Inspects `/Figure` structural elements for `/Alt` entries or `/Artifact` classification.
- **Status Classification**:
  - `Pass`: Figure element has descriptive `/Alt` text or is marked as decorative `/Artifact`.
  - `Issue`: Figure element lacks alternative text `/Alt` entry.
  - `Needs Human Review`: Contextual quality and accuracy of the alternative description requires human verification.

---

## 2.2 Milestone 7: Visual & Contrast Analysis (`core/contrast_analyzer.py`)

### Check 10: Text-to-Background Contrast Ratio
- **WCAG Success Criterion**: [WCAG 1.4.3 Contrast (Minimum) (Level AA)](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html)
- **Implementation**: Extracts text span font sizes, flags, and sRGB integer colors via PyMuPDF; inspects underlying vector drawings (`page.get_drawings()`) to establish enclosing background fill colors.
- **Formula**: Relative luminance $L = 0.2126 R + 0.7152 G + 0.0722 B$ (linearized sRGB); Contrast Ratio $\text{CR} = (L_1 + 0.05) / (L_2 + 0.05)$.
- **Status Classification**:
  - `Pass`: All evaluated text spans satisfy WCAG AA contrast ($\ge 4.5:1$ for normal text, $\ge 3.0:1$ for large text).
  - `Issue`: One or more text spans fail minimum contrast ratio requirements.

### Check 11: Web Inline CSS Text Contrast Parity
- **WCAG Success Criterion**: [WCAG 1.4.3 Contrast (Minimum) (Level AA)](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html)
- **Implementation**: Inspects elements with inline `style` attributes (`color` and `background-color`/`background`). Evaluates contrast ratio using the shared relative luminance engine (`core/web_checks.py::check_web_contrast`).
- **Status Classification**:
  - `Pass`: Inline styled elements satisfy WCAG AA contrast ($\ge 4.5:1$ normal, $\ge 3.0:1$ large).
  - `Issue`: Low contrast detected on inline styled elements.
  - `Needs Human Review`: No inline color styles detected; visual contrast depends on external stylesheets.

---

## 2.3 Milestone 8: Contextual AI Advisory Heuristics (`core/ai_evaluator.py`)

### Check 12: Sensory Characteristics (AI Advisory)
- **WCAG Success Criterion**: [WCAG 1.3.3 Sensory Characteristics (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/sensory-characteristics.html)
- **Implementation**: Contextual analysis of instructions relying on shape, size, or spatial orientation (e.g. "click the green button on the right", "see diagram below").
- **Status**: Always `Needs Human Review` (`analysis_method="AI"`). Never automated fail or pass.

### Check 13: Document Title Descriptiveness (AI Advisory)
- **WCAG Success Criterion**: [WCAG 2.4.2 Page Titled (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/page-titled.html) & [2.4.6 Headings and Labels (Level AA)](https://www.w3.org/WAI/WCAG21/Understanding/headings-and-labels.html)
- **Implementation**: Evaluates whether document title is generic, uninformative, or default software placeholders (e.g. `"Untitled Document"`, `"Scan001"`, `"Report"`, `"Draft"`).
- **Status**: `Needs Human Review` with actionable title guidance.

### Check 14: Color-Only Information Reliance (AI Advisory)
- **WCAG Success Criterion**: [WCAG 1.4.1 Use of Color (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/use-of-color.html)
- **Implementation**: Detects instructions or states communicated solely through color without secondary text or visual indicators (e.g. "required fields are in red").
- **Status**: `Needs Human Review` with multi-modal remediation guidance.

---

## 2.4 Feature Parity Checks (PDF & Web)

### Check 15: PDF Navigation Outlines (`check_pdf_outlines`)
- **WCAG Success Criterion**: [WCAG 2.4.1 Bypass Blocks (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/bypass-blocks.html)
- **Implementation**: For multi-page PDFs ($> 3$ pages), verifies presence of `/Outlines` dictionary in document catalog.
- **Status**: `Pass` if bookmarks exist; `Needs Human Review` if multi-page document lacks outlines.

### Check 16: Interactive Form Field Tooltips (`check_pdf_form_fields`)
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html) & [4.1.2 Name, Role, Value (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/name-role-value.html)
- **Implementation**: Inspects `/AcroForm` `/Fields` array to verify interactive form fields provide user-facing tooltip descriptions via `/TU`.
- **Status**: `Pass` if all fields have `/TU`; `Issue` if fields lack `/TU` descriptions.

### Check 17: Web Data Table Header Markup (`check_web_tables`)
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html)
- **Implementation**: Inspects `<table>` elements in HTML DOM to verify `<th>` header cell elements are present.
- **Status**: `Pass` if headers are declared; `Issue` if table composed solely of `<td>` data cells.

### Check 18: Web List Structural Consistency (`check_web_lists`)
- **WCAG Success Criterion**: [WCAG 1.3.1 Info and Relationships (Level A)](https://www.w3.org/WAI/WCAG21/Understanding/info-and-relationships.html)
- **Implementation**: Verifies `<ol>` and `<ul>` list containers encapsulate items within `<li>` elements.
- **Status**: `Pass` if valid; `Issue` if list container is empty or malformed.

---

## 3. Remediation Guidance Catalog

| Rule ID | Finding Status | Condition | Standard Remediation Text |
|---|---|---|---|
| `TITLE_001` | `Issue` | Document Title missing or empty | Set the document title in PDF document properties (e.g., File > Properties in Adobe Acrobat or via document authoring software before export). |
| `LANG_001` | `Issue` | Default language undeclared | Set the default document language in the PDF catalog properties (e.g., File > Properties > Advanced > Reading Options > Language in Acrobat). |
| `STRUCT_001` | `Issue` | Structure tree missing | Enable PDF tagging in your export settings (e.g., 'Save as Tagged PDF' in Microsoft Word or InDesign) or use Adobe Acrobat Autotag tool. |
| `TEXT_001` | `Issue` | Page lacks digital text layer | Run Optical Character Recognition (OCR) on this scanned page to generate a selectable text layer for assistive technology. |
| `IMG_001` | `Needs Human Review` | Image resources discovered | Review images on this page to ensure meaningful images have descriptive alternative text (/Alt) and decorative images are marked as artifacts. |
| `HEAD_001` | `Issue` | Skipped heading hierarchy level | Nest heading tags sequentially without skipping levels (e.g. nest &lt;H2&gt; before &lt;H3&gt;). |
| `TABLE_001` | `Issue` | Table missing header cells | Structure tables with row/column header cells (&lt;TH&gt; or &lt;th&gt;) to programmatically associate headers with data. |
| `LIST_001` | `Issue` | Broken list item nesting | Ensure list containers properly encapsulate items inside &lt;LI&gt; or &lt;li&gt; elements. |
| `FIG_001` | `Issue` / `Review` | Figure lacks alternative text | Provide concise, descriptive alternative text (/Alt) for informative figures or mark decorative graphics as /Artifact. |
| `CONTRAST_001`| `Issue` | Text contrast below WCAG AA ratio | Increase contrast between text and background colors to achieve at least 4.5:1 for standard text and 3:1 for large text. |
| `OUTLINE_001` | `Needs Human Review` | Multi-page doc lacks outlines | Provide a navigational bookmark outline tree in multi-page documents to facilitate screen reader navigation. |
| `FORM_001` | `Issue` | Form field lacks tooltip/label | Add a user-friendly descriptive tooltip (/TU or &lt;label&gt;) describing the expected input for each form control. |
| `AI_SENSORY` | `Needs Human Review` | Instructions rely on sensory cues | Provide secondary textual identifiers (e.g. labeled button names or section titles) alongside visual or positional cues. |
| `AI_TITLE` | `Needs Human Review` | Generic or uninformative title | Provide a descriptive, informative document title that clearly identifies the document's subject or purpose. |
| `AI_COLOR` | `Needs Human Review` | Information conveyed by color alone | Ensure information conveyed by color is also available through text, symbols, or additional formatting. |
| `*` | `Could Not Evaluate` | Parsing exception / encryption | Ensure the PDF file is unencrypted, valid, and not password protected, then retry screening. |

---

## 4. Web Checks & Remediation Catalog (Milestone 5)

| Rule ID | WCAG Criterion | Finding Status | Condition | Standard Remediation Text |
|---|---|---|---|---|
| `WEB_TITLE_001` | **2.4.2** Page Titled (Level A) | `Issue` | `<title>` missing or empty | Add a descriptive `<title>` element inside the `<head>` section of the HTML document. |
| `WEB_LANG_001` | **3.1.1** Language of Page (Level A) | `Issue` | `lang` attribute missing on `<html>` | Specify the primary natural language using the `lang` attribute on the `<html>` root element (e.g. `<html lang="en">`). |
| `WEB_IMG_001` | **1.1.1** Non-text Content (Level A) | `Issue` | One or more `<img>` tags lack `alt` attribute | Ensure every `<img>` element contains an `alt` attribute. Provide concise descriptions for informative images and `alt=""` for decorative images. |
| `WEB_IMG_001` | **1.1.1** Non-text Content (Level A) | `Needs Human Review` | All images contain `alt` attribute | Review image descriptions to confirm alternative text accurately conveys the image's function or intent. |
| `WEB_HEAD_001` | **1.3.1** Info and Relationships (Level A) | `Issue` | No `<h1>` or skipped heading levels | Structure page content with a single primary `<h1>` and avoid skipping heading levels (e.g. nest `<h2>` before `<h3>`). |
| `WEB_FORM_001` | **1.3.1** & **4.1.2** (Level A) | `Issue` | Form control lacks programmatic label | Provide programmatic labels for all form controls using `<label for="id">`, `aria-label`, or `aria-labelledby`. |
| `WEB_SKIP_001` | **2.4.1** Bypass Blocks (Level A) | `Needs Human Review` | Lacks `<main>` landmark and skip link | Provide a skip-to-content link at the beginning of the body or declare a semantic `<main>` landmark region. |
| `WEB_INPUT_001` | **1.3.5** Identify Input Purpose (Level AA) | `Needs Human Review` | Personal-data input lacks `autocomplete` | Add standard HTML `autocomplete` tokens (e.g. `autocomplete='email'`, `'name'`, `'tel'`) on inputs collecting user information. |
| `WEB_FOCUS_001` | **2.4.3** Focus Order (Level A) | `Issue` | Positive `tabindex > 0` detected | Remove positive `tabindex` values and rely on natural DOM source order (use `tabindex='0'` or `'-1'` only when necessary). |
| `PDF_FOCUS_001` | **2.4.3** Focus Order (Level A) | `Needs Human Review` | Tagged PDF page lacks `/Tabs /S` | Set Page Properties -> Tab Order -> 'Use Document Structure' (`/Tabs /S`) in Adobe Acrobat or your PDF authoring tool. |
| `WEB_LINK_001` | **2.4.4** Link Purpose (Level A) | `Needs Human Review` | Generic anchor text without `aria-label` | Replace generic link text like `'click here'` or `'read more'` with descriptive destination text, or add an explicit `aria-label`. |
| `WEB_NAME_001` | **2.5.3** Label in Name (Level A) | `Issue` | `aria-label` omits visible label text | Ensure each control's `aria-label` begins with or contains its exact visible text label for voice-control compatibility. |
| `WEB_LANG_002` | **3.1.2** Language of Parts (Level AA) | `Issue` | Nested element has empty `lang=""` | Provide a valid BCP 47 language tag (e.g. `lang='es'`) on nested foreign-language elements. |
| `WEB_INSTR_001` | **3.3.2** Labels or Instructions (Level A) | `Issue` | Required/pattern input lacks instructions | Provide a visible `<label>`, `aria-describedby` instruction, or `title` explaining required/format constraints. |

