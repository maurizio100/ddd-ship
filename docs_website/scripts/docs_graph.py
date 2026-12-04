#!/usr/bin/env python3
"""
The docs/ tree as a graph: what the docs connect, derived on every call, never stored or edited.

The docs stay the only source. This module reads them the way check-docs.py checks them (it holds
the Markdown parsers both use) and turns what they declare into nodes and edges: bounded contexts,
their business decisions, the messages in their communication tables and the parties outside them,
glossary terms, the context map, domain and integration flows, components, ADRs, arc42 chapters and
sections, and every other doc with its links.

Usage:
  docs_graph.py [--docs <dir>] build [--out <file> | --stdout]   the graph as JSON
  docs_graph.py [--docs <dir>] stats                              node and edge counts by type
  docs_graph.py [--docs <dir>] search <text>                      nodes whose id, label, alias or text contains it
  docs_graph.py [--docs <dir>] show <node>                        a node with all its edges
  docs_graph.py [--docs <dir>] impact <node> [--depth N]          what refers to the node (default depth 1)
  docs_graph.py [--docs <dir>] path <node> <node>                 the shortest connection between two nodes
  docs_graph.py [--docs <dir>] gaps                               what the docs leave unconnected
      --docs   the docs dir (default: the nearest docs/ at or above the working directory)
      <node>   an id (context:Shop, party:Payment provider, adr:0007) or a name that picks one node

Every edge carries its basis: "declared" when the docs state it (a link, a table row, a quote that
resolves, a README line, an ADR status line), "inferred" when it is matched from free text (a
glossary term in a rule, a name in a component's Talks to line). An inferred edge can be missing or
wrong; treat it as a hint and read the doc.

Use it for questions across the whole tree (what refers to this, which contexts no flow covers, how
many rules the flows quote). For a lookup or a "why", grep and read the docs: they say more.

Stdlib only, so a docs portal can run its own copy at build time.
"""

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
HEADING_RE = re.compile(r"^(#{2,3}) (.*)$")
INLINE_MARK_RE = re.compile(r"\*\*|__|`|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)")
LIST_ITEM_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
TABLE_RULE_RE = re.compile(r"^\|[\s:|-]+\|$")
FLOW_SUFFIX = ".flow.json"
ADR_CITE_RE = re.compile(r"\bADRs?[- ](\d{4})((?:\s*(?:,|and|&)\s*\d{4})*)")
SECTION_NUMBER_RE = re.compile(r"^(\d+(?:\.\d+)+)\.?\s")


# --------------------------------------------------------------------------- Markdown

def read(path):
    return path.read_text(encoding="utf-8").splitlines()


def strip_comments(lines):
    """Blank out <!-- ... --> blocks, keeping line numbers stable."""
    out, inside = [], False
    for line in lines:
        text = line
        if inside:
            if "-->" in text:
                text = text.split("-->", 1)[1]
                inside = False
            else:
                out.append("")
                continue
        while "<!--" in text:
            before, rest = text.split("<!--", 1)
            if "-->" in rest:
                text = before + rest.split("-->", 1)[1]
            else:
                text, inside = before, True
        out.append(text)
    return out


def cells(line):
    parts = line.strip().strip("|").split("|")
    return [p.strip() for p in parts]


def tables(lines):
    """Yield (section, header, rows) per Markdown table; rows are (line_no, cells)."""
    section, i = "", 0
    while i < len(lines):
        m = HEADING_RE.match(lines[i])
        if m:
            section = m.group(2).strip()
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header = [h.lower() for h in cells(lines[i])]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append((j + 1, cells(lines[j])))
                j += 1
            yield section, header, rows
            i = j
            continue
        i += 1


def col(header, row, name):
    return row[header.index(name)] if name in header and header.index(name) < len(row) else ""


def link_text(cell):
    m = LINK_RE.search(cell)
    return (m.group(1) if m else cell).strip()


def md_files(base):
    """Every .md under base, skipping node_modules (the portal symlinks one into docs/) and dot-dirs."""
    if not base.is_dir():
        return []
    return sorted(
        f for f in base.rglob("*.md")
        if not any(part == "node_modules" or part.startswith(".") for part in f.relative_to(base).parts)
    )


def plain(text):
    """Markdown inline text as it reads: a link as its text, no code or emphasis marks, single spaces."""
    return " ".join(INLINE_MARK_RE.sub("", LINK_RE.sub(lambda m: m.group(1), text)).split())


