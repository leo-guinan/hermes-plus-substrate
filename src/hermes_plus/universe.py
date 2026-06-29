from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import re
from typing import Any

from .models import stable_hash, utc_now, write_json, read_json

STOPWORDS = set("""the and that this with from have were will your about into there their because should would could just they them what when where which then than been also only does each make made more most some through after before while here there very over under out not for you are was but has its our all can how why use using used lets let gets get got who whom into onto across inside outside""".split())
TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_+-]{2,}")


def build_universe(root: Path) -> dict[str, Any]:
    observations = load_observations(root)
    suns = summarize_suns(observations)
    planets = build_planets(observations)
    universe = {
        "schema": "trust-substrate-universe/v1",
        "generated_at": utc_now(),
        "observation_count": len(observations),
        "sun_count": len(suns),
        "planet_count": sum(len(v) for v in planets.values()),
        "suns": suns,
        "universal_spread": universal_spread(suns),
    }
    write_json(root / "universe.json", universe)
    materialize_suns(root, observations, suns, planets)
    return universe


def load_observations(root: Path) -> list[dict[str, Any]]:
    out = []
    for shard in sorted((root / "observations").glob("**/*.observations.jsonl")) if (root / "observations").exists() else []:
        for line in shard.read_text().splitlines():
            if line.strip():
                out.append(json.loads(line))
    return out


