"""
Apply line-chart improvements to both Autocharter copies:

  1. Add `Dots` checkbox to the controls bar (toggle point markers on/off).
  2. Wire it through state save / restore / apply / showFigure.
  3. Make pointRadius density-aware (no more visible dot-blob on dense series).
  4. Make x-axis autoSkip when there are >30 labels.

Targets:
  - Ghaffa Farm Project/autocharter/index.html         (fork)
  - Autocharter/index (5).html                          (source/library)

Idempotent — running twice produces the same result.
"""

from __future__ import annotations
from pathlib import Path

TARGETS = [
    Path(r"C:/Users/DELL/Downloads/Claude Repository/Projects/Ghaffa Farm Project/autocharter/index.html"),
    Path(r"C:/Users/DELL/Downloads/Claude Repository/Projects/Autocharter/index (5).html"),
]


def replace_once(src: str, old: str, new: str, *, label: str, must_find: bool = True) -> str:
    if new in src and old not in src:
        # Already applied
        return src
    if old not in src:
        if must_find:
            raise RuntimeError(f"[{label}] anchor not found")
        return src
    return src.replace(old, new, 1)


# ---------------------------------------------------------------------------
# 1. HTML — insert Dots checkbox right after Data Labels group
# ---------------------------------------------------------------------------
HTML_OLD = """    <div class=\"ctrl-group\">
      <input type=\"checkbox\" id=\"showLabels\" onchange=\"onLabelsCheckChange()\">
      <label for=\"showLabels\">Data Labels</label>
    </div>"""

HTML_NEW = """    <div class=\"ctrl-group\">
      <input type=\"checkbox\" id=\"showLabels\" onchange=\"onLabelsCheckChange()\">
      <label for=\"showLabels\">Data Labels</label>
    </div>
    <div class=\"ctrl-group hidden\" id=\"dotsGroup\">
      <input type=\"checkbox\" id=\"showDots\" onchange=\"onDotsCheckChange()\">
      <label for=\"showDots\">Dots</label>
    </div>"""


# ---------------------------------------------------------------------------
# 2. JS — add dotsShownOverride state + helper next to labelsShownOverride
# ---------------------------------------------------------------------------
STATE_OLD = """// Per-chart override for the \"Data Labels\" checkbox (persisted across sessions)
var labelsShownOverride={};"""
STATE_NEW = """// Per-chart override for the \"Data Labels\" checkbox (persisted across sessions)
var labelsShownOverride={};
// Per-chart override for the \"Dots\" checkbox on line charts (persisted across sessions)
var dotsShownOverride={};
function getDotsShown(idx){
  var f=FIGS[idx];if(!f)return true;
  return dotsShownOverride[f.id]!==undefined?dotsShownOverride[f.id]:(f.dotsDefault!==false);
}"""


# ---------------------------------------------------------------------------
# 3. Persist dotsShownOverride in captureSettings / applyState / restoreSettings
# ---------------------------------------------------------------------------
CAPTURE_OLD = "    labelsShownOverride:Object.assign({},labelsShownOverride),"
CAPTURE_NEW = "    labelsShownOverride:Object.assign({},labelsShownOverride),\n    dotsShownOverride:Object.assign({},dotsShownOverride),"

APPLY_OLD = """  if(state.labelsShownOverride){
    Object.assign(labelsShownOverride,state.labelsShownOverride);
  }"""
APPLY_NEW = """  if(state.labelsShownOverride){
    Object.assign(labelsShownOverride,state.labelsShownOverride);
  }
  if(state.dotsShownOverride){
    Object.assign(dotsShownOverride,state.dotsShownOverride);
  }"""

RESTORE_OLD = "  labelsShownOverride=Object.assign({},settings.labelsShownOverride||{});"
RESTORE_NEW = "  labelsShownOverride=Object.assign({},settings.labelsShownOverride||{});\n  dotsShownOverride=Object.assign({},settings.dotsShownOverride||{});"