def doc_statements(path):
    """Each paragraph, list item and table row of a Markdown doc, as plain text; headings and code blocks skipped."""
    out, current, fenced = [], None, False
    for line in strip_comments(read(path)):
        s = line.strip()
        if s.startswith(("```", "~~~")):
            fenced, current = not fenced, None
            continue
        if fenced:
            continue
        if s.startswith(">"):
            s = s.lstrip(">").strip()
        if not s or s.startswith(("#", ":::")):
            current = None
        elif s.startswith("|"):
            current = None
            if not TABLE_RULE_RE.match(s):
                out.append(plain(" · ".join(c for c in cells(s) if c)))
        elif LIST_ITEM_RE.match(s) or current is None:
            current = [LIST_ITEM_RE.sub("", s, count=1)]
            out.append(current)
        else:
            current.append(s)
    return [x if isinstance(x, str) else plain(" ".join(x)) for x in out]


def business_bullets(path):
    """Each bullet under ## Business decisions (and its ### subsections), continuation lines joined."""
    bullets, inside, current = [], False, None
    for line in strip_comments(read(path)):
        if line.startswith("## "):
            inside = line[3:].strip().lower() == "business decisions"
            current = None
            continue
        if not inside:
            continue
        if line.startswith("- "):
            current = [line[2:].strip()]
            bullets.append(current)
        elif current is not None and line[:1].isspace() and line.strip():
            current.append(line.strip())
        else:
            current = None
    return [" ".join(b) for b in bullets]


def status_of(path):
    """A decision's status: `- **Status:** X` (component template) or the line after `## Status`."""
    lines = strip_comments(read(path))
    for i, line in enumerate(lines):
        m = re.match(r"^\s*-?\s*\*\*Status:?\*\*:?\s*(.+)$", line)
        if m:
            return m.group(1).strip()
        if re.match(r"^#{2,3}\s+Status\s*$", line):
            for nxt in lines[i + 1:]:
                if nxt.strip():
                    return nxt.strip()
    return ""


def party_matches(cell, name):
    """A party cell names the participant first, or as a whole word inside ("The subject context (first: X)")."""
    return cell.startswith(name) or re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", cell) is not None


def message_name(cell):
    """The message's name: the Message cell up to the first ' — ' or '; ' (the explanation after it)."""
    return re.split(r" — |; ", cell.strip(), maxsplit=1)[0].strip()


def message_matches(cell, text):
    """Two Message cells name the same message when their names are equal; each may explain it differently."""
    return message_name(cell) == message_name(text)


class ContextFiles:
    """The communication tables and business decisions of each context file, read once."""

    def __init__(self, domain):
        self.domain = domain
        self._tables, self._bullets = {}, {}

    def path(self, name):
        return self.domain / "contexts" / name / f"{name}.md"

    def exists(self, name):
        return bool(name) and "/" not in name and self.path(name).is_file()

    def names(self):
        base = self.domain / "contexts"
        return sorted(p.name for p in base.iterdir() if p.is_dir() and self.exists(p.name)) if base.is_dir() else []

    def rows(self, name, section, party):
        """(party, message, kind, line) per row of the context's ## <section> communication table."""
        key = (name, section)
        if key not in self._tables:
            found = []
            for sec, header, rows in tables(strip_comments(read(self.path(name)))):
                if sec.lower() == section and party in header and "message" in header:
                    found += [(link_text(col(header, r, party)), col(header, r, "message"),
                               col(header, r, "kind").lower(), n) for n, r in rows]
            self._tables[key] = found
        return self._tables[key]

    def has_row(self, name, section, party, other, kind, text):
        return any(party_matches(p, other) and k == kind and message_matches(m, text)
                   for p, m, k, _n in self.rows(name, section, party))

    def bullets(self, name):
        """The context's business decisions as plain text, the way a viewer shows them."""
        if name not in self._bullets:
            self._bullets[name] = [plain(b) for b in business_bullets(self.path(name))]
        return self._bullets[name]


def flow_rows(readme):
    """(line, link text, target, anchor) of each Flow cell in the README's flow tables."""
    for _section, header, rows in tables(strip_comments(read(readme))):
        if "flow" not in header:
            continue
        for n, r in rows:
            cell = col(header, r, "flow")
            m = LINK_RE.search(cell)
            target, _, anchor = m.group(2).partition("#") if m else ("", "", "")
            yield n, link_text(cell), target, anchor


def integration_target(docs, readme, target, anchor):
    """The integration flow a Flow cell links: a *.flow.json, or a page anchored with the flow's id."""
    if target.endswith(FLOW_SUFFIX):
        return (readme.parent / target).resolve()
    if anchor and (docs / (anchor + FLOW_SUFFIX)).is_file():
        return (docs / (anchor + FLOW_SUFFIX)).resolve()
    return None


