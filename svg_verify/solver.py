"""Bounded native repairs. All proposals are frozen before the first trial."""
from __future__ import annotations

from . import appearance, charts, curves, geometry, guard, layout, matching, moves, multiline, paints
from .model import SVGError, sha
from .reference import rgb, heatmap
from . import recheck
from .render import render
from .targets import prepare


def _advanced(doc, ref, base, targets, advisory):
    paths = curves.propose(doc.data,ref,base,targets)
    offset = sum(1 for _ in doc.root.iter()) + 1000
    for i, q in enumerate(paths):
        q.update(index=offset+i, id=f"sv-contour-{sha(doc.data)[:12]}-{i}")
        q["curve"] = "cubic" if "C" in q["value"]["d"] else "oblique"
    blocks = multiline.propose(doc.data,ref,base,targets,advisory=advisory)
    matches = matching.propose(doc.data,ref,base,targets,advisory=advisory)
    return paths + blocks + matches


def additions(doc, ref, base, targets, *, advisory=False):
    """Keep the original node order. Appended path IDs cannot alias source IDs."""
    lines = geometry.propose(doc.data, ref, base, targets)
    offset = sum(1 for _ in doc.root.iter())
    prefix = sha(doc.data)[:12]
    for i, q in enumerate(lines):
        q.update(index=offset+i, id=f"sv-rule-{prefix}-{i}")
    labels = layout.propose(doc.data, ref, base, targets, advisory=advisory)
    if advisory:
        return sorted(_advanced(doc, ref, base, targets, True)+lines+labels,
                      key=lambda q:-q["score"])
    return lines + labels


def _numbered(edits, offset):
    result = []
    for e in edits:
        if e["attr"] == "insert":
            e = dict(e, index=offset)
            offset += 1
        result.append(e)
    return result


def _proof(doc, changes, initial, ref, staged, candidate, mask, result, reports, contract):
    """Compare semantics again on rediscovered output and guard against loss of ink."""
    layout.verify_visible(candidate, changes, staged)
    multiline.verify_visible(candidate, changes, staged)
    proof = {}
    chart = result["chart"]
    if chart["detected"] or contract is not None:
        _, found = prepare(candidate, cross=True)
        if found["status"] != "ready":
            raise SVGError("Cannot remeasure chart objects after repair.")
        after = charts.analyze(candidate, found["targets"], contract, frames=staged)
        errors = charts.regressions(chart, after)
        if errors:
            reasons = after.get("visibility", {}).get("reasons", [])
            detail = ". " + reasons[0] if reasons else ""
            raise SVGError("Chart consistency check failed. " + " ".join(errors[:3]) + detail)
        proof["chart_after"] = after
    proof.update(guard.verify(doc.data, candidate, changes, initial, staged, ref, reports))
    proof["followup"] = recheck.verify_followup(candidate, changes, staged, mask)
    return proof


def _paint_step(proposal, nodes):
    """Bound a rejected solid-color estimate nearer to its original paint."""
    if proposal["attr"] not in ("fill", "stroke"):
        return None
    node = nodes[proposal["index"]]
    old = paints._color(paints._paint(node, proposal["attr"])[0])
    if old is None:
        return None
    new = bytes.fromhex(proposal["value"][1:])
    distance = max(abs(b-a) for a,b in zip(old, new))
    if distance <= 8:
        return None
    # Preserve hue direction. A single conservative retry must pass all the
    # same exact, near-match, locality and whole-page tests as a full change.
    step = tuple(round(a + (b-a)*8/distance) for a,b in zip(old, new))
    return dict(proposal, value="#%02x%02x%02x" % step,
                score=proposal["score"] * 8/distance,
                reason="A smaller paint adjustment fits the local reference.")


