"""MIRA Chapter 3 figures: native draw.io cells, static SVG and 3x PNG.

Standard library only. Rendering uses an installed Chromium browser, locally.
Run from the repository root: python docs/diagrams/chapter3/build_diagrams.py
"""

from __future__ import annotations

import base64
import html
import json
import os
import struct
import subprocess
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NAVY = "#203F5A"
INK = "#183449"
MUTED = "#52687A"
COLORS = {"blue": "#EDF5FC", "lavender": "#F2EEFA", "green": "#EEF6F0",
          "yellow": "#FFF8E5", "gray": "#F5F7F9", "white": "#FFFFFF"}
FONT = "Arial, Helvetica, sans-serif"
OVERFLOWS = []
ICONS = {
    "user": '<circle cx="12" cy="7" r="4"/><path d="M4 22v-3a8 8 0 0 1 16 0v3"/>',
    "browser": '<rect x="1" y="3" width="22" height="18" rx="2"/><path d="M1 8h22M5 5.5h.1M8 5.5h.1"/>',
    "server": '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 6h.1M6 18h.1M12 6h6M12 18h6"/>',
    "db": '<ellipse cx="12" cy="5" rx="10" ry="4"/><path d="M2 5v14c0 5 20 5 20 0V5M2 12c0 5 20 5 20 0"/>',
    "model": '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 9h6v6H9zM8 1v4M16 1v4M8 19v4M16 19v4M1 8h4M1 16h4M19 8h4M19 16h4"/>',
    "api": '<path d="m7 5-6 7 6 7M17 5l6 7-6 7M14 2l-4 20"/>',
    "doc": '<path d="M5 1h10l5 5v17H5zM15 1v6h5M8 11h8M8 15h8M8 19h5"/>',
    "process": '<rect x="2" y="3" width="20" height="18" rx="3"/><path d="M6 8h12M6 12h8M6 16h10"/>',
    "check": '<circle cx="12" cy="12" r="10"/><path d="m6 12 4 4 8-9"/>',
    "config": '<path d="M3 5h18M3 12h18M3 19h18"/><circle cx="8" cy="5" r="2" fill="white"/><circle cx="16" cy="12" r="2" fill="white"/><circle cx="10" cy="19" r="2" fill="white"/>',
}


def approx(text, size):
    return sum(0.27 if ch in " il.,:;!|" else 0.85 if ch in "WM@" else
               0.63 if ch.isupper() else 0.52 for ch in text) * size


def wrap(text, width, size):
    result = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = (line + " " + word).strip()
            if line and approx(candidate, size) > width:
                result.append(line)
                line = word
            else:
                line = candidate
        result.append(line)
    return result