def load_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def slugs(heading):
    """The anchors a heading answers to: GitHub's and the docs portal's (VitePress) slug."""
    text = plain(heading).lower()
    github = re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))
    portal = re.sub(r"-{2,}", "-", re.sub(r"[\s~`!@#$%^&*()\-_+=\[\]{}|\\;:\"'“”‘’<>,.?/]+", "-", text)).strip("-")
    portal = re.sub(r"^(\d)", r"_\1", portal)
    return github, portal


def shorten(text, limit=90):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:—-") + " …"


# --------------------------------------------------------------------------- the graph

class Graph:
    def __init__(self):
        self.nodes, self.edges, self._seen = {}, [], set()

    def node(self, nid, type_, label, **meta):
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, "type": type_, "label": label}
        for k, v in meta.items():
            if v not in (None, "", []) and k not in self.nodes[nid]:
                self.nodes[nid][k] = v
        return nid

    def edge(self, src, dst, type_, basis="declared", **meta):
        if not src or not dst or src == dst or src not in self.nodes or dst not in self.nodes:
            return
        key = (src, dst, type_)
        if key in self._seen:
            return
        self._seen.add(key)
        self.edges.append({"source": src, "target": dst, "type": type_, "basis": basis, **meta})

    def merge(self, old, new):
        """Fold node `old` into `new` (two names of one party); its edges move over."""
        if old == new or old not in self.nodes or new not in self.nodes:
            return
        edges, self.edges, self._seen = self.edges, [], set()
        for e in edges:
            meta = {k: v for k, v in e.items() if k not in ("source", "target", "type", "basis")}
            self.edge(new if e["source"] == old else e["source"], new if e["target"] == old else e["target"],
                      e["type"], e["basis"], **meta)
        gone = self.nodes.pop(old)
        aliases = self.nodes[new].setdefault("aliases", [])
        for a in [gone["label"], *gone.get("aliases", [])]:
            if a not in aliases and a != self.nodes[new]["label"]:
                aliases.append(a)