# ---------------------------------------------------------------------------
# 4. Add onDotsCheckChange() handler after onLabelsCheckChange()
# ---------------------------------------------------------------------------
HANDLER_OLD = """function onLabelsCheckChange(){
  var f=FIGS[currentIdx];
  if(!f)return;
  labelsShownOverride[f.id]=document.getElementById('showLabels').checked;
  queueSave();
  updateChart();
}"""
HANDLER_NEW = """function onLabelsCheckChange(){
  var f=FIGS[currentIdx];
  if(!f)return;
  labelsShownOverride[f.id]=document.getElementById('showLabels').checked;
  queueSave();
  updateChart();
}

function onDotsCheckChange(){
  var f=FIGS[currentIdx];
  if(!f)return;
  dotsShownOverride[f.id]=document.getElementById('showDots').checked;
  queueSave();
  updateChart();
}

function syncDotsControl(){
  var group=document.getElementById('dotsGroup');
  var box=document.getElementById('showDots');
  if(!group||!box)return;
  var f=FIGS[currentIdx];
  if(!f){group.classList.add('hidden');return;}
  var type=getSelectedChartType(currentIdx);
  if(!supportsLineThickness(type,f)){
    group.classList.add('hidden');
    return;
  }
  group.classList.remove('hidden');
  box.checked=getDotsShown(currentIdx);
}"""


# ---------------------------------------------------------------------------
# 5. Wire syncDotsControl into showFigure (after syncLineThicknessControls)
# ---------------------------------------------------------------------------
SHOW_OLD = """  document.getElementById('showLabels').checked=getLabelsShown(idx);
  syncChartTypeControls();
  syncLineThicknessControls();"""
SHOW_NEW = """  document.getElementById('showLabels').checked=getLabelsShown(idx);
  syncChartTypeControls();
  syncLineThicknessControls();
  syncDotsControl();"""


# ---------------------------------------------------------------------------
# 6. Also re-sync dots control when chart type changes
# ---------------------------------------------------------------------------
TYPECHANGE_OLD = """  chartTypeOverride[f.id]=select.value;
  syncLineThicknessControls();
  buildColorControls();"""
TYPECHANGE_NEW = """  chartTypeOverride[f.id]=select.value;
  syncLineThicknessControls();
  syncDotsControl();
  buildColorControls();"""


# ---------------------------------------------------------------------------
# 7. Add densityPointRadius helper + use it in renderLine/renderMultiLine,
#    gated by getDotsShown
# ---------------------------------------------------------------------------
# 7a. Multi-line — replace the whole datasets builder with density-aware version
ML_OLD_HEADER = """function renderMultiLine(ctx,f,cs,lbl,stacked){
  var series=getMultiSeries(f);
  var lineWidth=getLineThickness(currentIdx);
  var datasets=series.datasets.map(function(d,i){"""
ML_NEW_HEADER = """function densityPointRadius(n){
  if(!isFinite(n)||n<=0)return 3;
  if(n<=30)return 3;
  if(n<=60)return 2;
  if(n<=120)return 1;
  return 0;
}
function renderMultiLine(ctx,f,cs,lbl,stacked){
  var series=getMultiSeries(f);
  var lineWidth=getLineThickness(currentIdx);
  var dotsOn=getDotsShown(currentIdx);
  var pr=dotsOn?densityPointRadius((series.labels||[]).length):0;
  var datasets=series.datasets.map(function(d,i){"""

# 7b. ML — replace original pointRadius:3, pointHoverRadius:5
ML_OLD_PR = """      pointBackgroundColor:color,
      pointBorderColor:color,
      pointRadius:3,
      pointHoverRadius:5,"""
ML_NEW_PR = """      pointBackgroundColor:color,
      pointBorderColor:color,
      pointRadius:pr,
      pointHoverRadius:pr+2,"""

# Same idempotent target for already-patched (Ghaffar earlier had pr already; refresh)
ML_PR_VARIANTS = [
    (ML_OLD_PR, ML_NEW_PR),
    # Earlier-Ghaffar variant (already used pr but always-on)
    (
        "      pointBackgroundColor:color,\n      pointBorderColor:color,\n      pointRadius:pr,\n      pointHoverRadius:pr+2,",
        "      pointBackgroundColor:color,\n      pointBorderColor:color,\n      pointRadius:pr,\n      pointHoverRadius:pr+2,",
    ),
]

# 7c. Single-line — find pointRadius:4 / pointHoverRadius:6 in renderLine and
# patch to density-aware + dotsOn
SL_OLD = """        pointBackgroundColor:pointColor,
        pointBorderColor:pointColor,
        pointRadius:4,
        pointHoverRadius:6,"""
SL_NEW = """        pointBackgroundColor:pointColor,
        pointBorderColor:pointColor,
        pointRadius:getDotsShown(currentIdx)?densityPointRadius((series.labels||[]).length)+1:0,
        pointHoverRadius:getDotsShown(currentIdx)?densityPointRadius((series.labels||[]).length)+3:0,"""