class Figure:
    def __init__(self, slug, number, title, height, caption, sources, limitations=()):
        self.slug, self.number, self.title, self.height = slug, number, title, height
        self.caption, self.sources, self.limitations = caption, sources, limitations
        self.shapes, self.edges, self.texts = [], [], []
        self.text(40, 42, f"{number:02}  {title}", 27, bold=True)

    def group(self, key, x, y, w, h, title, color="blue", dashed=False):
        self.shapes.append(dict(id=key, kind="group", x=x, y=y, w=w, h=h,
                                fill=COLORS[color], dashed=dashed))
        self.text(x + 18, y + 29, title, 20, bold=True)

    def card(self, key, x, y, w, h, title, body="", icon="process", color="white", dashed=False,
             title_size=21, size=18.5):
        size = max(size, 20)
        title_size = max(title_size, 20)
        title_lines = wrap(title, w - (75 if icon else 36), title_size)
        body_lines = wrap(body, w - 36, size) if body else []
        self.shapes.append(dict(id=key, kind="card", x=x, y=y, w=w, h=h,
                                fill=COLORS[color], dashed=dashed, icon=icon))
        if not body:
            top = y + h / 2 - (len(title_lines) - 1) * 12
        else:
            top = y + 26
        self.shapes[-1]["icon_y"] = top - 11
        for i, line in enumerate(title_lines):
            self.text(x + (57 if icon else 18), top + i * 25, line, title_size, bold=True, owner=key)
        if body_lines:
            body_top = top + (len(title_lines) - 1) * 25 + 28
            for i, line in enumerate(body_lines):
                self.text(x + 18, body_top + i * 24, line, size, owner=key, color=MUTED)
            if body_top + (len(body_lines) - 1) * 24 + 14 > y + h:
                OVERFLOWS.append(f"{self.slug}/{key}: {body_lines}")

    def diamond(self, key, x, y, w, h, title):
        self.shapes.append(dict(id=key, kind="diamond", x=x, y=y, w=w, h=h,
                                fill=COLORS["yellow"], dashed=False))
        lines = wrap(title, w * 0.70, 19)
        for i, line in enumerate(lines):
            self.text(x + w / 2, y + h / 2 - (len(lines)-1) * 11.5 + i * 23,
                      line, 19, bold=True, anchor="middle", owner=key)

    def text(self, x, y, text, size=18, bold=False, color=INK, anchor="start", owner=None):
        self.texts.append(dict(x=x, y=y, text=text, size=size, bold=bold,
                               color=color, anchor=anchor, owner=owner))

    def edge(self, points, label=None, lx=None, ly=None, dashed=False, both=False):
        self.edges.append(dict(points=points, dashed=dashed, both=both))
        if label:
            for i, line in enumerate(label.split("\n")):
                self.text(lx, ly + i * 21, line, 17.5, anchor="middle", color=MUTED)
                self.texts[-1]["label_background"] = True

    def footer(self, text):
        for i, line in enumerate(wrap(text, 1120, 18)):
            self.text(40, self.height - 35 + 23 * i, line, 18, color=MUTED)

    def validate(self):
        collisions = []
        cards = [s for s in self.shapes if s["kind"] != "group"]
        for i, edge in enumerate(self.edges):
            for p, q in zip(edge["points"], edge["points"][1:]):
                if p[0] != q[0] and p[1] != q[1]:
                    raise ValueError(f"Non-orthogonal edge in {self.slug}: {p}, {q}")
                for c in cards:
                    x0, x1, y0, y1 = c["x"]+3, c["x"]+c["w"]-3, c["y"]+3, c["y"]+c["h"]-3
                    if p[0] == q[0]:
                        hit = x0 < p[0] < x1 and max(min(p[1], q[1]), y0) < min(max(p[1], q[1]), y1)
                    else:
                        hit = y0 < p[1] < y1 and max(min(p[0], q[0]), x0) < min(max(p[0], q[0]), x1)
                    if hit and c["kind"] != "diamond":
                        collisions.append({"edge": i, "card": c["id"], "segment": [p, q]})
        return collisions

    def svg(self):
        esc = html.escape
        output = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{self.height}" viewBox="0 0 1200 {self.height}" role="img" aria-labelledby="title desc">',
                  f'<title id="title">{esc(self.title)}</title><desc id="desc">{esc(self.caption)}</desc>',
                  '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto-start-reverse"><path d="M1 1L7 4L1 7" fill="none" stroke="'+NAVY+'" stroke-width="1.3"/></marker></defs>',
                  '<rect width="1200" height="100%" fill="white"/>']
        for s in self.shapes:
            if s["kind"] == "group":
                dash = ' stroke-dasharray="7 5"' if s["dashed"] else ""
                output.append(f'<rect x="{s["x"]}" y="{s["y"]}" width="{s["w"]}" height="{s["h"]}" rx="12" fill="{s["fill"]}" stroke="{NAVY}" stroke-opacity="0.42" stroke-width="1.2"{dash}/>')
        for e in self.edges:
            path = "M" + " L".join(f"{x},{y}" for x, y in e["points"])
            dash = ' stroke-dasharray="6 5"' if e["dashed"] else ""
            start = ' marker-start="url(#arrow)"' if e["both"] else ""
            output.append(f'<path d="{path}" fill="none" stroke="{NAVY}" stroke-width="1.7" stroke-linejoin="round" marker-end="url(#arrow)"{start}{dash}/>')
        for s in self.shapes:
            if s["kind"] == "group":
                continue
            x, y, w, h = (s[k] for k in ("x", "y", "w", "h"))
            dash = ' stroke-dasharray="6 4"' if s["dashed"] else ""
            if s["kind"] == "diamond":
                output.append(f'<path data-card="{s["id"]}" d="M{x+w/2},{y} L{x+w},{y+h/2} L{x+w/2},{y+h} L{x},{y+h/2} Z" fill="{s["fill"]}" stroke="{NAVY}" stroke-width="1.3"/>')
            else:
                output.append(f'<rect data-card="{s["id"]}" x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{s["fill"]}" stroke="{NAVY}" stroke-width="1.3"{dash}/>')
                if s.get("icon"):
                    output.append(f'<g transform="translate({x+18} {s["icon_y"]}) scale(.92)" fill="none" stroke="{NAVY}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">{ICONS[s["icon"]]}</g>')
        for t in self.texts:
            size, text = t["size"], esc(t["text"])
            if t.get("label_background"):
                w = approx(t["text"], size) + 14
                output.append(f'<rect x="{t["x"]-w/2}" y="{t["y"]-size*.65}" width="{w}" height="{size+7}" rx="3" fill="white"/>')
            owner = f' data-owner="{t["owner"]}"' if t["owner"] else ""
            output.append(f'<text x="{t["x"]}" y="{t["y"]}" dominant-baseline="central" text-anchor="{t["anchor"]}" font-family="{FONT}" font-size="{size}" font-weight="{600 if t["bold"] else 400}" fill="{t["color"]}"{owner}>{text}</text>')
        return "\n".join(output + ["</svg>"])

    def drawio(self):
        doc = ET.Element("mxfile", host="app.diagrams.net", type="device")
        diagram = ET.SubElement(doc, "diagram", name=self.title, id=self.slug)
        model = ET.SubElement(diagram, "mxGraphModel", dx="1200", dy=str(self.height), grid="1", gridSize="10",
                              guides="1", tooltips="1", connect="1", arrows="1", fold="1", page="1",
                              pageScale="1", pageWidth="1200", pageHeight=str(self.height), math="0", shadow="0")
        root = ET.SubElement(model, "root")
        ET.SubElement(root, "mxCell", id="0")
        ET.SubElement(root, "mxCell", id="1", parent="0")
        def vertex(key, value, style, x, y, w, h):
            cell = ET.SubElement(root, "mxCell", id=key, value=value, style=style, vertex="1", parent="1")
            ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h), **{"as": "geometry"})
        for s in self.shapes:
            style = ("rhombus;" if s["kind"] == "diamond" else "rounded=1;arcSize=12;") + f'whiteSpace=wrap;html=0;strokeColor={NAVY};strokeWidth=1.3;fillColor={s["fill"]};'
            if s["dashed"]:
                style += "dashed=1;dashPattern=7 5;"
            if s["kind"] == "group":
                style += "opacity=85;strokeOpacity=42;"
            vertex(s["id"], "", style, s["x"], s["y"], s["w"], s["h"])
            if s.get("icon"):
                svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="{NAVY}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">{ICONS[s["icon"]]}</g></svg>'
                vertex(s["id"]+"_icon", "", "shape=image;aspect=fixed;image=data:image/svg+xml,"+quote(svg, safe="")+";",
                       s["x"]+18, s["icon_y"], 22, 22)
        for i, e in enumerate(self.edges):
            style = f'edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;html=0;endArrow=open;endFill=0;strokeColor={NAVY};strokeWidth=1.7;'
            if e["dashed"]: style += "dashed=1;dashPattern=6 5;"
            if e["both"]: style += "startArrow=open;startFill=0;"
            endpoints = {}
            for endpoint, point in (("source", e["points"][0]), ("target", e["points"][-1])):
                for s in sorted(self.shapes, key=lambda item: item["kind"] == "group"):
                    dx, dy = (point[0] - s["x"]) / s["w"], (point[1] - s["y"]) / s["h"]
                    on_border = (-0.001 <= dx <= 1.001 and -0.001 <= dy <= 1.001
                                 and min(abs(dx), abs(dx-1), abs(dy), abs(dy-1)) < 0.001)
                    if on_border:
                        endpoints[endpoint] = s["id"]
                        prefix = "exit" if endpoint == "source" else "entry"
                        style += f"{prefix}X={dx};{prefix}Y={dy};{prefix}Perimeter=0;"
                        break
            cell = ET.SubElement(root, "mxCell", id=f"edge_{i}", style=style, edge="1", parent="1", **endpoints)
            geo = ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
            for name, point in (("sourcePoint", e["points"][0]), ("targetPoint", e["points"][-1])):
                ET.SubElement(geo, "mxPoint", x=str(point[0]), y=str(point[1]), **{"as": name})
            if len(e["points"]) > 2:
                array = ET.SubElement(geo, "Array", **{"as": "points"})
                for x, y in e["points"][1:-1]: ET.SubElement(array, "mxPoint", x=str(x), y=str(y))
        for i, t in enumerate(self.texts):
            w = max(24, approx(t["text"], t["size"]) + 14)
            x = t["x"] - (w / 2 if t["anchor"] == "middle" else 0)
            style = f'text;html=0;align={"center" if t["anchor"] == "middle" else "left"};verticalAlign=middle;whiteSpace=wrap;rounded=0;strokeColor=none;fillColor={"#FFFFFF" if t.get("label_background") else "none"};fontColor={t["color"]};fontFamily=Arial;fontSize={t["size"]};fontStyle={1 if t["bold"] else 0};spacing=0;'
            vertex(f"text_{i}", t["text"], style, x, t["y"]-t["size"]*.7, w, t["size"]*1.4)
        return ET.tostring(doc, encoding="unicode")