class Builder:
    def __init__(self, docs):
        self.docs = docs.resolve()
        self.g = Graph()
        self.ctx = ContextFiles(self.docs / "domain")
        self.contexts = {}
        self.page = {}        # Path -> node id of the doc
        self.anchors = {}     # (Path, anchor) -> arc42 section id
        self.parties = {}     # casefolded name or alias -> party id
        self.decisions = defaultdict(list)
        self.messages = []
        self.ends = {}        # message id -> (sender id, receiver id)
        self.terms = {}       # (context or None, term) -> term id

    def rel(self, path):
        return path.resolve().relative_to(self.docs).as_posix()

    def build(self):
        self.contexts_()
        self.components()
        self.arc42()
        self.adrs()
        self.other_docs()
        self.domain()
        self.context_map()
        self.glossaries()
        self.flows()
        self.links()
        self.component_lines()
        self.mentions()
        return {"nodes": list(self.g.nodes.values()), "edges": self.g.edges}

    # ----- parties

    def party(self, cell):
        """The party a communication cell or flow participant names: `Name (Alias)`, `Name (a / b)`, or a group `Name (a, b)`."""
        text = plain(cell)
        m = re.match(r"^(.+?)\s*\((.+)\)$", text)
        name, inner = (m.group(1).strip(), m.group(2).strip()) if m else (text, "")
        members = [x.strip() for x in inner.split(",")] if "," in inner else []
        aliases = [] if members or not inner or re.match(r"^ADRs?[- ]\d{4}$", inner) else \
            [x.strip() for x in inner.split("/") if x.strip()]
        nid = next((self.parties[a.casefold()] for a in [name, *aliases] if a.casefold() in self.parties), None)
        if nid is None:
            nid = self.g.node(f"party:{name}", "party", name)
        for a in [name, *aliases]:
            if a.casefold() not in self.parties:
                self.parties[a.casefold()] = nid
            if a != self.g.nodes[nid]["label"]:
                self.g.nodes[nid].setdefault("aliases", [])
                if a not in self.g.nodes[nid]["aliases"]:
                    self.g.nodes[nid]["aliases"].append(a)
        for member in members:
            self.g.edge(self.party(member), nid, "part_of")
        return nid

    def same_party(self, name, other):
        """`other` is a second name for the party `name`, declared by a flow's link to its integration flow.
        The name the communication tables use stays; the other becomes an alias."""
        keep = self.parties.get(name.casefold())
        if not keep:
            self.parties[name.casefold()] = other
            return
        if keep == other:
            return
        self.g.merge(other, keep)
        for k, v in list(self.parties.items()):
            if v == other:
                self.parties[k] = keep
        for mid, (src, dst) in self.ends.items():
            self.ends[mid] = (keep if src == other else src, keep if dst == other else dst)

    def party_or_context(self, cell):
        cell = plain(cell)
        if cell in self.contexts:
            return self.contexts[cell]
        for name in self.contexts:
            if party_matches(cell, name):
                return self.contexts[name]
        return self.party(cell)

    # ----- nodes from files

    def contexts_(self):
        for name in self.ctx.names():
            path = self.ctx.path(name)
            self.contexts[name] = self.g.node(f"context:{name}", "context", name, path=self.rel(path))
            self.page[path.resolve()] = self.contexts[name]
            glossary = path.parent / "glossary.md"
            if glossary.is_file():
                self.page[glossary.resolve()] = self.contexts[name]

    def components(self):
        base = self.docs / "services"
        for readme in sorted(base.glob("*/README.md")) if base.is_dir() else []:
            name = readme.parent.name
            self.page[readme.resolve()] = self.g.node(f"component:{name}", "component", name, path=self.rel(readme))

    def arc42(self):
        base = self.docs / "arc42"
        for f in sorted(base.glob("[0-9][0-9]-*.md")) if base.is_dir() else []:
            lines = strip_comments(read(f))
            title = next((plain(l.lstrip("# ")) for l in lines if l.startswith("# ")), f.stem)
            chapter = self.g.node(f"arc42:{f.stem[:2]}", "arc42", title, path=self.rel(f))
            self.page[f.resolve()] = chapter
            for line in lines:
                m = HEADING_RE.match(line)
                if not m:
                    continue
                heading = m.group(2).strip()
                num = SECTION_NUMBER_RE.match(plain(heading))
                github, portal = slugs(heading)
                if num:
                    sid = self.g.node(f"arc42:§{num.group(1)}", "arc42", plain(heading), path=self.rel(f),
                                      anchor=portal)
                    self.g.edge(sid, chapter, "part_of")
                    for a in (github, portal):
                        self.anchors[(f.resolve(), a)] = sid

    def adrs(self):
        base = self.docs / "adr"
        for f in md_files(base):
            m = re.match(r"^(\d{4})-", f.name)
            if not m:
                continue
            lines = strip_comments(read(f))
            first = next((l for l in lines if l.startswith("# ")), f"# ADR {m.group(1)}")
            title = plain(re.sub(r"^#\s*(?:ADR[- ]?\d{4}\s*[:—-]\s*)?", "", first))
            status = plain(status_of(f))
            self.page[f.resolve()] = self.g.node(
                f"adr:{m.group(1)}", "adr", f"ADR {m.group(1)}: {title}", path=self.rel(f),
                status=status.split(" ")[0].strip("(—,.").lower() if status else None, statusLine=status or None)

    def other_docs(self):
        for f in md_files(self.docs):
            if f.resolve() in self.page:
                continue
            lines = read(f)
            title = next((plain(l.lstrip("# ")) for l in lines if l.startswith("# ")), f.stem)
            nid = self.g.node(f"doc:{self.rel(f)}", "doc", title, path=self.rel(f))
            self.page[f.resolve()] = nid
            parts = f.resolve().relative_to(self.docs).parts
            if parts[0] == "services" and len(parts) > 2:
                self.g.edge(nid, f"component:{parts[1]}", "part_of")

    # ----- the domain

    def domain(self):
        for name, cid in self.contexts.items():
            path = self.ctx.path(name)
            for i, bullet in enumerate(self.ctx.bullets(name), 1):
                did = self.g.node(f"decision:{name}:{i}", "decision", shorten(bullet), text=bullet,
                                  path=self.rel(path))
                self.decisions[name].append(did)
                self.g.edge(cid, did, "decides")
            for section, party, outbound in (("outbound communication", "to", True),
                                             ("inbound communication", "from", False)):
                for cell, msg, kind, _n in self.ctx.rows(name, section, party):
                    if not msg:
                        continue
                    other = self.party_or_context(cell)
                    src, dst = (cid, other) if outbound else (other, cid)
                    name_ = message_name(plain(msg))
                    mid = f"message:{self.g.nodes[src]['label']}>{self.g.nodes[dst]['label']}:{name_}"
                    if mid not in self.g.nodes:
                        self.g.node(mid, "message", name_, text=plain(msg), kind=kind, path=self.rel(path))
                        self.g.nodes[mid]["listedBy"] = []
                        self.messages.append(mid)
                        self.ends[mid] = (src, dst)
                    if name not in self.g.nodes[mid]["listedBy"]:
                        self.g.nodes[mid]["listedBy"].append(name)
                    self.g.edge(src, mid, "sends")
                    self.g.edge(mid, dst, "receives")
                    if (other, cid, "exchanges") not in self.g._seen:
                        self.g.edge(cid, other, "exchanges")

    def context_map(self):
        path = self.docs / "domain" / "context-map.md"
        if not path.is_file():
            return
        for section, header, rows in tables(strip_comments(read(path))):
            if section.lower() != "relationships" or "upstream" not in header:
                continue
            for _n, r in rows:
                up, down = link_text(col(header, r, "upstream")), link_text(col(header, r, "downstream"))
                self.g.edge(self.contexts.get(up), self.contexts.get(down), "upstream_of",
                            pattern=plain(col(header, r, "type")) or None)

    def glossaries(self):
        files = [(self.docs / "domain" / "glossary.md", None)] + [
            (self.ctx.path(n).parent / "glossary.md", n) for n in self.contexts]
        for f, ctx in files:
            if not f.is_file():
                continue
            for section, header, rows in tables(strip_comments(read(f))):
                if "term" not in header or "definition" not in header:
                    continue
                for _n, r in rows:
                    term = plain(col(header, r, "term")).replace("⚠", "").strip()
                    if not term:
                        continue
                    owners = [ctx] if ctx else [c.strip() for c in plain(col(header, r, "contexts")).split(",")
                                                if c.strip() in self.contexts]
                    tid = self.g.node(f"term:{ctx}/{term}" if ctx else f"term:{term}", "term", term,
                                      text=plain(col(header, r, "definition")), path=self.rel(f))
                    for owner in owners:
                        self.g.edge(tid, self.contexts[owner], "defined_in")
                    self.terms[(ctx, term)] = tid

    def flows(self):
        files = sorted(f for f in (self.docs / "domain" / "flows").glob("*.json") if not f.name.startswith("_")) \
            if (self.docs / "domain" / "flows").is_dir() else []
        files += sorted(f for f in self.docs.rglob("*" + FLOW_SUFFIX) if "node_modules" not in f.parts)
        ids, drills = {}, []
        for f in files:
            flow = load_json(f)
            if not flow or "participants" not in flow or "scenarios" not in flow:
                continue
            integration = flow.get("kind") == "integration"
            key = self.rel(f)[: -len(FLOW_SUFFIX)] if integration else f.stem
            fid = self.g.node(f"flow:{key}", "flow", str(flow.get("title", key)), path=self.rel(f),
                              kind="integration" if integration else "domain", text=flow.get("summary"),
                              scenarios=[s.get("name", "") for s in flow["scenarios"] if isinstance(s, dict)])
            ids[f.resolve()] = fid
            parts = {p.get("id"): p for p in flow["participants"] if isinstance(p, dict)}
            for p in parts.values():
                if p.get("kind") == "context" and p.get("name") in self.contexts:
                    self.g.edge(fid, self.contexts[p["name"]], "involves")
                elif p.get("kind") in ("foreign", "shared"):
                    if p.get("integration"):
                        linked = load_json((f.parent / p["integration"]))
                        names = [x.get("name") for x in (linked or {}).get("participants", [])
                                 if isinstance(x, dict) and x.get("kind") == "foreign"]
                        if len(names) == 1:
                            self.same_party(p.get("name", ""), self.party(names[0]))
                        drills.append((fid, (f.parent / p["integration"]).resolve()))
                    pid = self.party(p.get("name", ""))
                    if p.get("kind") == "shared":
                        self.g.nodes[pid]["shared"] = True
                    self.g.edge(fid, pid, "involves")
            if integration:
                source = (f.parent / str(flow.get("source", ""))).resolve()
                self.g.edge(fid, self.page.get(source), "pictures")
                rel = f.resolve().relative_to(self.docs).parts
                if rel[0] == "services" and len(rel) > 2:
                    self.g.edge(fid, f"component:{rel[1]}", "part_of")
            for s in flow["scenarios"]:
                for step in (s.get("steps", []) if isinstance(s, dict) else []):
                    if not isinstance(step, dict):
                        continue
                    if not integration:
                        for rule in step.get("rules", []):
                            quote = plain(str(rule.get("quote", "")))
                            for did in self.decisions.get(rule.get("context"), []):
                                if quote and quote in self.g.nodes[did]["text"]:
                                    self.g.edge(fid, did, "quotes")
                    for msg in step.get("messages", []):
                        a, b = parts.get(msg.get("from")), parts.get(msg.get("to"))
                        if not a or not b or str(msg.get("kind", "")).lower() == "reply":
                            continue
                        for mid in self.messages:
                            n = self.g.nodes[mid]
                            if n["kind"] == str(msg.get("kind", "")).lower() \
                                    and message_matches(n["label"], str(msg.get("text", ""))) \
                                    and self.ends_match(mid, a, b):
                                self.g.edge(fid, mid, "shows")
        for fid, target in drills:
            self.g.edge(fid, ids.get(target), "drills_into")

    def ends_match(self, mid, a, b):
        src, dst = self.ends[mid]
        return self.end_is(src, a) and self.end_is(dst, b)

    def end_is(self, nid, participant):
        name = str(participant.get("name", ""))
        node = self.g.nodes[nid]
        if participant.get("kind") == "context":
            return nid == self.contexts.get(name)
        return node["type"] == "party" and self.parties.get(plain(name).casefold()) == nid

    # ----- links, citations, README lines

    def links(self):
        for f, nid in list(self.page.items()):
            if f.suffix != ".md" or not f.is_file():
                continue
            text = "\n".join(strip_comments(read(f)))
            for _, target in LINK_RE.findall(text):
                if re.match(r"^[a-z]+:|^/", target):
                    continue
                path, _, anchor = target.partition("#")
                dest = (f.parent / path).resolve() if path else f
                self.g.edge(nid, self.anchors.get((dest, anchor)) or self.page.get(dest), "links")
            for m in ADR_CITE_RE.finditer(text):
                for num in [m.group(1), *re.findall(r"\d{4}", m.group(2) or "")]:
                    self.g.edge(nid, f"adr:{num}", "cites")
            if self.g.nodes.get(nid, {}).get("type") == "adr":
                status = self.g.nodes[nid].get("statusLine", "")
                for verb, num in re.findall(r"(amends|refines|supersedes|superseded by|amended by)\s+\[?ADR[- ]?(\d{4})",
                                            status, re.I):
                    verb = verb.lower()
                    if verb in ("amends", "refines", "supersedes"):
                        self.g.edge(nid, f"adr:{num}", "supersedes" if verb == "supersedes" else "amends")
                    else:
                        self.g.edge(f"adr:{num}", nid, "supersedes" if "super" in verb else "amends")

    def component_lines(self):
        components = sorted((n for n in self.g.nodes.values() if n["type"] == "component"),
                            key=lambda n: -len(n["label"]))
        for n in components:
            for line in strip_comments(read(self.docs / n["path"])):
                m = re.match(r"^\s*-\s*\*\*(Bounded context\(s\)|Talks to):\*\*\s*(.*)$", line)
                if not m:
                    continue
                body = plain(m.group(2))
                if m.group(1).startswith("Bounded"):
                    for c in re.split(r",\s*", body):
                        self.g.edge(n["id"], self.contexts.get(c.strip()), "implements")
                    continue
                for other in components:
                    if other is not n and re.search(rf"(?<![\w-]){re.escape(other['label'])}(?![\w-])", body):
                        self.g.edge(n["id"], other["id"], "talks_to", "inferred")
                for alias, pid in self.parties.items():
                    if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", body.casefold()):
                        self.g.edge(n["id"], pid, "talks_to", "inferred")

    def mentions(self):
        """Glossary terms named in a rule or a message: the context's own terms, then the shared ones."""
        def pattern(names):
            names = sorted({t for t in names if len(t) >= 4}, key=len, reverse=True)
            return re.compile(r"(?<!\w)(" + "|".join(map(re.escape, names)) + r")(?!\w)") if names else None
        shared = {t: tid for (c, t), tid in self.terms.items() if c is None}
        for name in self.contexts:
            own = {t: tid for (c, t), tid in self.terms.items() if c == name}
            for short in list(own):
                base = re.sub(r"\s*\(.*\)$", "", short)
                own.setdefault(base, own[short])
            known = {**shared, **own}
            rx = pattern(known)
            if not rx:
                continue
            texts = [d for d in self.decisions[name]] + [m for m in self.messages
                                                         if name in self.g.nodes[m].get("listedBy", [])]
            for nid in texts:
                for hit in set(rx.findall(self.g.nodes[nid].get("text", ""))):
                    self.g.edge(nid, known[hit], "mentions", "inferred")


