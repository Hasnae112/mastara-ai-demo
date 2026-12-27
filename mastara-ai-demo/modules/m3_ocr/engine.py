"""Tesseract local par flux binaires. Aucune écriture des pages sur disque."""
from io import BytesIO
from pathlib import Path
import os
import shutil
import subprocess
import time

from PIL import ImageOps, ImageFilter, ImageStat
from .text import classify

MODELS = Path(__file__).resolve().parents[2] / "data/ocr_models"


def executable():
    explicit = os.environ.get("MASTARA_TESSERACT")
    if explicit:
        return explicit
    for folder in ("ProgramFiles", "ProgramFiles(x86)"):
        path = Path(os.environ.get(folder, "C:/Program Files"))/"Tesseract-OCR/tesseract.exe"
        if path.is_file():
            return str(path)
    return shutil.which("tesseract")


def missed_lines(image, boxes):
    # Regrouper les rangées sombres hors des mots trouvés par Tesseract.
    mask = image.point(lambda v: 255 if v < 145 else 0)
    for x,y,w,h in boxes:
        mask.paste(0,(max(0,x-6),max(0,y-6),x+w+6,y+h+6))
    _, rows = mask.getprojection()
    groups = []
    for y,ink in enumerate(rows):
        if not ink:
            continue
        if not groups or y-groups[-1][1] > 10:
            groups.append([y,y])
        groups[-1][1] = y
    for y,end in groups:
        if not 14 <= end-y <= 140:
            continue
        x,_,right,_ = mask.crop((0,y,image.width,end+1)).getbbox()
        if 2*(end-y) < right-x < image.width*.95:
            yield ImageOps.expand(image.crop((x,y,right,end+1)),20,255)


def read_words(cmd, models, langs, image, mode, deadline):
    left = deadline-time.monotonic()
    if left<=0:
        raise subprocess.TimeoutExpired("ocr",0)
    buf = BytesIO()
    image.save(buf,format="PNG")
    proc = subprocess.run([cmd,"stdin","stdout","--tessdata-dir",str(models),
        "-l","+".join(langs),"--psm",str(mode),"--oem","1","--dpi","300",
        "-c","tessedit_create_tsv=1"],input=buf.getvalue(),stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,timeout=min(12,left),check=True,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
        env={**os.environ,"OMP_THREAD_LIMIT":"1"})
    lines, scores, boxes = {}, [], []
    for line in proc.stdout.decode("utf8","replace").splitlines():
        cells = line.split("\t",11)
        if len(cells)!=12 or cells[0]!="5" or not cells[11].strip():
            continue
        lines.setdefault(tuple(cells[1:5]),[]).append(cells[11])
        scores.append(float(cells[10]))
        boxes.append(tuple(map(int,cells[6:10])))
    return "\n".join(" ".join(words) for words in lines.values()),scores,boxes


def recognize(image, deadline, models=MODELS):
    cmd = executable()
    if not cmd:
        return "", None, 0, [], ["engine_missing"]
    langs = [l for l in ("fra","ara") if (models/(l+".traineddata")).is_file()]
    if not langs:
        return "", None, 0, [], ["models_missing"]
    warnings = ["partial_languages"] if len(langs)<2 else []
    gray = image.convert("L")
    if ImageStat.Stat(gray).stddev[0] < 3:
        return "", None, 0, warnings+["no_readable_text"], []
    gray = ImageOps.autocontrast(gray)
    gray.thumbnail((2600,2600))
    if max(gray.size)<1100:
        gray = gray.resize((gray.width*2,gray.height*2))
    gray = gray.filter(ImageFilter.UnsharpMask(radius=1,percent=90,threshold=3))
    best = ("",None,0)
    rank = -1
    best_data = None
    for angle in (0,90,270,180):
        canvas = gray.rotate(angle,expand=True)
        try:
            text,scores,boxes = read_words(cmd,models,langs,canvas,6,deadline)
        except subprocess.TimeoutExpired:
            return "",None,0,warnings,["timeout"]
        except (OSError,subprocess.CalledProcessError,ValueError):
            return "",None,0,warnings,["engine_failed"]
        if not scores:
            continue
        score = round(sum(scores)/len(scores),1)
        quality = score + min(len(scores),10) + (25 if classify(text) else 0)
        if quality>rank:
            best,rank=(text,score,angle),quality
            best_data = canvas,scores,boxes
        if score>=80 and len(scores)>=4 and classify(text):
            break
    text,score,angle = best
    if best_data and score>=75:
        from itertools import islice
        canvas,scores,boxes = best_data
        for region in islice(missed_lines(canvas,boxes),2):
            try:
                extra,conf,_ = read_words(cmd,models,langs,region,13,deadline)
            except (subprocess.SubprocessError,OSError,ValueError):
                warnings.append("partial_ocr")
                break
            if conf and min(conf)>=75 and classify(extra) and extra not in text:
                text += "\n"+extra
                scores.extend(conf)
                warnings.append("recovered_line")
        score = round(sum(scores)/len(scores),1)
        if min(scores)<45:
            warnings.append("uncertain_word")
    if score is None or score<75:
        warnings.append("low_confidence")
    if angle:
        warnings.append("rotation_applied")
    return text,score,angle,warnings,[]