def physical():
    f = Figure("01_physical_deployment", 1, "Physical system deployment", 900,
        "Local deployment of MIRA. One FastAPI process contains a background grading thread; it serves the browser, calls Ollama over HTTP and accesses read-only source databases and writable runtime SQLite files.",
        ["src/ui/__main__.py", "src/ui/routes.py", "src/api/main.py", "src/grading/config.py", "src/grading/qwen_client.py", "src/api/exam_store.py", "src/grading/store.py"],
        ["Loopback addresses describe the default launcher, not an Internet deployment.", "CPU inference is supported; a GPU is optional. The application enforces no RAM/VRAM minimum.", "PCM registry configuration is optional; it does not add a separate database server."])
    f.group("host", 28, 85, 1144, 705, "LOCAL WORKSTATION", "gray", True)
    f.group("client", 60, 140, 1080, 145, "Client interface", "blue")
    f.card("teacher", 85, 189, 190, 66, "Teacher", icon="user")
    f.card("browser", 345, 189, 760, 66, "Browser · HTML / CSS / JavaScript", icon="browser")
    f.edge([(275,222), (345,222)])
    f.group("processes", 60, 345, 1080, 185, "Application processes", "lavender")
    f.card("backend", 85, 390, 485, 122, "FastAPI + Uvicorn", "One FastAPI process with one\nbackground grading thread\nHTTP · 127.0.0.1:8000", "server")
    f.card("ollama", 780, 390, 325, 122, "Local Ollama", "Qwen3 · configurable tag\nHTTP · 127.0.0.1:11434", "model")
    f.edge([(725,255), (725,315), (327,315), (327,390)], "HTTP · teacher bearer token", 510, 315)
    f.edge([(570,451), (780,451)], "HTTP / JSON", 675, 430, both=True)
    f.text(675,483,"POST /api/generate",17,anchor="middle",color=MUTED)
    f.group("files", 60, 550, 1080, 205, "SQLite files · local filesystem", "green")
    cards = [(85,"bank","Question bank","question_bank.db\nRead-only"),
             (350,"profiles","Initial profiles","student_profiles_\nsample.db · read-only"),
             (615,"exams","Exam revisions","exams.db\nRead / write"),
             (880,"grading","Grading + skills","grading.db\nRead / write")]
    for x,key,title,body in cards: f.card(key,x,635,235,110,title,body,"db",title_size=19,size=17.5)
    for x,_,_,_ in cards: f.edge([(327,512),(327,540),(600,540),(600,605),(x+117.5,605),(x+117.5,635)])
    f.text(800,605,"SQLite file access",18,anchor="middle",color=MUTED)
    f.texts[-1]["label_background"] = True
    f.text(60,774,"CPU inference supported · GPU optional · memory needs depend on the selected model tag",18,color=MUTED)
    f.card("registry_note",60,810,1080,52,"Optional assessment: PCM_REGISTRY_FILE + M3 profiles; registry is a JSON configuration.",icon="config",color="yellow",dashed=True,title_size=19)
    return f


def modules():
    f = Figure("02_backend_modules",2,"Backend modules and shared interfaces",1160,
        "Backend modules within a single FastAPI process. API routes coordinate exam generation, grading and configured skill assessment; shared inference clients and SQLite adapters are identified by dependency tags.",
        ["src/api/main.py","src/api/adaptive_generator.py","src/exam_generator/orchestration/exam_service.py","src/exam_generator/adaptation/planner.py","src/grading/service.py","src/grading/engine.py","src/grading/rubric_assessment.py","src/grading/assessment_store.py","src/grading/pcm.py"],
        ["The backend is one process, not three microservices.","Automatic assessment requires a compatible configured registry and M3 profiles.","The legacy explicit-level PCM API remains separate from automatic levels."])
    f.group("api_group",40,90,1120,150,"API / routing layer", "blue")
    f.card("api",70,139,1060,72,"src/api/main.py + src/grading/routes.py", "Teacher auth · schema validation · revision binding · async job endpoints", "api",size=19)
    for x,key,title,color in [(40,"gen_group","Generation","blue"),(425,"grade_group","Grading","lavender"),(810,"assess_group","Assessment","green")]:
        f.group(key,x,300,350,430,title,color)
    f.card("gen_service",65,350,300,112,"AdaptiveExamGenerator", "ExamService\nPlan → construct → assemble", "process",title_size=20)
    f.card("grade_service",450,350,300,112,"GradingService", "One local worker\nGrade, persist, finalize", "process",title_size=20)
    f.card("assess_service",835,350,300,112,"AssessmentStore", "Automatic finalizer\nAfter grading completes", "process",title_size=20)
    f.edge([(600,211),(600,270),(215,270),(215,350)],"request + profile",215,271)
    f.edge([(600,211),(600,350)],"submission",660,279)
    f.edge([(750,406),(835,406)],"auto",792,388)
    f.card("gen_modules",65,515,300,180,"Planner + validators", "Planner / SourceSelector\nTemplateInstantiator\nQuestion / quality validators\nReview + exam store [D]", "check",title_size=20,size=18)
    f.card("grade_modules",450,515,300,180,"Verdict + level engines", "First-error verdict engine\nWhole-answer level engine\nEvidence / arithmetic checks\nGradingStore [D]", "check",title_size=19.5,size=18)
    f.card("assess_modules",835,515,300,180,"PCM + persistence", "Eligible observations + versions\npcm.py: joint EAP / mastery\nassessment_store.py [D]\nNo direct Qwen call", "check",title_size=20,size=18)
    for x in (215,600,985): f.edge([(x,462),(x,515)])
    f.group("shared",40,800,1120,255,"Shared interfaces", "gray")
    f.card("llm_gen",65,850,320,155,"[L] Generation client", "exam_generator/ai/\nqwen_client.py\nTemplate wording only", "model",title_size=20)
    f.card("llm_grade",435,850,330,155,"[L] Grading client", "grading/qwen_client.py\nVerdict and rubric payloads\nLocal Ollama HTTP", "model",title_size=20)
    f.card("data",815,850,320,155,"[D] SQLite access", "Read-only M3 adapters\nSQLiteExamStore\nGradingStore / AssessmentStore", "db",title_size=20,size=18)
    f.edge([(215,695),(215,740),(340,740),(340,850)],"wording requests [L]",340,771)
    f.edge([(600,695),(600,850)],"grading requests [L]",600,771)
    f.edge([(985,695),(985,850)],"evidence + estimates [D]",985,771)
    f.footer("Generation and grading use distinct prompts and clients. Optional routes provide assessment retry and legacy explicit-level PCM.")
    return f


