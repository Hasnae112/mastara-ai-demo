"""Génère l'index de traçabilité hors ligne depuis le même catalogue que les deux espaces."""
from html import escape
from pathlib import Path
from backend import official
from modules.m3_verification.presentation import condition_text

PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Idarati · Sources et pièces | MASTARA AI</title>
<style>
body{font:16px/1.5 system-ui;color:#173831;background:#f5f8f7;margin:0}
main{max-width:1050px;margin:3em auto;padding:0 1em}h1{line-height:1.12;letter-spacing:-.035em}
a,strong,summary{color:#00614e}summary{cursor:pointer;font-weight:650;padding:1em}
details{background:white;margin:.7em 0;border:1px solid #c6d8d1;border-radius:10px}
article{padding:0 1em 1em}table{border-collapse:collapse;width:100%;font-size:.92em}
td,th{vertical-align:top;text-align:left;padding:.65em;border-bottom:1px solid #dde6e2}
th{background:#eff5f1}small{display:block;overflow-wrap:anywhere;color:#49615d}
.warn{background:#fff3da;color:#784309}input,button{font:inherit;background:white;color:inherit;border:1px solid #9abbb0;border-radius:6px;padding:.55em}
input{width:min(80%,29em)}button{cursor:pointer}header{margin-bottom:1.8em}
@media print{input,button{display:none}details{break-before:page}}
</style><main><header><strong>MASTARA AI / Registre des sources</strong>
<h1>Les pièces demandées par Idarati</h1>
<p>Relecture du 20 décembre 2026. Les liens ouvrent les fiches officielles. Les intitulés ci-dessous sont des synthèses de travail. Les numéros renvoient aux lignes de la rubrique « Documents requis », intertitres compris.</p>
<p>Une alternative dépend de vos réponses. Les lignes à confirmer sont exclues du calcul automatique. Les réponses à plusieurs questions peuvent être liées. Vérifiez votre situation dans le questionnaire.</p>
<input type="search" aria-label="Rechercher" placeholder="Procédure, pièce, administration…" id="search">
<button id="expand">Tout ouvrir</button> <span id="count" aria-live="polite"></span></header>"""
END = """</main><script>
const rows=[...document.querySelectorAll('details')], search=document.querySelector('#search'),
expand=document.querySelector('#expand'),count=document.querySelector('#count');
const norm=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
function update(){for(const row of rows)row.hidden=!norm(row.textContent).includes(norm(search.value.trim()));
count.textContent=rows.filter(r=>!r.hidden).length+' fiches';}
search.oninput=update;update();
expand.onclick=()=>{const open=rows.some(r=>!r.hidden&&!r.open);for(const row of rows)if(!row.hidden)row.open=open;
expand.textContent=open?'Tout fermer':'Tout ouvrir';};
</script></html>"""


def render():
    catalog, data = official.snapshot({})
    if catalog.messages or len(data) != 20:
        raise ValueError(catalog.messages)
    out = [PAGE]
    for index, (key, (p, *_)) in enumerate(data.items(), 1):
        info = official.record(key, data)
        docs = {d.document_id: d for d in p.documents}
        out.append(f'<details><summary>{index:02} · {escape(p.name)}</summary><article>'
                   f'<p dir="rtl" lang="ar">{escape(p.name_ar or "")}</p>'
                   f'<strong>{escape(p.administration)}</strong> · Délai indiqué {escape(p.delay or "non précisé")}<br>'
                   f'<a href="{escape(p.source_url)}" target="_blank" rel="noopener noreferrer">Consulter la fiche officielle</a>'
                   f'<small>Contrôle UTC {escape(info["checked"])} · SHA-256 {info["fingerprint"]}</small>'
                   '<table><thead><tr><th>Ligne</th><th>Pièce ou rubrique</th><th>Application</th></tr></thead><tbody>')
        for line in info["documents"]:
            n = line["line"]
            if line["status"] == "heading":
                out.append(f'<tr><th>{n}</th><th colspan="2">{escape(line["text"])}</th></tr>')
            elif line["status"] == "confirm":
                out.append(f'<tr class="warn"><td>{n}</td><td>{escape(line["text"])}</td>'
                           f'<td>À confirmer. {escape(line["reason"])}</td></tr>')
            else:
                for code in line["document_ids"]:
                    d = docs[code]
                    status = condition_text(p, d) if d.condition else "Obligatoire" if d.mandatory else ""
                    if not d.mandatory:
                        status = "Facultative. " + status
                    out.append(f'<tr><td>{n}</td><td>{escape(d.name)}<small>{escape(d.help or "")}</small></td>'
                               f'<td>{escape(status)}</td></tr>')
        out.append('</tbody></table>')
        for note in p.notes:
            out.append(f'<small>{escape(note)}</small>')
        out.append('</article></details>')
    return "".join([*out, END])


if __name__ == "__main__":
    (Path(__file__).resolve().parents[1]/"docs/PIECES_IDARATI.html").write_text(render(), encoding="utf8")
