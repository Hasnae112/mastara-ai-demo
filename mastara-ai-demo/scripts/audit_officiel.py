"""Relire les fiches publiques d'Aya sans écrire dans le catalogue."""
import json
import hashlib
import argparse
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.robotparser import RobotFileParser
import requests
from playwright.sync_api import sync_playwright
from modules.m3_catalog.idarati_connector import check_url, visible_text
from modules.m3_catalog.idarati_extractor import extract_procedure, clean, sections

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "controle_idarati"


def run(only=None):
    rows = json.loads((ROOT/"data/catalog_complet/metadata_v2.json").read_bytes())["records"]
    OUT.mkdir(exist_ok=True)
    robots = requests.get("https://idarati.ma/robots.txt", timeout=15)
    robots.raise_for_status()
    policy = RobotFileParser()
    policy.parse(robots.text.splitlines())
    with sync_playwright() as engine, engine.chromium.launch(channel="chrome", headless=True) as browser:
        page = browser.new_page()
        page.set_default_timeout(9000)
        for row in rows:
            if only and row["procedure_id"] != only:
                continue
            url = check_url(row["source_url"])
            assert row["procedure_id"] == "IDR_" + url.split("/")[-1]
            if not policy.can_fetch(page.evaluate("navigator.userAgent"), url):
                raise PermissionError("robots.txt")
            time.sleep(3)
            result = dict(url=url, checked=datetime.now(timezone.utc).isoformat())
            try:
                body = visible_text(page, url)
                record = extract_procedure(body, reference="Idarati FR", url=url, method="Chrome, texte visible")
                lines = sections([clean(x) for x in body.splitlines() if clean(x)])["documents"]
                result.update(fingerprint=record.fingerprint, title=record.name_fr,
                              administration=record.administration, delay=record.delay, fees=record.fees,
                              documents=[dict(line=f"Documents requis, ligne {n}", text=text)
                                         for n, text in enumerate(lines, 1)])
            except Exception as exc:
                result["error"] = str(exc)[:220]
            print(row["procedure_id"],result.get("error",result.get("fingerprint")==row["fingerprint"]),flush=True)
            target = OUT / (row["procedure_id"]+".json")
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
            if any(x in result.get("error","") for x in ("HTTP 403","HTTP 401","HTTP 429","CAPTCHA")):
                break


def row_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def publish():
    """Exporter les preuves, sans le texte intégral du portail."""
    base = ROOT / "data/catalog_complet"
    records = json.loads((base/"metadata_v2.json").read_bytes())["records"]
    output = ROOT / "data/idarati_complements/provenance.json"
    procedures = {p["procedure_id"]: p for p in json.loads((base/"procedures_v2.json").read_bytes())["procedures"]}
    sources = {p["procedure_id"]: p for p in json.loads((base/"sources_v2.json").read_bytes())["sources"]}
    evidence = {}
    for row in records:
        key = row["procedure_id"]
        check = json.loads((OUT/(key+".json")).read_bytes())
        if (check.get("fingerprint") != row["fingerprint"] or check["url"] != check_url(row["source_url"])
                or check["title"] != row["name_fr"] or check["administration"] != row["administration"]
                or key != "IDR_" + check["url"].split("/")[-1]):
            raise ValueError(f"Relecture requise pour {key}. Publication annulée.")
        lines = {}
        for n, doc in enumerate(check["documents"], 1):
            if int(doc["line"].split()[-1]) != n:
                raise ValueError(f"Numérotation discontinue pour {key}")
            lines[str(n)] = {"heading": doc["text"].endswith(":"),
                             "sha256": hashlib.sha256(doc["text"].encode()).hexdigest()}
        evidence[key] = {k: check[k] for k in ("url", "checked", "fingerprint")}
        evidence[key]["lines"] = lines
        evidence[key]["catalog_hash"] = row_hash([procedures[key], sources[key], row])
    if len(evidence) != 20:
        raise ValueError("Contrôle incomplet")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(evidence, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if args.publish:
        publish()
    else:
        run(args.only)