def generation():
    f = Figure("03_exam_generation",3,"Adaptive exam generation and approval",1800,
        "Exam generation from current mastery evidence to an approved revision. Adaptive planning assigns skills and difficulty quotas; deterministic question construction, bounded wording recovery and validation precede explicit teacher approval.",
        ["src/api/main.py","src/api/services.py","src/exam_generator/adaptation/policy.py","src/exam_generator/adaptation/planner.py","src/exam_generator/adaptation/difficulty_allocator.py","src/exam_generator/adaptation/source_selector.py","src/exam_generator/orchestration/exam_service.py","src/exam_generator/orchestration/question_generation.py","src/exam_generator/orchestration/review_service.py"],
        ["No global evidence threshold silently switches an adaptive request into a standard exam.","The default planner uses min_evidence=3 and mastery_target=2.0; both are policy settings.","Non-adaptive generation currently uses FakeExamGenerator and does not call Qwen.","Indirect validation does not prove mathematical semantic equivalence.","Wording attempts, Direct fallback and template exclusion are bounded by a common deadline."])
    f.card("request",370,95,470,65,"Student + exam settings",icon="user")
    f.card("profile",370,205,470,85,"Load current student profile", "Initial M3 data + runtime skill assessments", "db")
    f.diamond("mode",425,335,360,105,"Adaptive mode requested?")
    f.edge([(605,160),(605,205)])
    f.edge([(605,290),(605,335)])
    f.card("standard",50,335,255,140,"Standard / default", "FakeExamGenerator\nStored question assembly\nNo Qwen inference", "doc",title_size=20)
    f.edge([(425,387.5),(305,387.5)],"No",362,369)
    f.card("classify",370,485,470,150,"Classify each skill", "NO_DATA: n = 0\nPARTIAL: 0 < n < 3\nWEAK: n ≥ 3 and mastery < 2.0\nACHIEVED: n ≥ 3 and mastery ≥ 2.0", "process")
    f.edge([(605,440),(605,485)],"Yes",640,463)
    f.card("strategy",370,680,470,95,"Choose strategy + target skills", "Up to two weakest skills → focused practice\nOtherwise: diagnostic or advanced review", "process",size=18)
    f.card("quotas",370,820,470,95,"Allocate skill × difficulty quotas", "Teacher totals, or mastery-band weights\nLargest remainder + coordinated min-cost flow", "process",size=18)
    f.card("select",370,960,470,95,"Select unique question sources", "Question bank + template instances\nMin-cost assignment with finite fallback", "db")
    f.card("construct",370,1100,470,105,"Construct the selected questions", "Stored item: unchanged; no model\nTemplate: deterministic math + Qwen wording", "model")
    f.card("validate",370,1250,470,95,"Validate and assemble full exam", "Question / source / quota checks\nQuality report; no partial exam is saved", "check")
    f.card("draft",370,1390,470,110,"Save draft → teacher clicks Approve", "Review / rubric edits are optional\nBackend validates the current revision", "doc",title_size=20)
    f.diamond("gate",425,1540,360,105,"Revision + Quality Gate pass?")
    f.card("approved",370,1690,470,65,"Save approved immutable revision",icon="check",color="green")
    for y0,y1 in [(635,680),(775,820),(915,960),(1055,1100),(1205,1250),(1345,1390),(1500,1540),(1645,1690)]: f.edge([(605,y0),(605,y1)])
    f.edge([(177.5,475),(35,475),(35,1297),(370,1297)])
    f.card("policy",55,705,245,160,"Policy defaults", "One focus skill: 40%\nTwo focus skills: 60%\nMixed diagnostic: 60%\nPer-skill evidence", "config",color="yellow",title_size=19,size=17.5)
    f.card("retry",885,1085,270,170,"Wording rejected", "Bounded wording retries\nIndirect → Direct\nExclude template; replan\nShared deadline", "process",color="yellow",title_size=18.5,size=17.5)
    f.edge([(840,1152.5),(885,1152.5)])
    f.edge([(1155,1170),(1175,1170),(1175,1007.5),(840,1007.5)],"retry / replan",1030,987)
    f.card("error",885,1300,270,110,"Generation failed", "Budget / capacity limit\nTyped error; no draft", "doc",color="gray",title_size=18.5,size=17.5)
    f.edge([(1020,1255),(1020,1300)],"exhausted",1070,1278)
    f.edge([(840,1297.5),(862,1297.5),(862,1355),(885,1355)])
    f.card("blocked",885,1540,270,105,"Approval blocked", "Stale / blocked revision\nReload or correct draft", "doc",color="gray",title_size=18.5,size=17.5)
    f.edge([(785,1592.5),(885,1592.5)],"No",835,1572)
    f.edge([(1020,1540),(1020,1445),(840,1445)])
    f.text(640,1667,"Yes",17.5,color=MUTED)
    return f