def build_graph(docs):
    return Builder(Path(docs)).build()


# --------------------------------------------------------------------------- gaps

def gaps(graph, docs):
    """What the docs leave unconnected, as data; check-docs.py reports the actionable ones as warnings."""
    docs = Path(docs)
    nodes = {n["id"]: n for n in graph["nodes"]}
    inc = defaultdict(list)
    for e in graph["edges"]:
        inc[e["target"]].append(e)

    def has_in(nid, etype, src_type=None):
        return any(e["type"] == etype and (src_type is None or nodes[e["source"]]["type"] == src_type)
                   for e in inc[nid])

    by_type = defaultdict(list)
    for n in graph["nodes"]:
        by_type[n["type"]].append(n)
    domain_flows = [n for n in by_type["flow"] if n.get("kind") == "domain"]
    integration_flows = [n for n in by_type["flow"] if n.get("kind") == "integration"]

    coverage = {}
    for d in by_type["decision"]:
        ctx = d["id"].split(":")[1]
        quoted, total = coverage.get(ctx, (0, 0))
        coverage[ctx] = (quoted + has_in(d["id"], "quotes"), total + 1)

    chapters = sorted((docs / "arc42").glob("[0-9][0-9]-*.md")) if (docs / "arc42").is_dir() else []
    arc42_text = plain(" ".join(line for f in chapters for line in read(f))).casefold()

    def named(n):
        return any(re.search(rf"(?<!\w){re.escape(x.casefold())}(?!\w)", arc42_text)
                   for x in [n["label"], *n.get("aliases", [])])

    entry = {"README.md", "index.md"}
    return {
        "contextsWithoutFlow": [n["id"] for n in by_type["context"]
                                if domain_flows and not has_in(n["id"], "involves", "flow")],
        "decisionCoverage": {c: {"quoted": q, "total": t} for c, (q, t) in sorted(coverage.items())},
        "partiesNotInArc42": [n["id"] for n in by_type["party"]
                              if chapters and not n.get("shared") and not has_in(n["id"], "part_of")
                              and not named(n)],
        "partiesWithoutIntegrationFlow": [n["id"] for n in by_type["party"]
                                          if integration_flows and not n.get("shared") and not any(
                                              e["type"] == "involves" and nodes[e["source"]].get("kind") == "integration"
                                              for e in inc[n["id"]])],
        "unlinkedDocs": [n["path"] for n in graph["nodes"]
                         if n.get("path", "").endswith(".md") and n["type"] in ("doc", "adr", "arc42", "component")
                         and "/" in n["path"] and Path(n["path"]).name not in entry
                         and not any(part.startswith("_") for part in Path(n["path"]).parts)
                         and not n["id"].startswith("arc42:§")
                         and not any(e["type"] == "links" and nodes[e["source"]].get("path") != n["path"]
                                     for e in inc[n["id"]])],
    }


