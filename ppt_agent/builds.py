"""Click-by-click builds ("appear" animations) for step-wise layouts, added after rendering.

The renderer names every shape `role:group:id`. For a `process` slide the groups are step0, arrow0, step1, ...,
loop and callout. The first step is visible from the start; each click then reveals the next arrow + step,
then the loop-back, then the insight callout. Static renders (PNG export, QA) show the final state, so QA is
unaffected. Instructors who prefer no animation can delete them in PowerPoint (Animation pane).
"""
from __future__ import annotations

import re
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
BUILD_LAYOUTS = {"process"}


def _click_groups(names: list[str]) -> list[list[str]]:
    groups: dict[str, list[str]] = {}
    for nm in names:
        parts = nm.split(":")
        if len(parts) >= 2:
            groups.setdefault(parts[1], []).append(nm)
    steps = sorted((int(m.group(1)) for g in groups if (m := re.fullmatch(r"step(\d+)", g))))
    clicks = []
    for i in steps[1:]:
        clicks.append(groups.get(f"arrow{i - 1}", []) + groups.get(f"step{i}", []))
    for g in ("loop", "callout"):
        if groups.get(g):
            clicks.append(groups[g])
    return [c for c in clicks if c]


def _timing_xml(clicks: list[list[int]], text_ids: set[int]) -> etree._Element:
    ids = iter(range(3, 10_000))
    par_clicks = []
    for shape_ids in clicks:
        effects = []
        for k, spid in enumerate(shape_ids):
            node = "clickEffect" if k == 0 else "withEffect"
            effects.append(
                f'<p:par><p:cTn id="{next(ids)}" presetID="1" presetClass="entr" presetSubtype="0" fill="hold" '
                f'grpId="0" nodeType="{node}"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
                f'<p:set><p:cBhvr><p:cTn id="{next(ids)}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/>'
                f'</p:stCondLst></p:cTn><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst>'
                f'<p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/>'
                f'</p:to></p:set></p:childTnLst></p:cTn></p:par>')
        par_clicks.append(
            f'<p:par><p:cTn id="{next(ids)}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst>'
            f'<p:childTnLst><p:par><p:cTn id="{next(ids)}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
            f'<p:childTnLst>{"".join(effects)}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')
    bld = "".join(f'<p:bldP spid="{i}" grpId="0" animBg="1"/>' for c in clicks for i in c if i in text_ids)
    xml = (f'<p:timing xmlns:p="{P_NS}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">'
           f'<p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq">'
           f'<p:childTnLst>{"".join(par_clicks)}</p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" delay="0">'
           f'<p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst><p:nextCondLst><p:cond evt="onNext" delay="0">'
           f'<p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq></p:childTnLst></p:cTn></p:par></p:tnLst>'
           + (f"<p:bldLst>{bld}</p:bldLst>" if bld else "") + "</p:timing>")
    return etree.fromstring(xml)


def add_step_builds(pptx_path: str | Path, layouts: list[str | None]) -> list[int]:
    """Add click builds to every slide whose layout supports them. Returns the 1-based slide numbers changed."""
    prs = Presentation(str(pptx_path))
    changed = []
    for idx, (slide, layout) in enumerate(zip(prs.slides, layouts)):
        if layout not in BUILD_LAYOUTS:
            continue
        by_name = {sh.name: sh for sh in slide.shapes}
        clicks = [[by_name[n].shape_id for n in c] for c in _click_groups(list(by_name))]
        if not clicks:
            continue
        text_ids = {sh.shape_id for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()}
        sld = slide._element
        old = sld.find(qn("p:timing"))
        if old is not None:
            sld.remove(old)
        timing = _timing_xml(clicks, text_ids)
        # schema order: cSld, clrMapOvr, transition, timing, extLst
        anchor = next(e for e in (sld.find(qn("p:transition")), sld.find(qn("p:clrMapOvr")), sld.find(qn("p:cSld")))
                      if e is not None)
        anchor.addnext(timing)
        changed.append(idx + 1)
    if changed:
        prs.save(str(pptx_path))
    return changed