def grading():
    f = Figure("04_ai_grading",4,"AI-assisted grading and rubric assessment",1710,
        "Grading against a frozen approved revision. Verified model proposals produce question verdicts, followed by a separate whole-answer rubric assessment. Durable results support deterministic feedback and configured automatic skill updates.",
        ["src/grading/adapter.py","src/grading/service.py","src/grading/engine.py","src/grading/rubric_assessment.py","src/grading/qwen_client.py","src/grading/store.py","src/grading/routes.py"],
        ["One verdict repair and one rubric-stage repair are separate bounded budgets, each configurable to zero.","Provider failures/timeouts do not trigger a verdict retry; unresolved outputs remain UNCERTAIN.","Source quoting and arithmetic checks do not prove unrestricted mathematical reasoning.","Feedback is deterministic; there is no separate LLM feedback-writing call.","COMPLETED grading may still have a pending or failed assessment update."])
    f.card("request",365,95,480,75,"Submit approved revision + answers",icon="user")
    f.card("admit",365,225,480,115,"Authenticate and bind the snapshot", "Student / revision / answer membership\nAttempt identity / registry coverage / capacity", "api",size=18.5)
    f.edge([(605,170),(605,225)])
    f.card("reject",50,225,255,115,"Request rejected", "Invalid / busy request\nNo model call", "doc",color="gray",title_size=19,size=17.5)
    f.edge([(365,282.5),(305,282.5)])
    f.card("queue",365,395,480,85,"Persist input and queue the job", "Return 202 + job ID; one local worker", "server")
    f.edge([(605,340),(605,395)])
    f.group("loop",335,535,540,950,"FOR EACH ANSWER", "lavender")
    f.card("boundary",365,590,480,110,"Handle deterministic boundaries", "Unsupported context → UNCERTAIN\nSupported blank → INCORRECT; level 0", "check",size=18)
    f.edge([(605,480),(605,590)])
    f.card("qwen",365,755,480,95,"Construct verdict prompt → Qwen", "Question + reference + rubric + raw answer\nStructured action proposal, not a numeric score", "model",size=18)
    f.edge([(605,700),(605,755)],"supported, nonblank",710,726)
    f.card("validator",365,900,480,115,"Validate evidence and calculations", "Schema / IDs / source spans / first error\nBounded AST and Fraction arithmetic", "check")
    f.edge([(605,850),(605,900)])
    f.diamond("verdict",430,1060,350,100,"Verdict confirmed?")
    f.edge([(605,1015),(605,1060)])
    f.card("repair",50,1030,255,140,"Verdict repair", "At most one repair\nNo retry on timeout or\nprovider failure", "process",color="yellow",title_size=19,size=18)
    f.edge([(430,1110),(305,1110)],"No",365,1087)
    f.edge([(177.5,1030),(177.5,957.5),(365,957.5)],"revalidate",255,935)
    f.card("uncertain",50,1220,255,115,"Still unresolved", "UNCERTAIN\nNull level; no PCM", "doc",color="gray",title_size=19,size=17.5)
    f.edge([(177.5,1170),(177.5,1220)])
    f.card("level",365,1210,480,140,"Assess whole-answer rubric level", "CORRECT / INCORRECT → separate Qwen call\nWhole-answer level 0–4\nValidate quotes and verdict / level consistency\nOwn bounded repair; failed level stays null", "model",size=18)
    f.edge([(605,1160),(605,1210)],"Yes",640,1184)
    f.card("question_save",365,1380,480,80,"Store verdict + level + progress",icon="db",title_size=20)
    f.edge([(605,1350),(605,1380)])
    f.edge([(305,1277.5),(320,1277.5),(320,1420),(365,1420)])
    f.edge([(845,645),(925,645),(925,1420),(845,1420)])
    f.edge([(820,1380),(820,1365),(900,1365),(900,675),(845,675)],"next",900,725)
    f.card("poll",930,810,225,165,"UI polls by job ID", "Saved progress\nSaved results\nGET only reads", "browser",color="blue",dashed=True,title_size=18.5,size=18)
    f.card("complete",365,1540,480,125,"Save feedback; mark COMPLETED", "Deterministic overall feedback\nThen finalize assessment if configured\nJob completion ≠ assessment applied", "check",title_size=20,size=18)
    f.edge([(605,1460),(605,1540)],"all answers processed",715,1505)
    f.footer("UNCERTAIN remains a published result. Teacher inspection is optional; processing does not wait for a manual grade.")
    return f


def prompts():
    f = Figure("05_prompt_construction",5,"Prompt construction and model output contracts",1190,
        "Separate prompt contracts for first-error verdicts and whole-answer levels. Each combines instructions, contextual data and a structured output schema; Python validates the proposals before storing results.",
        ["src/grading/engine.py:question_data,make_payload,case_schema","src/grading/rubric_assessment.py:INSTRUCTIONS,Proposal,assess_level","src/grading/rubric.py","src/grading/qwen_client.py"],
        ["reference_solution is not a separate field in the frozen verdict prompt; reference reasoning is carried by the question rubric.","The rubric prompt does include reference_solution and the shared level definitions.","The exam-quality rubric C1–C4 is never used to grade student work.","The expected JSON shown is a model proposal, not the final persisted API schema."])
    f.group("guard",40,95,1120,140,"Shared guardrails and model options", "gray")
    f.card("guard_card",65,142,1070,75,"Student text is data · valid alternative methods are allowed", "Structured JSON · think=false · temperature=0 · seed=42 · configurable model and context", "config",title_size=20,size=18)
    f.group("verdict_group",40,290,530,745,"VERDICT / FIRST-ERROR STAGE", "lavender")
    f.group("level_group",630,290,530,745,"WHOLE-ANSWER RUBRIC STAGE", "green")
    f.card("verdict_data",70,345,470,205,"Verdict DATA fields", "question_text\nreference_answer\nrubric\nstudent_answer\nskill_ids", "doc",size=19)
    f.card("level_data",660,345,470,205,"Rubric DATA fields", "question_text · reference_answer\nreference_solution · rubric\nstudent_answer · target_skill_id\nrubric_version\nachievement_levels: definitions 0–4", "doc",size=18.5)
    f.card("verdict_prompt",70,610,470,90,"Instructions + guidance + DATA", "engine.make_payload + case_schema", "api",title_size=20)
    f.card("level_prompt",660,610,470,90,"Rubric instructions + DATA", "assess_level + Proposal schema", "api",title_size=20)
    f.edge([(305,550),(305,610)])
    f.edge([(895,550),(895,610)])
    f.card("verdict_out",70,790,470,195,"Expected model proposal", "steps[]:\nevidence · description · rubric_ids\ndecision · skill_errors\nfinal_answer_quote: exact student text", "model",size=18.5)
    f.card("level_out",660,790,470,195,"Expected model proposal", "observed_level: integer 0–4 or null\nrationale: short Vietnamese reason\nevidence: exact student quotations", "model",size=18.5)
    f.edge([(305,700),(305,790)],"Ollama / JSON",405,748)
    f.edge([(895,700),(895,790)],"Ollama / JSON",995,748)
    f.card("distinction",40,1080,1120,70,"Python validates both outputs. Exam-quality rubric C1–C4 is separate from answer grading.",icon="check",color="yellow",title_size=20)
    return f


