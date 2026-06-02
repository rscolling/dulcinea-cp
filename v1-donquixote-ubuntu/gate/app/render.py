"""HTML rendering for the committee gate.

Renders the packet in priority order (../../agents/hitl-gate.md): red-flag banner
on top, recommendation, privilege-by-privilege, verified credentials WITH their
source/method/date (verify, don't trust), screening, compliance — then the
decision form. No template engine; plain escaped f-strings.
"""

from __future__ import annotations

import html
from typing import Any

_STYLE = """
<style>
 body{font:15px/1.5 system-ui,sans-serif;max-width:920px;margin:24px auto;padding:0 16px;color:#1a1a1a}
 h1{font-size:22px} h2{font-size:16px;border-bottom:1px solid #ddd;padding-bottom:4px;margin-top:28px}
 .banner{background:#b00020;color:#fff;padding:12px 16px;border-radius:6px;font-weight:600;margin:12px 0}
 .rec{display:inline-block;padding:4px 10px;border-radius:4px;background:#eef;font-weight:600}
 table{border-collapse:collapse;width:100%;margin:8px 0} td,th{border:1px solid #ddd;padding:6px 8px;text-align:left;font-size:14px}
 .v{color:#137333;font-weight:600}.d{color:#b06000;font-weight:600}.u{color:#b00020;font-weight:600}
 .src{color:#666;font-size:12px}
 form{margin-top:24px;padding:16px;border:1px solid #ccc;border-radius:6px;background:#fafafa}
 label{display:block;margin:8px 0 2px} input[type=text],textarea{width:100%;padding:6px}
 button{margin-top:12px;padding:8px 18px;font-weight:600;cursor:pointer}
 .q td{font-size:14px} a{color:#1558d6}
</style>
"""


def _esc(x: Any) -> str:
    return html.escape(str(x))


def _result_class(r: str) -> str:
    return {"VERIFIED": "v", "DISCREPANCY": "d", "UNREACHABLE": "u"}.get(r, "")


def render_queue(files: list[dict[str, Any]]) -> str:
    board = [f for f in files if f["status"] == "BOARD_REVIEW"]
    rows = "".join(
        f"<tr><td><a href='/files/{_esc(f['id'])}'>{_esc(f['provider'])}</a></td>"
        f"<td><span class='rec'>{_esc(f.get('recommendation') or '—')}</span></td>"
        f"<td>{_esc(f.get('red_flag_banner') or '')}</td></tr>"
        for f in board
    )
    if not rows:
        rows = "<tr><td colspan=3>No files awaiting committee review.</td></tr>"
    return f"""<!doctype html><html><head><meta charset=utf-8><title>C&P Committee Queue</title>{_STYLE}</head>
<body><h1>Professional Standards Board — Review Queue</h1>
<table class=q><tr><th>Provider</th><th>Recommendation</th><th>Flag</th></tr>{rows}</table>
<p class=src>{len(board)} file(s) awaiting decision. The committee grants; the system only assembles.</p>
</body></html>"""


def _payloads(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e.get("payload", {}) for e in entries]


def render_packet(packet: dict[str, Any]) -> str:
    f = packet["file"]
    fid = f["id"]
    banner = packet.get("red_flag_banner")
    banner_html = f"<div class=banner>🛑 {_esc(banner)}</div>" if banner else ""

    # Privilege-by-privilege
    priv_rows = ""
    for d in _payloads(packet.get("privilege_analysis", [])):
        gaps = d.get("gaps")
        gaps_s = "; ".join(gaps) if isinstance(gaps, list) else (gaps or "")
        priv_rows += (f"<tr><td>{_esc(d.get('requested_privilege'))}</td>"
                      f"<td>{_esc(d.get('determination'))}</td>"
                      f"<td>{_esc(', '.join(d.get('supporting_credentials', [])))}</td>"
                      f"<td class=src>{_esc(gaps_s)}</td></tr>")

    # Verified credentials with source + method + date (verify, don't trust)
    cred_rows = ""
    for c in _payloads(packet.get("verified_credentials", [])):
        r = c.get("result", "")
        cred_rows += (f"<tr><td>{_esc(c.get('credential_type'))}</td>"
                      f"<td class={_result_class(r)}>{_esc(r)}</td>"
                      f"<td>{_esc(c.get('issuing_body'))}</td>"
                      f"<td>{_esc(c.get('verification_method'))}</td>"
                      f"<td class=src>{_esc(c.get('source_reference'))} · {_esc(c.get('verification_date',''))[:10]}</td></tr>")

    # Screening
    scr = (_payloads(packet.get("screening_results", [])) or [{}])[-1]
    scr_html = (f"<p>Hard stops: <b class=u>{_esc(scr.get('hard_stops') or 'none')}</b> · "
                f"Red flags: <b class=d>{_esc(scr.get('red_flags') or 'none')}</b></p>")

    # Compliance
    comp = (_payloads(packet.get("compliance", [])) or [{}])[-1]
    comp_html = (f"<p>Survey-ready: <b>{_esc(comp.get('survey_ready'))}</b> · "
                 f"Verification coverage: <b>{_esc(comp.get('verification_coverage_pct'))}%</b> · "
                 f"NPDB: {_esc(comp.get('npdb_query'))}</p>")

    decided = packet.get("committee_decision")
    if decided:
        dp = decided[-1].get("payload", {})
        decision_block = (f"<div class=banner style='background:#137333'>Decision recorded: "
                          f"{_esc(dp.get('decision'))} by {_esc(dp.get('decided_by'))}</div>")
    else:
        decision_block = f"""
<form method=post action="/files/{_esc(fid)}/decide">
 <h2>Committee decision</h2>
 <label><input type=radio name=decision value=GRANT required> GRANT</label>
 <label><input type=radio name=decision value=GRANT_WITH_FPPE> GRANT WITH FPPE</label>
 <label><input type=radio name=decision value=DEFER> DEFER (return for rework)</label>
 <label><input type=radio name=decision value=DENY> DENY</label>
 <label><input type=checkbox name=override value=true> This OVERRIDES the system recommendation</label>
 <label>Your name / role<input type=text name=decided_by required></label>
 <label>Reasoning (recorded in the audit trail)<textarea name=reasoning rows=3 required></textarea></label>
 <button type=submit>Record decision</button>
</form>"""

    return f"""<!doctype html><html><head><meta charset=utf-8><title>Packet — {_esc(f['provider'])}</title>{_STYLE}</head>
<body><p><a href="/">← queue</a></p>
<h1>Credentialing packet — {_esc(f['provider'])}</h1>
{banner_html}
<p>Recommendation: <span class=rec>{_esc(packet.get('recommendation') or '—')}</span> · status {_esc(f['status'])}</p>
<h2>Privilege-by-privilege</h2>
<table><tr><th>Privilege</th><th>Determination</th><th>Supporting (verified)</th><th>Gaps</th></tr>{priv_rows or '<tr><td colspan=4>—</td></tr>'}</table>
<h2>Verified credentials (source · method · date)</h2>
<table><tr><th>Credential</th><th>Result</th><th>Issuing body</th><th>Method</th><th>Source</th></tr>{cred_rows or '<tr><td colspan=5>—</td></tr>'}</table>
<h2>Screening</h2>{scr_html}
<h2>Compliance</h2>{comp_html}
{decision_block}
<p class=src>Audit entries on file: {_esc(packet.get('audit_entry_count'))}. Every conclusion above traces to a recorded source.</p>
</body></html>"""
