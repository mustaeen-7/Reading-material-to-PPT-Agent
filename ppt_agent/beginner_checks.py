"""Beginner-first code checks (improvement spec, Phase 2). Deterministic: no model is called here.

Plan checks   -> `plan_findings(plan, analysis, doc, profile, settings)`   (run when a plan is stored)
Slide checks  -> `slide_findings(content, plan_slide, doc, profile, settings)` and `content_ledger_findings(...)`
                 (run with the technical validation of the generated content)
Leak check    -> `leak_findings(spec, contents)` (run on the assembled deck, on slides and student notes)

Findings are dicts {severity, code, message, slide}; severities follow the spec: a term used before it is taught,
more than 2 new terms, an uncovered core topic, a wrong quiz layout, a broken hands-on order, an invented name and an
instructor leak are ERRORS; wording (long sentences, hard words, British spelling) is a WARNING.
Thresholds live in config/settings.toml [beginner]; their source is the PWM benchmark (tools/measure_deck.py).
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from ppt_agent.config import Profile, Settings
from ppt_agent.document import Document
from ppt_agent.schemas import DocumentAnalysis, PlannedSlide, SlidePlan
from ppt_agent.technical_validator import on_slide_text

HANDS_ON_LAYOUTS = {"terminal", "verification"}


def _f(severity: str, code: str, message: str, slide: int | None = None) -> dict:
    return {"severity": severity, "code": code, "message": message, "slide": slide}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _plain(s: str) -> str:
    return re.sub(r"[`*]{1,3}", "", s or "")


def threshold(settings: Settings | None, key: str, default):
    try:
        return settings.raw.get("beginner", {}).get(key, default) if settings is not None else default
    except AttributeError:
        return default


# ------------------------------------------------------------------ what a student reads on a plan slide

def plan_student_texts(s: PlannedSlide) -> list[tuple[str, str]]:
    """(field, text) the student can see for a plan slide. key_points, explanation and notes are instructor text."""
    out = [("title", s.title)]
    out += [("slide_text", t) for t in s.slide_text]
    for k in ("remember", "why_it_matters", "think_first"):
        v = getattr(s, k, None)
        if v:
            out.append((k, v))
    return out


# ------------------------------------------------------------------ term ledger

def _aliases(term: str) -> set[str]:
    t = term.strip()
    out = {t, re.sub(r"\s*\([^)]*\)", "", t).strip()}
    out |= {a.strip() for a in re.findall(r"\(([^)]+)\)", t)}
    return {a for a in out if len(a) >= 2}


def _distinctive(alias: str) -> bool:
    """A short lowercase everyday word ('map', 'scan') is not a reliable marker of a forward reference."""
    if " " in alias or not alias.isalpha():
        return True
    return alias != alias.lower() or len(alias) >= 6


def _mentions(text: str, alias: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(alias)}(?![\w])", _plain(text), re.I) is not None


def ledger_findings(slides: list[tuple[int, list[tuple[str, str]]]], registry: dict[int, list], *,
                    source: str) -> list[dict]:
    """slides: (number, [(field, text)]) in teaching order; registry: slide number -> its new_terms.
    A term used on a slide BEFORE the slide that teaches it is an error. A title may use only terms taught on an
    EARLIER slide (a term taught on the same slide as its title is a warning: say the need first, then the name)."""
    out: list[dict] = []
    taught_at: dict[str, int] = {}
    terms: dict[str, list] = {}
    for num, tl in sorted(registry.items()):
        for t in tl:
            taught_at.setdefault(_norm(t.term), num)
            terms.setdefault(_norm(t.term), []).append(t)
    for key, num in list(taught_at.items()):
        t = terms[key][0]
        if len(terms[key]) > 1:
            out.append(_f("info", "term_retaught", f"Term '{t.term}' is defined as new more than once.", num))
        for num_i, texts in slides:
            if num_i > num:
                continue
            for field, text in texts:
                hit = next((a for a in _aliases(t.term) if _mentions(text, a)), None)
                if not hit:
                    continue
                if num_i < num:
                    sev = "error" if _distinctive(hit) else "info"
                    where = "Title" if field == "title" else f"Text ({field})"
                    out.append(_f(sev, "term_before_taught",
                                  f"{where} uses '{hit}' on slide {num_i}, but it is taught on slide {num} "
                                  f"({source}). Say it in plain words first, or move the definition earlier.", num_i))
                elif field == "title" and _distinctive(hit):
                    out.append(_f("warning", "title_uses_new_term",
                                  f"Title uses '{hit}', which this slide teaches. A title may use only terms already "
                                  "defined; ask the question in plain words.", num_i))
    return out


# ------------------------------------------------------------------ names (packages, launch files, worlds, robots)

_PLACEHOLDER = re.compile(r"[<>$]|\.\.\.|…")
_LAUNCH_FILE = re.compile(r"(?<![\w.\-/])([\w\-]+(?:\.[\w\-]+)*\.launch\.(?:py|xml|yaml|yml))\b")
_WORLD_FILE = re.compile(r"(?<![\w.\-/])([\w\-]+\.world)\b")
_MAP_FILE = re.compile(r"(?<![\w.\-/])([\w\-]+\.pgm)\b")
_ROS2_PKG = re.compile(r"\bros2\s+(?:launch|run|pkg\s+(?:prefix|executables|xml|list))\s+([^\s<>`'\"]+)")
_ROS2_LAUNCH2 = re.compile(r"\bros2\s+launch\s+\S+\s+([^\s`'\"]+)")
_PACKAGES_SELECT = re.compile(r"--packages-(?:select|up-to)\s+((?:[\w\-]+\s*)+)")
_ARG = re.compile(r"\b(world|world_name|map|map_name|robot|robot_name|robot_model|model|entity)(?::=|=)([^\s`'\",]+)")
_ENTITY = re.compile(r"\s-entity\s+([^\s`'\",]+)")
_LAUNCH_ARGS_TOK = re.compile(r"^(?:-|\w+:=)")


def _clean(tok: str) -> str:
    return tok.strip("`'\".,;:()[]")


def names_in(text: str) -> list[tuple[str, str]]:
    """(kind, name) for every package, launch file, world, map or robot name written in `text`."""
    text = _plain(text).replace("‑", "-")
    found: list[tuple[str, str]] = []
    for m in _LAUNCH_FILE.finditer(text):
        found.append(("launch file", m.group(1)))
    for m in _WORLD_FILE.finditer(text):
        found.append(("world", m.group(1)))
    for m in _MAP_FILE.finditer(text):
        found.append(("map", m.group(1)))
    for m in _ROS2_PKG.finditer(text):
        found.append(("package", _clean(m.group(1))))
    for m in _ROS2_LAUNCH2.finditer(text):
        tok = _clean(m.group(1))
        if tok and not _LAUNCH_ARGS_TOK.match(tok) and ".launch." in tok:
            found.append(("launch file", tok))
    for m in _PACKAGES_SELECT.finditer(text):
        found += [("package", _clean(p)) for p in m.group(1).split()]
    for m in _ARG.finditer(text):
        kind = {"world": "world", "world_name": "world", "map": "map", "map_name": "map"}.get(m.group(1), "robot")
        found.append((kind, _clean(m.group(2))))
    for m in _ENTITY.finditer(text):
        found.append(("robot", _clean(m.group(1))))
    seen, out = set(), []
    for k, n in found:
        if n and (k, n) not in seen and not _LAUNCH_ARGS_TOK.match(n):
            seen.add((k, n))
            out.append((k, n))
    return out


def allowed_name_corpus(doc: Document, profile: Profile | None) -> str:
    prof = ""
    if profile is not None:
        prof = "\n".join([profile.example_launch, profile.environment, profile.audience, *profile.technical_rules])
    return (doc.full_text() + "\n" + prof).lower()


def name_findings(text: str, corpus_lower: str, slide: int | None) -> list[dict]:
    out = []
    for kind, name in names_in(text):
        if _PLACEHOLDER.search(name):
            continue
        base = name.rsplit("/", 1)[-1].lower()
        if name.lower() in corpus_lower or base in corpus_lower:
            continue
        out.append(_f("error", "name_not_in_reading",
                      f"The {kind} name '{name}' is in neither the reading nor the course profile. Use a placeholder "
                      "in angle brackets (for example <robot_package>) or the example in the profile.", slide))
    return out


# ------------------------------------------------------------------ plan checks

def _is_hands_on(s: PlannedSlide) -> bool:
    return s.layout in HANDS_ON_LAYOUTS or s.hands_on_origin is not None or bool(s.needs or s.provides)


TAGGED_LAYOUTS = {"terminal", "verification", "activity"}   # these slides must carry needs/provides (may be empty)

_SETUP_MARK = re.compile(r"setup\.(?:ba)?sh|\bsource\b|\bsourced\b|\bprepare\b|\bsetup\b", re.I)
_TERMINAL = re.compile(r"\bterminal\s*(\d+)\b", re.I)
_READING_SETUP = re.compile(r"source\s+\S*setup\.(?:ba)?sh", re.I)


def _core_concepts(analysis: DocumentAnalysis):
    return [c for c in analysis.concepts if getattr(c, "tier", "core") == "core"]


def analysis_findings(analysis: DocumentAnalysis, settings: Settings | None = None) -> list[dict]:
    """Objectives and levels (spec 3.1): every topic has one objective; core is a small group."""
    out: list[dict] = []
    ids = {o.id for o in analysis.objectives}
    if not ids:
        out.append(_f("error", "no_objectives", "The analysis has no objectives (O1, O2, ...)."))
    for c in analysis.concepts:
        if ids and c.objective_id not in ids:
            out.append(_f("error", "topic_objective", f"Topic {c.id} ({c.name}) has objective_id '{c.objective_id}', which "
                                                      "is not one of the objectives."))
    limit = float(threshold(settings, "max_core_share", 0.4))
    n = len(analysis.concepts)
    core = len(_core_concepts(analysis))
    if n and core / n > limit:
        out.append(_f("error", "too_many_core",
                      f"Too many core topics: {core} of {n} ({core / n:.0%}) are tagged core; the limit is {limit:.0%}. "
                      "Core is the direct subject of an objective (about one to two per objective). Topics that only help "
                      "the student understand a core topic are enabling; extra depth is supporting."))
    return out


def quiz_findings(plan: SlidePlan, analysis: DocumentAnalysis, settings: Settings | None = None) -> list[dict]:
    """Quizzes work on objectives, not topics (spec 13). No per-topic coverage, no label matching."""
    out: list[dict] = []
    slides = plan.slides
    quizzes = [s for s in slides if s.layout == "quiz"]
    if len(quizzes) != 2:
        out.append(_f("error", "quiz_count", f"The deck must have exactly two quiz slides (Quiz A and Quiz B); the plan "
                                             f"has {len(quizzes)}."))
        return out
    qa, qb = quizzes
    if qa.part != 1 or qb.part != 2:
        out.append(_f("error", "quiz_part", "Quiz A must have part 1 and Quiz B part 2 (the quiz name comes from the part).",
                      qa.number if qa.part != 1 else qb.number))
    for s in slides:
        if s.layout == "quiz":
            continue
        if s.part == 1 and s.number > qa.number:
            out.append(_f("error", "quiz_a_position", f"Part 1 slide {s.number} comes after Quiz A (slide {qa.number}); "
                                                      "Quiz A must follow all Part 1 slides.", s.number))
        if s.part == 2:
            if s.number > qb.number:
                out.append(_f("error", "quiz_b_position", f"Part 2 slide {s.number} comes after Quiz B (slide {qb.number}); "
                                                          "Quiz B must follow all Part 2 slides.", s.number))
            if s.number < qa.number:
                out.append(_f("error", "quiz_part_order", f"Part 2 slide {s.number} comes before Quiz A (slide {qa.number}).",
                              s.number))
        if s.concepts and s.part is None and s.layout not in ("section", "objectives"):
            out.append(_f("warning", "part_missing", "Slide teaches a topic but has no part (1 or 2).", s.number))
    # time: each quiz is a timed activity
    min_q = float(threshold(settings, "min_quiz_minutes", 3))
    for label, q in (("A", qa), ("B", qb)):
        if q.duration_minutes is None or q.duration_minutes < min_q:
            out.append(_f("error", "quiz_minutes",
                          f"Quiz {label} needs at least {min_q:g} minutes in the plan"
                          + (f" (it has {q.duration_minutes:g})." if q.duration_minutes is not None else " (it has none)."),
                          q.number))
    # objectives: every objective in exactly one quiz, and every slide's part matches its objective's quiz
    objs = {o.id.upper(): o for o in analysis.objectives}
    if not objs:
        return out
    where: dict[str, list[str]] = {k: [] for k in objs}
    for label, q in (("A", qa), ("B", qb)):
        for raw in q.quiz_covers:
            oid = raw.strip().upper()
            if oid not in objs:
                out.append(_f("error", "quiz_unknown_objective",
                              f"Quiz {label} lists '{raw}', which is not an objective id (O1, O2, ...).", q.number))
            else:
                where[oid].append(label)
    for oid, got in where.items():
        if len(got) != 1:
            out.append(_f("error", "quiz_objective_count",
                          f"Objective {oid} ({objs[oid].label}) is in " + ("no quiz" if not got else "both quizzes")
                          + "; each objective must be in exactly one quiz.", qa.number))
    part_of = {oid: (1 if got == ["A"] else 2) for oid, got in where.items() if len(got) == 1}
    for s in slides:
        if s.layout == "quiz" or not s.objective_id:
            continue
        oid = s.objective_id.strip().upper()
        if oid not in objs:
            out.append(_f("error", "slide_unknown_objective", f"Slide has objective_id '{s.objective_id}', which is not "
                                                              "an objective.", s.number))
        elif oid in part_of and s.part is not None and s.part != part_of[oid]:
            out.append(_f("error", "part_mismatch",
                          f"Slide is part {s.part}, but its objective {oid} is covered by Quiz "
                          f"{'A' if part_of[oid] == 1 else 'B'}.", s.number))
    n1 = sum(1 for v in part_of.values() if v == 1)
    n2 = sum(1 for v in part_of.values() if v == 2)
    if abs(n1 - n2) > 1:
        reason = (plan.quiz_split_note or "").strip()
        out.append(_f("warning", "quiz_split_unbalanced",
                      f"Quiz A covers {n1} objectives and Quiz B covers {n2} (more than 1 apart). "
                      + (f"Reason given: {reason}" if reason else "No reason is given in quiz_split_note.")))
    return out


def coverage_findings(plan: SlidePlan, analysis: DocumentAnalysis) -> list[dict]:
    """Hands-on coverage table (spec 14.7): one row per objective; no minimum number of hands-on slides."""
    out: list[dict] = []
    objs = {o.id.upper() for o in analysis.objectives}
    if not objs:
        return out
    by_no = {s.number: s for s in plan.slides}
    seen: dict[str, int] = {}
    for row in plan.objective_coverage:
        oid = row.objective_id.strip().upper()
        seen[oid] = seen.get(oid, 0) + 1
        if oid not in objs:
            out.append(_f("error", "coverage_unknown_objective", f"The hands-on table lists '{row.objective_id}', which is "
                                                                 "not an objective."))
            continue
        if row.mode == "idea_only":
            if not (row.reason or "").strip():
                out.append(_f("error", "coverage_no_reason", f"Objective {oid} is 'idea only' but gives no reason."))
            continue
        sl = by_no.get(row.slide) if row.slide is not None else None
        if sl is None or not (sl.layout in TAGGED_LAYOUTS or sl.needs is not None):
            out.append(_f("error", "coverage_bad_slide",
                          f"Objective {oid} points to slide {row.slide}, which is not a hands-on slide."))
            continue
        if row.mode == "proposed":
            if sl.hands_on_origin != "proposed":
                out.append(_f("warning", "coverage_origin_mismatch",
                              f"Objective {oid} is 'proposed' but slide {sl.number} is not marked proposed.", sl.number))
            if row.extra_minutes is None:
                out.append(_f("error", "coverage_minutes", f"Proposed hands-on for {oid} does not show its extra minutes."))
        elif sl.hands_on_origin == "proposed":
            out.append(_f("warning", "coverage_origin_mismatch",
                          f"Objective {oid} is 'reading' but slide {sl.number} is marked proposed.", sl.number))
    for oid in sorted(objs):
        if oid not in seen:
            out.append(_f("error", "coverage_missing", f"The hands-on table has no row for objective {oid}."))
        elif seen[oid] > 1:
            out.append(_f("error", "coverage_duplicate", f"The hands-on table has {seen[oid]} rows for objective {oid}."))
    return out


def handson_findings(plan: SlidePlan, doc: Document, profile: Profile | None = None) -> list[dict]:
    """Dependency tags are matched by token (spec 14.6). All environment tokens are true at the start of a hands-on and
    no runtime token is; a runtime token in `needs` must be provided by an EARLIER step of the same hands-on."""
    from ppt_agent.schemas import ENV_TOKENS
    env = set(ENV_TOKENS)
    if profile is not None and profile.hands_on_tokens.get("environment"):
        env = set(profile.hands_on_tokens["environment"])
    out: list[dict] = []
    slides = plan.slides
    for s in slides:
        if s.layout in TAGGED_LAYOUTS and (s.needs is None or s.provides is None):
            out.append(_f("error", "tags_missing",
                          "This terminal, verification or activity slide has no needs/provides tags (write an empty "
                          "list if it needs and provides nothing).", s.number))
    reading_setup = bool(_READING_SETUP.search(doc.full_text()))
    runs: list[list[PlannedSlide]] = []
    cur: list[PlannedSlide] = []
    for s in slides:
        if _is_hands_on(s):
            cur.append(s)
        elif s.layout != "section":
            if cur:
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)
    for run in runs:
        provided: set[str] = set()
        terminals_seen: dict[str, int] = {}
        for s in run:
            for tok in s.needs or []:
                if tok in env or tok in provided:
                    continue
                out.append(_f("error", "need_not_provided",
                              f"This step needs '{tok}', but no earlier step of the hands-on provides it (nothing is "
                              "running when a hands-on starts).", s.number))
            provided |= set(s.provides or [])
            if s.hands_on_origin is None:
                out.append(_f("warning", "handson_origin_missing",
                              "Hands-on slide does not say whether its steps come from the reading or are proposed.",
                              s.number))
            body = " ".join([*s.slide_text, s.title])
            for tn in _TERMINAL.findall(body):
                terminals_seen.setdefault(tn, s.number)
        if reading_setup:
            for tn, first_no in terminals_seen.items():
                ok = False
                for s in run:
                    if s.number > first_no:
                        break
                    body = " ".join([*s.slide_text, s.title])
                    if re.search(rf"\bterminal\s*{tn}\b", body, re.I) and _SETUP_MARK.search(body):
                        ok = True
                        break
                if not ok:
                    out.append(_f("error", "terminal_setup_missing",
                                  f"Terminal {tn} is used, and the reading requires a setup (source) step for each "
                                  "terminal, but no step prepares it.", first_no))
    return out


def plan_findings(plan: SlidePlan, analysis: DocumentAnalysis, doc: Document, profile: Profile | None,
                  settings: Settings | None = None) -> list[dict]:
    out: list[dict] = []
    max_terms = int(threshold(settings, "max_new_terms_per_slide", 2))
    registry = {s.number: s.new_terms for s in plan.slides if s.new_terms}
    out += ledger_findings([(s.number, plan_student_texts(s)) for s in plan.slides], registry, source="plan")
    for s in plan.slides:
        if len(s.new_terms) > max_terms:
            out.append(_f("error", "too_many_new_terms",
                          f"{len(s.new_terms)} new terms on one slide (maximum {max_terms}): "
                          f"{', '.join(t.term for t in s.new_terms)}.", s.number))
    # core topics
    covered = {c for s in plan.slides for c in s.concepts}
    deferred = {_norm(d.topic) for d in plan.shortened_or_deferred}
    for c in analysis.concepts:
        tier = getattr(c, "tier", "core")
        if tier in ("core", "enabling") and c.id not in covered:
            out.append(_f("error", "core_uncovered", f"{tier.capitalize()} topic {c.id} ({c.name}) has no slide. Only "
                                                     "supporting topics may be left out."))
        if tier == "core" and _norm(c.name) in deferred:
            out.append(_f("error", "core_deferred", f"Core topic '{c.name}' is listed as shortened or deferred."))
    for d in plan.shortened_or_deferred:
        if not d.reason.strip():
            out.append(_f("warning", "deferred_no_reason", f"Shortened or deferred topic '{d.topic}' has no reason."))
    out += analysis_findings(analysis, settings)
    out += quiz_findings(plan, analysis, settings)
    out += handson_findings(plan, doc, profile)
    out += coverage_findings(plan, analysis)
    out += terminal_run_findings(plan, int(threshold(settings, "max_consecutive_terminal", 2)))
    out += native_diagram_findings(plan)
    out += maths_findings([(s.number, plan_student_texts(s)) for s in plan.slides if s.layout != "section"], registry, max_terms)
    corpus = allowed_name_corpus(doc, profile)
    for s in plan.slides:
        text = "\n".join([*s.slide_text, s.title])
        out += name_findings(text, corpus, s.number)
        out += wording_findings(plan_student_texts(s), s.number, settings, taught=[t.term for t in s.new_terms], doc=doc,
                                kind="plan")
        out += leak_text_findings(text, s.number, "the slide text")
        rp = remember_problem(s.remember or "", int(threshold(settings, "max_remember_words", 15)))
        if rp:
            out.append(_f("warning", "remember_not_one_line", rp, s.number))
    return out


# ------------------------------------------------------------------ wording (sentences, hard words, spelling)

HARD_WORDS = {
    "utilize": "use", "utilise": "use", "leverage": "use", "facilitate": "help", "plethora": "many", "myriad": "many",
    "subsequently": "then", "aforementioned": "earlier", "notwithstanding": "even so", "henceforth": "from now on",
    "paradigm": "way", "ubiquitous": "everywhere", "intricate": "detailed", "nuanced": "detailed", "seamless": "smooth",
    "seamlessly": "smoothly", "cumbersome": "hard to use", "endeavor": "try", "commence": "start", "ascertain": "find out",
    "elucidate": "explain", "necessitate": "need", "approximately": "about", "methodology": "method",
    "predominantly": "mostly", "consequently": "so", "furthermore": "also", "moreover": "also", "thereby": "so",
    "whereby": "where", "hence": "so", "albeit": "although", "prior to": "before", "in order to": "to",
}
HEDGES = ["perhaps", "arguably", "somewhat", "it seems", "sort of", "kind of", "more or less", "to some extent",
          "in some cases it might", "may or may not", "basically", "essentially"]
IDIOMS = ["under the hood", "out of the box", "at the end of the day", "a piece of cake", "hit the ground running",
          "rule of thumb", "ballpark", "deep dive", "low-hanging fruit", "game changer", "dive into", "dive in",
          "tip of the iceberg", "in a nutshell", "on the fly", "off the shelf", "boils down to", "bread and butter",
          "wrap your head around", "heavy lifting", "bird's-eye view", "bird's eye view", "up and running",
          "back to square one", "the big picture", "rock solid", "sanity check", "take a look under", "ring a bell"]
# explicit -ise/-yse verbs that appear in teaching text (stem + ise/ising/ised/ises/isation)
_ISE_VERBS = ["organ", "optim", "recogn", "real", "normal", "initial", "visual", "summar", "minim", "maxim", "custom",
              "synchron", "local", "categor", "priorit", "serial", "final", "general", "emphas", "apolog", "character",
              "standard", "stabil", "digit", "memor", "special", "central", "util", "familiar", "authentic", "mobil",
              "parameter", "random", "capital", "legal", "social", "personal", "popular", "rational", "neutral",
              "trivial", "vocal", "verbal", "theor"]
BRITISH: dict[str, str] = {
    "colour": "color", "colours": "colors", "coloured": "colored", "behaviour": "behavior", "behaviours": "behaviors",
    "centre": "center", "centres": "centers", "centred": "centered", "metre": "meter", "metres": "meters",
    "litre": "liter", "litres": "liters", "grey": "gray", "favour": "favor", "favourite": "favorite", "honour": "honor",
    "neighbour": "neighbor", "neighbours": "neighbors", "labour": "labor", "programme": "program",
    "programmes": "programs", "travelling": "traveling", "travelled": "traveled", "modelling": "modeling",
    "modelled": "modeled", "labelled": "labeled", "labelling": "labeling", "cancelled": "canceled",
    "cancelling": "canceling", "fulfil": "fulfill", "licence": "license", "defence": "defense", "catalogue": "catalog",
    "enrol": "enroll", "manoeuvre": "maneuver", "manoeuvres": "maneuvers", "ageing": "aging", "whilst": "while",
    "learnt": "learned", "sceptical": "skeptical", "tyre": "tire", "tyres": "tires", "aluminium": "aluminum",
    "artefact": "artifact", "artefacts": "artifacts", "mould": "mold", "storey": "story", "sulphur": "sulfur",
    "analyse": "analyze", "analysed": "analyzed", "analyses": "analyzes", "analysing": "analyzing", "gaol": "jail",
    "kerb": "curb", "plough": "plow", "oscillator colour": "oscillator color", "judgement": "judgment",
    "acknowledgement": "acknowledgment", "practise": "practice", "dialogue": "dialog", "offence": "offense",
    "pretence": "pretense", "sizeable": "sizable", "speciality": "specialty", "cosy": "cozy", "draught": "draft",
    "jewellery": "jewelry", "paralyse": "paralyze", "mum": "mom", "maths": "math", "fibre": "fiber", "theatre": "theater",
}
for _stem in _ISE_VERBS:
    for _suf in ("ise", "ises", "ised", "ising", "isation", "isations"):
        BRITISH.setdefault(_stem + _suf, _stem + _suf.replace("is", "iz", 1))


def _sentences(text: str) -> list[str]:
    out = []
    for ln in re.split(r"[\n|]+", text):
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", ln.strip()):
            if sent.strip():
                out.append(sent.strip())
    return out


_COMMANDISH = re.compile(r"^(?:[$#>]\s|ros2\s|source\s|colcon\s|sudo\s|cd\s|export\s|rviz2|gazebo|python3?\s)|:=|\s--\w")


def wording_findings(texts: list[tuple[str, str]], slide: int | None, settings: Settings | None,
                     taught: list[str] | None = None, doc: Document | None = None, kind: str = "slide") -> list[dict]:
    """Sentence length, hard words, idioms, hedging and British spelling in the words a student reads."""
    out: list[dict] = []
    max_words = int(threshold(settings, "max_sentence_words", 20))
    reading = doc.full_text().lower() if doc is not None else ""
    taught_l = " ".join(taught or []).lower()
    long_seen, hard_seen, spell_seen = set(), set(), set()
    for field, raw in texts:
        text = _plain(raw)
        if not text.strip() or _COMMANDISH.search(text.strip()):
            continue
        prose = re.sub(r"`[^`]*`", "x", raw)
        for sent in _sentences(prose):
            if _COMMANDISH.search(sent):
                continue
            n = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", sent))
            if n > max_words and sent not in long_seen:
                long_seen.add(sent)
                out.append(_f("warning", "long_sentence", f"{n}-word sentence in {field} (limit {max_words}): "
                                                          f"'{sent[:70]}...'", slide))
        low = text.lower()
        for w, simple in HARD_WORDS.items():
            if re.search(rf"\b{re.escape(w)}\b", low) and w not in hard_seen:
                hard_seen.add(w)
                out.append(_f("warning", "hard_word", f"Hard word '{w}' in {field}; say '{simple}'.", slide))
        for phrase in IDIOMS + HEDGES:
            if phrase in low and phrase not in hard_seen:
                hard_seen.add(phrase)
                out.append(_f("warning", "idiom_or_hedge", f"'{phrase}' in {field}: idioms and hedging are hard for a "
                                                           "reader with basic English; say it directly.", slide))
        for w in re.findall(r"[A-Za-z']+", low):
            if len(w) >= 14 and w not in reading and w not in taught_l and w not in hard_seen:
                hard_seen.add(w)
                out.append(_f("info", "rare_word", f"Long word '{w}' in {field}; a beginner may not know it.", slide))
            am = BRITISH.get(w)
            if am and w not in spell_seen:
                spell_seen.add(w)
                out.append(_f("error" if kind == "slide" else "warning", "british_spelling",
                              f"British spelling '{w}' in {field}; the course uses "
                                                             f"American English ('{am}').", slide))
    return out


# ------------------------------------------------------------------ leak check

LEAK_SLIDE = [
    (re.compile(r"NOT EXECUTED"), "NOT EXECUTED"),
    (re.compile(r"Supplementary\s*\(|\bSupplementary:"), "Supplementary"),
    (re.compile(r"\bSources?:\s*B\d{4}"), "Sources: B00xx"),
    (re.compile(r"\bINTENTION\b|\bPOINT TO\b|VALIDATION NOTE|Verification status"), "instructor label"),
]
LEAK_NOTES = LEAK_SLIDE + [
    (re.compile(r"\b(?:EXPLAIN|TRANSITION|EXAMPLE|ASK\s*\()"), "instructor label"),
    (re.compile(r"\bInstructions:|\bDebrief:|\bExpected:"), "facilitation label"),
]
INSTRUCTOR_VOICE = re.compile(r"\b(ask the (?:class|students|learners)|tell the (?:class|students)|point to|"
                              r"reveal after|call on|have the students|instructor)\b", re.I)


def leak_text_findings(text: str, slide: int | None, where: str, notes: bool = False) -> list[dict]:
    out = []
    for rx, label in (LEAK_NOTES if notes else LEAK_SLIDE):
        m = rx.search(text)
        if m:
            out.append(_f("error", "instructor_leak",
                          f"Instructor-only text ('{label}') appears in {where}: '{m.group(0)}'. It belongs in the "
                          "instructor guide.", slide))
    if notes:
        m = INSTRUCTOR_VOICE.search(text)
        if m:
            out.append(_f("error", "instructor_direction_in_notes",
                          f"Student notes contain an instructor-style direction ('{m.group(0)}').", slide))
    return out


def _flat_strings(x, skip=("speaker_notes", "narration_notes")) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [t for k, v in x.items() if k not in skip for t in _flat_strings(v, skip)]
    if isinstance(x, list):
        return [t for v in x for t in _flat_strings(v, skip)]
    return []


def leak_findings(spec: dict, contents: dict[int, BaseModel]) -> list[dict]:
    """Deck level (deck slide numbers): on-slide text always; the notes only in student mode (narration notes exist),
    because decks built before the improvement spec legitimately carry the old instructor notes."""
    out = []
    for sl in spec["slides"]:
        pn = sl.get("plan_slide")
        if not pn:
            continue
        text = " | ".join(_flat_strings(sl.get("content") or {}))
        out += leak_text_findings(text, sl["number"], "the on-slide text")
        c = contents.get(pn)
        if c is not None and (getattr(c, "narration_notes", "") or "").strip():
            out += leak_text_findings(sl.get("notes") or "", sl["number"], "the student notes", notes=True)
    return out


# ------------------------------------------------------------------ slide checks on generated content

def student_text_of(content: BaseModel) -> list[tuple[str, str]]:
    out = [("slide", on_slide_text(content))]
    for k in ("remember", "why_it_matters", "think_first", "narration_notes"):
        v = getattr(content, k, None)
        if v:
            out.append((k, v))
    for t in getattr(content, "new_terms", []) or []:
        out.append(("new_terms", f"{t.term}: {t.meaning}"))
    return out


def slide_findings(content: BaseModel, s: PlannedSlide, doc: Document, profile: Profile | None,
                   settings: Settings | None = None, corpus_lower: str | None = None) -> list[dict]:
    """Per-slide beginner checks on the generated content (plan slide numbering)."""
    out: list[dict] = []
    if s.layout in ("section", "quiz"):
        return out
    corpus = corpus_lower if corpus_lower is not None else allowed_name_corpus(doc, profile)
    max_terms = int(threshold(settings, "max_new_terms_per_slide", 2))
    nt = getattr(content, "new_terms", None) or []
    if len(nt) > max_terms:
        out.append(_f("error", "too_many_new_terms", f"{len(nt)} new terms on one slide (maximum {max_terms}).", s.number))
    out += name_findings(on_slide_text(content), corpus, s.number)
    if s.layout not in ("code", "terminal"):
        out += wording_findings(student_text_of(content), s.number, settings, taught=[t.term for t in nt], doc=doc)
    else:   # code and command lines are not prose; only the words around them are checked
        out += wording_findings([x for x in student_text_of(content) if x[0] != "slide"], s.number, settings,
                                taught=[t.term for t in nt], doc=doc)
    if "remember" in type(content).model_fields:
        rem = (getattr(content, "remember", "") or "").strip()
        new_format = bool((getattr(content, "narration_notes", "") or "").strip()
                          or (getattr(content, "why_it_matters", "") or "").strip())
        if not rem:
            if new_format:
                out.append(_f("error", "remember_missing", "The slide has no Remember line.", s.number))
        else:
            rp = remember_problem(rem, int(threshold(settings, "max_remember_words", 15)))
            if rp:
                out.append(_f("error", "remember_not_one_line", rp, s.number))
            if "insight" not in type(content).model_fields:
                out.append(_f("info", "remember_not_shown", f"The '{s.layout}' layout has no callout slot, so the "
                                                            "Remember line is stored but not drawn.", s.number))
    text = on_slide_text(content)
    if s.layout in ("terminal", "verification", "activity", "code"):
        out += setup_findings(text, s.number)
    if s.layout in ("terminal", "verification"):
        out += terminal_findings(content, s.number)
    out += identifier_findings(text, " ".join(t.term for t in nt), s.number)
    return out


def content_ledger_findings(plan: SlidePlan, contents: dict[int, BaseModel]) -> list[dict]:
    """Term ledger on the generated content: what the learner reads versus what the plan teaches, slide by slide."""
    registry = {s.number: s.new_terms for s in plan.slides if s.new_terms}
    items = []
    for s in plan.slides:
        c = contents.get(s.number)
        if c is None or s.layout == "section":
            continue
        texts = [("title", s.title), ("slide", on_slide_text(c))]
        rem = getattr(c, "remember", "")
        if rem:
            texts.append(("remember", rem))
        items.append((s.number, texts))
    return ledger_findings(items, registry, source="content")


# ------------------------------------------------------------------ Section 17 rules (u1b fix round)

SETUP_MARKS = [(re.compile(r"\bUbuntu\s*\d"), "Ubuntu version"), (re.compile(r"\bLTS\b"), "LTS"),
               (re.compile(r"\bcolcon\b", re.I), "colcon"), (re.compile(r"Gazebo Classic\s*\d"), "Gazebo version"),
               (re.compile(r"\binstall folder\b|\bworkspace path\b|\bworkspace is built\b", re.I), "workspace setup"),
               (re.compile(r"\bROS 2 Humble \(Desktop\)", re.I), "ROS install type")]
INTERNAL_LABELS = re.compile(r"\bIllustrative\b|\bTyped (?:topic )?list\b|NOT A REAL RESULT|VERIFY LOCALLY|"
                             r"\bDocumented expectations?\b|\bExpected: verify", re.I)
MATH_TERMS = {"radian": r"\bradians?\b", "cos": r"\bcos\b|\bcosine\b", "sin": r"\bsin\b|\bsine\b",
              "counterclockwise": r"\bcounter-?clockwise\b|\bclockwise\b", "axes aligned": r"\baxes aligned\b|\baxis-aligned\b"}
FORMULA = re.compile(r"\d\s*[×x*/]\s*(?:sin|cos|\d)|\b(?:sin|cos)\s*\(|≈|\b\w+\s*=\s*[\w.(]+\s*[×+\-*/]\s*[\w.(]")
SNAKE = re.compile(r"(?<![\w/.\-])([a-z]{2,}(?:_[a-z0-9]+)+)(?![\w/.\-])")
DRAWING_WORDS = re.compile(r"\b(drawing|diagram|figure|illustration|schematic)\b", re.I)
DRAWING_LAYOUTS = {"scenario", "concept", "explanation", "activity", "predict"}
_FLAG = re.compile(r"(?<![\w-])(--[a-z][\w-]*|-[a-zA-Z])(?=[\s=]|$)")


def remember_problem(rem: str, limit: int) -> str | None:
    """Spec 17.6: exactly one sentence, at most `limit` words. Returns the problem or None."""
    rem = (rem or "").strip()
    if not rem:
        return None
    n = len(re.findall(r"\w+", rem))
    sents = _sentences(rem)
    if "\n" in rem or len(sents) > 1:
        return f"The Remember line must be exactly ONE sentence; it has {len(sents)} sentences ({n} words)."
    if n > limit:
        return f"The Remember line must be at most {limit} words; it has {n}."
    return None


def maths_findings(slides: list[tuple[int, list[tuple[str, str]]]], registry: dict[int, list], max_terms: int) -> list[dict]:
    """Spec 17.3/17.4: maths words count as terms; a slide with a formula and several terms is split."""
    out: list[dict] = []
    taught: set[str] = set()
    taught_text = ""
    for num, texts in sorted(slides, key=lambda x: x[0]):
        mine = registry.get(num, [])
        taught_text += " " + " ".join(f"{t.term} {t.meaning}" for t in mine).lower()
        body = "\n".join(t for f, t in texts)
        implicit = []
        for name, rx in MATH_TERMS.items():
            if re.search(rx, body, re.I) and not re.search(rx, taught_text, re.I) and name not in taught:
                implicit.append(name)
        if implicit:
            out.append(_f("error", "maths_term_untaught",
                          f"Maths word(s) {', '.join(implicit)} used without a one-line meaning. They count as new terms: "
                          "add them to the new terms, or say it in plain words (for example 'turn left' for "
                          "'counterclockwise').", num))
        taught.update(n for n in MATH_TERMS if re.search(MATH_TERMS[n], taught_text, re.I))
        total = len(mine) + len(implicit)
        flines = [ln for f, t in texts for ln in t.splitlines() if FORMULA.search(ln)]
        if flines and total >= 2:
            out.append(_f("error", "maths_slide_not_split",
                          f"A slide with a formula and {total} new terms (maths words included). Split it: one new "
                          "idea or one calculation step per slide.", num))
        elif len(flines) > 1:
            out.append(_f("warning", "maths_two_steps", "More than one calculation on one slide; one step per slide is easier.", num))
    return out


def setup_findings(text: str, slide: int | None) -> list[dict]:
    hits = [label for rx, label in SETUP_MARKS if rx.search(text)]
    if len(hits) >= 2:
        return [_f("error", "setup_on_student_slide",
                   f"Setup list on a student slide ({', '.join(hits)}). The IDE is ready; put preflight lists in the "
                   "instructor guide. Show at most one plain line.", slide)]
    return []


def terminal_findings(content: BaseModel, slide: int | None) -> list[dict]:
    """Spec 17.2 for terminal and verification slides."""
    out: list[dict] = []
    lines = getattr(content, "lines", None) or []
    notes = " ".join(list(getattr(content, "notes", None) or []) + list(getattr(content, "expectations", None) or []))
    for ln in lines:
        if getattr(ln, "kind", "") != "command":
            continue
        flags = [m for m in _FLAG.findall(ln.text) if m not in ("-h", "--help")]
        miss = [f for f in dict.fromkeys(flags) if f not in notes]
        if miss:
            out.append(_f("error", "option_unexplained",
                          f"Command `{ln.text.strip()[:60]}` has option(s) {', '.join(miss)} with no explanation. Add one "
                          "short line per option, for example '`--once`: print one message, then stop'.", slide))
    text = on_slide_text(content)
    m = INTERNAL_LABELS.search(text)
    if m:
        out.append(_f("error", "internal_label", f"Internal label '{m.group(0)}' on a student slide. Use 'Example output "
                                                 "(your result may differ)' or 'What you should see'.", slide))
    return out


def identifier_findings(text: str, taught_text: str, slide: int | None) -> list[dict]:
    """Spec 17.3: a node or plugin name is a term. Flag snake_case names in running text that were never introduced."""
    prose = "\n".join(ln for ln in text.splitlines() if not _COMMANDISH.search(ln.strip()))
    names = [n for n in dict.fromkeys(SNAKE.findall(re.sub(r"`", "", prose))) if n not in taught_text.lower()]
    if names:
        return [_f("warning", "name_not_introduced",
                   f"Name(s) {', '.join(names[:4])} appear without an introduction. A name is a term: introduce it on "
                   "first use, or leave it out unless the student will use it.", slide)]
    return []


def terminal_run_findings(plan: SlidePlan, limit: int = 2) -> list[dict]:
    out, run = [], 0
    for s in plan.slides:
        run = run + 1 if s.layout == "terminal" else 0
        if run == limit + 1:
            out.append(_f("error", "terminal_run", f"{run} terminal slides in a row (maximum {limit}). Put a short predict "
                                                   "or check question between them.", s.number))
    return out


def native_diagram_findings(plan: SlidePlan) -> list[dict]:
    """A native diagram is drawn only on the `diagram` layout (spec 17.7, root cause of u1b slide 15)."""
    out = []
    for s in plan.slides:
        if s.visual.kind == "native_diagram" and s.layout in DRAWING_LAYOUTS:
            out.append(_f("warning", "native_diagram_no_slot",
                          f"The plan asks for a native diagram on a '{s.layout}' slide, but only the 'diagram' layout draws "
                          "one. Use the diagram layout, or plan an illustration, or do not name a drawing on the slide.",
                          s.number))
    return out


# findings of these codes are sent back to the content writer by the QA fix loop (with the message as feedback)
FIXABLE_BEGINNER = {"british_spelling", "remember_not_one_line", "setup_on_student_slide", "option_unexplained",
                    "internal_label", "maths_term_untaught", "maths_slide_not_split", "too_many_new_terms",
                    "instructor_direction_in_notes", "term_before_taught", "remember_missing"}