def assessment():
    f = Figure("06_skill_assessment",6,"Automatic skill assessment from accumulated evidence",1690,
        "Automatic skill assessment in one transaction, from eligibility filtering to persisted status. Eligible observations support cumulative PCM/EAP and mastery mapping; an empty set still commits no_eligible_evidence and exclusion reasons.",
        ["src/grading/service.py:submit,finalize,start","src/grading/assessment_store.py:finalize_assessment","src/grading/pcm.py:Registry,estimate,mastery_level","src/grading/store.py:admit,apply_pcm","src/api/main.py:current_profile","src/grading/routes.py"],
        ["Automatic assessment requires M3 profiles, rubric-enabled grading and a registry for student-answer-v1.","A blank answer in supported context is eligible level 0; unresolved/context-unsupported answers are excluded.","The default generated registry is synthetic, not empirically calibrated.","The legacy explicit-level API is separate and uses its own pcm_reviews table.","No late observations are added after an attempt has been finalized; incompatible parameter histories require migration."])
    f.card("start",355,100,490,95,"Completed grading job", "Saved levels / exclusion reasons + frozen revision", "doc")
    f.diamond("enabled",415,245,370,105,"Automatic assessment enabled?")
    f.edge([(600,195),(600,245)])
    f.card("disabled",45,245,260,115,"Update disabled", "No configuration\nGrading retained", "doc",color="gray",title_size=19,size=17.5)
    f.edge([(415,297.5),(305,297.5)],"No",360,277)
    f.card("legacy",900,445,255,145,"Legacy PCM API", "PUT /jobs/{id}/pcm\nExplicit levels supplied\nSeparate pcm_reviews", "api",color="yellow",dashed=True,title_size=18.5,size=17.5)
    f.card("configuration",900,245,255,150,"Auto-update config", "M3 profiles\nRubric stage enabled\nCompatible registry", "config",color="yellow",dashed=True,title_size=18.5,size=18)
    f.group("transaction",25,380,850,1085,"ATOMIC UPDATE · BEGIN IMMEDIATE", "green")
    f.card("filter",355,435,490,115,"Filter eligible observations", "Resolved verdict + validated level 0–4\nSupported context; one frozen primary skill", "check")
    f.edge([(600,350),(600,435)],"Yes",635,365)
    f.diamond("any",415,590,370,100,"Any eligible observations?")
    f.edge([(600,550),(600,590)])
    f.card("empty",45,590,260,140,"No eligible evidence", "no_eligible_evidence\nCommit state + reasons\nProfile unchanged", "doc",color="gray",title_size=18.5,size=18)
    f.edge([(415,640),(305,640)],"No",360,619)
    f.card("versions",355,775,490,95,"Validate registry and history", "Source / primary skill / parameter versions\nReject changed or incompatible parameters", "check")
    f.edge([(600,690),(600,775)],"Yes",635,703)
    f.card("registry",900,745,255,170,"PCM item registry", "Item thresholds\nSkill + rubric levels\nMastery cutoffs\nFrozen parameters", "config",color="yellow",dashed=True,title_size=18.5,size=17.5)
    f.edge([(900,822.5),(845,822.5)])
    f.card("observations",355,915,490,100,"Insert new; load prior observations", "Unique student + attempt + question\nAccumulate eligible history for each skill", "db",title_size=20)
    f.edge([(600,870),(600,915)])
    f.card("eap",355,1060,490,125,"Joint PCM / EAP per skill", "p(θ | x) ∝ N(0,1) × ∏ᵢ Pᵢ(xᵢ | θ)\nGrid: −12 to 12; step 0.05\nCompute posterior mean and SD", "process",size=19)
    f.edge([(600,1015),(600,1060)])
    f.card("mastery",355,1230,490,80,"Map EAP to mastery 0–4", "Count configured cutoffs reached, inclusive", "process")
    f.edge([(600,1185),(600,1230)])
    f.card("commit",355,1350,490,85,"Commit counts + estimates + state", "evidence_count = observations actually used", "db",title_size=20)
    f.edge([(600,1310),(600,1350)])
    f.card("failure",900,1200,255,195,"Failure and recovery", "Retain grading\nRoll back update\nRetry saved levels\nResume pending jobs\nafter restart", "server",color="gray",title_size=19,size=17.5)
    f.edge([(875,1300),(900,1300)])
    f.card("profile",355,1530,490,100,"Profile lookup → next adaptive plan", "Overlay runtime estimates on initial M3 data\nGET does not infer or add observations", "browser",title_size=20,size=18)
    f.edge([(600,1435),(600,1530)],"applied",655,1496)
    f.footer("Legacy summary counts without raw observations are not reconstructed as PCM evidence. Teacher review is optional.")
    return f


