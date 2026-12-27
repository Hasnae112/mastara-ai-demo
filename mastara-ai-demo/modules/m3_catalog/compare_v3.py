"""Contrôle public bilingue, sans sauvegarde des pages ni des textes intégraux."""
from datetime import date
import hashlib
import json
from pathlib import Path
import time
from urllib.robotparser import RobotFileParser
import requests
from playwright.sync_api import sync_playwright
from .idarati_connector import visible_text, check_url, BASE
from .idarati_extractor import clean, digest
from .catalog_manager import export_json

OUT = BASE/"idarati_processed"/"audit_v3"
SOURCE = BASE/"m3_catalog"/"metadata_v2.json"


def inspect(page, url, expected, debug=False):
    fr = visible_text(page,url)
    words = [clean(x) for x in fr.splitlines() if clean(x)]
    if digest("\n".join(words)) != expected["fingerprint"]:
        raise ValueError("Texte français modifié, réexaminer la fiche")
    french = words[words.index("Documents requis")+1:words.index("Service chargé de recevoir la demande")]
    time.sleep(2)
    page.get_by_text("Français",exact=True).first.click()
    page.get_by_text("عربية",exact=True).first.click()
    page.locator("h2").filter(has_text="الوثائق المطلوبة").first.wait_for(timeout=18000)
    if page.url.rstrip("/")!=url:
        raise ValueError("Détail redirigé")
    body = page.locator("body").inner_text()
    arabic = body.split("الوثائق المطلوبة",1)[1].split("المصلحة المكلفة",1)[0]
    ar = [clean(x) for x in arabic.splitlines() if clean(x)]
    if not ar or len(ar)>50:
        raise ValueError("Rubrique arabe non délimitée")
    if debug:
        for n,s in enumerate(ar,1):
            print(n,s if len(s)<150 else s[:54]+" ... "+s[-85:],flush=True)
    def metrics(lines):
        return [dict(line=n,length=len(x),sha256=digest(x)) for n,x in enumerate(lines,1)]
    return dict(url=url,date=date.today().isoformat(),fr_sha256=expected["fingerprint"],
                name_ar=page.locator("h1").first.inner_text(),fr=metrics(french),ar=metrics(ar))


def collect(numbers,debug=False):
    records=json.loads(SOURCE.read_bytes())["records"]
    robots = requests.get("https://idarati.ma/robots.txt",timeout=15)
    robots.raise_for_status()
    policy = RobotFileParser()
    policy.parse(robots.text.splitlines())
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        for i in numbers:
            record = records[i-1]
            url = check_url(record["source_url"])
            dest = OUT/f"{i:02}.json"
            with browser.new_context() as ctx:
                page = ctx.new_page()
                page.set_default_timeout(10000)
                if not policy.can_fetch(page.evaluate("navigator.userAgent"),url):
                    raise PermissionError("robots.txt")
                time.sleep(3)
                print("Fiche",i,flush=True)
                try:
                    info = inspect(page,url,record,debug)
                    export_json(dest,info)
                    print(len(info["fr"]),len(info["ar"]),flush=True)
                except Exception as exc:
                    print(type(exc).__name__,str(exc)[:145],flush=True)
                    if "HTTP" in str(exc) or "CAPTCHA" in str(exc):
                        break


if __name__=="__main__":
    import sys
    selection=list(dict.fromkeys(int(k) for k in sys.argv[1:]))
    if not 1<=len(selection)<=5 or not all(1<=i<=20 for i in selection):
        raise SystemExit("Indiquer un à cinq numéros de fiche entre 1 et 20")
    collect(selection)
