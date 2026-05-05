"""
Inject cleaned Ghaffar CSVs into autocharter/index.html.

For each chart in data/manifest.json:
  - inline the CSV into QA_FIXTURE_CATALOG
  - add a chart spec to DEMO_PROJECT_SPECS

Multi-series time-series charts use mode:'manual' with chartType:'multiple-lines'
and explicit labelCol/valueCols, because the auto-detector misclassifies
(date,a,b,c) as bubble/scatter and (date,a,b,c,d) as grouped-column.

Single-series time series use mode:'auto' (auto-detector handles them well).

Idempotent — same input → same output.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
HTML_PATH = ROOT / "index.html"
MANIFEST = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))


# Stable chart_id derived from filename
def chart_id_for(file: str) -> str:
    return "ghaffar_" + re.sub(r"[^a-z0-9]+", "_", file.replace(".csv", "").lower()).strip("_")


def js_string_array_for_csv(csv_text: str) -> str:
    lines = csv_text.splitlines()
    return ",\n".join("      " + json.dumps(ln, ensure_ascii=False) for ln in lines)


def build_fixture_catalog_js() -> str:
    blocks = []
    for fx in MANIFEST:
        csv_text = (DATA_DIR / fx["file"]).read_text(encoding="utf-8")
        body = js_string_array_for_csv(csv_text)
        kind = fx["kind"]
        # expectedShape: hint for the importer; use 'multiSeries' for multi-line, else 'categorySeries'
        shape = "multiSeries" if kind == "multiple-lines" else "categorySeries"
        # expectedType: hint for default rendered type when manual mapping isn't used
        expected_type = kind if kind != "multiple-lines" else "multiple-lines"
        blocks.append(
            "  {\n"
            f"    fileName:{json.dumps(fx['file'])},\n"
            f"    expectedShape:{json.dumps(shape)},\n"
            f"    expectedType:{json.dumps(expected_type)},\n"
            "    csv:csvFixture([\n"
            f"{body}\n"
            "    ])\n"
            "  }"
        )
    return "var QA_FIXTURE_CATALOG=[\n" + ",\n".join(blocks) + "\n];"


def build_demo_project_specs_js() -> str:
    chart_lines = []
    LABEL_THRESHOLD = 36  # data labels look fine up to this many points on single-line
    for fx in MANIFEST:
        cid = chart_id_for(fx["file"])
        kind = fx["kind"]
        ncols = fx["value_cols"]
        n_rows = fx["rows"]
        # Hide data labels for any multi-series chart (they collide between series)
        # and for single-series charts denser than the readability threshold.
        labels_default = (kind == "line") and (n_rows <= LABEL_THRESHOLD)
        # Dots default OFF: a JpMorgan-clean line is just a line. Toggle the
        # "Dots" checkbox in the UI to bring point markers back per chart.
        override = (
            "override:{"
            f"labelsDefault:{'true' if labels_default else 'false'},"
            "dotsDefault:false"
            "}"
        )
        if kind == "multiple-lines":
            value_cols = list(range(1, ncols + 1))
            spec = (
                "{"
                f"id:{json.dumps(cid)},"
                f"fixture:{json.dumps(fx['file'])},"
                "mode:'manual',"
                f"map:{{chartType:'multiple-lines',labelCol:0,valueCols:{json.dumps(value_cols)}}},"
                "defaultType:'multiple-lines',"
                "intendedType:'multiple-lines',"
                "allowedTypes:['multiple-lines','grouped-column','stacked-column','stacked-area','combo','table'],"
                f"{override},"
                f"title:{json.dumps(fx['title'])}"
                "}"
            )
        else:
            spec = (
                "{"
                f"id:{json.dumps(cid)},"
                f"fixture:{json.dumps(fx['file'])},"
                "mode:'auto',"
                f"defaultType:{json.dumps(kind)},"
                f"{override},"
                f"title:{json.dumps(fx['title'])}"
                "}"
            )
        chart_lines.append("      " + spec)
    return (
        "var DEMO_PROJECT_SPECS=[\n"
        "  {\n"
        "    id:'project_ghaffar_farm_data',\n"
        "    name:'Ghaffar Farm — Indonesia Beef & Macro Data',\n"
        "    categoryName:'CEIC Series',\n"
        "    charts:[\n"
        + ",\n".join(chart_lines)
        + "\n    ]\n"
        "  }\n"
        "];"
    )


def replace_block(src: str, decl: str, new_block: str) -> str:
    pattern = re.compile(r"var\s+" + re.escape(decl) + r"\s*=\s*\[(?:.|\n)*?\n?\];", re.MULTILINE)
    if not pattern.search(src):
        raise RuntimeError(f"could not find `var {decl}=[...];`")
    return pattern.sub(lambda _m: new_block, src, count=1)


def patch_init_fallback(src: str) -> str:
    if "var demoProjects=createBuiltInDemoProjects();" in src:
        return src
    target = (
        "    projects=[createSeedProject(legacy)].concat(createBuiltInDemoProjects());\n"
        "    activeProjectId=projects[0].id;"
    )
    replacement = (
        "    var demoProjects=createBuiltInDemoProjects();\n"
        "    projects=demoProjects.length?demoProjects:[createSeedProject(legacy)];\n"
        "    activeProjectId=projects[0].id;"
    )
    return src.replace(target, replacement, 1)


def main():
    src = HTML_PATH.read_text(encoding="utf-8")
    src = replace_block(src, "QA_FIXTURE_CATALOG", build_fixture_catalog_js())
    src = replace_block(src, "DEMO_PROJECT_SPECS", build_demo_project_specs_js())
    src = patch_init_fallback(src)
    HTML_PATH.write_text(src, encoding="utf-8")
    print(f"injected {len(MANIFEST)} fixtures into {HTML_PATH.name}")
    print(f"new size: {len(src):,} bytes")


if __name__ == "__main__":
    main()