def databases():
    f = Figure("07_database_dataflow",7,"Database responsibilities and data flow",1340,
        "Separation of source and runtime data. Exam revisions freeze grading context, while the grading store records submissions, attempt identity, cumulative observations and derived skill estimates used in the composed student profile.",
        ["src/api/data_adapter.py","src/exam_generator/api/m3_adapter.py","src/exam_generator/api/question_repository.py","src/exam_generator/api/template_repository.py","src/api/exam_store.py","src/grading/adapter.py","src/grading/store.py","src/grading/assessment_store.py"],
        ["The boxes represent SQLite files, not separate database server processes.","Rubrics and references are held inside revision/context JSON, not an invented rubric table.","SQL updates of the canonical source databases are not implemented in the active application path.","Legacy manual pcm_reviews records do not replace the automatic observation history.","Profile composition is a read-time view, not a new physical database."])
    f.group("access",40,90,1120,170,"Application access responsibilities", "blue")
    f.card("generator",70,145,320,80,"Generator + approval",icon="process",title_size=20)
    f.card("assessor",440,145,320,80,"Assessment + profile lookup",icon="process",title_size=19)
    f.card("grader",810,145,320,80,"Grading worker + adapter",icon="process",title_size=19)
    f.group("sources",40,350,350,665,"SOURCE FILES", "yellow",True)
    f.card("bank",65,415,300,235,"question_bank.db", "questions · answers\nquestion_skills · skills\nquestion_templates\nquestion_template_skills\nSource text, solutions, rules", "db",title_size=19,size=18)
    f.card("initial",65,720,300,235,"Initial profile database", "student_profiles_sample.db\nStudents · Tests\ntest_questions\nstudent_skill_mastery\nInitial mastery and history", "db",title_size=18.5,size=17.5)
    f.text(65,985,"Read-only",18,color=MUTED)
    f.group("runtime",450,350,710,800,"RUNTIME FILES · READ / WRITE", "green")
    f.card("exam_db",480,415,650,175,"exams.db · SQLiteExamStore", "exam_drafts: current draft JSON\nexam_revisions: immutable revision JSON\nFrozen question text, reference answer and grading_context", "db",size=19)
    f.group("grading_db",480,650,650,460,"grading.db · GradingStore / AssessmentStore", "white")
    f.card("job_tables",500,710,280,175,"Grading + identity", "grading_jobs\ngrading_questions\ngrading_attempts\ngrading_request_keys", "db",title_size=18.5,size=17.5)
    f.card("skill_tables",805,710,300,175,"Cumulative assessment", "assessment_parameters\nassessment_observations\nskill_assessments", "db",title_size=18.5,size=17.5)
    f.card("old_reviews",500,930,280,115,"Legacy manual review", "pcm_reviews\nExplicit-level API", "db",color="gray",dashed=True,title_size=18.5,size=17.5)
    f.card("binding",805,930,300,145,"Observation binding", "Student / attempt / item\nFrozen primary skill\nSource + level + versions", "doc",title_size=18.5,size=17.5)
    f.edge([(230,225),(230,315),(215,315),(215,415)],"R · sources",230,289)
    f.edge([(390,185),(405,185),(405,502),(480,502)],"R/W · revisions",405,285)
    f.edge([(600,225),(600,315),(430,315),(430,625),(790,625),(790,650)],"R / W · evidence + estimates",750,625)
    f.edge([(430,625),(430,837.5),(365,837.5)],"R",398,817)
    f.edge([(970,225),(970,290),(1175,290),(1175,510),(1130,510)],"R · exact approved revision",1025,269)
    f.edge([(1175,510),(1175,800),(1130,800)],"R/W",1165,740)
    f.card("view",65,1205,1065,80,"Composed profile = initial source data + stored cumulative estimates", "Read by the profile API, plan preview and subsequent exam generation. Source files remain unchanged.", "browser",title_size=21,size=18)
    f.edge([(215,955),(215,1205)])
    f.edge([(800,1110),(800,1205)])
    f.footer("R / W labels describe module access. Registry JSON is configuration; its frozen parameter snapshot is stored at runtime.")
    return f


