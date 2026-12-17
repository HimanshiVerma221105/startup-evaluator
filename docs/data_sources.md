# Data Sources, Preprocessing, Storage and Privacy

This document describes the data sources used by the Startup Evaluator, how the data is accessed and preprocessed, which components use it, and the privacy measures followed.

## 1. Data Source Inventory

| Source | Type | Access | Used by | Preprocessing | Privacy / Permission Notes |
|---|---|---|---|---|---|
| User-submitted idea | Free text | Web form → API | All agents | Length check, credential/PII regex, whitespace normalization | Banner warns against confidential data; retained 30 days, then deleted |
| Web search (Tavily/Serper) | Live public web | API key | Market, Competitor, Business | Keep title, URL, snippet only; deduplicate | Public data; respect provider terms; store URLs for citation |
| Public web pages | HTML | `fetch_page` tool | Competitor | HTTPS only, block private IPs, strip HTML, truncate to 200KB | Read-only, allowlist/budget enforced, treated as untrusted data |
| PyPI JSON API / GitHub API | Package metadata | HTTP, no key or a free token | Tech | Extract latest release date, stars, open issues | Public metadata only |
| Cloud pricing (manual table) | CSV/JSON in repo | Local file | Tech (`CloudCostEstimator`) | Hand-collected from public pricing pages, with date noted | Public; record the date, since prices change |
| Evaluation cases (`eval/cases.json`) | 15 ideas written by you | Local file | Evaluation | Labeled good/bad/edge | Self-authored, no personal data |
| Run history (SQLite) | Structured | Local DB | Backend | JSON-serialized reports | Contains user ideas, so access is restricted and retention is limited |

## 2. Data Sources Not Used

The Startup Evaluator does not use:

- Private datasets.
- Scraped personal data.
- User data for model training.

## 3. Privacy and Data Handling

The project follows these privacy principles:

1. User-submitted ideas are checked for potentially sensitive information.
2. Users are warned not to submit confidential information.
3. User-submitted ideas are retained for 30 days and then deleted.
4. Public web information is used according to the respective provider's terms.
5. Web content is treated as untrusted input.
6. API keys and credentials are stored in environment variables and are never committed to the public repository.
7. Run history is stored locally in SQLite with restricted access and limited retention.

## 4. Data Storage

The project uses the following storage methods:

- **SQLite:** Stores structured run history and JSON-serialized evaluation reports.
- **Local CSV/JSON files:** Store cloud pricing information and evaluation cases.
- **External APIs:** Provide public web search results and package metadata.

## 5. Conclusion

The Startup Evaluator uses user-submitted startup ideas, publicly accessible web information, software package metadata, manually collected cloud pricing information, and self-authored evaluation cases. Data collection is limited to what is required for startup evaluation, with privacy and responsible data handling considered throughout the workflow.