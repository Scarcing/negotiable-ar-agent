"""Reference-backed tangram sessions. No user camera/audio content is saved."""
import base64
import json
from pathlib import Path
import re
import threading
import time
from functools import lru_cache

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "tangram_catalog.json").read_text(encoding="utf-8"))
TARGETS = {target["id"]: target for target in CATALOG["targets"]}
SESSIONS = {}
LOCK = threading.RLock()


def is_tangram(data):
    task = data.get("task", {})
    return task.get("kind") == "tangram" or "tangram" in str(task.get("name", "")).lower()


def session(data):
    identifier = data.get("sessionId", "legacy")
    if not isinstance(identifier, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", identifier):
        raise ValueError("Invalid session ID")
    with LOCK:
        now = time.monotonic()
        for key in list(SESSIONS):
            if now - SESSIONS[key]["touched"] > 600: del SESSIONS[key]
        if identifier not in SESSIONS:
            if len(SESSIONS) >= 8:
                del SESSIONS[min(SESSIONS, key=lambda key: SESSIONS[key]["touched"])]
            SESSIONS[identifier] = {"targetId": "", "history": [], "image": None, "imageAt": 0, "touched": now, "vision": {}, "stepIndex": 0}
        state = SESSIONS[identifier]
        state["touched"] = now
        if "targetId" in data:
            target = data["targetId"]
            if target and target not in TARGETS: raise ValueError("Unknown tangram target")
            if target != state["targetId"]:
                state["targetId"] = target; state["history"] = []; state["stepIndex"] = 0
        return state


def public_targets():
    return [{"id": item["id"], "name": item["name"]} for item in TARGETS.values()]


def reference_bytes(identifier):
    if identifier not in TARGETS: raise ValueError("Unknown tangram target")
    return (ROOT / "references" / TARGETS[identifier]["image"]).read_bytes()


def target_context(state):
    target = TARGETS.get(state["targetId"])
    if not target: return {"selected": False, "instruction": "Ask which target the user wants to build; never pick one implicitly."}, None
    context = {"selected": True, "id": target["id"], "name": target["name"], "guidance": target["guidance"],
               "rules": "Use all seven pieces: two large triangles, one medium triangle, two small triangles, one square, one parallelogram. No overlap. Rotate pieces; the parallelogram may need flipping. Match shapes/sizes, not a fixed color scheme."}
    if "layout" in target: context["layout"] = target["layout"]
    plan = reference_plan(target["id"])
    if plan and state["stepIndex"] < len(plan): context["currentPlacement"] = plan[state["stepIndex"]]
    return context, base64.b64encode(reference_bytes(target["id"])).decode()


@lru_cache(maxsize=40)
def reference_plan(identifier):
    """Extract placement regions from the reference, never from guessed user poses."""
    import cv2
    import numpy as np
    from image_processing import isolate_pieces
    target = TARGETS[identifier]
    if target.get("layout"):
        pieces = [{"piece": item["piece"], "vertices": item["vertices"]} for item in target["layout"]]
    else:
        raw = reference_bytes(identifier)
        _, metadata = isolate_pieces(base64.b64encode(raw).decode())
        candidates = metadata["candidates"]
        if len(candidates) != 7: return []  # Use image-backed VLM coaching for ambiguous references.
        decoded = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        height, width = decoded.shape[:2]
        polygons = []
        for candidate in candidates:
            points = np.array([[x * width, y * height] for x, y in candidate["vertices"]], dtype=np.float32)
            hull = cv2.convexHull(points)
            polygon = cv2.approxPolyDP(hull, cv2.arcLength(hull, True) * 0.06, True).reshape(-1, 2)
            polygons.append(polygon.tolist())
        labels = ["large triangle 1", "large triangle 2", "", "", "", "small triangle 1", "small triangle 2"]
        middle = [2, 3, 4]
        medium = min(middle, key=lambda index: abs(len(polygons[index]) - 3))
        labels[medium] = "medium triangle"
        quads = [index for index in middle if index != medium]
        def square_score(index):
            p = np.array(polygons[index]); edges = np.roll(p, -1, axis=0) - p
            lengths = np.linalg.norm(edges, axis=1)
            return float(np.std(lengths) / max(1, np.mean(lengths))) + abs(len(p) - 4)
        square = min(quads, key=square_score); labels[square] = "square"
        labels[next(index for index in quads if index != square)] = "parallelogram"
        pieces = [{"piece": label, "vertices": polygon} for label, polygon in zip(labels, polygons)]
    all_points = [point for piece in pieces for point in piece["vertices"]]
    xmin, xmax = min(x for x, y in all_points), max(x for x, y in all_points)
    ymin, ymax = min(y for x, y in all_points), max(y for x, y in all_points)
    plan = []
    for piece in pieces:
        points = piece["vertices"]
        cx = (sum(x for x, y in points) / len(points) - xmin) / max(0.001, xmax - xmin)
        cy = (sum(y for x, y in points) / len(points) - ymin) / max(0.001, ymax - ymin)
        horizontal = "left" if cx < .4 else "right" if cx > .6 else "middle"
        vertical = "upper" if cy < .35 else "lower" if cy > .65 else "middle"
        region = (vertical + " " + horizontal) if not (vertical == horizontal == "middle") else "middle"
        kind = piece["piece"]
        noun = "a large triangle" if kind.startswith("large") else "a small triangle" if kind.startswith("small") else "the " + kind
        instruction = f"Put {noun} at the {region} of the outline."
        if "triangle" in kind:
            pair = max(((a, b) for a in points for b in points), key=lambda pair: (pair[1][0] - pair[0][0]) ** 2 + (pair[1][1] - pair[0][1]) ** 2)
            a, b = sorted(pair, key=lambda point: point[0])
            dx, dy = b[0] - a[0], b[1] - a[1]
            if abs(dy) < abs(dx) * .2: edge = "horizontal"
            elif abs(dx) < abs(dy) * .2: edge = "vertical"
            else: edge = "sloping up to the right" if dy < 0 else "sloping down to the right"
            instruction += " Keep its longest edge " + edge + "."
        else: instruction += " Turn it to match the reference."
        plan.append({"piece": kind, "instruction": instruction})
    return plan


def step_hint(state):
    if not state["targetId"]: return None
    plan = reference_plan(state["targetId"])
    if len(plan) != 7: return None
    index = state["stepIndex"]
    if index >= 7: return "Check the outline against the reference. Verify all seven pieces are used, with no gaps or overlap. Does your tangram match?"
    return f"Step {index + 1} of 7. " + plan[index]["instruction"] + " Say 'done' when placed."


def coached_command(state, text, newly_selected=False):
    command = " ".join(re.sub(r"[^a-z ]", " ", text.lower()).split())
    if not state["targetId"] or len(reference_plan(state["targetId"])) != 7: return None
    if command in ("done", "i placed it", "placed it", "next", "next step", "ready for the next piece"):
        state["stepIndex"] = min(7, state["stepIndex"] + 1)
    elif command in ("go back", "previous step", "back one step"):
        state["stepIndex"] = max(0, state["stepIndex"] - 1)
    elif not newly_selected and command not in ("help", "help please", "help me", "i need help", "can you help me", "give me a hint", "hint", "repeat", "say again", "what should i do next", "what do i do next"):
        return None
    return step_hint(state)


def select_from_speech(text):
    lowered = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    lowered = " ".join(lowered.split())
    choosing = bool(re.search(r"\b(make|build|choose|select|try|create|want|making|building)\b", lowered))
    matches = []
    for target in TARGETS.values():
        for alias in target["aliases"]:
            for match in re.finditer(r"\b" + re.escape(alias) + r"\b", lowered):
                matches.append((match.start(), match.end(), target["id"]))
    matches = [item for item in matches if not any(other[0] <= item[0] and other[1] >= item[1] and other[1] - other[0] > item[1] - item[0] for other in matches)]
    identifiers = {item[2] for item in matches}
    if len(identifiers) == 1 and (choosing or len(lowered.split()) <= 4): return identifiers.pop()
    return None


def policy_signal(text):
    text = " ".join(re.sub(r"[^a-z ]", " ", text.lower()).split())
    commands = {
        "quiet": "Quiet", "be quiet": "Quiet", "stop talking": "Quiet", "leave me alone": "Quiet",
        "resume": "Resume", "resume help": "Resume", "help more often": "MoreHelp", "more help": "MoreHelp",
        "less help": "LessHelp", "help less often": "LessHelp", "yes": "Accept", "yes please": "Accept", "yes a hint": "Accept",
        "no": "Decline", "no thanks": "Decline", "not now": "Later", "later": "Later",
    }
    return commands.get(text, "")


def remember_frame(state, encoded, vision):
    with LOCK:
        state.update(image=encoded, imageAt=time.monotonic(), vision=vision, touched=time.monotonic())


def history(state):
    with LOCK: return list(state["history"][-6:])


def remember_turn(state, user, assistant):
    with LOCK:
        state["history"] += [{"role": "user", "content": user[:500]}, {"role": "assistant", "content": assistant[:300]}]
        state["history"] = state["history"][-6:]