# Variant where Ghaffar had previously been patched without dots toggle:
SL_OLD_GHAFFAR = """        pointBackgroundColor:pointColor,
        pointBorderColor:pointColor,
        pointRadius:densityPointRadius((series.labels||[]).length)+1,
        pointHoverRadius:densityPointRadius((series.labels||[]).length)+3,"""


# ---------------------------------------------------------------------------
# 8. autoSkip on x-axis when >30 labels
# ---------------------------------------------------------------------------
AUTOSKIP_OLD = "      autoSkip:defaults.autoSkip!==undefined?defaults.autoSkip:false,"
AUTOSKIP_NEW = (
    "      autoSkip:defaults.autoSkip!==undefined?defaults.autoSkip:"
    "(axisKey==='x'&&Array.isArray(labels)&&labels.length>30),\n"
    "      autoSkipPadding:8,"
)


# ---------------------------------------------------------------------------
def patch_file(p: Path) -> None:
    print(f"\n=== {p}")
    if not p.exists():
        print("  MISSING — skipping")
        return
    src = p.read_text(encoding="utf-8")
    orig_len = len(src)

    # 1. HTML
    src = replace_once(src, HTML_OLD, HTML_NEW, label="HTML showDots checkbox")
    # 2. State
    src = replace_once(src, STATE_OLD, STATE_NEW, label="dotsShownOverride state")
    # 3a. capture
    src = replace_once(src, CAPTURE_OLD, CAPTURE_NEW, label="captureSettings dots")
    # 3b. applyState
    src = replace_once(src, APPLY_OLD, APPLY_NEW, label="applyState dots")
    # 3c. restoreSettings
    src = replace_once(src, RESTORE_OLD, RESTORE_NEW, label="restoreSettings dots")
    # 4. handlers + syncDotsControl
    src = replace_once(src, HANDLER_OLD, HANDLER_NEW, label="onDotsCheckChange + syncDotsControl")
    # 5. showFigure wires syncDotsControl
    src = replace_once(src, SHOW_OLD, SHOW_NEW, label="showFigure syncDotsControl")
    # 6. type-change wires syncDotsControl
    src = replace_once(src, TYPECHANGE_OLD, TYPECHANGE_NEW, label="onChartTypeChange syncDotsControl")
    # 7a. Multi-line header (densityPointRadius + dotsOn)
    if "function densityPointRadius(" not in src:
        src = replace_once(src, ML_OLD_HEADER, ML_NEW_HEADER, label="renderMultiLine header (add density)")
    else:
        # already had densityPointRadius; just ensure dotsOn gating exists
        old_alt = "function renderMultiLine(ctx,f,cs,lbl,stacked){\n  var series=getMultiSeries(f);\n  var lineWidth=getLineThickness(currentIdx);\n  var pr=densityPointRadius((series.labels||[]).length);\n  var datasets=series.datasets.map(function(d,i){"
        new_alt = "function renderMultiLine(ctx,f,cs,lbl,stacked){\n  var series=getMultiSeries(f);\n  var lineWidth=getLineThickness(currentIdx);\n  var dotsOn=getDotsShown(currentIdx);\n  var pr=dotsOn?densityPointRadius((series.labels||[]).length):0;\n  var datasets=series.datasets.map(function(d,i){"
        src = replace_once(src, old_alt, new_alt, label="renderMultiLine dotsOn gating", must_find=False)
    # 7b. Multi-line pointRadius
    src = replace_once(src, ML_OLD_PR, ML_NEW_PR, label="renderMultiLine pointRadius -> pr", must_find=False)
    # 7c. Single-line pointRadius (try original first, then Ghaffar variant)
    if SL_OLD in src:
        src = src.replace(SL_OLD, SL_NEW, 1)
        print("  patched renderLine pointRadius (original)")
    elif SL_OLD_GHAFFAR in src:
        src = src.replace(SL_OLD_GHAFFAR, SL_NEW, 1)
        print("  patched renderLine pointRadius (ghaffar variant)")
    elif "pointRadius:getDotsShown(currentIdx)?densityPointRadius" in src:
        print("  renderLine pointRadius already patched")
    else:
        print("  WARN: renderLine pointRadius anchor not found")
    # 8. autoSkip
    src = replace_once(src, AUTOSKIP_OLD, AUTOSKIP_NEW, label="x-axis autoSkip default", must_find=False)

    if len(src) == orig_len and "var dotsShownOverride={};" in src:
        print("  nothing to do (already patched)")
    p.write_text(src, encoding="utf-8")
    print(f"  -> {len(src):,} bytes")


def main():
    for t in TARGETS:
        patch_file(t)


if __name__ == "__main__":
    main()