def solve(doc, ref, initial, targets, result, area, protected, limit, frames, contract):
    base = rgb(initial["inkscape"])
    nodes = list(doc.root.iter())
    chart = result["chart"]
    locked = set(chart["protected"])
    originals = paints.propose(doc.data, ref, base, targets, limit=96)
    motions = moves.propose(doc.data, ref, base, targets, limit=96)
    motions = matching.annotate(doc.data,ref,base,targets,motions)
    originals += [q for q in motions if q["index"] not in locked
                  and q.get("match",{}).get("ordered",True)
                  and not q.get("match",{}).get("ambiguous")]
    extra = additions(doc, ref, base, targets)
    extra = [q for q in extra if q["index"] not in locked]
    result["proposed"] = len(originals) + len(extra)
    result["proposals_by_type"] = dict(
        order_moves_held=sum(not q.get("match",{}).get("ordered",True) for q in motions),
        data_moves_held=sum(q["index"] in locked for q in motions),
        geometry=sum(q["attr"]=="insert" for q in extra),
        layout=sum(q["attr"]=="transform" for q in extra))
    ambiguous = sum(bool(q.get("match",{}).get("ambiguous")) for q in motions)
    if ambiguous:
        result["proposals_by_type"]["ambiguous_moves_held"] = ambiguous
    result["attempts"] = []
    # Validate all text references even if no automatic patch is possible.
    guard.text_boxes(doc, targets)

    held_paints = set()

    def choose(pool):
        batch = guard.select(doc, targets, pool, area, protected, limit)
        linked = charts.filter_paints(chart, batch)
        held_paints.update(e["index"] for e in batch if e not in linked)
        return linked

    def measure(batch):
        edits = _numbered(batch, len(nodes))
        moved = multiline.unlocked(doc, edits)
        mask = guard.mask_for(doc.size, guard.text_boxes(doc, targets, moved))
        candidate = guard.patch(doc.data, edits)
        kept = set(range(len(edits)))
        staged, reports = {}, {}
        for engine, before in initial.items():
            frame = staged[engine] = render(candidate, *doc.size, engine)
            stats, details = guard.inspect(ref, before, frame, edits, mask)
            reports[engine] = {**result["engines"][engine], **stats}
            if stats["outside"]:
                raise SVGError(f"{engine}: changes escaped the proposed regions. No file released.")
            kept.intersection_update(i for i,x in enumerate(details) if x["passed"])
            for e, detail in zip(edits, details):
                e.setdefault("evidence", {})[engine] = detail
        result["attempts"].append(dict(tested=len(edits), passed=len(kept)))
        return kept, edits, mask, candidate, staged, reports

    def expand(anchor):
        # Keep v0.4's successful boxes fixed. Every new trial starts from
        # the original document, never an accumulated copy of a prior trial.
        suggestions = _advanced(doc,ref,base,targets,False)
        suggestions = [q for q in suggestions if q["index"] not in locked]
        if len(anchor)>=limit:
            return None
        proposals = appearance.propose(doc,ref,base,targets,anchor,area,protected)
        moving = {q["index"] for q in suggestions if "match" in q}
        proposals = [q for q in proposals if q["appearance"]["owner"] not in moving
                     and (q["attr"]!="stop-color" or q["appearance"]["owner"] not in locked)]
        suggestions.extend(proposals)
        result["proposed"] += len(suggestions)
        result["proposals_by_type"].update(
            contours=sum("curve" in q for q in suggestions),
            multiline=sum("layout" in q for q in suggestions),
            matched=sum("match" in q for q in suggestions),
            appearance=len(proposals))
        # Matching multiline placements sometimes agree with a local
        # estimate. Record the independent line evidence in that case.
        rows = {(q["index"],q["value"]):q["layout"] for q in suggestions if "layout" in q}
        for e in anchor:
            if e["kind"]=="text" and (e["index"],e["value"]) in rows:
                e["layout"] = rows[e["index"],e["value"]]
        if not suggestions:
            return None
        base_edits = [dict(e,score=1e30) for e in anchor]
        for _ in range(4):
            batch = choose(base_edits+suggestions)
            if len(batch)<=len(anchor):
                break
            kept, changes, mask, candidate, staged, reports = measure(batch)
            if not set(range(len(anchor))) <= kept:
                raise SVGError("New proposals interfere with earlier repairs.")
            if len(kept)==len(changes):
                proof = _proof(doc,changes,initial,ref,staged,candidate,mask,result,reports,contract)
                return candidate, proof, reports, changes, staged
            rejected = {(e["index"],e["attr"]) for i,e in enumerate(batch) if i not in kept}
            suggestions = [q for q in suggestions if (q["index"],q["attr"]) not in rejected]
        return None

    def attempt(extended):
        pool = list(originals)
        smaller = []
        # First preserve the evidence from previously supported edits. Add
        # disjoint repairs only into spare space, then render the joint result.
        batch = choose(pool)
        for cycle in range(4):
            if not batch:
                break
            kept, edits, mask, candidate, staged, reports = measure(batch)
            if len(kept) == len(batch):
                break
            if cycle == 3:
                raise SVGError("Some patches still interact after isolating the changes.")
            bad = {q["index"] for i,q in enumerate(batch) if i not in kept}
            if extended:
                for q in pool:
                    if q["index"] in bad and (step := _paint_step(q, nodes)):
                        smaller.append(step)
            pool = [q for q in pool if q["index"] not in bad]
            if cycle < 2:
                batch = choose(pool)
            else:
                batch = charts.filter_paints(chart, [q for i,q in enumerate(batch) if i in kept])
        anchor = list(batch)
        if extended:
            # Stable priority for every already-accepted object. No change of
            # target, box, or threshold based on the repaired rendering.
            anchors = [dict(q, score=1e30) for q in anchor]
            richer = choose(anchors + extra + smaller)
            if len(richer) > len(anchor):
                batch = richer
                for _ in range(3):
                    kept, edits, mask, candidate, staged, reports = measure(batch)
                    if len(kept) == len(batch):
                        break
                    if any(i not in kept for i in range(len(anchor))):
                        raise SVGError("Additional repairs affected a previous object.")
                    batch = charts.filter_paints(chart, [q for i,q in enumerate(batch) if i in kept])
                    if not batch:
                        return None
                else:
                    raise SVGError("Could not isolate a stable set of additional repairs.")
        if extended:
            try:
                refined = expand(batch)
                if refined is not None:
                    return refined
            except SVGError as exc:
                result["expansion_held"] = str(exc)
        if not batch:
            return None
        proof = _proof(doc, edits, initial, ref, staged, candidate, mask, result, reports, contract)
        return candidate, proof, reports, edits, staged

    try:
        solved = attempt(True)
    except SVGError as exc:
        if not originals or not result["attempts"] or not (
                extra or any(t["passed"] < t["tested"] for t in result["attempts"])):
            raise
        result["fallback_reason"] = str(exc)
        solved = attempt(False)
    if held_paints:
        result["proposals_by_type"]["legend_paints_held"] = len(held_paints)
    if solved is None:
        if held_paints:
            result["reasons"].append("Held a color change to preserve the link between a legend and its series.")
        result.update(status="needs_review", outcome="withheld")
        result["reasons"].append("No safe gain confirmed. Inspect the difference map and protected regions.")
        return None
    candidate, proof, evidence, edits, staged = solved
    threshold = result.get("max_mae")
    if threshold is not None and any(v["after"]["mae"] > threshold for v in evidence.values()):
        result["proposed_mae"] = {k:v["after"]["mae"] for k,v in evidence.items()}
        raise SVGError("The candidate exceeds the requested maximum RGB MAE. Hold delivery.")
    result.update(proof, engines=evidence, edits=edits, outcome="improved",
                  candidate_sha256=sha(candidate), deliverable=True)
    if frames is not None:
        frames["after"] = rgb(staged["inkscape"])
        frames["residual"] = heatmap(ref, frames["after"])
    return candidate
