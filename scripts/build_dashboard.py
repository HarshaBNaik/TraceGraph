from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path


def read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path):
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def build_dashboard(out_dir: Path) -> Path:
    payload = {
        "case": out_dir.name,
        "timeline": read_json(out_dir / "timeline.json", []),
        "correlations": read_json(out_dir / "correlations.json", []),
        "contradictions": read_json(out_dir / "contradictions.json", []),
        "findings": read_json(out_dir / "explainable_findings.json", []),
        "evidence": read_json(out_dir / "evidence_index.json", []),
        "graphSummary": read_json(out_dir / "graph_summary.json", {}),
        "graphData": read_json(out_dir / "graph_data.json", {"nodes": [], "edges": []}),
        "manifest": read_csv(out_dir / "evidence_manifest.csv"),
    }
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    page = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TraceGraph | Investigation Workspace</title>
<style>
:root{--bg:#0b1220;--panel:#111c2e;--panel2:#16243a;--line:#26364e;--text:#e8eef7;--muted:#9aabc2;--blue:#62a5ff;--teal:#53d2bd;--amber:#f4bd66;--red:#ff7d83;--green:#74d9a5}
*{box-sizing:border-box}body{margin:0;background:linear-gradient(140deg,#0b1220,#101b2d 55%,#0b1424);color:var(--text);font:14px/1.55 Segoe UI,Arial,sans-serif}
header{padding:28px max(22px,calc((100% - 1450px)/2));border-bottom:1px solid var(--line);background:#0c1728dd;position:sticky;top:0;z-index:5;backdrop-filter:blur(12px)}
.brand{display:flex;align-items:center;gap:14px}.mark{width:42px;height:42px;border-radius:13px;background:#19375a;color:#90c1ff;display:grid;place-items:center;font-size:22px;font-weight:800;border:1px solid #2b4e75}
h1{margin:0;font-size:25px;letter-spacing:.2px}.subtitle{margin:3px 0 0;color:var(--muted)}.case-pill{margin-left:auto;padding:7px 12px;border:1px solid var(--line);border-radius:999px;color:#bcd4f4;background:#14233a}
.shell{max-width:1450px;margin:0 auto;padding:22px}.nav{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:20px}.nav button{border:1px solid var(--line);background:#101b2b;color:#b7c5d8;padding:9px 13px;border-radius:9px;cursor:pointer;font-weight:600}.nav button.active{background:#1b3b60;border-color:#37679a;color:#fff}
.grid{display:grid;gap:14px}.metrics{grid-template-columns:repeat(auto-fit,minmax(170px,1fr));margin:14px 0 22px}.metric,.card{background:linear-gradient(145deg,#142238,#111c2e);border:1px solid var(--line);border-radius:14px;padding:17px}.metric .label{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.8px}.metric .value{font-size:29px;font-weight:750;margin-top:4px}.metric .hint{font-size:12px;color:var(--muted)}
.columns{grid-template-columns:1.2fr 1fr}.section-title{font-size:18px;margin:6px 0 13px}.muted{color:var(--muted)}.note{padding:12px 14px;background:#142a42;border-left:3px solid var(--blue);border-radius:8px;color:#c4d7f0;margin:13px 0}
table{width:100%;border-collapse:collapse;min-width:680px}th{text-align:left;color:#9fb4cf;font-size:11px;text-transform:uppercase;letter-spacing:.7px;background:#182941;position:sticky;top:0}td,th{padding:11px 12px;border-bottom:1px solid #25364c;vertical-align:top}td{color:#d9e3f0}tr:hover td{background:#18294166}.table-wrap{overflow:auto;border:1px solid var(--line);border-radius:10px}
.tag{display:inline-block;border-radius:999px;padding:3px 8px;font-size:11px;font-weight:700;background:#233650;color:#c5d9f1}.tag.green{background:#15382f;color:#8be3bb}.tag.amber{background:#44341b;color:#ffd18a}.tag.red{background:#48242a;color:#ffadb1}.tag.blue{background:#1a3555;color:#9ecaff}
.item{padding:14px 0;border-bottom:1px solid var(--line)}.item:last-child{border-bottom:0}.item h3{font-size:14px;margin:0 0 5px}.item p{margin:5px 0;color:#c6d3e3}.evidence-ref{font-family:Consolas,monospace;color:#90c1ff;font-size:12px}.json{white-space:pre-wrap;overflow-wrap:anywhere;background:#0a1422;border:1px solid #23344a;padding:10px;border-radius:8px;color:#c7d7eb;font:12px/1.5 Consolas,monospace}
input{width:100%;background:#0b1727;border:1px solid #344963;border-radius:9px;padding:11px;color:var(--text);outline:none}input:focus{border-color:var(--blue)}.search-row{max-width:620px;margin:8px 0 15px}.graph-wrap{overflow:auto;border:1px solid var(--line);border-radius:12px;background:#0d1929;padding:10px}.graph-wrap svg{display:block;max-width:none}.empty{padding:22px;color:var(--muted);text-align:center;border:1px dashed #34455c;border-radius:10px}.footer{margin:28px 0 8px;color:#8294ac;font-size:12px;border-top:1px solid var(--line);padding-top:15px}
@media(max-width:850px){header{position:static}.shell{padding:14px}.columns{grid-template-columns:1fr}.case-pill{display:none}h1{font-size:21px}}
</style></head><body>
<header><div class="brand"><div class="mark">T</div><div><h1>TraceGraph Investigation Workspace</h1><div class="subtitle">Explainable digital forensic analysis · evidence-linked review</div></div><div class="case-pill" id="caseName">Case</div></div></header>
<main class="shell"><nav class="nav" id="nav"></nav><section id="content"></section><div class="footer">TraceGraph is a research/demo aid. Automated flags do not establish guilt, attribution, intent or causation. Verify every finding against original evidence.</div></main>
<script id="tracegraph-data" type="application/json">__PAYLOAD__</script>
<script>
const D=JSON.parse(document.getElementById('tracegraph-data').textContent);
document.getElementById('caseName').textContent='CASE · '+D.case.toUpperCase();
const tabs=[['overview','Overview'],['timeline','Timeline'],['graph','Knowledge Graph'],['correlations','Correlations'],['contradictions','Contradictions'],['findings','Explainable Findings'],['evidence','Evidence & Integrity']];
const $=s=>document.querySelector(s); const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tag=(text,kind='')=>`<span class="tag ${kind}">${esc(text)}</span>`;
const table=(headers,rows)=>rows.length?`<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(v=>`<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:`<div class="empty">No records available for this section.</div>`;
const evidenceById=id=>D.evidence.find(e=>e.evidence_id===id);
const evidenceDescription=id=>{const e=evidenceById(id);return e?`${e.source_file} · row ${e.row_number}`:'Source record not found'};
function metric(label,value,hint){return `<div class="metric"><div class="label">${label}</div><div class="value">${value}</div><div class="hint">${hint||''}</div></div>`}
function initNav(active){$('#nav').innerHTML=tabs.map(([id,name])=>`<button data-tab="${id}" class="${id===active?'active':''}">${name}</button>`).join('');$('#nav').querySelectorAll('button').forEach(b=>b.onclick=()=>render(b.dataset.tab));}
function renderOverview(){const conflicts=D.contradictions.filter(x=>x.status==='CONTRADICTION').length;const g=D.graphSummary||{};return `
<div class="grid metrics">${metric('Evidence records',D.evidence.length,'Row-level references')}${metric('Timeline events',D.timeline.length,'Browser, download, network')}${metric('Correlations',D.correlations.length,'Cross-source matches')}${metric('Potential conflicts',conflicts,'Requires examiner review')}${metric('Explainable findings',D.findings.length,'Rule + source evidence')}</div>
<div class="grid columns"><div class="card"><div class="section-title">Investigation snapshot</div><p class="muted">The case has <b>${g.nodes||0} graph nodes</b> and <b>${g.edges||0} relationships</b>. Each indexed record has a stable evidence reference that is reused throughout the analysis.</p><div class="note">A shared domain and nearby timestamps identify a relationship worth reviewing. They do not independently prove causation or malicious activity.</div><p class="muted">The prototype uses deterministic rules and TF-IDF retrieval. It does not use a generative AI model to invent or assert findings.</p></div>
<div class="card"><div class="section-title">Evidence source coverage</div>${table(['Source file','Records'],Object.entries(D.evidence.reduce((a,e)=>(a[e.source_file]=(a[e.source_file]||0)+1,a),{})).map(([k,v])=>[esc(k),v]))}</div></div>
<div class="card" style="margin-top:14px"><div class="section-title">Latest findings</div>${D.findings.slice(0,4).map(f=>`<div class="item"><h3>${esc(f.finding_id)} · ${esc(f.type)}</h3><p>${esc(f.summary)}</p><span class="evidence-ref">${f.supporting_evidence.map(x=>esc(x.evidence_id)).join(' · ')}</span></div>`).join('')||'<div class="empty">No findings generated.</div>'}</div>`}
function renderTimeline(){const rows=D.timeline.map(e=>[esc(e.event_id),esc(e.timestamp||'Missing'),tag(e.source,'blue'),`<span class="evidence-ref">${esc(e.evidence_id)}</span>`,esc(e.source_file+' · row '+e.row_number),tag(e.timestamp_valid?'Valid timestamp':'Check timestamp',e.timestamp_valid?'green':'amber')]);return `<div class="card"><div class="section-title">Chronological event reconstruction</div>${table(['Event','Timestamp as supplied','Source','Evidence ID','Original location','Timestamp'],rows)}<p class="muted">Timestamps are retained as supplied. Confirm timezone, clock drift and source reliability before interpreting event order.</p></div>`}
function renderGraph(){const nodes=D.graphData.nodes||[],edges=D.graphData.edges||[];const order=['case','evidence','claim','event','domain','url','file','sha256','ip_address'];const groups={};order.forEach(t=>groups[t]=nodes.filter(n=>n.type===t));nodes.forEach(n=>{if(!groups[n.type])groups[n.type]=[...nodes.filter(x=>x.type===n.type)];});const kinds=Object.keys(groups).filter(k=>groups[k].length);const colW=190,rowH=66,top=55,width=kinds.length*colW+30,height=Math.max(290,...kinds.map(k=>groups[k].length*rowH+top))+20;const pos={};kinds.forEach((k,ci)=>groups[k].forEach((n,ri)=>pos[n.id]={x:ci*colW+20,y:top+ri*rowH}));let paths=edges.map(e=>{const a=pos[e.from],b=pos[e.to];if(!a||!b)return '';const x1=a.x+142,y1=a.y+17,x2=b.x,y2=b.y+17,cx=(x1+x2)/2;return `<path d="M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}" stroke="#56708e" stroke-width="1.4" fill="none" opacity=".55"><title>${esc(e.relationship)}</title></path>`}).join('');let boxes=kinds.map((k,ci)=>groups[k].map(n=>{const p=pos[n.id],color={case:'#a98cff',evidence:'#65a8ff',event:'#54d2bd',claim:'#f4bd66',domain:'#8bd0a6',url:'#83b6df',file:'#e3a66e',sha256:'#b59ce8',ip_address:'#e58c9c'}[n.type]||'#8aa0bd';const label=(n.label||n.id).split('\n')[0].slice(0,19);return `<g><rect x="${p.x}" y="${p.y}" width="142" height="36" rx="7" fill="#172a42" stroke="${color}" stroke-width="1.4"><title>${esc(n.label||n.id)} · ${esc(n.type)}</title></rect><text x="${p.x+8}" y="${p.y+22}" font-size="10.5" fill="#e1ebf8">${esc(label)}</text></g>`}).join('')).join('');return `<div class="card"><div class="section-title">Evidence relationship graph</div><p class="muted">Nodes are grouped by type. Hover over a node or relationship for its label. Horizontal scrolling may be needed for larger graphs.</p><div class="graph-wrap"><svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="Evidence graph">${paths}${boxes}</svg></div><div class="muted" style="margin-top:12px">${nodes.length} nodes · ${edges.length} edges · NetworkX GraphML and DOT versions are also available in the outputs folder.</div></div>`}
function renderCorrelations(){const rows=D.correlations.map(c=>[`<b>${esc(c.correlation_id)}</b>`,`<span class="evidence-ref">${esc(c.shared_domain)}</span>`,`${esc(c.source_a)}<br><span class="evidence-ref">${esc(c.evidence_a)}</span>`,`${esc(c.source_b)}<br><span class="evidence-ref">${esc(c.evidence_b)}</span>`,`${esc(c.time_gap_seconds)} sec`]);return `<div class="card"><div class="section-title">Cross-source event correlations</div>${table(['Correlation','Shared domain','First record','Second record','Time gap'],rows)}<div class="note">Rule: the same normalized hostname must appear in two different source types within the configured time window. Every match links to both original records.</div></div>`}
function renderContradictions(){if(!D.contradictions.length)return '<div class="empty">No claims.csv supplied. Add structured investigator claims to enable contradiction review.</div>';return D.contradictions.map(c=>`<div class="card" style="margin-bottom:12px"><div style="display:flex;justify-content:space-between;gap:10px"><b>${esc(c.contradiction_id)}</b>${tag(c.status,c.status==='CONTRADICTION'?'red':c.status==='SUPPORTED_BY_RECORDS'?'green':'amber')}</div><p><b>Claim:</b> ${esc(c.claim_text)}</p><p>${esc(c.reason)}</p>${(c.matching_evidence||[]).map(m=>`<div class="item"><span class="evidence-ref">${esc(m.evidence_id)}</span> · ${esc(m.source_file)} row ${m.row_number}<div class="json">${esc(JSON.stringify(m.record,null,2))}</div></div>`).join('')}<p class="muted">${esc(c.review_note||'')}</p></div>`).join('')}
function renderFindings(){if(!D.findings.length)return '<div class="empty">No explainable findings generated by the configured rules.</div>';return D.findings.map(f=>`<div class="card" style="margin-bottom:12px"><div style="display:flex;justify-content:space-between;gap:10px"><b>${esc(f.finding_id)} · ${esc(f.type)}</b>${tag(f.priority||f.assessment,'amber')}</div><h3>${esc(f.summary)}</h3><p><b>Why generated:</b> ${esc(f.why_generated)}</p>${f.claim?`<p><b>Claim:</b> ${esc(f.claim)}</p>`:''}<p><b>Supporting evidence</b></p>${f.supporting_evidence.map(e=>`<div class="item"><span class="evidence-ref">${esc(e.evidence_id)}</span> · ${esc(e.source_file)} row ${e.row_number}<div class="json">${esc(JSON.stringify(e.record,null,2))}</div></div>`).join('')}<div class="note">${esc(f.limitations)}</div></div>`).join('')}
function renderEvidence(){const rows=D.evidence.map(e=>[`<b class="evidence-ref">${esc(e.evidence_id)}</b>`,esc(e.source_file),esc(e.row_number),`<div class="json">${esc(JSON.stringify(e.record))}</div>`]);const manifest=D.manifest.map(m=>[esc(m.relative_path),esc(m.size_bytes),`<span class="evidence-ref">${esc(m.sha256)}</span>`,tag('Baseline','green')]);return `<div class="card"><div class="section-title">Search indexed evidence</div><div class="search-row"><input id="evidenceSearch" placeholder="Search text, domain, filename or evidence ID..."></div><div id="evidenceResults">${table(['Evidence ID','Source file','Row','Original record'],rows)}</div></div><div class="card" style="margin-top:14px"><div class="section-title">SHA-256 integrity baseline</div>${table(['Relative file','Size (bytes)','SHA-256','Status'],manifest)}<p class="muted">The manifest allows later verification of source-file integrity. It is not a complete legal chain-of-custody log.</p></div>`}
function render(tab){initNav(tab);const views={overview:renderOverview,timeline:renderTimeline,graph:renderGraph,correlations:renderCorrelations,contradictions:renderContradictions,findings:renderFindings,evidence:renderEvidence};$('#content').innerHTML=views[tab]();if(tab==='evidence'){$('#evidenceSearch').addEventListener('input',e=>{const q=e.target.value.toLowerCase();const filtered=D.evidence.filter(x=>JSON.stringify(x).toLowerCase().includes(q));$('#evidenceResults').innerHTML=table(['Evidence ID','Source file','Row','Original record'],filtered.map(x=>[`<b class="evidence-ref">${esc(x.evidence_id)}</b>`,esc(x.source_file),esc(x.row_number),`<div class="json">${esc(JSON.stringify(x.record))}</div>`]));});}}
render('overview');
</script></body></html>'''
    html = page.replace("__PAYLOAD__", payload_json)
    target = out_dir / "dashboard.html"
    target.write_text(html, encoding="utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a self-contained offline HTML investigation dashboard.")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    target = build_dashboard(Path(args.out))
    print(f"Offline dashboard generated: {target}")

if __name__ == "__main__":
    main()
