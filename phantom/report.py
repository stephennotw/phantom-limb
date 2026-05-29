"""
Phantom Limb Report Generator.
Produces HTML and JSON reports showing the ghost directory tree,
deletion timeline, and reconstruction gaps.
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Optional

from phantom.models import (
    DeletionMethod,
    EvidenceSource,
    GapFinding,
    GhostNode,
    NodeType,
    ReconstructionResult,
)


class ReportGenerator:
    """Generates HTML and JSON reports from Phantom Limb reconstruction results."""

    def __init__(self, result: ReconstructionResult, output_dir: str = "."):
        self.result = result
        self.output_dir = os.path.abspath(output_dir)
        os.makedirs(self.output_dir, exist_ok=True)

    def generate(self, fmt: str = "html") -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if fmt == "json":
            return self._generate_json(timestamp)
        elif fmt == "both":
            json_path = self._generate_json(timestamp)
            html_path = self._generate_html(timestamp)
            print(f"  Reports saved to:")
            print(f"    HTML: {html_path}")
            print(f"    JSON: {json_path}")
            return html_path
        else:
            return self._generate_html(timestamp)

    def _generate_json(self, timestamp: str) -> str:
        path = os.path.join(self.output_dir, f"phantom_report_{timestamp}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.result.to_dict(), f, indent=2, default=str)
        return path

    def _generate_html(self, timestamp: str) -> str:
        path = os.path.join(self.output_dir, f"phantom_report_{timestamp}.html")
        html = self._build_html()
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return path

    def _build_tree_html(self, nodes: List[GhostNode], depth: int = 0) -> str:
        """Recursively build the ghost tree HTML."""
        parts = []
        for node in nodes:
            indent = depth * 20
            is_dir = node.node_type == NodeType.DIRECTORY
            icon = "📁" if is_dir else self._file_icon(node.filename)
            sources_badges = " ".join(
                f'<span class="src-badge">{s.value.split(" ")[0]}</span>'
                for s in node.source_types
            )

            size_str = self._format_size(node.file_size) if node.file_size > 0 else ""
            score = f"{node.corroboration_score:.0%}"
            method_class = self._method_class(node.deletion_method)

            del_ts = node.deleted.strftime("%Y-%m-%d %H:%M:%S") if node.deleted else ""

            parts.append(f"""
<div class="tree-node" style="margin-left:{indent}px" data-type="{'dir' if is_dir else 'file'}">
    <div class="node-header" onclick="toggleNode(this)">
        <span class="node-icon">{icon}</span>
        <span class="node-name">{self._escape(node.filename or '(unknown)')}</span>
        <span class="node-meta">
            {f'<span class="node-size">{size_str}</span>' if size_str else ''}
            <span class="node-score" title="Corroboration score">{score}</span>
            <span class="node-method {method_class}">{node.deletion_method.value}</span>
            {f'<span class="node-del-ts">{del_ts}</span>' if del_ts else ''}
        </span>
        <span class="node-sources">{sources_badges}</span>
    </div>
    <div class="node-details" style="display:none">
        <div class="detail-row"><strong>Original Path:</strong> {self._escape(node.original_path)}</div>
        {f'<div class="detail-row"><strong>Created:</strong> {node.created}</div>' if node.created else ''}
        {f'<div class="detail-row"><strong>Modified:</strong> {node.modified}</div>' if node.modified else ''}
        {f'<div class="detail-row"><strong>Deleted:</strong> {node.deleted}</div>' if node.deleted else ''}
        {f'<div class="detail-row"><strong>SHA1:</strong> {node.sha1}</div>' if node.sha1 else ''}
        {f'<div class="detail-row"><strong>MFT Entry:</strong> {node.mft_entry}:{node.mft_sequence}</div>' if node.mft_entry else ''}
        <div class="detail-row"><strong>Deletion Evidence:</strong> {self._escape(node.deletion_evidence)}</div>
        <div class="detail-row"><strong>Evidence Records ({node.evidence_count}):</strong></div>
        <div class="evidence-list">
            {''.join(f"<div class='ev-item'>📎 {self._escape(r.source.value)}: {self._escape(r.source_file)}</div>" for r in node.evidence_records[:10])}
        </div>
    </div>
    {self._build_tree_html(node.children, depth + 1) if node.children else ''}