# --------------------------------------------------------------------------- queries

# Edges whose source refers to the target; impact walks them backwards.
REFERS = {"cites", "quotes", "shows", "links", "mentions", "implements", "involves", "pictures",
          "drills_into", "amends", "supersedes", "sends", "receives", "talks_to", "upstream_of", "exchanges"}
# Edges that place a node inside another: impact names the owner but does not walk past it.
OWNER = {"decides": "source", "defined_in": "target", "part_of": "target"}
# Hubs connect too much to explain anything as a step in a path.
NO_PATH_THROUGH = {"component", "doc"}
ORDER = ["context", "party", "component", "flow", "adr", "term", "arc42", "decision", "message", "doc"]


class Query:
    def __init__(self, graph):
        self.nodes = {n["id"]: n for n in graph["nodes"]}
        self.out, self.inc = defaultdict(list), defaultdict(list)
        for e in graph["edges"]:
            self.out[e["source"]].append(e)
            self.inc[e["target"]].append(e)

    def search(self, q):
        q = q.casefold()
        return [n for n in self.nodes.values()
                if q in n["id"].casefold() or q in n["label"].casefold() or q in n.get("text", "").casefold()
                or any(q in a.casefold() for a in n.get("aliases", []))]

    def find(self, q):
        if q in self.nodes:
            return q
        exact = [n for n in self.nodes.values()
                 if q.casefold() in {n["label"].casefold(), n["id"].split(":", 1)[-1].casefold(),
                                     *(a.casefold() for a in n.get("aliases", []))}]
        hits = sorted(exact or self.search(q), key=lambda n: ORDER.index(n["type"]))
        if len(hits) == 1 or (len(hits) > 1 and hits[0]["type"] != hits[1]["type"]):
            return hits[0]["id"]
        raise SystemExit(f"'{q}' picks {len(hits)} nodes; use an id:\n"
                         + "\n".join(f"  {n['id']}" for n in hits[:20]))

    def show(self, nid):
        n = self.nodes[nid]
        lines = [f"{n['id']}  [{n['type']}]  {n['label']}"]
        for k in ("path", "status", "kind", "aliases", "text", "scenarios", "listedBy"):
            if n.get(k) and n.get(k) != n["label"]:
                lines.append(f"  {k}: {', '.join(n[k]) if isinstance(n[k], list) else n[k]}")
        for title, edges, end in (("out", self.out[nid], "target"), ("in", self.inc[nid], "source")):
            if edges:
                lines.append(f"{title}:")
                for e in sorted(edges, key=lambda e: (e["type"], e[end])):
                    mark = "  (inferred)" if e["basis"] == "inferred" else ""
                    extra = f"  [{e['pattern']}]" if e.get("pattern") else ""
                    lines.append(f"  {e['type']:<12} {e[end]}{extra}{mark}")
        return "\n".join(lines)

    def impact(self, nid, depth):
        owners = sorted({e[end] for etype, end in OWNER.items()
                         for e in (self.inc[nid] if end == "source" else self.out[nid]) if e["type"] == etype})
        seen, frontier = {nid: 0}, deque([nid])
        while frontier:
            cur = frontier.popleft()
            if seen[cur] >= depth:
                continue
            for e in self.inc[cur]:
                if e["type"] in REFERS and e["source"] not in seen:
                    seen[e["source"]] = seen[cur] + 1
                    frontier.append(e["source"])
        groups = defaultdict(list)
        for n, d in seen.items():
            if n != nid:
                groups[self.nodes[n]["type"]].append((d, n))
        lines = [f"What refers to {nid} (depth {depth}):"]
        if owners:
            lines.append("  owned by: " + ", ".join(owners))
        for t in sorted(groups, key=ORDER.index):
            lines.append(f"{t} ({len(groups[t])}):")
            lines += [f"  {'·' * d} {n}" for d, n in sorted(groups[t])]
        return "\n".join(lines)

    def path(self, a, b):
        prev, frontier = {a: None}, deque([a])
        while frontier and b not in prev:
            cur = frontier.popleft()
            for e in self.out[cur] + self.inc[cur]:
                nxt = e["target"] if e["source"] == cur else e["source"]
                if nxt in prev or (nxt != b and self.nodes[nxt]["type"] in NO_PATH_THROUGH):
                    continue
                prev[nxt] = (cur, e)
                frontier.append(nxt)
        if b not in prev:
            return f"no connection between {a} and {b}"
        steps, cur = [], b
        while prev[cur]:
            p, e = prev[cur]
            steps.append(f"  {'-' + e['type'] + '->' if e['source'] == p else '<-' + e['type'] + '-'} {cur}")
            cur = p
        return "\n".join([a, *reversed(steps)])


