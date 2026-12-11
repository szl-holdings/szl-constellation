"""SZL Constellation v4.8 - the C2 plane.

/c2 serves the holographic C-UAS operating picture (killinchu radar-amber
identity). /api/c2/scenario generates receipted, hash-chained SYNTHETIC track
events (deterministic by seed; generator proven 24/24 against the estate
verifier convention). /api/c2/verify recomputes posted chains server-side.
Public synthetic - no public effector. Lambda advisory. Doctrine v11.
"""

# SZL Holo Space v2
from szl_holo_space_v2 import SZL_HOLO_CSS, SZL_HOLO_HEAD

# SZL Holographic Space Fabric v2
from szl_hologram_assets import A11OY_HOLO_CSS, A11OY_HOLO_HEAD, merge_hologram_css, merge_hologram_head
import ast, hashlib, json, math, os, random, time, urllib.request
from collections import deque
from pathlib import Path
from typing import Any

from crosscheck import crosscheck_chains
from atlas_public import cached_public_atlas
from atlas_runtime import (RuntimeObservationError, failed_public_observation,
                           observe_public_space_runtime)
from presentation import ASSETS as PRESENTATION_ASSETS, read_asset
from pydantic import BaseModel, ConfigDict, Field, ValidationError

GENESIS = "0" * 64
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = {}
CACHE_TTL = 300
SENTRA = "https://szlholdings-sentra.hf.space"
ASSURANCE_VERIFIER = "https://szlholdings-a11oy.hf.space/api/a11oy/v1/verify/receipt"
ASSURANCE_UI = "https://szlholdings-a11oy.hf.space/verify"
# The same source runs on the public Space and on the private staging Space.
# Hugging Face sets SPACE_ID in the runtime; only these two ids are honoured,
# anything else (including local runs) reports as the public Space.
KNOWN_SPACE_HOSTS = {
    "SZLHOLDINGS/szl-constellation": "szlholdings-szl-constellation.hf.space",
    "SZLHOLDINGS/szl-constellation-staging": "szlholdings-szl-constellation-staging.hf.space",
}
DEFAULT_SPACE_ID = "SZLHOLDINGS/szl-constellation"


def _resolve_space_id(declared=None):
    value = os.environ.get("SPACE_ID", "") if declared is None else declared
    value = str(value or "").strip()
    return value if value in KNOWN_SPACE_HOSTS else DEFAULT_SPACE_ID


SPACE_ID = _resolve_space_id()
SPACE_HOST = KNOWN_SPACE_HOSTS[SPACE_ID]
MAX_PROXY_RESPONSE_BYTES = 1_000_000
MAX_CROSSCHECK_REQUEST_BYTES = 1_000_000
MAX_SOURCE_BINDING_BYTES = 256_000
MAX_SOURCE_BINDING_FILES = 128
SOURCE_BINDING_NAME = "szl-source-binding.json"
SOURCE_REPOSITORY = "szl-holdings/szl-constellation"


class CrosscheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a: list[dict[str, Any]]
    b: list[dict[str, Any]]
    rel_tol: float = Field(default=0.01, ge=0.0, le=1.0, allow_inf_nan=False)


def _reject_non_finite_json(value):
    raise ValueError(f"non-finite JSON number is forbidden: {value}")


def _strict_json_loads(value):
    return json.loads(value, parse_constant=_reject_non_finite_json)


def _load(name):
    with open(os.path.join(HERE, name), "r", encoding="utf-8") as f:
        return json.load(f, parse_constant=_reject_non_finite_json)

MANIFEST = _load("estates.json")
VERTICALS = _load("verticals.json")
VERT_BY_ID = {v["id"]: v for v in VERTICALS["verticals"]}
FAMILIES = {f["id"]: f for f in VERTICALS.get("family_flagships", [])}

def _receipt(payload):
    body = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
        allow_nan=False,
    )
    return {"sha256": hashlib.sha256(body.encode()).hexdigest(),
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "signature": "UNSIGNED_HONEST - hash commits to the payload; verify by recomputing"}

def _fetch_json(url, timeout=8, payload=None, *, expected_type=dict):
    data = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "szl-constellation/4.8", "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        content_type = r.headers.get("Content-Type", "").lower()
        if "json" not in content_type:
            raise ValueError("upstream did not return JSON")
        raw = r.read(MAX_PROXY_RESPONSE_BYTES + 1)
        if len(raw) > MAX_PROXY_RESPONSE_BYTES:
            raise ValueError("upstream JSON exceeds response bound")
        decoded = _strict_json_loads(raw.decode("utf-8"))
        if not isinstance(decoded, expected_type):
            shape = "array" if expected_type is list else "object"
            raise ValueError(f"upstream JSON {shape} required")
        return decoded


def _fetch_hub_listing(url, timeout=8):
    rows = _fetch_json(url, timeout=timeout, expected_type=list)
    if any(
        not isinstance(row, dict)
        or not isinstance(row.get("id"), str)
        or not row["id"].strip()
        for row in rows
    ):
        raise ValueError("upstream Hub listing requires objects with non-empty string ids")
    return rows


def _bounded_response_bytes(response, *, limit, require_json=False):
    content_type = response.headers.get("Content-Type", "").lower()
    if require_json and "json" not in content_type:
        raise ValueError("upstream did not return JSON")
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("upstream response exceeds bound")
    return raw