</div>""")
        return "\n".join(parts)

    def _build_timeline_html(self) -> str:
        events = self.result.deletion_timeline[:200]
        if not events:
            return '<div class="empty-state">No deletion events with timestamps found</div>'

        rows = []
        for event in events:
            method_class = self._method_class(event.method)
            batch = f'<span class="batch-tag">{event.batch_id}</span>' if event.batch_id else ""
            rows.append(f"""
<tr>
    <td>{event.timestamp.strftime('%Y-%m-%d %H:%M:%S')}</td>
    <td>{self._escape(event.filename)}</td>
    <td class="path-cell" title="{self._escape(event.path)}">{self._escape(self._truncate(event.path, 60))}</td>
    <td><span class="{method_class}">{event.method.value}</span> {batch}</td>
    <td>{event.source.value}</td>
</tr>""")

        return f"""
<table class="timeline-table">
<thead><tr><th>Timestamp</th><th>File</th><th>Path</th><th>Method</th><th>Source</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
{f'<div class="more-note">Showing first 200 of {len(self.result.deletion_timeline)} events</div>' if len(self.result.deletion_timeline) > 200 else ''}"""

    def _build_gaps_html(self) -> str:
        if not self.result.gaps:
            return '<div class="empty-state">No reconstruction gaps detected</div>'

        parts = []
        for gap in self.result.gaps:
            sev_class = f"gap-{gap.severity}"
            icon = {"high": "🔴", "medium": "🟡", "low": "🔵"}.get(gap.severity, "⚪")
            details = "<br>".join(self._escape(d) for d in gap.details[:5])
            parts.append(f"""
<div class="gap-card {sev_class}">
    <div class="gap-header">{icon} {self._escape(gap.description)}</div>
    <div class="gap-details">{details}</div>
    {f'<div class="gap-suggestion">💡 {self._escape(gap.suggestion)}</div>' if gap.suggestion else ''}