def format_gaps(found):
    lines = []

    def section(title, items):
        lines.append(f"{title} ({len(items)}):")
        lines.extend(f"  {i}" for i in items)

    section("Contexts no domain flow involves", found["contextsWithoutFlow"])
    section("Business decisions quoted by a flow, per context",
            [f"{c}: {v['quoted']}/{v['total']}" for c, v in found["decisionCoverage"].items()])
    section("Parties the communication tables name that no arc42 chapter does", found["partiesNotInArc42"])
    section("Parties without an integration flow", found["partiesWithoutIntegrationFlow"])
    section("Docs nothing links to", found["unlinkedDocs"])
    return "\n".join(lines)


def default_docs():
    for base in [Path.cwd(), *Path.cwd().parents]:
        if (base / "docs").is_dir():
            return base / "docs"
    return None


def main(argv):
    ap = argparse.ArgumentParser(prog="docs_graph.py", description="The docs/ tree as a graph.")
    ap.add_argument("--docs", help="the docs dir (default: the nearest docs/ at or above the working directory)")
    ap.add_argument("command", choices=["build", "stats", "search", "show", "impact", "path", "gaps"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--out", help="build: write the graph to this file")
    ap.add_argument("--stdout", action="store_true", help="build: print the graph")
    ap.add_argument("--depth", type=int, default=1, help="impact: how many steps out (default 1)")
    a = ap.parse_args(argv)
    docs = Path(a.docs) if a.docs else default_docs()
    if not docs or not docs.is_dir():
        print("nothing to read: no docs/ directory", file=sys.stderr)
        return 2
    graph = build_graph(docs)
    if a.command == "build":
        data = json.dumps(graph, ensure_ascii=False, indent=1)
        if a.out:
            Path(a.out).write_text(data + "\n", encoding="utf-8")
            print(f"{len(graph['nodes'])} nodes, {len(graph['edges'])} edges -> {a.out}")
        else:
            print(data)
        return 0
    if a.command == "gaps":
        print(format_gaps(gaps(graph, docs)))
        return 0
    q = Query(graph)
    if a.command == "stats":
        for kind in ("nodes", "edges"):
            counts = defaultdict(int)
            for x in graph[kind]:
                counts[x["type"]] += 1
            print(f"{kind}: {len(graph[kind])}  " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        return 0
    if a.command == "search":
        for n in sorted(q.search(" ".join(a.args)), key=lambda n: (ORDER.index(n["type"]), n["id"])):
            print(f"{n['id']:<60} {n['label'][:70]}")
        return 0
    if a.command == "path":
        if len(a.args) != 2:
            ap.error("path needs two nodes")
        print(q.path(q.find(a.args[0]), q.find(a.args[1])))
        return 0
    if not a.args:
        ap.error(f"{a.command} needs a node")
    nid = q.find(" ".join(a.args))
    print(q.show(nid) if a.command == "show" else q.impact(nid, a.depth))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