def summarize_suns(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for obs in observations:
        grouped[obs.get("sun_hint") or "sun_misc"].append(obs)
    suns = []
    for sun_id, rows in sorted(grouped.items()):
        energy = sum_energy(rows)
        terms = top_terms(rows, 12)
        entropy = shannon([obs.get("energy", {}).get("total", 0.0) for obs in rows])
        density = energy["total"] / max(1, len(terms))
        suns.append({
            "schema": "trust-substrate-sun/v1",
            "sun_id": sun_id,
            "name": sun_id.removeprefix("sun_").replace("_", " ").title(),
            "observation_count": len(rows),
            "energy_total": round(energy["total"], 4),
            "energy_vector": {k: v for k, v in energy.items() if k != "total"},
            "mass": round(math.log1p(len(rows)) * math.log1p(energy["total"]), 4),
            "density": round(density, 4),
            "entropy": round(entropy, 4),
            "stability": round(1.0 / (1.0 + entropy), 4),
            "top_terms": terms,
            "last_observed_at": max((r.get("observed_at", "") for r in rows), default=""),
        })
    return sorted(suns, key=lambda x: x["energy_total"], reverse=True)


def build_planets(observations: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for obs in observations:
        grouped[obs.get("sun_hint") or "sun_misc"].append(obs)
    result = {}
    for sun_id, rows in grouped.items():
        term_counts = Counter()
        obs_terms = {}
        for obs in rows:
            terms = terms_for(obs.get("text", ""))
            obs_terms[obs["observation_id"]] = terms
            term_counts.update(set(terms))
        seed_terms = [t for t, _ in term_counts.most_common(5)] or ["misc"]
        planets = []
        for term in seed_terms:
            members = [obs for obs in rows if term in obs_terms.get(obs["observation_id"], [])]
            if not members:
                continue
            energy = sum_energy(members)
            pid_hash = stable_hash({"sun": sun_id, "term": term})[:16]
            planet_id = f"planet_{term}_{pid_hash}".replace("-", "_")
            planets.append({
                "schema": "trust-substrate-planet/v1",
                "planet_id": planet_id,
                "sun_id": sun_id,
                "name": term.replace("_", " ").title(),
                "summary": f"Attractor around '{term}' inside {sun_id}.",
                "observation_ids": [m["observation_id"] for m in members[:200]],
                "top_terms": top_terms(members, 10),
                "energy_total": round(energy["total"], 4),
                "mass_share": 0.0,
                "entropy_signature": {
                    "novelty": round(len(set().union(*(set(terms_for(m.get("text", ""))) for m in members))) / max(1, len(members)), 4),
                    "recurrence": round(len(members) / max(1, len(rows)), 4),
                    "tool_dependence": round(sum(1 for m in members if m.get("actor_role") == "tool") / max(1, len(members)), 4),
                    "artifact_pressure": round(sum(m.get("energy", {}).get("artifact", 0) for m in members), 4),
                    "failure_pressure": round(sum(1 for m in members if m.get("features", {}).get("error_flag")) / max(1, len(members)), 4),
                },
                "equivalence_class": f"eq_{stable_hash({'sun': sun_id, 'term': term, 'kind': 'term-attractor'})[:16]}",
                "beamline_ids": [f"beam_{stable_hash({'sun': sun_id, 'planet': planet_id})[:16]}"],
                "local_clock": {"cadence": "none", "expected_artifacts": [], "health_sensor_ids": []},
            })
        total_energy = sum(p["energy_total"] for p in planets) or 1.0
        for p in planets:
            p["mass_share"] = round(p["energy_total"] / total_energy, 4)
        result[sun_id] = planets
    return result


def materialize_suns(root: Path, observations: list[dict[str, Any]], suns: list[dict[str, Any]], planets: dict[str, list[dict[str, Any]]]) -> None:
    by_sun = {sun["sun_id"]: sun for sun in suns}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for obs in observations:
        grouped[obs.get("sun_hint") or "sun_misc"].append(obs)
    for sun_id, sun in by_sun.items():
        base = root / "suns" / sun_id
        write_json(base / "sun.json", sun)
        write_json(base / "manifests" / "planet_manifest.json", {"schema": "trust-substrate-planet-manifest/v1", "planets": planets.get(sun_id, [])})
        for planet in planets.get(sun_id, []):
            write_json(base / "planets" / f"{planet['planet_id']}.json", planet)
            beamline = {
                "schema": "trust-substrate-beamline/v1",
                "beamline_id": planet["beamline_ids"][0],
                "sun_id": sun_id,
                "planet_id": planet["planet_id"],
                "input_signature": {"semantic_features": planet["top_terms"], "temporal_pattern": "observed", "failure_pattern": "mixed"},
                "transform": {"method": "term-attractor + energy summarization", "version": "v0.1.0"},
                "output_signature": {"planet_equivalence_class": planet["equivalence_class"], "planet_terms": planet["top_terms"], "planet_energy_vector": {}},
                "evidence": {"observation_ids": planet["observation_ids"][:20], "exemplar_ids": planet["observation_ids"][:5], "counterexamples": []},
                "confidence": 0.35,
            }
            write_json(base / "beamlines" / f"{beamline['beamline_id']}.json", beamline)


def sum_energy(rows: list[dict[str, Any]]) -> dict[str, float]:
    keys = ["attention", "compute", "risk", "artifact", "coordination", "total"]
    return {k: round(sum(float(r.get("energy", {}).get(k, 0.0)) for r in rows), 4) for k in keys}


def top_terms(rows: list[dict[str, Any]], n: int) -> list[str]:
    c = Counter()
    for row in rows:
        c.update(terms_for(row.get("text", "")))
    return [t for t, _ in c.most_common(n)]


def terms_for(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text.lower()) if t.lower() not in STOPWORDS and len(t) > 2]


def shannon(values: list[float]) -> float:
    total = sum(v for v in values if v > 0)
    if total <= 0:
        return 0.0
    entropy = 0.0
    for v in values:
        if v <= 0:
            continue
        p = v / total
        entropy -= p * math.log2(p)
    return entropy


def universal_spread(suns: list[dict[str, Any]]) -> dict[str, Any]:
    if len(suns) < 2:
        return {"spread": 0.0, "pairs": []}
    pairs = []
    for i, a in enumerate(suns):
        for b in suns[i+1:]:
            dist = sun_distance(a, b)
            pairs.append({"a": a["sun_id"], "b": b["sun_id"], "distance": round(dist, 4)})
    return {"spread": round(sum(p["distance"] for p in pairs) / len(pairs), 4), "pairs": sorted(pairs, key=lambda x: x["distance"], reverse=True)[:25]}


def sun_distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    keys = ["attention", "compute", "risk", "artifact", "coordination"]
    av = [float(a.get("energy_vector", {}).get(k, 0.0)) for k in keys]
    bv = [float(b.get("energy_vector", {}).get(k, 0.0)) for k in keys]
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(av, bv)))
