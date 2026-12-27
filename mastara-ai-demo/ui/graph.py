"""Graphe interactif des dépendances, rangé par administration.

Fichier HTML autonome (aucune bibliothèque distante) : glisser pour déplacer, molette ou
boutons pour zoomer, clic sur une procédure pour isoler ses liens et lire son détail.
Le graphe affiche ce que M2 a calculé ; il ne détecte rien lui-même.
"""
from __future__ import annotations

import json
from collections import defaultdict

import networkx as nx

WIDTH, HEIGHT, GAP_X, GAP_Y, HEAD, PAD, COLUMNS = 220, 62, 70, 20, 40, 22, 4


def _columns(nodes: list[str], edges: list[tuple[str, str]]) -> dict[str, int]:
    """Colonne de chaque procédure : un prérequis est placé à gauche de ce qui en dépend."""
    graph = nx.DiGraph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from((a, b) for a, b in edges if a in graph and b in graph)
    groups = nx.condensation(graph)
    start: dict[int, int] = {}
    columns: dict[str, int] = {}
    for group in nx.topological_sort(groups):
        members = sorted(groups.nodes[group]["members"])
        start[group] = max((start[p] + len(groups.nodes[p]["members"])
                            for p in groups.predecessors(group)), default=0)
        for offset, node in enumerate(members):  # une boucle s'étale sur plusieurs colonnes
            columns[node] = start[group] + offset
    return columns


def layout(nodes: list[dict], edges: list[list[str]]) -> tuple[dict, list[dict], int, int]:
    """Position de chaque nœud et cadre de chaque administration."""
    linked = {n for edge in edges for n in edge[:2]}
    columns = _columns([n["id"] for n in nodes], [(e[0], e[1]) for e in edges])
    lanes: dict[str, list[dict]] = defaultdict(list)
    for node in nodes:
        lanes[node["organism"]].append(node)
    span = max([COLUMNS, *(columns[n] + 1 for n in linked if n in columns)])
    width = PAD * 2 + span * WIDTH + (span - 1) * GAP_X
    positions, frames, y = {}, [], 0
    for organism, members in lanes.items():
        rows: list[set[int]] = []
        for node in sorted(members, key=lambda n: (n["id"] not in linked, columns[n["id"]])):
            fixed = columns[node["id"]] if node["id"] in linked else None
            for index in range(len(members) + 1):
                if index == len(rows):
                    rows.append(set())
                free = [c for c in ([fixed] if fixed is not None else range(span)) if c not in rows[index]]
                if free:
                    rows[index].add(free[0])
                    positions[node["id"]] = (PAD + free[0] * (WIDTH + GAP_X),
                                             y + HEAD + index * (HEIGHT + GAP_Y))
                    break
        height = HEAD + len(rows) * (HEIGHT + GAP_Y) - GAP_Y + PAD
        frames.append({"name": organism, "y": y, "h": height})
        y += height + 18
    return positions, frames, width, y


_PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;font-family:"Source Sans","Source Sans 3","Segoe UI",system-ui,sans-serif;color:#243B53;background:#fff}
#box{position:relative;height:100vh;border:1px solid #DCE4E1;border-radius:12px;overflow:hidden;background:#FBFCFC}
svg{width:100%;height:100%;display:block;cursor:grab;touch-action:none}svg.drag{cursor:grabbing}
.lane rect{fill:#fff;stroke:#DCE4E1}.lane text{font-size:14px;font-weight:650;fill:#475569}
.card{width:100%;height:100%;border:1.5px solid #B9C8C3;border-radius:8px;background:#fff;padding:6px 10px 6px 12px;font-size:13px;line-height:1.28;cursor:pointer;display:flex;gap:8px;align-items:center}
.card span{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;color:#102A43}
.card i{flex:none;width:10px;height:10px;border-radius:50%;border:2px solid #7A8B99}.card.validated i{background:#16794B;border-color:#16794B}
.card.critical{border:2.5px solid #B4233A;background:#FFF7F8}.card.high{border:2.5px solid #A15C00;background:#FFFBF4}.card.medium{border:2.5px solid #4B4F9E}
g.node:focus{outline:none}g.node:focus .card{outline:3px solid #E0B458}
path.e{fill:none;stroke:#5F7386;stroke-width:1.8}path.e.cycle{stroke:#B4233A;stroke-width:3}path.e.relation{stroke:#8496A5;stroke-dasharray:5 5}
.dim{opacity:.16}.node,.e{transition:opacity .12s}
#tools{position:absolute;top:12px;right:12px;display:flex;gap:6px}#tools button{width:36px;height:36px;border:1px solid #B8C7C3;background:#fff;border-radius:8px;font-size:18px;color:#102A43;cursor:pointer}
#tools button:hover{border-color:#006B54;background:#E6F1ED}#tools button:focus-visible{outline:3px solid #E0B458}
#info{position:absolute;left:12px;bottom:12px;width:min(400px,calc(100% - 24px));max-height:60%;overflow:auto;background:#fff;border:1px solid #C5D2CE;border-radius:10px;padding:14px 16px;box-shadow:0 6px 24px rgba(16,42,67,.12);font-size:14px;line-height:1.45}
#info[hidden]{display:none}#info h3{margin:0 24px 4px 0;font-size:16px;color:#102A43}#info p{margin:4px 0}#info ul{margin:4px 0;padding-left:18px}#info .x{position:absolute;top:8px;right:8px;border:0;background:none;font-size:20px;cursor:pointer;color:#475569}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head><body><div id="box"><svg role="group" aria-label="Graphe des dépendances entre procédures"><defs>
<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" fill="#5F7386"/></marker>
<marker id="b" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0 10 5 0 10z" fill="#B4233A"/></marker></defs><g id="world"></g></svg>
<div id="tools"><button id="in" aria-label="Agrandir">+</button><button id="out" aria-label="Réduire">−</button><button id="fit" aria-label="Tout afficher">⤢</button></div><div id="info" hidden></div></div>
<script>
const D=__DATA__,W=__W__,H=__H__,NS='http://www.w3.org/2000/svg',svg=document.querySelector('svg'),world=document.getElementById('world'),info=document.getElementById('info');
const make=(n,a,p)=>{const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);p.appendChild(e);return e};
const by=Object.fromEntries(D.nodes.map(n=>[n.id,n]));
D.frames.forEach(f=>{const g=make('g',{class:'lane'},world);make('rect',{x:0,y:f.y,width:D.width,height:f.h,rx:12},g);make('text',{x:22,y:f.y+26},g).textContent=f.name.length>95?f.name.slice(0,94)+'…':f.name;make('title',{},g).textContent=f.name});
D.edges.forEach(e=>{const a=by[e.a],b=by[e.b],y1=a.y+H/2,y2=b.y+H/2;let d;
 if(b.x>a.x){const x1=a.x+W,c=Math.max(30,(b.x-x1)/2);d=`M${x1} ${y1}C${x1+c} ${y1} ${b.x-c} ${y2} ${b.x} ${y2}`}
 else if(b.x===a.x){const x=a.x+W;d=`M${x} ${y1}C${x+46} ${y1} ${x+46} ${y2} ${x} ${y2}`}
 else{const x1=a.x+W/2,x2=b.x+W/2,y=Math.max(a.y,b.y)+H+26;d=`M${x1} ${a.y+H}C${x1} ${y} ${x2} ${y} ${x2} ${b.y+H}`}
 e.el=make('path',{class:'e '+e.kind,d,'marker-end':e.kind==='cycle'?'url(#b)':'url(#a)'},world);make('title',{},e.el).textContent=e.title});
D.nodes.forEach(n=>{const g=make('g',{class:'node',tabindex:0,role:'button','aria-label':n.name},world);n.el=g;
 const f=make('foreignObject',{x:n.x,y:n.y,width:W,height:H},g),c=document.createElement('div');c.className='card '+n.status+' '+n.severity;c.title=n.name;
 const i=document.createElement('i'),s=document.createElement('span');s.textContent=n.name;c.append(i,s);f.appendChild(c);
 g.addEventListener('click',()=>{if(!moved)pick(n)});g.addEventListener('keydown',k=>{if(k.key==='Enter'||k.key===' '){k.preventDefault();pick(n)}})});
function pick(n){const near=new Set([n.id]);D.edges.forEach(e=>{const on=e.a===n.id||e.b===n.id;e.el.classList.toggle('dim',!on);if(on){near.add(e.a);near.add(e.b)}});
 D.nodes.forEach(m=>m.el.classList.toggle('dim',!near.has(m.id)));info.replaceChildren();
 const add=(t,x,p=info)=>{const e=document.createElement(t);e.textContent=x;p.appendChild(e);return e};
 const x=add('button','×');x.className='x';x.setAttribute('aria-label','Fermer');x.onclick=clear;add('h3',n.name);add('p',n.organism);add('p',n.status==='validated'?'Procédure validée':'Brouillon');
 const list=(t,v)=>{if(v.length){add('b',t);const u=add('ul','');v.forEach(z=>add('li',z,u))}};
 const rel=e=>e.kind==='relation',to=D.edges.filter(e=>e.b===n.id),of=D.edges.filter(e=>e.a===n.id);
 list('Dépend de',to.filter(e=>!rel(e)).map(e=>by[e.a].name));list('Nécessaire pour',of.filter(e=>!rel(e)).map(e=>by[e.b].name));
 list('Relations relevées, non contraignantes',[...to.filter(rel).map(e=>by[e.a].name),...of.filter(rel).map(e=>by[e.b].name)]);list('Anomalies',n.anomalies);info.hidden=false}
function clear(){info.hidden=true;document.querySelectorAll('.dim').forEach(e=>e.classList.remove('dim'))}
let k=1,tx=0,ty=0,from=null,moved=false;const apply=()=>world.setAttribute('transform',`translate(${tx} ${ty}) scale(${k})`);
function fit(){const r=svg.getBoundingClientRect();if(!r.width)return;k=Math.min(1.15,(r.width-32)/D.width);k=Math.max(k,.45);tx=Math.max(16,(r.width-D.width*k)/2);ty=16;apply()}
function zoom(f,x,y){const n=Math.min(2.5,Math.max(.25,k*f));tx=x-(x-tx)*n/k;ty=y-(y-ty)*n/k;k=n;apply()}
const mid=f=>{const r=svg.getBoundingClientRect();zoom(f,r.width/2,r.height/2)};
document.getElementById('in').onclick=()=>mid(1.25);document.getElementById('out').onclick=()=>mid(.8);document.getElementById('fit').onclick=()=>{clear();fit()};
svg.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.metaKey){ty-=e.deltaY;tx-=e.deltaX;apply()}else{const r=svg.getBoundingClientRect();zoom(e.deltaY<0?1.12:.89,e.clientX-r.left,e.clientY-r.top)}e.preventDefault()},{passive:false});
svg.addEventListener('pointerdown',e=>{from=[e.clientX-tx,e.clientY-ty,e.clientX,e.clientY];moved=false});
window.addEventListener('pointermove',e=>{if(!from)return;if(Math.hypot(e.clientX-from[2],e.clientY-from[3])>4)moved=true;if(moved){svg.classList.add('drag');tx=e.clientX-from[0];ty=e.clientY-from[1];apply()}});
window.addEventListener('pointerup',()=>{from=null;svg.classList.remove('drag')});
svg.addEventListener('click',e=>{if(!moved&&!e.target.closest('.node'))clear()});document.addEventListener('keydown',e=>{if(e.key==='Escape')clear()});
new ResizeObserver(fit).observe(svg);fit();
</script></body></html>"""


def build(nodes: list[dict], edges: list[list[str]], relations: list[list[str]], cycles: list[list[str]],
          anomalies: dict[str, list[tuple[str, str]]]) -> tuple[str, int]:
    """HTML du graphe et hauteur conseillée.

    nodes : {id, name, status, organism} ; edges : [prérequis, procédure] venant de M2 ;
    relations : même forme, relevées dans le catalogue et non contraignantes ;
    cycles : identifiants dans l'ordre de la boucle ; anomalies : id vers [(gravité, texte)].
    """
    known = {n["id"] for n in nodes}
    real = {tuple(e[:2]) for e in edges}
    loop = {(c[i], c[(i + 1) % len(c)]) for c in cycles for i in range(len(c))}
    extra = [e for e in relations if tuple(e) not in real and set(e) <= known]
    positions, frames, width, height = layout(nodes, [*edges, *extra])
    rank = ["critical", "high", "medium", "low"]
    data = {
        "width": width, "frames": frames,
        "nodes": [{**n, "x": positions[n["id"]][0], "y": positions[n["id"]][1],
                   "severity": min((s for s, _ in anomalies.get(n["id"], [])), key=rank.index, default=""),
                   "anomalies": [text for _, text in anomalies.get(n["id"], [])]} for n in nodes],
        "edges": [{"a": a, "b": b, "kind": "cycle" if (a, b) in loop else "",
                   "title": "Dépendance dans une boucle" if (a, b) in loop else "Prérequis"}
                  for a, b in edges]
        + [{"a": a, "b": b, "kind": "relation", "title": "Relation relevée, non contraignante"}
           for a, b in extra]}
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = (_PAGE.replace("__W__", str(WIDTH)).replace("__H__", str(HEIGHT)).replace("__DATA__", payload))
    return page, min(720, max(300, int(height * .95) + 40))
