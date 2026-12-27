"""Consultation limitée des fiches visibles, sans point d'accès privé."""
import argparse
from datetime import date
import logging
from pathlib import Path
import re
import time
from urllib.robotparser import RobotFileParser
import requests
from .idarati_extractor import extract_procedure
from .validator import Record, validate_procedure
from .public_facts import reduce_public

BASE = Path(__file__).resolve().parents[2] / "data"
WORK = BASE / "idarati_processed"
PREFIX = "https://idarati.ma/idarati-procedures/procedures/procedure/"
EXAMPLES = [PREFIX + x for x in ["c4d8cb86-2184-4ebd-9f7e-4cc22f4f7290","c430f1e6-bc5b-4e08-8909-5145b01feb4a","a7efb3a8-1ef0-4e36-a0b2-cc1bc1482127","a9b06ee6-1231-4a97-87a8-2099fd5fe352","e814b93c-d906-4cee-a66c-cf40628d9dd5"]]
LOG = logging.getLogger("idarati")
LIST = "https://idarati.ma/idarati-procedures/procedures/"


def search(query):
    """Une page de résultats, aucune visite automatique des fiches."""
    from playwright.sync_api import sync_playwright
    if len(query.strip()) < 3:
        raise ValueError("Saisir au moins trois caractères")
    r = requests.get("https://idarati.ma/robots.txt", timeout=15)
    r.raise_for_status()
    policy = RobotFileParser()
    policy.parse(r.text.splitlines())
    with sync_playwright() as engine:
        with engine.chromium.launch(channel="chrome", headless=True) as browser:
            page = browser.new_page()
            if not policy.can_fetch(page.evaluate("navigator.userAgent"), LIST):
                raise PermissionError("Accès exclu par robots.txt")
            page.goto(LIST, wait_until="domcontentloaded", timeout=30000)
            links = page.locator('a[href*="/procedure/"]')
            links.first.wait_for(timeout=16000)
            page.wait_for_timeout(2500)
            before = links.all_text_contents()
            box = page.get_by_placeholder("Recherche par Mot-clé")
            box.fill(query.strip())
            box.press("Enter")
            for _ in range(12):
                page.wait_for_timeout(750)
                current = links.all_text_contents()
                if current and current != before:
                    return [(a.inner_text(),check_url(a.evaluate("e=>e.href"))) for a in links.all()[:10]]
            raise ValueError("Résultats vides ou non actualisés, vérifier manuellement la recherche")


def check_url(url):
    if not re.fullmatch(re.escape(PREFIX) + r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}/?", url):
        raise ValueError("URL de fiche publique Idarati attendue")
    return url.rstrip("/")


def visible_text(page, url):
    response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
    if not response or response.status >= 400:
        raise ValueError(f"HTTP {response.status if response else 'inconnu'}")
    if page.url.rstrip("/") != url:
        raise ValueError("Redirection, fiche non confirmée")
    page.locator("h2").filter(has_text="Documents requis").first.wait_for(timeout=18000)
    refuse = page.get_by_text("Je refuse", exact=True)
    if refuse.count() and refuse.first.is_visible():
        refuse.first.click(timeout=2500)
    acts = page.get_by_role("button", name="Actes légaux")
    if acts.count() and acts.first.is_visible():
        acts.first.click(timeout=3500)
        page.wait_for_timeout(650)
    body = page.locator("body").inner_text()
    title = page.locator("h1").first.inner_text().strip()
    start = body.find(title, body.find(title) + len(title))
    if start < 0:
        start = body.index(title)
    return body[start:].split("Nous contacter")[0].strip()


def import_procedures(urls, refresh=False, work=WORK, offline=False):
    if offline and refresh:
        raise ValueError("Choisir --offline ou --refresh")
    todo = list(dict.fromkeys(check_url(u) for u in urls))
    if not 1 <= len(todo) <= 5:
        raise ValueError("Entre une et cinq fiches par lancement")
    cache = work / "cache"
    cache.mkdir(exist_ok=True, parents=True)
    records, errors = [], []
    from contextlib import ExitStack
    with ExitStack() as stack:
        page = None
        for url in todo:
            path = cache / (url.split("/")[-1] + ".json")
            try:
                if not refresh and path.is_file():
                    item = validate_procedure(Record.model_validate_json(path.read_bytes()))
                    if item.source_url == url and (offline or (date.today()-item.retrieved).days in range(7)):
                        records.append(item)
                        LOG.info("Cache %s", url)
                        continue
                if offline:
                    raise FileNotFoundError("Aucun cache utilisable pour cette fiche")
                if page is None:
                    from playwright.sync_api import sync_playwright
                    robots = requests.get("https://idarati.ma/robots.txt", timeout=15)
                    robots.raise_for_status()
                    policy = RobotFileParser()
                    policy.parse(robots.text.splitlines())
                    engine = stack.enter_context(sync_playwright())
                    browser = stack.enter_context(engine.chromium.launch(channel="chrome", headless=True))
                    page = browser.new_page()
                    page.set_default_timeout(9000)
                if not policy.can_fetch(page.evaluate("navigator.userAgent"), url):
                    raise PermissionError("Accès exclu par robots.txt")
                time.sleep(3)
                LOG.info("Lecture %s", url)
                content = visible_text(page, url)
                item = extract_procedure(content, reference="Idarati • fiche publique FR • Documents requis",
                                         url=url, method="Chrome / Playwright, texte visible")
                item = reduce_public(item, cache / "mtnra.xlsx")
                tmp = path.with_suffix(".tmp")
                tmp.write_text(item.model_dump_json(indent=2), "utf8")
                tmp.replace(path)
                records.append(item)
            except Exception as exc:
                message = f"{type(exc).__name__}: {str(exc)[:320]}"
                LOG.warning("%s %s", url, message)
                errors.append(dict(input=url, error=message))
                if any(s in message for s in ("HTTP 403", "HTTP 401", "HTTP 429", "robots.txt", "CAPTCHA")):
                    break
    return records, errors


def import_procedure(url, **kwargs):
    records, errors = import_procedures([url], **kwargs)
    if errors:
        raise ValueError(errors[0]["error"])
    return records[0]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*")
    parser.add_argument("--examples", action="store_true")
    parser.add_argument("--search")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if args.search:
        for name, url in search(args.search):
            print(name, url, sep="\n")
        raise SystemExit()
    items, errors = import_procedures(EXAMPLES if args.examples else args.urls, args.refresh, offline=args.offline)
    from .catalog_manager import update_catalog
    print(update_catalog(items, errors, publish=args.publish))
    raise SystemExit(int(bool(errors)))