def _provider_runtime():
    req = urllib.request.Request(
        f"https://huggingface.co/api/spaces/{SPACE_ID}",
        headers={"User-Agent": "szl-constellation-source-binding/1.0", "Accept": "application/json", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(req, timeout=8) as response:
        payload = _strict_json_loads(_bounded_response_bytes(
            response, limit=MAX_PROXY_RESPONSE_BYTES, require_json=True
        ).decode("utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("runtime"), dict):
        raise ValueError("provider runtime object unavailable")
    runtime = payload["runtime"]
    revision = str(runtime.get("sha") or "").lower()
    if len(revision) != 40 or any(ch not in "0123456789abcdef" for ch in revision):
        raise ValueError("provider runtime revision unavailable")
    domains = runtime.get("domains")
    domain_ready = isinstance(domains, list) and any(
        isinstance(item, dict)
        and item.get("domain") == SPACE_HOST
        and item.get("stage") == "READY"
        for item in domains
    )
    replicas = runtime.get("replicas")
    current_replicas = replicas.get("current") if isinstance(replicas, dict) else None
    if runtime.get("stage") != "RUNNING" or current_replicas != 1 or not domain_ready:
        raise ValueError("provider runtime is not one ready replica")
    return {
        "revision": revision,
        "stage": runtime["stage"],
        "replicas": current_replicas,
        "domain_stage": "READY",
    }


def _remote_app_sha256(revision):
    url = f"https://huggingface.co/spaces/{SPACE_ID}/resolve/{revision}/app.py"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "szl-constellation-source-binding/1.0", "Accept": "text/plain"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        raw = _bounded_response_bytes(
            response, limit=MAX_PROXY_RESPONSE_BYTES, require_json=False
        )
    return hashlib.sha256(raw).hexdigest(), url


def _local_app_sha256():
    with open(os.path.join(HERE, "app.py"), "rb") as app_file:
        return hashlib.sha256(app_file.read()).hexdigest()


def source_binding():
    app_sha256 = _local_app_sha256()
    try:
        runtime = _provider_runtime()
        revision = runtime["revision"]
        remote_sha256, immutable_source = _remote_app_sha256(revision)
        if remote_sha256 != app_sha256:
            raise ValueError("running app bytes do not match provider runtime revision")
        return {
            "state": "MEASURED",
            "space_id": SPACE_ID,
            "source_revision": revision,
            "app_sha256": app_sha256,
            "remote_app_sha256": remote_sha256,
            "app_bytes_match": True,
            "provider_stage": runtime["stage"],
            "provider_replicas": runtime["replicas"],
            "domain_stage": runtime["domain_stage"],
            "immutable_source": immutable_source,
        }
    except Exception as exc:
        return {
            "state": "UNAVAILABLE",
            "space_id": SPACE_ID,
            "source_revision": "UNAVAILABLE",
            "app_sha256": app_sha256,
            "remote_app_sha256": None,
            "app_bytes_match": False,
            "immutable_source": None,
            "detail": type(exc).__name__,
        }


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate source-binding JSON key")
        result[key] = value
    return result


def _hex_digest(value, length):
    return (
        isinstance(value, str)
        and len(value) == length
        and all(character in "0123456789abcdef" for character in value)
    )


def _verified_publisher_manifest(root, space_id):
    """Check the publisher declaration against packaged bytes, without GitHub I/O."""
    root = Path(root).resolve()
    manifest_path = root / SOURCE_BINDING_NAME
    if manifest_path.is_symlink() or not manifest_path.resolve().is_relative_to(root):
        raise ValueError("source-binding manifest is outside the Space")
    with manifest_path.open("rb") as source_file:
        raw = source_file.read(MAX_SOURCE_BINDING_BYTES + 1)
    if len(raw) > MAX_SOURCE_BINDING_BYTES:
        raise ValueError("source-binding manifest exceeds byte bound")
    manifest = json.loads(
        raw.decode("utf-8"),
        parse_constant=_reject_non_finite_json,
        object_pairs_hook=_unique_json_object,
    )
    if not isinstance(manifest, dict):
        raise ValueError("source-binding manifest must be an object")
    if manifest.get("schema") != "szl.github-to-huggingface-source/v1":
        raise ValueError("source-binding schema mismatch")
    if manifest.get("state") != "SOURCE_BOUND_PUBLICATION":
        raise ValueError("source-binding declaration state mismatch")

    source = manifest.get("source")
    if not isinstance(source, dict) or source.get("repository") != SOURCE_REPOSITORY:
        raise ValueError("source-binding repository mismatch")
    if source.get("path") != "space" or source.get("relation") != "protected-main-canonical-publisher":
        raise ValueError("source-binding source path or relation mismatch")
    if not _hex_digest(source.get("revision"), 40):
        raise ValueError("source-binding GitHub revision is invalid")

    if space_id not in KNOWN_SPACE_HOSTS:
        raise ValueError("source-binding Space is not allowlisted")
    is_production = space_id == DEFAULT_SPACE_ID
    destination = manifest.get("destination")
    if not isinstance(destination, dict) or destination != {
        "target": "production" if is_production else "staging",
        "repoId": space_id,
        "repoType": "space",
        "visibility": "public" if is_production else "private",
        "hardware": "cpu-basic",
    }:
        raise ValueError("source-binding destination mismatch")

    workflow = manifest.get("workflow")
    if not isinstance(workflow, dict) or not all(
        isinstance(workflow.get(key), str)
        and workflow[key].isascii()
        and workflow[key].isdecimal()
        and int(workflow[key]) > 0
        for key in ("runId", "runAttempt")
    ):
        raise ValueError("source-binding workflow identity is invalid")

    managed = manifest.get("managedFiles")
    if not isinstance(managed, dict) or not 1 <= len(managed) <= MAX_SOURCE_BINDING_FILES:
        raise ValueError("source-binding managed-file set is invalid")
    if not {"app.py", "README.md", "estates.json", "verticals.json"}.issubset(managed):
        raise ValueError("source-binding required files are missing")
    observed = {}
    for relative, declared in managed.items():
        if (
            not isinstance(relative, str)
            or not relative
            or relative == SOURCE_BINDING_NAME
            or "\\" in relative
            or ":" in relative
            or any(part in {"", ".", ".."} for part in relative.split("/"))
        ):
            raise ValueError("source-binding file path is invalid")
        if (
            not isinstance(declared, dict)
            or set(declared) != {"bytes", "sha256"}
            or type(declared["bytes"]) is not int
            or declared["bytes"] < 0
            or not _hex_digest(declared["sha256"], 64)
        ):
            raise ValueError("source-binding file metadata is invalid")
        parts = relative.split("/")
        local_file = root.joinpath(*parts)
        if any(root.joinpath(*parts[:depth]).is_symlink() for depth in range(1, len(parts) + 1)):
            raise ValueError("source-binding file path contains a symlink")
        if not local_file.is_file() or not local_file.resolve().is_relative_to(root):
            raise ValueError("source-binding file is missing or outside the Space")
        digest = hashlib.sha256()
        size = 0
        with local_file.open("rb") as asset:
            for chunk in iter(lambda: asset.read(1024 * 1024), b""):
                size += len(chunk)
                digest.update(chunk)
        observed[relative] = {"bytes": size, "sha256": digest.hexdigest()}
        if observed[relative] != declared:
            raise ValueError("source-binding file bytes differ from declaration")

    tree_sha256 = hashlib.sha256(
        json.dumps(observed, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if manifest.get("managedTreeSha256") != tree_sha256:
        raise ValueError("source-binding managed-tree digest mismatch")
    return {
        "state": "LOCAL_BYTES_VERIFIED",
        "source_authority": "PUBLISHER_DECLARED",
        "github_attestation": "NOT_PERFORMED_AT_RUNTIME",
        "space_id": space_id,
        "source_repository": SOURCE_REPOSITORY,
        "source_revision": source["revision"],
        "publisher_run_id": workflow["runId"],
        "managed_file_count": len(observed),
        "managed_tree_sha256": tree_sha256,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
    }


def publisher_source_binding(root=None, space_id=None):
    """Return only locally checked publisher claims; never imply GitHub was queried."""
    selected_space = SPACE_ID if space_id is None else space_id
    try:
        return _verified_publisher_manifest(HERE if root is None else root, selected_space)
    except Exception as exc:
        return {
            "state": "UNAVAILABLE",
            "source_authority": "PUBLISHER_DECLARED",
            "github_attestation": "NOT_PERFORMED_AT_RUNTIME",
            "space_id": selected_space,
            "source_revision": "UNAVAILABLE",
            "detail": type(exc).__name__,
        }


def listener_source_contract():
    source_path = os.path.join(HERE, "app.py")
    with open(source_path, "r", encoding="utf-8") as source_file:
        tree = ast.parse(source_file.read(), filename=source_path)
    uvicorn_calls = 0
    launch_calls = 0
    mounts_with_ssr_disabled = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value.id if isinstance(node.func.value, ast.Name) else None
        if owner == "uvicorn" and node.func.attr == "run":
            uvicorn_calls += 1
        if node.func.attr == "launch":
            launch_calls += 1
        if owner == "gr" and node.func.attr == "mount_gradio_app":
            if any(
                keyword.arg == "ssr_mode"
                and isinstance(keyword.value, ast.Constant)
                and keyword.value.value is False
                for keyword in node.keywords
            ):
                mounts_with_ssr_disabled += 1
    valid = uvicorn_calls == 1 and launch_calls == 0 and mounts_with_ssr_disabled == 1
    return {
        "state": "METHOD",
        "valid": valid,
        "uvicorn_run_calls": uvicorn_calls,
        "launch_calls": launch_calls,
        "mounts_with_ssr_disabled": mounts_with_ssr_disabled,
    }

def _cached(key, fn):
    hit = CACHE.get(key)
    now = time.time()
    if hit and now - hit["at"] < CACHE_TTL:
        out = dict(hit["value"]); out["cache"] = {"hit": True, "age_s": round(now - hit["at"], 1)}
        return out
    value = fn()
    CACHE[key] = {"at": now, "value": value}
    out = dict(value); out["cache"] = {"hit": False, "age_s": 0}
    return out

def _probe(url, timeout=6):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "szl-constellation/4.8"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"url": url, "state": "MEASURED", "http": r.status}
    except urllib.error.HTTPError as e:
        return {"url": url, "state": "MEASURED", "http": e.code, "note": "reachable, non-2xx"}
    except Exception as e:
        return {"url": url, "state": "UNAVAILABLE", "detail": type(e).__name__}  # class name only (CodeQL py/stack-trace-exposure)

# ---------- current read-only assurance contract ----------

def assurance_contract():
    """Report the current facade contract, never an admission or receipt verdict."""
    try:
        facade = _fetch_json(SENTRA + "/api/live", timeout=12)
        if not isinstance(facade, dict) or (
            facade.get("status") != "REACHABLE"
            or type(facade.get("http_status")) is not int
            or facade["http_status"] != 200
            or facade.get("receipt_verified") is not False
            or facade.get("source") != ASSURANCE_VERIFIER
        ):
            raise ValueError("read-only assurance facade contract invalid")
        manifest = facade.get("data")
        if not isinstance(manifest, dict):
            raise ValueError("verifier manifest unavailable")
        trial = manifest.get("try")
        reproduce = manifest.get("reproduce")
        evidence = manifest.get("evidence")
        if (
            manifest.get("schema") != "szl.public-receipt-verifier/manifest/v1"
            or manifest.get("state") != "LIVE"
            or not isinstance(trial, dict)
            or trial.get("method") != "POST"
            or trial.get("endpoint") != "/api/a11oy/v1/verify/receipt"
            or not isinstance(reproduce, dict)
            or reproduce.get("human_ui") != "/verify"
            or not isinstance(evidence, list)
            or len(evidence) != 3
            or any(not isinstance(check, str) for check in evidence)
            or set(evidence) != {"signature", "payload_digest", "hash_chain"}
        ):
            raise ValueError("canonical receipt-verifier manifest contract invalid")
        result = {
            "state": "REPORTED",
            "source": SENTRA + "/api/live",
            "provider_reachable": True,
            "receipt_verified": False,
            "approval_granted": False,
            "verifier": ASSURANCE_VERIFIER,
            "verifier_ui": ASSURANCE_UI,
            "manifest_schema": manifest["schema"],
            "checks_declared": evidence,
            "label": "REPORTED - upstream contract is reachable; no receipt was verified and no action was approved",
        }
        result["receipt"] = _receipt(result)
        return result
    except Exception:
        return {
            "state": "UNAVAILABLE",
            "receipt_verified": False,
            "approval_granted": False,
            "detail": "upstream assurance contract unavailable or incompatible",
            "label": "UNAVAILABLE - no replacement verdict is computed locally",
        }


def _retired_assurance_contract():
    return {
        "state": "UNAVAILABLE",
        "reason": "RETIRED_CONTRACT",
        "receipt_verified": False,
        "approval_granted": False,
        "replacement": "/api/assurance/status",
        "label": "UNAVAILABLE - legacy assurance planes are retired; the replacement is read-only receipt verification, not admission",
    }


def sentra_gate_proxy(scores_text, weights_text, threshold):
    return _retired_assurance_contract()


def sentra_yawar_proxy(chain_text):
    return _retired_assurance_contract()


def sentra_planes():
    return _retired_assurance_contract()

# ---------- C2 scenario engine (public synthetic) ----------

def c2_scenario(seed, n):
    try:
        seed_i = int(seed)
        n = int(n)
    except Exception:
        return {"state": "INVALID", "detail": "seed must be an integer, n a count"}
    if not (1 <= n <= 200):
        return {"state": "INVALID", "detail": "n in 1..200"}
    rng = random.Random(seed_i)
    events, prev = [], GENESIS
    tracks = {}
    tid = 0
    for i in range(n):
        if not tracks or rng.random() < 0.35:
            tid += 1
            tracks[tid] = {"r": 30 + rng.random() * 60, "th": rng.random() * 6.283, "cls": "unknown"}
            kind = "spawn"
        else:
            t = tracks[rng.choice(list(tracks))]
            t["r"] = max(8, t["r"] + (rng.random() - 0.55) * 8)
            t["th"] += (rng.random() - 0.5) * 0.3
            kind = rng.choice(["update", "update", "classify", "evaluate"])
            if kind == "classify":
                t["cls"] = rng.choice(["friendly", "unknown", "hostile-suspect"])
        ev = {"seq": i, "t": round(i * 2.5, 1), "track": tid, "kind": kind,
              "r": round(tracks[tid]["r"], 2), "theta": round(tracks[tid]["th"], 4),
              "cls": tracks[tid]["cls"], "truth": "SYNTHETIC"}
        ev["prev_hash"] = prev
        ev["chain_hash"] = hashlib.sha256((prev + _canon({k: v for k, v in ev.items() if k not in ("prev_hash", "chain_hash")})).encode()).hexdigest()
        prev = ev["chain_hash"]
        events.append(ev)
    return {"state": "MEASURED", "seed": seed_i, "events": events, "terminal": prev,
            "truth": "PUBLIC SYNTHETIC - simulated tracks, no public effector; ROE evaluation is advisory and never executes",
            "receipt": _receipt({"seed": seed_i, "n": n, "terminal": prev}),
            "label": "MEASURED - deterministic by seed; generator proven 24/24 against the estate verifier convention"}

def c2_verify(events):
    if not isinstance(events, list) or not events:
        return {"state": "INVALID", "detail": "expected a non-empty array of events"}
    prev = GENESIS
    for i, ev in enumerate(events):
        if not isinstance(ev, dict) or "prev_hash" not in ev or "chain_hash" not in ev:
            return {"state": "INVALID", "detail": f"event {i} missing chain fields"}
        if ev["prev_hash"] != prev:
            return {"state": "INVALID", "detail": f"link broken at event {i}"}
        expected = hashlib.sha256((prev + _canon({k: v for k, v in ev.items() if k not in ("prev_hash", "chain_hash")})).encode()).hexdigest()
        if ev["chain_hash"] != expected:
            return {"state": "INVALID", "detail": f"payload tampered at event {i}"}
        prev = ev["chain_hash"]
    return {"state": "MEASURED", "chain_valid": True, "events": len(events),
            "terminal": prev[:16], "label": "MEASURED - recomputed server-side, link by link"}

# ---------- computing kernels ----------

def lambda_gate(scores, weights, threshold=0.97):
    if len(scores) != len(weights) or not scores:
        return {"state": "INVALID", "detail": "scores and weights must be equal-length and non-empty"}
    if any(not (0.0 <= s <= 1.0) for s in scores) or any(w < 0 for w in weights) or sum(weights) <= 0:
        return {"state": "INVALID", "detail": "scores in [0,1], weights >= 0, positive total weight"}
    tw = sum(weights)
    lam = math.exp(sum(w * math.log(max(s, 1e-12)) for s, w in zip(scores, weights)) / tw)
    return {"state": "MEASURED", "lambda": round(lam, 6), "threshold": threshold,
            "gate": "ADVISORY-PASS" if lam >= threshold else "ADVISORY-HOLD",
            "label": "METHOD - advisory only, never green by assertion"}

def ouroboros(iterations, tax_rate=0.02):
    iterations = int(iterations)
    if iterations < 1 or iterations > 10000 or not (0.0 <= tax_rate < 1.0):
        return {"state": "INVALID", "detail": "iterations 1..10000, tax_rate in [0,1)"}
    budget, rows, spent = 1.0, [], 0.0
    for i in range(1, iterations + 1):
        tax = budget * tax_rate
        budget -= tax
        spent += tax
        if i <= 12 or i == iterations:
            rows.append({"iter": i, "remaining": round(budget, 6), "tax_paid": round(spent, 6)})
        if budget < 1e-9:
            rows.append({"iter": i, "remaining": 0.0, "tax_paid": round(spent, 6), "halt": "BUDGET-EXHAUSTED"})
            break
    return {"state": "MEASURED", "converged": budget < 1e-9, "final_budget": round(budget, 6),
            "total_tax": round(spent, 6), "trace": rows, "label": "METHOD - bounded loop-tax accounting"}

def _canon(o): return json.dumps(o, sort_keys=True, separators=(",", ":"), default=str)

def _verify_chain_detailed(receipts):
    prev = GENESIS
    links = []
    for i, r in enumerate(receipts):
        ok = isinstance(r, dict) and "prev_hash" in r and "chain_hash" in r
        if ok and r["prev_hash"] != prev:
            links.append({"index": i, "valid": False, "fault": "link broken"}); ok = False
        elif ok:
            payload = {k: v for k, v in r.items() if k not in ("prev_hash", "chain_hash")}
            expected = hashlib.sha256((prev + _canon(payload)).encode()).hexdigest()
            if r["chain_hash"] != expected:
                links.append({"index": i, "valid": False, "fault": "payload tampered"}); ok = False
        if ok:
            links.append({"index": i, "valid": True})
            prev = r["chain_hash"]
        else:
            if not (isinstance(r, dict) and "prev_hash" in r and "chain_hash" in r):
                links[-1]["fault"] = "missing chain fields"
            break
    return links, prev

def _parse_receipt_chain(text, *, require_receipts):
    """Return (receipts, None), or (None, why the posted text is not a chain).

    A JSON syntax error is rebuilt from the decoder's own fields, which locate
    the fault in the caller's text (the same words as str(JSONDecodeError)).
    Any other failure is reported by class name only, so no exception text
    reaches a response (CodeQL py/stack-trace-exposure).
    """
    try:
        receipts = json.loads(text)
    except json.JSONDecodeError as e:
        return None, f"parse error: {e.msg}: line {e.lineno} column {e.colno} (char {e.pos})"
    except Exception as e:
        return None, f"parse error: {type(e).__name__}"
    if isinstance(receipts, dict):
        receipts = [receipts]
    if not isinstance(receipts, list) or (require_receipts and not receipts):
        expected = "a non-empty JSON array" if require_receipts else "a JSON array"
        return None, f"parse error: expected {expected} of receipts"
    return receipts, None

def verify_receipt_chain(text):
    receipts, problem = _parse_receipt_chain(text, require_receipts=False)
    if problem is not None:
        return {"state": "INVALID", "detail": problem}
    links, terminal = _verify_chain_detailed(receipts)
    valid = len(links) == len(receipts) and all(l["valid"] for l in links)
    if not valid:
        bad = next((l for l in links if not l["valid"]), None)
        return {"state": "INVALID", "detail": f"{bad['fault']} at receipt {bad['index']}" if bad else "incomplete chain"}
    return {"state": "MEASURED", "chain_valid": True, "receipts": len(receipts),
            "terminal": terminal[:16], "label": "MEASURED - linkage recomputed"}

def _d2xy(n, d):
    x = y = 0; t = d; s = 1
    while s < n:
        rx = 1 & (t // 2); ry = 1 & (t ^ rx)
        if ry == 0:
            if rx == 1: x = s - 1 - x; y = s - 1 - y
            x, y = y, x
        x += s * rx; y += s * ry; t //= 4; s *= 2
    return x, y

def receipt_curve(chain_text):
    receipts, problem = _parse_receipt_chain(chain_text, require_receipts=True)
    if problem is not None:
        return {"state": "INVALID", "detail": problem, "svg": ""}
    links, terminal = _verify_chain_detailed(receipts)
    n_receipts = len(receipts)
    k = 1
    while 4 ** k < n_receipts: k += 1
    side = 2 ** k
    scale = 540 / side
    pts = [_d2xy(side, i) for i in range(n_receipts)]
    pts = [(x * scale + 16, y * scale + 16) for x, y in pts]
    validity = {l["index"]: l for l in links}
    segs, nodes = [], []
    for i in range(1, n_receipts):
        v = validity.get(i, {"valid": False})
        color = "#3af4c8" if v.get("valid") else "#ff5d73"
        segs.append(f'<line x1="{pts[i-1][0]:.1f}" y1="{pts[i-1][1]:.1f}" x2="{pts[i][0]:.1f}" y2="{pts[i][1]:.1f}" stroke="{color}" stroke-width="2.2" stroke-opacity=".85"/>')
    for i, (x, y) in enumerate(pts):
        v = validity.get(i, {"valid": True})
        if i == 0:
            color, r = "#e6edfb", 5
        else:
            color, r = ("#3af4c8", 4) if v.get("valid") else ("#ff5d73", 6)
        nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}"/>')
    bad = [l for l in links if not l["valid"]]
    state = "MEASURED" if len(links) == n_receipts and not bad else "INVALID"
    caption = (f"chain-valid · {n_receipts} receipts · terminal {terminal[:16]}" if state == "MEASURED"
               else f"broken: {bad[0]['fault']} at receipt {bad[0]['index']} · curve turns red at the fault")
    svg = (f'<svg viewBox="0 0 572 572" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:560px;background:#05080f;border:1px solid rgba(140,170,220,.2);border-radius:12px">'
           + "".join(segs) + "".join(nodes)
           + f'<text x="16" y="556" fill="#9fb0cf" font-family="monospace" font-size="12">{caption}</text></svg>')
    return {"state": state, "receipts": n_receipts, "hilbert_order": k,
            "verification": verify_receipt_chain(chain_text),
            "svg": svg, "caption": caption,
            "receipt": _receipt({"n": n_receipts, "terminal": terminal[:16], "state": state}),
            "label": "MEASURED - Hilbert mapping bijective+continuous (proven); link colors recomputed, never assumed"}

def receipt_curve_svg(chain_text):
    d = receipt_curve(chain_text)
    return d["svg"] or f"<div style='color:#ff5d73;font:12px monospace'>{d.get('detail','INVALID')}</div>"

def bm25_rank(corpus_text, query, k1=1.5, b=0.75):
    docs = [d.strip() for d in corpus_text.split("\n") if d.strip()]
    q = [t for t in query.lower().split() if t]
    if not docs or not q:
        return {"state": "INVALID", "detail": "need non-empty corpus lines and query"}
    toks = [d.lower().split() for d in docs]
    avgdl = sum(len(t) for t in toks) / len(toks)
    df = {}
    for t in toks:
        for term in set(t): df[term] = df.get(term, 0) + 1
    N = len(toks)
    def score(ti):
        tf = {}
        for term in ti: tf[term] = tf.get(term, 0) + 1
        s = 0.0
        for term in q:
            if term not in df: continue
            idf = math.log(1 + (N - df[term] + 0.5) / (df[term] + 0.5))
            f = tf.get(term, 0)
            s += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * len(ti) / max(avgdl, 1e-9)))
        return s
    ranked = sorted(((score(t), docs[i]) for i, t in enumerate(toks)), key=lambda x: -x[0])
    return {"state": "MEASURED", "results": [{"rank": i + 1, "bm25": round(s, 4), "doc": d[:90]}
            for i, (s, d) in enumerate(ranked[:5])], "label": "MEASURED - BM25 k1=1.5 b=0.75"}

def quant_curve(bits):
    bits = int(bits)
    if bits < 2 or bits > 16:
        return {"state": "INVALID", "detail": "bit-width 2..16"}
    base = [math.sin(i * 0.7) + 0.5 * math.cos(i * 1.3) for i in range(256)]
    amax = max(abs(v) for v in base)
    levels = 2 ** bits - 1
    q = [round(v / amax * (levels / 2)) / (levels / 2) * amax for v in base]
    dot = sum(a * b for a, b in zip(base, q))
    na = math.sqrt(sum(v * v for v in base)); nb = math.sqrt(sum(v * v for v in q))
    cos = dot / (na * nb) if na and nb else 0.0
    top1_base = max(range(256), key=lambda i: base[i]); top1_q = max(range(256), key=lambda i: q[i])
    return {"state": "MEASURED", "bits": bits, "cosine": round(cos, 4),
            "top1_preserved": top1_base == top1_q, "dim": 256,
            "label": "MEASURED - uniform absmax on deterministic fixture, NOT a real model"}

def engine_status():
    engines = ["VLLM", "SGLANG", "LLAMACPP", "MLX", "TGI", "TRANSFORMERS"]
    rows = []
    for e in engines:
        ep = os.environ.get(f"{e}_ENDPOINT")
        rows.append({"engine": e.lower(), "state": "MEASURED" if ep else "BLOCKED",
                     "detail": ep if ep else "no endpoint configured on this host"})
    return {"state": "MEASURED", "engines": rows,
            "label": "honest by design - BLOCKED is reported, never fabricated"}

def kernel_console(variant, d_model, n_heads, n_kv_heads, d_latent, seq_len):
    variant = (variant or "").upper()
    d_model, n_heads, n_kv_heads, d_latent, seq_len = int(d_model), int(n_heads), int(n_kv_heads), int(d_latent), int(seq_len)
    if variant not in ("MHA", "GQA", "MQA", "MLA"):
        return {"state": "INVALID", "detail": "variant must be MHA, GQA, MQA, or MLA"}
    if not (d_model > 0 and n_heads > 0 and seq_len > 0 and d_model % n_heads == 0):
        return {"state": "INVALID", "detail": "d_model>0 divisible by n_heads>0, seq_len>0"}
    if variant == "MHA": n_kv_heads = n_heads
    if variant == "MQA": n_kv_heads = 1
    if variant == "GQA" and not (0 < n_kv_heads <= n_heads):
        return {"state": "INVALID", "detail": "GQA needs 1 <= n_kv_heads <= n_heads"}
    d_h = d_model // n_heads
    flops_attn = 4 * seq_len * seq_len * d_model
    if variant == "MLA":
        if d_latent <= 0:
            return {"state": "INVALID", "detail": "MLA needs d_latent > 0"}
        kv_bytes = 2 * seq_len * d_latent * 2
        kv_note = f"latent cache: 2 x s({seq_len}) x d_c({d_latent}) x fp16"
    else:
        kv_bytes = 2 * seq_len * n_kv_heads * d_h * 2
        kv_note = f"kv cache: 2 x s({seq_len}) x h_kv({n_kv_heads}) x d_h({d_h}) x fp16"
    bytes_moved = 4 * seq_len * d_model * 2 + kv_bytes
    intensity = flops_attn / bytes_moved if bytes_moved else 0.0
    RIDGE = 139.0
    return {"state": "METHOD", "variant": variant,
            "dims": {"d_model": d_model, "n_heads": n_heads, "n_kv_heads": n_kv_heads, "d_latent": d_latent, "seq_len": seq_len, "head_dim": d_h},
            "attn_flops": flops_attn, "kv_cache_bytes": kv_bytes, "kv_note": kv_note,
            "est_bytes_moved": bytes_moved, "arithmetic_intensity": round(intensity, 2),
            "ridge_flop_per_byte_declared": RIDGE,
            "bound": "compute-bound (declared ridge)" if intensity >= RIDGE else "memory-bound (declared ridge)",
            "receipt": _receipt({"variant": variant, "flops": flops_attn, "kv": kv_bytes}),
            "label": "METHOD - closed-form cost math on declared dims; ridge constant declared, not measured"}

# ---------- live estate measurement + drift ----------

def _measure_org():
    out = {"state": "MEASURED", "github": {}, "huggingface": {}}
    try:
        gh = _fetch_json("https://api.github.com/search/repositories?q=org:szl-holdings&per_page=1", timeout=10)
        out["github"] = {"org_repos_total": gh.get("total_count"), "source": "github search api"}
    except Exception as e:
        out["github"] = {"state": "UNAVAILABLE", "detail": type(e).__name__}
        out["state"] = "PARTIAL"
    for kind, url in (("spaces", "https://huggingface.co/api/spaces?author=SZLHOLDINGS&limit=100"),
                      ("models", "https://huggingface.co/api/models?author=SZLHOLDINGS&limit=100"),
                      ("datasets", "https://huggingface.co/api/datasets?author=SZLHOLDINGS&limit=100")):
        try:
            rows = _fetch_hub_listing(url, timeout=10)
            out["huggingface"][kind] = {"count": len(rows),
                                        "names": sorted(r.get("id", "").split("/")[-1] for r in rows)}
        except Exception as e:
            out["huggingface"][kind] = {"state": "UNAVAILABLE", "detail": type(e).__name__}
            out["state"] = "PARTIAL"
    out["receipt"] = _receipt({k: v for k, v in out.items() if k != "receipt"})
    out["label"] = "MEASURED live from GitHub + Hub APIs at request time (5-min cache)"
    return out

def live_estates():
    return _cached("org-measure", _measure_org)

def estate_drift():
    live = live_estates()
    if live.get("state") == "UNAVAILABLE" or live.get("state") == "PARTIAL" and "spaces" not in live.get("huggingface", {}):
        return {"state": "UNAVAILABLE", "detail": "live measure incomplete; drift not computed on partial evidence"}
    live_spaces = set(live.get("huggingface", {}).get("spaces", {}).get("names", []))
    if not live_spaces:
        return {"state": "UNAVAILABLE", "detail": "no live space listing; drift not computed on partial evidence"}
    declared = {s["name"] for s in MANIFEST["live_lattice"]}
    expected_gone = {c["absorbed"] for c in MANIFEST.get("consolidation_log", [])}
    missing = sorted(declared - live_spaces)
    added = sorted(live_spaces - declared)
    rows = []
    for name in missing:
        rows.append({"node": name, "drift": "MISSING-LIVE",
                     "classification": "EXPECTED (decommissioned per consolidation log)" if name in expected_gone else "UNEXPECTED - investigate"})
    for name in added:
        rows.append({"node": name, "drift": "ADDED-LIVE",
                     "classification": "unmanifested - admit into the map or explain"})
    return {"state": "MEASURED", "drifted": bool(rows), "divergence": rows,
            "baseline": {"declared_lattice": len(declared), "consolidations": len(MANIFEST.get("consolidation_log", []))},
            "live": {"spaces": len(live_spaces)},
            "receipt": _receipt({"missing": missing, "added": added}),
            "label": "MEASURED - DECLARED manifest vs live Hub listing; expected decommissions cross-referenced from the consolidation log"}

def kernel_line():
    def _go():
        wanted = set(MANIFEST.get("kernel_line", []))
        try:
            models = _fetch_hub_listing("https://huggingface.co/api/models?author=SZLHOLDINGS&limit=100")
        except Exception as e:
            return {"state": "UNAVAILABLE", "detail": f"hub api unreachable: {type(e).__name__}", "label": "UNAVAILABLE - no fabricated counts"}
        rows = []
        for m in models:
            name = m.get("id", "").split("/")[-1]
            if name in wanted:
                rows.append({"kernel": name, "downloads": m.get("downloads", 0), "likes": m.get("likes", 0),
                             "task": m.get("pipeline_tag") or "-"})
        rows.sort(key=lambda r: -r["downloads"])
        return {"state": "MEASURED", "kernels": rows, "org_models_total": len(models),
                "label": "MEASURED - live from huggingface.co/api"}
    return _cached("kernels", _go)

def khipu_line():
    def _go():
        try:
            models = _fetch_hub_listing("https://huggingface.co/api/models?author=SZLHOLDINGS&limit=100")
        except Exception as e:
            return {"state": "UNAVAILABLE", "detail": type(e).__name__}
        rows = [{"model": m.get("id", "").split("/")[-1], "downloads": m.get("downloads", 0),
                 "likes": m.get("likes", 0), "task": m.get("pipeline_tag") or "-"}
                for m in models if "khipu" in m.get("id", "").lower()]
        rows.sort(key=lambda r: -r["downloads"])
        return {"state": "MEASURED", "family": "khipu", "members": rows,
                "total_downloads": sum(r["downloads"] for r in rows),
                "label": "MEASURED - live from the Hub API, khipu-labeled only"}
    return _cached("khipu-line", _go)

def second_brain():
    targets = ["szl-second-brain-inrepo", "szl-lake", "killinchu-osint-corpus", "a11oy-verifiable-corpus", "szl-estate-graph"]
    rows, ok = [], True
    for t in targets:
        try:
            d = _fetch_json(f"https://huggingface.co/api/datasets/SZLHOLDINGS/{t}")
            rows.append({"dataset": t, "downloads": d.get("downloads", 0), "likes": d.get("likes", 0),
                         "files": len(d.get("siblings", [])), "private": d.get("private", False)})
        except Exception as e:
            ok = False
            rows.append({"dataset": t, "state": "UNAVAILABLE", "detail": type(e).__name__})
    return {"state": "MEASURED" if ok else "PARTIAL", "memory_plane": rows,
            "label": "MEASURED where reachable - never fabricated"}

def vertical_status(vid):
    v = VERT_BY_ID.get(vid)
    if not v:
        return {"state": "INVALID", "detail": f"unknown vertical '{vid}'"}
    probes = [_probe(u) for u in v.get("live", [])]
    return {"state": "MEASURED", "vertical": v["name"], "domain": v["domain"],
            "endpoints": probes or [{"note": "no public endpoint declared - internal or build-gated"}],
            "assets": {"repos": v["repos"], "spaces": v["spaces"], "kernels": v["kernels"],
                       "models": v["models"], "datasets": v["datasets"]},
            "receipt": _receipt({"vertical": vid, "probes": probes}),
            "label": "MEASURED where probed; asset map DECLARED from the 2026-09-04 audit"}

def killinchu_osint():
    ep = VERT_BY_ID["killinchu"].get("widget_endpoint")
    try:
        d = _fetch_json(ep, timeout=12)
        return {"state": "MEASURED", "source": ep, "mesh": d, "receipt": _receipt(d),
                "label": "MEASURED - live from the killinchu runtime's governed OSINT mesh"}
    except Exception as e:
        return {"state": "UNAVAILABLE", "detail": f"killinchu runtime unreachable: {type(e).__name__}",
                "declared_mesh": ["CISA KEV", "NIST NVD", "OFAC SDN", "UNSC 1718 (DPRK)", "CIA World Leaders",
                                   "NSA advisories", "CERT-UA", "Ukraine Data.gov.ua", "PRC MFA", "PRC State Council"],
                "label": "UNAVAILABLE - declared source list shown, nothing fabricated"}

# ---------- trust-path engine ----------

def _wiring_graph():
    adj = {}
    def edge(a, b, kind):
        adj.setdefault(a, []).append((b, kind))
        adj.setdefault(b, []).append((a, kind))
    edge("hub:second_brain", "hub:anatomy", "trinity")
    edge("hub:second_brain", "hub:ouroboros", "trinity")
    edge("hub:anatomy", "hub:ouroboros", "trinity")
    for e in MANIFEST["estates"]:
        edge(e["name"], f"hub:{e.get('hub','second_brain')}", "synapse")
        n = e["name"]
        for v in VERTICALS["verticals"]:
            if (any(r.endswith("/"+n) for r in v["repos"])
               or any(s.endswith("/"+n) for s in v["spaces"]) or n == v["id"] or n.startswith(v["id"]+"-")):
                edge(n, f"vertical:{v['id']}", "wired-into")
    for v in VERTICALS["verticals"]:
        edge(f"vertical:{v['id']}", "hub:second_brain", "governed-by")
        for r in VERTICALS["shared_substrate"]["repos"]:
            edge(f"vertical:{v['id']}", f"substrate:{r.split('/')[-1]}", "runs-on")
    return adj

GRAPH = _wiring_graph()

def trust_path(a, b):
    if a not in GRAPH or b not in GRAPH:
        known = sorted(n for n in GRAPH if not n.startswith(("hub:", "substrate:")))
        return {"state": "INVALID", "detail": f"unknown node; {len(known)} known estates/verticals, e.g. {known[:10]}",
                "known_count": len(known)}
    prev = {a: None}; q = deque([a])
    while q:
        cur = q.popleft()
        if cur == b: break
        for nxt, kind in GRAPH.get(cur, []):
            if nxt not in prev:
                prev[nxt] = (cur, kind); q.append(nxt)
    if b not in prev:
        return {"state": "MEASURED", "connected": False, "detail": "no wiring path - the graph says these are islands", "label": "MEASURED - absence reported, never bridged by fiat"}
    path, kinds, cur = [b], [], b
    while prev[cur] is not None:
        cur, kind = prev[cur]
        path.append(cur); kinds.append(kind)
    path.reverse(); kinds.reverse()
    out = {"state": "MEASURED", "connected": True, "from": a, "to": b,
           "hops": len(path) - 1, "path": path, "edge_kinds": kinds}
    out["receipt"] = _receipt({"from": a, "to": b, "path": path})
    out["label"] = "MEASURED - BFS shortest path over the audited wiring graph (trinity-connected)"
    return out

# ---------- consoles ----------

CSS = (Path(HERE) / "presentation" / "szl-tokens.css").read_text(encoding="utf-8") + """
body,.gradio-container{background:var(--bg)!important;color:var(--text)!important;font-family:var(--font-body)!important}
.gradio-container{width:100%!important;max-width:1280px!important;padding:24px!important;--body-background-fill:var(--bg);--body-text-color:var(--text);--body-text-color-subdued:var(--text-sub);--block-background-fill:var(--surface);--block-border-color:var(--border);--block-label-text-color:var(--text-sub);--block-label-background-fill:var(--surface);--block-title-text-color:var(--text);--input-background-fill:var(--surface);--input-border-color:var(--control-edge);--input-text-color:var(--text);--button-primary-background-fill:var(--action-bg);--button-primary-background-fill-hover:var(--action-hover-bg);--button-primary-text-color:var(--action-ink);--button-secondary-background-fill:var(--surface);--button-secondary-text-color:var(--text);--button-secondary-border-color:var(--control-edge)}
.gradio-container :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:3px solid var(--focus)!important;outline-offset:3px!important}
.gradio-container.gradio-container{padding:clamp(16px,2vw,24px)!important}
.gradio-container>.main{width:100%!important;padding:0!important}
.gradio-container .html-container{padding:0!important}
.console-skip{position:fixed;top:-100px;left:16px;z-index:100;padding:12px 18px;background:var(--surface);color:var(--link);border:1px solid var(--control-edge);border-radius:10px}
.console-skip:focus{top:12px}
.gradio-container button{min-width:44px!important}
.gradio-container button,.gradio-container input:not([type=range]),.gradio-container select{min-height:44px!important}
.gradio-container button.primary{color:var(--action-ink)!important;background:var(--action-bg)!important}
.gradio-container button.primary:hover{color:var(--action-ink)!important;background:var(--action-hover-bg)!important}
.gradio-container button.primary:active{color:var(--action-ink)!important;background:var(--action-press-bg)!important}
.gradio-container .tab-wrapper{height:auto!important;min-height:58px!important;padding-bottom:0!important;align-items:stretch!important}
.gradio-container .tab-container{height:58px!important;align-items:stretch!important}
.gradio-container .tab-container button{min-width:44px;flex-shrink:0!important;color:var(--text-sub)!important;font-size:14px!important;line-height:1.5!important}
.gradio-container button[role=tab][aria-selected=true]{color:var(--text)!important;border-bottom:2px solid var(--holo-teal)!important}
.gradio-container [role=tablist]{display:flex!important;flex-wrap:nowrap!important;gap:0!important;overflow:hidden!important;border-bottom:1px solid var(--border)!important;padding-bottom:0!important}
.gradio-container [role=tabpanel]{min-width:0!important;padding-top:20px!important}
.gradio-container input,.gradio-container textarea{font-size:16px!important;min-height:44px!important}
.gradio-container button[aria-label="More tabs"]{min-width:44px!important;min-height:44px!important;color:var(--text)!important;background:var(--surface)!important;border:1px solid var(--control-edge)!important}
.gradio-container .overflow-dropdown{background:var(--surface)!important;border:1px solid var(--control-edge)!important;max-height:min(65vh,640px);overflow-y:auto!important;overscroll-behavior:contain}
.gradio-container .overflow-dropdown button{color:var(--text)!important;background:var(--surface)!important;text-align:left}
.gradio-container .overflow-dropdown button:hover,.gradio-container .overflow-dropdown .overflow-item-selected{color:var(--text)!important;background:var(--surface-raised)!important}
.gradio-container .overflow-dropdown .overflow-item-selected{box-shadow:inset 3px 0 var(--holo-teal)}
.wire{background:var(--surface);border:1px solid var(--border);border-radius:16px;padding:24px;margin:10px 0 24px;font-size:14px;color:var(--text-sub);border-left:3px solid var(--accent,var(--holo-teal));overflow-wrap:anywhere}
.wire h4{margin:0 0 12px;font-size:20px;line-height:1.4;color:var(--text)!important}
.wire h4 span,.wire .motif,.wire>div:last-child{color:var(--text-sub)!important}
.wire .motif{font:600 12px/1.6 var(--font-mono);letter-spacing:.06em;text-transform:uppercase;margin-bottom:12px}
.wire .row{display:flex;align-items:flex-start;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.wire .tag{display:inline-flex;align-items:center;min-height:44px;max-width:100%;font:500 13px/1.5 var(--font-mono);color:var(--link)!important;background:var(--surface-raised);border:1px solid var(--control-edge);border-radius:9px;padding:9px 12px;text-decoration:none;overflow-wrap:anywhere}
.wire .tag:hover{color:var(--link-hover)!important;border-color:var(--holo-teal)}
.wire .lbl{font:600 11px/1.5 var(--font-mono);letter-spacing:.07em;text-transform:uppercase;color:var(--text-sub);width:74px;padding-top:12px;flex:none}
.console-identity{display:flex;align-items:center;gap:14px;border-bottom:1px solid var(--border);padding-bottom:20px;margin-bottom:20px}
.console-identity img{display:block;width:40px;height:40px}
.console-identity strong{font-size:16px;color:var(--text)}
.console-identity small{display:block;color:var(--text-sub);font-size:12px;margin-top:4px}
.console-title{font:650 clamp(32px,5vw,54px)/1.12 var(--font-heading)!important;letter-spacing:-.03em;margin:28px 0 16px!important;color:var(--text)!important}
.console-description{max-width:80ch;color:var(--text-sub);font-size:16px;line-height:1.7;margin:0 0 28px}
.backbar{display:flex;flex-wrap:wrap;gap:8px;font:600 14px/1.5 var(--font-body);margin:12px 0 20px}
.backbar a,.backbar button{display:inline-flex;align-items:center;min-height:44px;border:1px solid var(--control-edge);border-radius:10px;padding:9px 14px;color:var(--link)!important;text-decoration:none;background:var(--surface);font:inherit;cursor:pointer}
html[data-motion=paused] .gradio-container *,html[data-motion=paused] .gradio-container *::before,html[data-motion=paused] .gradio-container *::after{animation:none!important;transition:none!important}
@media(max-width:640px){.gradio-container{padding:16px!important}.wire{padding:18px}.wire .lbl{width:100%;padding-top:0}.gradio-container .tab-container button{font-size:12px!important;padding:8px 10px!important}}
@media(prefers-reduced-motion:reduce){.gradio-container *,.gradio-container *::before,.gradio-container *::after{animation:none!important;transition:none!important}}
@media(forced-colors:active){body,.gradio-container,.wire,.wire .tag,.backbar a{background:Canvas!important;color:CanvasText!important;border-color:CanvasText!important}.gradio-container a{color:LinkText!important}.gradio-container :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline-color:Highlight!important}}
"""

def wire_html(v):
    accent = v.get("accent", "#3af4c8")
    motif = v.get("motif", "")
    def tags(items, cls, base):
        return "".join(f'<a class="tag {cls}" href="{base}{i}" target="_blank" rel="noopener">{i}</a>' for i in items)
    return f"""<div class="wire" style="--accent:{accent}"><h4>{v['name']} &middot; <span style="color:#6b7a99">{v['domain']}</span></h4>
{f'<div class="motif">{motif}</div>' if motif else ''}
<div style="font-size:12.5px;margin-bottom:12px;line-height:1.6">{v['tagline']}</div>
<div class="row"><span class="lbl">repos</span>{tags(v['repos'],'','https://github.com/')}</div>
<div class="row"><span class="lbl">spaces</span>{tags(v['spaces'],'','https://huggingface.co/spaces/')}</div>
<div class="row"><span class="lbl">kernels</span>{tags(v['kernels'],'k','https://huggingface.co/SZLHOLDINGS/')}</div>
<div class="row"><span class="lbl">models</span>{tags(v['models'],'m','https://huggingface.co/SZLHOLDINGS/')}</div>
<div class="row"><span class="lbl">datasets</span>{tags(v['datasets'],'d','https://huggingface.co/datasets/SZLHOLDINGS/') if v['datasets'] else '<span class="tag d">none declared</span>'}</div>
<div style="color:#6b7a99;font-size:11px;margin-top:6px">{v['widget_note']}</div></div>"""

def family_html(f):
    accent = f.get("accent", "#d4a444")
    members = "".join(f'<span class="tag m">{m}</span>' for m in f["members"])
    linked = "".join(f'<span class="tag k">{m}</span>' for m in f.get("linked", []))
    return f"""<div class="wire" style="--accent:{accent}"><h4>{f['name']} &middot; <span style="color:#6b7a99">{f['family']}</span></h4>
{f'<div class="motif">' + f.get('motif','') + '</div>' if f.get('motif') else ''}
<div class="row"><span class="lbl">members</span>{members}</div>
{f'<div class="row"><span class="lbl">linked</span>' + linked + '</div>' if linked else ''}
<div style="color:#6b7a99;font-size:11px;margin-top:6px">{f['note']}</div></div>"""

def build_consoles():
    import gradio as gr
    with gr.Blocks(title="SZL Constellation - Consoles", fill_width=True, css=SZL_HOLO_CSS, head=SZL_HOLO_HEAD) as demo:
        gr.HTML("""<a class="console-skip" href="#console-main">Skip to main content</a><div class="console-identity"><img src="/assets/szl/szl-icon-32.svg" alt="SZL Holdings" width="40" height="40"><div><strong>CONSTELLATION</strong><small>SZL Holdings · source and evidence</small></div></div>
        <nav class="backbar" aria-label="Constellation navigation"><a href="/">Estate map</a><a href="/atlas/">Live public 3D atlas</a><a href="/c2">C2 reference</a><a href="/fabric">Shader fabric</a><a href="/api/constellation/manifest">Declared manifest</a><button type="button" data-theme-toggle>Light theme</button><button type="button" data-motion-toggle aria-pressed="false">Pause motion</button></nav>
        <h1 class="console-title" id="console-main" tabindex="-1">Vertical consoles</h1>
        <p class="console-description">Inspect a vertical, then choose its explicit probe or local computation. Every console probes live at request time and reports UNAVAILABLE rather than fabricate. Reachability, source integrity and action approval remain separate claims.</p>""")
        with gr.Tabs():
            with gr.Tab("SZL Foundry"):
                f = FAMILIES.get("szl-foundry")
                if f: gr.HTML(family_html(f))
                fd = gr.JSON(label="family drift - the workbench checks itself")
                gr.Button("Measure family drift", variant="primary").click(estate_drift, None, fd)
                fk = gr.JSON(label="kernel line (live)")
                gr.Button("Measure the kernel line").click(kernel_line, None, fk)
            with gr.Tab("KHIPU"):
                f = FAMILIES.get("khipu")
                if f: gr.HTML(family_html(f))
                kl = gr.JSON(label="the khipu dynasty, measured live")
                gr.Button("Measure the dynasty", variant="primary").click(khipu_line, None, kl)
                kc = gr.Textbox(lines=5, label="Khipu council corpus",
                                value="khipu kernels knot the run and hash the proof\nayllu convenes the council of eleven seats\nthe gguf runs byte-verified in ci now\nlambda stays conjecture one advisory\nreceipts make every claim checkable")
                kq = gr.Textbox(label="Ask the dynasty", value="receipts proof kernels")
                kout = gr.JSON(label="ranking")
                gr.Button("Convene with ayllu").click(bm25_rank, [kc, kq], kout)
            with gr.Tab("Ouroboros Loop"):
                f = FAMILIES.get("ouroboros-loop")
                if f: gr.HTML(family_html(f))
                oi = gr.Slider(1, 500, 50, step=1, label="Iterations")
                ot = gr.Slider(0.0, 0.5, 0.02, label="Loop tax")
                oout = gr.JSON(label="loop-tax ledger")
                gr.Button("Run the loop", variant="primary").click(ouroboros, [oi, ot], oout)
                ls1 = gr.Slider(0, 1, 0.9, label="evidence")
                ls2 = gr.Slider(0, 1, 0.95, label="provenance")
                ls3 = gr.Slider(0, 1, 0.99, label="receipts")
                lout = gr.JSON(label="lambda gate")
                gr.Button("Compute Lambda").click(
                    lambda a, b, c: lambda_gate([a, b, c], [1, 2, 1]), [ls1, ls2, ls3], lout)
                qb2 = gr.Slider(2, 16, 4, step=1, label="Quant bit-width")
                qout2 = gr.JSON(label="quant curve")
                gr.Button("Measure").click(quant_curve, qb2, qout2)
            with gr.Tab("Sentra Assurance"):
                gr.HTML("""<div class="wire" style="--accent:#8a6bff"><h4>Assurance &middot; <span style="color:#6b7a99">Receipt verification</span></h4>
<div class="motif">read-only evidence</div>
<div style="font-size:12.5px;line-height:1.6">The current facade reports the canonical verifier contract. Legacy GATE/YAWAR planes are retired.
Reachability is not verification. Open the canonical verifier to check a receipt's signature, payload digest, and hash chain; verification never grants action approval.</div></div>""")
                gp = gr.JSON(label="current assurance contract (reported, not a verdict)")
                gr.Button("Read current assurance contract").click(assurance_contract, None, gp)
                gr.Button("Open canonical receipt verifier", link=ASSURANCE_UI)
            with gr.Tab("Receipt Curve"):
                rc = gr.Textbox(lines=7, label="Receipt chain (JSON array)",
                                placeholder='[{"seq":0,"prev_hash":"000...","chain_hash":"..."}, ...]')
                rsvg = gr.HTML(label="the curve")
                rjson = gr.JSON(label="verification detail")
                gr.Button("Draw the curve", variant="primary").click(receipt_curve_svg, rc, rsvg)
                gr.Button("Verify with detail").click(receipt_curve, rc, rjson)
            for v in VERTICALS["verticals"]:
                vid = v["id"]
                with gr.Tab(v["name"].split(" /")[0]):
                    gr.HTML(wire_html(v))
                    outv = gr.JSON(label=f"{v['name']} - live status")
                    gr.Button("Probe live endpoints", variant="primary").click(
                        lambda x=vid: vertical_status(x), None, outv)
                    if v["widget"] == "osint":
                        outw = gr.JSON(label="governed OSINT mesh - live from killinchu")
                        gr.Button("Query the source mesh").click(killinchu_osint, None, outw)
                    elif v["widget"] == "lambda":
                        p1 = gr.Slider(0, 1, 0.9, label="Axis - evidence")
                        p2 = gr.Slider(0, 1, 0.95, label="Axis - provenance")
                        p3 = gr.Slider(0, 1, 0.99, label="Axis - receipts")
                        p4 = gr.Slider(0, 1, 0.92, label="Axis - gates")
                        pt = gr.Slider(0.5, 1.0, 0.97, label="Advisory threshold")
                        outp = gr.JSON(label="PURIQ verdict")
                        gr.Button("Execute the formula gate").click(
                            lambda a, b, c, d, t: lambda_gate([a, b, c, d], [1, 1, 2, 1], t),
                            [p1, p2, p3, p4, pt], outp)
                    elif v["widget"] == "receipts":
                        rin = gr.Textbox(lines=7, label="Paste a receipt chain (JSON array)")
                        rout = gr.JSON(label="verification (local recomputation)")
                        gr.Button("Verify chain").click(verify_receipt_chain, rin, rout)
                    elif v["widget"] == "ouroboros":
                        oi = gr.Slider(1, 500, 50, step=1, label="Iterations")
                        ot = gr.Slider(0.0, 0.5, 0.02, label="Loop tax")
                        oout = gr.JSON(label="loop-tax ledger")
                        gr.Button("Run the loop").click(ouroboros, [oi, ot], oout)
                    elif v["widget"] == "bm25":
                        bc = gr.Textbox(lines=6, label="Doctrine corpus - one claim per line",
                                        value="deny by default is the trust posture\nreceipts make every claim checkable\nlambda gate aggregates axis scores geometrically\nthe ouroboros loop taxes every iteration\nfail closed means blocked never fabricated\nthe second brain answers only with evidence")
                        bq = gr.Textbox(label="Query the council", value="receipts checkable claims")
                        bout = gr.JSON(label="ranking")
                        gr.Button("Convene").click(bm25_rank, [bc, bq], bout)
                    elif v["widget"] == "quant":
                        qb = gr.Slider(2, 16, 4, step=1, label="Bit-width")
                        qout = gr.JSON(label="quality at width")
                        gr.Button("Measure the frontier").click(quant_curve, qb, qout)
            with gr.Tab("Drift"):
                dout = gr.JSON(label="drift report")
                gr.Button("Compute drift", variant="primary").click(estate_drift, None, dout)
            with gr.Tab("Kernel Console"):
                kvar = gr.Dropdown(["MHA", "GQA", "MQA", "MLA"], value="GQA", label="variant")
                with gr.Row():
                    kdm = gr.Slider(256, 8192, 2048, step=256, label="d_model")
                    kh = gr.Slider(1, 128, 32, step=1, label="n_heads")
                with gr.Row():
                    kkv = gr.Slider(1, 128, 8, step=1, label="n_kv_heads (GQA)")
                    kdc = gr.Slider(64, 1024, 512, step=64, label="d_latent (MLA)")
                kseq = gr.Slider(512, 131072, 8192, step=512, label="seq_len")
                kout = gr.JSON(label="cost verdict")
                gr.Button("Compute the variant", variant="primary").click(
                    kernel_console, [kvar, kdm, kh, kkv, kdc, kseq], kout)
            with gr.Tab("Trust Paths"):
                pa = gr.Textbox(label="from", value="sda")
                pb = gr.Textbox(label="to", value="lambda-gate-holo")
                pout = gr.JSON(label="trust path")
                gr.Button("Compute the path", variant="primary").click(trust_path, [pa, pb], pout)
            with gr.Tab("Live Estate"):
                out_le = gr.JSON(label="the org, measured now")
                gr.Button("Measure the estate", variant="primary").click(live_estates, None, out_le)
            with gr.Tab("Second Brain"):
                out_sb = gr.JSON(label="the memory plane, live")
                gr.Button("Query the second brain", variant="primary").click(second_brain, None, out_sb)
            with gr.Tab("Kernel Line"):
                out_k = gr.JSON(label="kernels - measured from the Hub")
                gr.Button("Measure the kernel line", variant="primary").click(kernel_line, None, out_k)
            with gr.Tab("Engines"):
                out6 = gr.JSON(label="engines on this host")
                gr.Button("Probe endpoints", variant="primary").click(engine_status, None, out6)
            with gr.Tab("Crosscheck"):
                chain_a = gr.Textbox(lines=10, label="Receipt chain A (JSON)")
                chain_b = gr.Textbox(lines=10, label="Receipt chain B (JSON)")
                rel_tol = gr.Slider(0.0, 1.0, value=0.01, step=0.001,
                                    label="Relative tolerance")
                crosscheck_out = gr.JSON(label="cross-implementation verdict")
                gr.Button("Crosscheck chains", variant="primary").click(
                    crosscheck_chains, [chain_a, chain_b, rel_tol], crosscheck_out)
    return demo

# ---------- FastAPI root app ----------

def create_app():
    import gradio as gr
    from fastapi import FastAPI, Request
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
    from fastapi.staticfiles import StaticFiles

    app = FastAPI(title="SZL Constellation")

    # Every presentation URL selects one literal bounded file. This never
    # exposes the source tree, receipt files or a user-controlled path.
    def presentation_route(route):
        def asset():
            try:
                data, content_type = read_asset(route)
            except OSError:
                return Response("Presentation asset unavailable", status_code=503, media_type="text/plain")
            return Response(data, headers={"Content-Type": content_type, "X-Content-Type-Options": "nosniff"})
        return asset

    for route in PRESENTATION_ASSETS:
        app.add_api_route(route, presentation_route(route), methods=["GET"], include_in_schema=False)

    # Only public manifests are assets; never expose the repository root.
    @app.get("/static/estates.json", include_in_schema=False)
    def static_estates():
        return FileResponse(os.path.join(HERE, "estates.json"), media_type="application/json")

    @app.get("/static/verticals.json", include_in_schema=False)
    def static_verticals():
        return FileResponse(os.path.join(HERE, "verticals.json"), media_type="application/json")

    @app.get("/", include_in_schema=False)
    def root():
        return FileResponse(os.path.join(HERE, "holo", "index.html"))

    # The 3D atlas is additive and its static assets contain no credentials.
    # It never changes the pre-existing source-bound root or C2 renderers.
    app.mount("/atlas", StaticFiles(directory=os.path.join(HERE, "atlas"), html=True),
              name="public-frontier-atlas")

    @app.get("/api/atlas/public", include_in_schema=False)
    def api_atlas_public():
        try:
            result = cached_public_atlas()
            return JSONResponse(result, headers={
                "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            })
        except Exception:
            # Neither private names, HTTP body details nor exception text cross
            # this public boundary. No stale snapshot is promoted on failure.
            return JSONResponse(
                {"schema": "szl.public-hub-holographic-atlas/v1", "state": "UNAVAILABLE",
                 "reason_code": "PUBLIC_HUB_METADATA_NOT_VERIFIED",
                 "production_qualified": False, "execution_authorized": False},
                status_code=503, headers={"Cache-Control": "no-store",
                                           "X-Content-Type-Options": "nosniff"})

    @app.get("/api/atlas/space-runtime/{space_name}", include_in_schema=False)
    def api_atlas_space_runtime(space_name: str):
        """Anonymous Hub Space stage with an exact public-source fence.

        A provider RUNNING stage never establishes readiness or action
        authority. Lookup errors cannot expose private names or tokens.
        """
        headers = {"Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff"}
        try:
            return JSONResponse(observe_public_space_runtime(space_name),
                                headers=headers)
        except RuntimeObservationError as exc:
            return JSONResponse(failed_public_observation(exc.reason_code),
                                status_code=exc.http_status, headers=headers)
        except Exception:
            return JSONResponse(failed_public_observation(
                "UNEXPECTED_PUBLIC_OBSERVATION_FAILURE"),
                status_code=503, headers=headers)

    @app.get("/c2", include_in_schema=False)
    def c2():
        return FileResponse(os.path.join(HERE, "c2", "index.html"))

    # Shader Fabric v1.1 runtime routes (additive; public assets only).
    @app.get("/fabric", include_in_schema=False)
    def fabric_entry():
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/holo/demo.html", status_code=307)

    @app.get("/holo/demo.html", include_in_schema=False)
    def fabric_demo():
        return FileResponse(os.path.join(HERE, "holo", "demo.html"), media_type="text/html")

    @app.get("/holo/szl-shader-fabric.js", include_in_schema=False)
    def fabric_engine():
        return FileResponse(os.path.join(HERE, "holo", "szl-shader-fabric.js"), media_type="text/javascript")

    @app.get("/estates.json", include_in_schema=False)
    def fabric_estates():
        return FileResponse(os.path.join(HERE, "estates.json"), media_type="application/json")

    @app.get("/healthz")
    def healthz():
        return {
            "ok": True,
            "status": "ok",
            "service": "szl-constellation",
            "app_sha256": _local_app_sha256(),
        }

    @app.get("/api/source")
    def api_source():
        return source_binding()

    @app.get("/api/build-info")
    def api_build_info():
        hub = source_binding()
        publisher = publisher_source_binding()
        return {
            "schema": "szl.build-info/v1",
            **hub,
            "state": "MEASURED"
            if hub["state"] == "MEASURED" and publisher["state"] == "LOCAL_BYTES_VERIFIED"
            else "UNAVAILABLE",
            "publisher_binding": publisher,
        }

    @app.get("/api/c2/scenario")
    def api_c2_scenario(seed: int = 7, n: int = 28):
        return c2_scenario(seed, n)

    class C2Verify(BaseModel):
        events: list

    @app.post("/api/c2/verify")
    def api_c2_verify(req: C2Verify):
        return c2_verify(req.events)

    @app.get("/api/constellation/manifest")
    def api_manifest():
        payload = {"estates": MANIFEST["estates"], "live_lattice": MANIFEST["live_lattice"],
                   "hubs": MANIFEST["hubs"], "kernel_line": MANIFEST["kernel_line"],
                   "verticals": [v["id"] for v in VERTICALS["verticals"]],
                   "family_flagships": [f["id"] for f in VERTICALS.get("family_flagships", [])]}
        return {"state": "DECLARED", "manifest": payload, "receipt": _receipt(payload)}

    @app.get("/api/constellation/paths")
    def api_paths(frm: str = "sda", to: str = "lambda-gate-holo"):
        return trust_path(frm, to)

    @app.get("/api/estates")
    def api_estates():
        return live_estates()

    @app.get("/api/estate/drift")
    def api_drift():
        return estate_drift()

    @app.get("/api/kernels/console")
    def api_kernel_console(variant: str = "GQA", d_model: int = 2048, n_heads: int = 32,
                           n_kv_heads: int = 8, d_latent: int = 512, seq_len: int = 8192):
        return kernel_console(variant, d_model, n_heads, n_kv_heads, d_latent, seq_len)

    @app.get("/api/sentra/planes")
    def api_sentra_planes():
        return JSONResponse(sentra_planes(), status_code=410)

    @app.get("/api/assurance/status")
    def api_assurance_status():
        result = assurance_contract()
        return JSONResponse(result, status_code=200 if result["state"] == "REPORTED" else 503)

    @app.get("/api/receipts/curve")
    def api_receipt_curve(chain: str = "[]"):
        return receipt_curve(chain)

    @app.get("/api/families")
    def api_families():
        return {"state": "DECLARED", "families": VERTICALS.get("family_flagships", []),
                "receipt": _receipt(VERTICALS.get("family_flagships", []))}

    @app.get("/api/families/khipu/line")
    def api_khipu():
        return khipu_line()

    @app.get("/api/verticals")
    def api_verticals():
        payload = {"verticals": VERTICALS["verticals"], "shared_substrate": VERTICALS["shared_substrate"]}
        return {"state": "DECLARED", **payload, "receipt": _receipt(payload)}

    @app.get("/api/verticals/{vid}/status")
    def api_vertical_status(vid: str):
        return vertical_status(vid)

    @app.get("/api/kernels")
    def api_kernels():
        return kernel_line()

    @app.post("/api/crosscheck")
    async def api_crosscheck(request: Request):
        declared = request.headers.get("content-length")
        try:
            if declared is not None:
                declared_bytes = int(declared)
                if declared_bytes < 0:
                    return JSONResponse({"state": "BLOCKED", "error": "INVALID_CONTENT_LENGTH"}, status_code=400)
                if declared_bytes > MAX_CROSSCHECK_REQUEST_BYTES:
                    return JSONResponse(
                        {"state": "BLOCKED", "error": "REQUEST_TOO_LARGE", "max_bytes": MAX_CROSSCHECK_REQUEST_BYTES},
                        status_code=413,
                    )
        except ValueError:
            return JSONResponse({"state": "BLOCKED", "error": "INVALID_CONTENT_LENGTH"}, status_code=400)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_CROSSCHECK_REQUEST_BYTES:
                return JSONResponse(
                    {"state": "BLOCKED", "error": "REQUEST_TOO_LARGE", "max_bytes": MAX_CROSSCHECK_REQUEST_BYTES},
                    status_code=413,
                )
            raw.extend(chunk)
        try:
            decoded = _strict_json_loads(raw)
            payload = CrosscheckRequest.model_validate(decoded)
        except (UnicodeDecodeError, ValueError, TypeError, ValidationError, RecursionError):
            return JSONResponse({"state": "BLOCKED", "error": "INVALID_REQUEST"}, status_code=422)
        verdict = crosscheck_chains(_canon(payload.a), _canon(payload.b), payload.rel_tol)
        return {**verdict, "receipt": _receipt(verdict)}

    panels_error = None
    try:
        demo = build_consoles()
        # HF enables SSR by default. A mounted sub-app must not compete with
        # the root Uvicorn process for port 7860.
        app = gr.mount_gradio_app(app, demo, path="/panels", css=CSS,
                                  head='<script src="/assets/szl/native.js" defer></script>', ssr_mode=False)
    except Exception as exc:
        panels_error = type(exc).__name__

        @app.get("/panels", include_in_schema=False)
        @app.get("/panels/", include_in_schema=False)
        def panels_unavailable():
            return HTMLResponse(
                '<!doctype html><html lang="en"><meta charset="utf-8">'
                '<title>Constellation consoles unavailable</title>'
                '<body style="background:#070b12;color:#d4a444;font:16px monospace;padding:3rem">'
                '<h1>CONSOLES UNAVAILABLE</h1><p>The console plane failed to mount ('
                + panels_error + '). No mounted status is claimed.</p>'
                '<p><a href="/">Constellation map</a> · '
                '<a href="/api/panels/status">Status evidence</a></p></body></html>',
                status_code=503,
            )

    @app.get("/api/panels/status")
    def api_panels_status():
        if panels_error is None:
            return {"state": "MEASURED", "panels": "MOUNTED", "mount": "/panels"}
        return {"state": "UNAVAILABLE", "panels": "MOUNT_FAILED", "detail": panels_error}

    @app.get("/readyz")
    def readyz():
        binding = source_binding()
        publisher = publisher_source_binding()
        listener = listener_source_contract()
        checks = {
            "manifests_loaded": bool(MANIFEST.get("estates")) and bool(VERTICALS.get("verticals")),
            "panels_mounted": panels_error is None,
            "source_revision_measured": binding["state"] == "MEASURED",
            "publisher_source_binding_local_bytes_verified": publisher["state"] == "LOCAL_BYTES_VERIFIED",
            "single_listener_source_contract_validated": listener["valid"],
        }
        ready = all(checks.values())
        return JSONResponse(
            {"ready": ready, "state": "MEASURED" if ready else "UNAVAILABLE", "checks": checks, "source": binding, "publisher_binding": publisher, "listener_contract": listener},
            status_code=200 if ready else 503,
        )

    return app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860)