def chromium():
    for candidate in [os.environ.get("CHROME_PATH"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                      r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
        if candidate and Path(candidate).exists(): return candidate
    raise RuntimeError("Set CHROME_PATH to an installed Chromium browser for PNG export")


def png_metadata(path):
    data = path.read_bytes()
    width, height = struct.unpack(">II", data[16:24])
    # 300 dpi metadata; image pixels are unchanged.
    payload = struct.pack(">IIB", 11811, 11811, 1)
    chunk = struct.pack(">I",len(payload)) + b"pHYs" + payload
    chunk += struct.pack(">I",zlib.crc32(b"pHYs"+payload) & 0xFFFFFFFF)
    path.write_bytes(data[:33] + chunk + data[33:])
    return width, height


def render(figure, scale=3):
    target = (HERE / "previews" if scale == 1 else HERE) / f"{figure.slug}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    cache = ROOT / "data/runtime/diagram-render-profile"
    cache.mkdir(parents=True, exist_ok=True)
    command = [chromium(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--no-default-browser-check", f"--user-data-dir={cache}",
               f"--force-device-scale-factor={scale}", f"--window-size=1200,{figure.height}",
               f"--screenshot={target}", (HERE / f"{figure.slug}.svg").as_uri()]
    result = subprocess.run(command, capture_output=True, timeout=60,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if result.returncode or not target.exists():
        raise RuntimeError(result.stderr.decode("utf-8",errors="replace")[-2500:])
    return png_metadata(target)


def browser_text_audit(figures):
    """Measure actual Arial glyph bounds; no script is embedded in deliverables."""
    preview = HERE / "previews"
    preview.mkdir(exist_ok=True)
    page = preview / "text_audit.html"
    page.write_text('<!doctype html><meta charset="utf-8"><body>' +
        ''.join(f'<section data-figure="{f.slug}">{f.svg()}</section>' for f in figures) +
        '''<pre id="audit"></pre><script>
const issues=[];
for(const section of document.querySelectorAll('section')) {
  const svg=section.querySelector('svg');
  for(const text of svg.querySelectorAll('text[data-owner]')) {
    const card=svg.querySelector('[data-card="'+text.dataset.owner+'"]');
    if(card.tagName!=='rect') continue;
    const a=text.getBBox(), b=card.getBBox(), pad=3;
    if(a.x<b.x+pad || a.y<b.y+pad || a.x+a.width>b.x+b.width-pad || a.y+a.height>b.y+b.height-pad)
      issues.push({figure:section.dataset.figure,card:text.dataset.owner,text:text.textContent,
                   text_bounds:[a.x,a.y,a.width,a.height],card_bounds:[b.x,b.y,b.width,b.height]});
  }
}
document.getElementById('audit').textContent=JSON.stringify(issues);
</script>''', encoding="utf-8")
    cache = ROOT / "data/runtime/diagram-render-profile"
    result = subprocess.run([chromium(), "--headless=new", "--disable-gpu", "--no-first-run",
        f"--user-data-dir={cache}", "--dump-dom", page.as_uri()], capture_output=True, timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    import re
    match = re.search(r'<pre id="audit">(.*?)</pre>', result.stdout.decode("utf-8"), re.S)
    if result.returncode or not match:
        raise RuntimeError("Browser text audit did not complete")
    issues = json.loads(html.unescape(match.group(1)))
    (HERE / "text_audit.json").write_text(json.dumps(issues,ensure_ascii=False,indent=2),encoding="utf-8")
    return issues


def documentation(figures):
    lines = ["# MIRA — Chapter 3 diagrams", "",
             "Seven diagrams based on the active repository implementation. Labels and captions are in English. The existing overall logical architecture is intentionally not recreated.", "",
             "## Files and use", "",
             "- `.drawio`: native editable shapes, text, line icons and connected edges; open in diagrams.net / draw.io.",
             "- `.svg`: vector figure with a white background; preferred for an academic report.",
             "- `.png`: 3600 px wide, white background, 300 dpi metadata. Use the original file, not a screenshot of the preview.",
             "- `previews/`: smaller copies for quick inspection; `overview.html` is a local gallery.",
             "- `build_diagrams.py`: reproducible layout and rendering source; Python standard library + local Chrome/Edge.", "",
             "Insert vector figures at full text width. For the long generation, grading and assessment flowcharts, allow one portrait page and check the final PDF at actual size; avoid placing two flowcharts on the same page. Numbering below is a suggested order; replace it with the report's final Chapter 3 numbering.", "",
             "Pastel boundaries identify functional groups; dashed boundaries identify deployment, optional configuration or a read-only source collection. Navy arrows show control flow or module access as labelled. White cards are components or processing steps, not separate services by default.", ""]
    gallery = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>MIRA Chapter 3 diagrams</title>',
               '<style>body{font:16px Arial;color:#183449;background:#fff;margin:32px}main{display:grid;grid-template-columns:repeat(2,1fr);gap:24px}article{border:1px solid #cbd7e0;border-radius:10px;padding:16px}h1{font-size:24px}h2{font-size:16px;font-weight:600;margin:0 0 12px}img{width:100%;height:420px;object-fit:contain}a{color:#203f5a}p{font-size:14px;line-height:1.5}</style>',
               '<h1>MIRA · Chapter 3 diagrams</h1><main>']
    for f in figures:
        lines += [f"## {f.number}. {f.title}", "",
                  f"[SVG]({f.slug}.svg) · [PNG]({f.slug}.png) · [Editable draw.io]({f.slug}.drawio)", "",
                  f"**Caption.** {f.caption}", "", "**Code evidence.**", ""]
        for source in f.sources:
            path = source.split(":",1)[0]
            lines.append(f"- [{source}](../../../{path})")
        lines += ["", "**Scope and limitations.**", ""] + [f"- {item}" for item in f.limitations] + [""]
        gallery.append(f'<article><h2>{f.number:02} · {html.escape(f.title)}</h2><a href="{f.slug}.svg"><img src="{f.slug}.svg" alt="{html.escape(f.title)}"></a><p><a href="{f.slug}.drawio">Editable source</a> · <a href="{f.slug}.svg">SVG</a> · <a href="{f.slug}.png">PNG</a></p></article>')
    lines += ["## Verification", "",
              "`layout_audit.json` records connector intersections with card interiors. `text_audit.json` records any text extending outside its owning card, measured in Chromium with actual font metrics. All seven PNG exports were visually inspected. These checks verify figure rendering; no application code is changed by the figure builder.", "",
              "Run from the repository root:", "", "```powershell", ".\\.venv\\Scripts\\python.exe docs/diagrams/chapter3/build_diagrams.py", "```", ""]
    (HERE / "README.md").write_text("\n".join(lines),encoding="utf-8")
    (HERE / "overview.html").write_text("\n".join(gallery+["</main></html>"]),encoding="utf-8")


def package(figures):
    """Archive complete figures and editable sources, excluding browser scratch data."""
    names = [f"{f.slug}.{ext}" for f in figures for ext in ("drawio", "svg", "png")]
    names += [f"previews/{f.slug}.png" for f in figures]
    names += ["README.md", "overview.html", "build_diagrams.py", "figure_manifest.json",
              "layout_audit.json", "text_audit.json"]
    target = HERE.parent / "MIRA_Chapter3_Diagrams.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(HERE / name, f"chapter3/{name}")
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Archive integrity check failed")
    return target


def main():
    figures = [physical(), modules(), generation(), grading(), prompts(), assessment(), databases()]
    if OVERFLOWS:
        raise ValueError("Text overflow:\n" + "\n".join(OVERFLOWS))
    index, qa = [], []
    for figure in figures:
        collisions = figure.validate()
        (HERE / f"{figure.slug}.svg").write_text(figure.svg(), encoding="utf-8")
        (HERE / f"{figure.slug}.drawio").write_text(figure.drawio(), encoding="utf-8")
        qa.append({"figure":figure.slug,"connector_card_intersections":collisions})
        index.append({"id":figure.slug,"title":figure.title,"caption":figure.caption,
                      "sources":figure.sources,"limitations":figure.limitations,
                      "viewbox":[1200,figure.height]})
    (HERE / "figure_manifest.json").write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding="utf-8")
    (HERE / "layout_audit.json").write_text(json.dumps(qa,indent=2),encoding="utf-8")
    issues = browser_text_audit(figures)
    print(json.dumps({"actual_font_overflows":len(issues)}),flush=True)
    if issues:
        raise ValueError("See text_audit.json for actual font bounds")
    for figure in figures:
        print(json.dumps({"figure":figure.slug,"png_pixels":render(figure)},ensure_ascii=True),flush=True)
        render(figure, scale=1)
    documentation(figures)
    print(json.dumps({"archive":str(package(figures))}),flush=True)


if __name__ == "__main__":
    main()