</div>""")
        return "\n".join(parts)

    def _build_html(self) -> str:
        result = self.result
        summary = result.summary
        duration = ""
        if result.scan_start and result.scan_end:
            dur = (result.scan_end - result.scan_start).total_seconds()
            duration = f"{dur:.1f}s"

        tree_html = self._build_tree_html(
            [n for n in result.ghost_nodes if not n.parent_id][:500]
        )
        timeline_html = self._build_timeline_html()
        gaps_html = self._build_gaps_html()

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Phantom Limb - Deleted Evidence Reconstruction Report</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
       background: #0a0a0f; color: #c9d1d9; line-height: 1.6; }}
.container {{ max-width: 1300px; margin: 0 auto; padding: 20px; }}
.header {{ background: linear-gradient(135deg, #161b22 0%, #0d1117 100%);
           border: 1px solid #30363d; border-radius: 12px; padding: 32px; margin-bottom: 24px; }}
.header h1 {{ font-size: 28px; color: #e6edf3; }}
.header .subtitle {{ color: #8b949e; font-size: 14px; margin-top: 4px; }}
.header .meta {{ display: flex; gap: 20px; margin-top: 16px; color: #8b949e; font-size: 13px; }}
.stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 24px; }}
.stat-card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 20px; text-align: center; }}
.stat-value {{ font-size: 36px; font-weight: 700; color: #58a6ff; }}
.stat-label {{ font-size: 12px; color: #8b949e; text-transform: uppercase; letter-spacing: 1px; margin-top: 4px; }}
.section {{ background: #161b22; border: 1px solid #30363d; border-radius: 12px; padding: 24px; margin-bottom: 24px; }}
.section h2 {{ font-size: 20px; color: #e6edf3; margin-bottom: 16px; padding-bottom: 8px; border-bottom: 1px solid #30363d; }}
.tabs {{ display: flex; gap: 4px; margin-bottom: 16px; }}
.tab {{ padding: 8px 16px; background: #21262d; border: 1px solid #30363d; border-radius: 6px;
        cursor: pointer; color: #8b949e; font-size: 13px; }}
.tab.active {{ background: #388bfd22; color: #58a6ff; border-color: #388bfd; }}
.tab-content {{ display: none; }}
.tab-content.active {{ display: block; }}
.tree-node {{ margin: 2px 0; }}
.node-header {{ display: flex; align-items: center; gap: 8px; padding: 6px 10px; border-radius: 4px; cursor: pointer; font-size: 13px; }}
.node-header:hover {{ background: #21262d; }}
.node-icon {{ font-size: 16px; flex-shrink: 0; }}
.node-name {{ color: #e6edf3; font-weight: 500; }}
.node-meta {{ display: flex; gap: 8px; margin-left: auto; align-items: center; font-size: 11px; }}
.node-size {{ color: #8b949e; }}
.node-score {{ color: #3fb950; font-weight: 600; }}
.node-method {{ padding: 1px 6px; border-radius: 3px; font-size: 10px; }}
.node-del-ts {{ color: #8b949e; }}
.method-normal {{ background: #238636; color: #fff; }}
.method-shift {{ background: #da3633; color: #fff; }}
.method-bulk {{ background: #a371f7; color: #fff; }}
.method-rename {{ background: #d29922; color: #fff; }}
.method-secure {{ background: #f85149; color: #fff; }}
.method-unknown {{ background: #484f58; color: #c9d1d9; }}
.node-sources {{ display: flex; gap: 4px; }}
.src-badge {{ background: #388bfd22; color: #58a6ff; padding: 1px 6px; border-radius: 3px; font-size: 10px; }}
.node-details {{ background: #0d1117; border: 1px solid #21262d; border-radius: 6px; padding: 12px; margin: 4px 0 4px 36px; font-size: 12px; }}
.detail-row {{ padding: 2px 0; color: #8b949e; }}
.detail-row strong {{ color: #c9d1d9; }}
.evidence-list {{ margin-top: 4px; }}
.ev-item {{ padding: 2px 0; color: #8b949e; font-size: 11px; }}
.timeline-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
.timeline-table th {{ background: #21262d; padding: 8px 12px; text-align: left; color: #8b949e; border-bottom: 1px solid #30363d; }}
.timeline-table td {{ padding: 6px 12px; border-bottom: 1px solid #21262d; }}
.path-cell {{ max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.batch-tag {{ background: #a371f722; color: #a371f7; padding: 1px 6px; border-radius: 3px; font-size: 10px; margin-left: 4px; }}
.gap-card {{ border-radius: 8px; padding: 16px; margin-bottom: 12px; }}
.gap-high {{ background: #f8514922; border: 1px solid #f8514944; }}
.gap-medium {{ background: #d2992222; border: 1px solid #d2992244; }}
.gap-low {{ background: #388bfd22; border: 1px solid #388bfd44; }}
.gap-header {{ font-weight: 600; color: #e6edf3; margin-bottom: 8px; }}
.gap-details {{ color: #8b949e; font-size: 13px; }}
.gap-suggestion {{ margin-top: 8px; color: #3fb950; font-size: 13px; }}
.empty-state {{ text-align: center; color: #484f58; padding: 40px; }}
.more-note {{ text-align: center; color: #8b949e; padding: 12px; font-size: 12px; }}
.footer {{ text-align: center; color: #484f58; font-size: 12px; padding: 24px; }}
@media (max-width: 768px) {{ .stats {{ grid-template-columns: repeat(2, 1fr); }} }}
</style>
</head>
<body>
<div class="container">
<div class="header">
    <h1>👻 Phantom Limb — Deleted Evidence Reconstruction Report</h1>
    <div class="subtitle">Cross-correlated reconstruction of deleted files from orphaned metadata</div>
    <div class="meta">
        <span>📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</span>
        <span>⏱ Duration: {duration}</span>
        <span>📊 Sources: {len(result.sources_loaded)} loaded</span>
        <span>👻 Ghost Nodes: {len(result.ghost_nodes)}</span>
    </div>
</div>

<div class="stats">
    <div class="stat-card"><div class="stat-value">{summary['total_deleted_files']}</div><div class="stat-label">Deleted Files</div></div>
    <div class="stat-card"><div class="stat-value">{summary['total_deleted_dirs']}</div><div class="stat-label">Deleted Dirs</div></div>
    <div class="stat-card"><div class="stat-value">{summary['deletion_events']}</div><div class="stat-label">Deletion Events</div></div>
    <div class="stat-card"><div class="stat-value">{summary['total_evidence_records']}</div><div class="stat-label">Evidence Records</div></div>
</div>

<div class="section">
    <div class="tabs">
        <div class="tab active" onclick="switchTab(event, 'tree-tab')">Ghost File Tree</div>
        <div class="tab" onclick="switchTab(event, 'timeline-tab')">Deletion Timeline</div>
        <div class="tab" onclick="switchTab(event, 'gaps-tab')">Reconstruction Gaps</div>
    </div>
    <div id="tree-tab" class="tab-content active">
        <h2>Ghost File Tree ({len(result.ghost_nodes)} nodes)</h2>
        {tree_html if tree_html.strip() else '<div class="empty-state">No ghost nodes reconstructed</div>'}
    </div>
    <div id="timeline-tab" class="tab-content">
        <h2>Destruction Timeline ({len(result.deletion_timeline)} events)</h2>
        {timeline_html}
    </div>
    <div id="gaps-tab" class="tab-content">
        <h2>Reconstruction Gaps ({len(result.gaps)})</h2>
        {gaps_html}
    </div>
</div>

<div class="section">
    <h2>Sources Loaded</h2>
    {''.join(f'<div style="padding:4px 0;color:#3fb950">✓ {self._escape(s)}</div>' for s in result.sources_loaded)}
    {''.join(f'<div style="padding:4px 0;color:#8b949e">⏭ {self._escape(s)}</div>' for s in result.sources_skipped)}
</div>

<div class="footer">
    Generated by Phantom Limb v1.0.0 | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | All analysis performed locally
</div>
</div>
<script>
function switchTab(e, tabId) {{
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    e.target.classList.add('active');
    document.getElementById(tabId).classList.add('active');
}}
function toggleNode(header) {{
    const details = header.nextElementSibling;
    if (details && details.classList.contains('node-details')) {{
        details.style.display = details.style.display === 'none' ? 'block' : 'none';
    }}
}}
</script>
</body>
</html>"""

    def _file_icon(self, filename: str) -> str:
        if not filename:
            return "📄"
        ext = os.path.splitext(filename)[1].lower()
        icons = {
            ".exe": "⚙️", ".dll": "🔧", ".sys": "🖥️",
            ".pdf": "📕", ".doc": "📘", ".docx": "📘", ".xls": "📗", ".xlsx": "📗",
            ".jpg": "🖼️", ".jpeg": "🖼️", ".png": "🖼️", ".gif": "🖼️",
            ".zip": "📦", ".rar": "📦", ".7z": "📦",
            ".txt": "📄", ".log": "📋", ".csv": "📊",
            ".ps1": "📜", ".bat": "📜", ".cmd": "📜", ".vbs": "📜",
            ".evtx": "📒", ".pf": "⏱️",
        }
        return icons.get(ext, "📄")

    def _method_class(self, method: DeletionMethod) -> str:
        return {
            DeletionMethod.NORMAL_DELETE: "method-normal",
            DeletionMethod.SHIFT_DELETE: "method-shift",
            DeletionMethod.BULK_DELETE: "method-bulk",
            DeletionMethod.RENAME_DELETE: "method-rename",
            DeletionMethod.SECURE_WIPE: "method-secure",
            DeletionMethod.ANTIFORENSIC_TOOL: "method-secure",
            DeletionMethod.UNKNOWN: "method-unknown",
        }.get(method, "method-unknown")

    @staticmethod
    def _format_size(size: int) -> str:
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
            size /= 1024
        return f"{size:.1f}TB"

    @staticmethod
    def _truncate(s: str, max_len: int) -> str:
        return s if len(s) <= max_len else s[:max_len - 3] + "..."

    @staticmethod
    def _escape(text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )
