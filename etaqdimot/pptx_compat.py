"""Normalize generated OOXML presentation metadata for strict/mobile readers."""
import zipfile
import posixpath
from lxml import etree
from pptx.oxml.xmlchemy import OxmlElement
from pptx.opc.constants import RELATIONSHIP_TYPE as RT, CONTENT_TYPE as CT
from pptx.opc.packuri import PackURI
from pptx.opc.package import Part
from pptx.oxml.ns import qn

EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"


def normalize(prs):
    root = prs._element
    size = root.find(qn("p:sldSz"))
    if size is not None:
        ratio = prs.slide_width / prs.slide_height
        if abs(ratio-16/9)<0.0001:
            size.set("type","screen16x9")
            screen = "On-screen Show (16:9)"
        elif abs(ratio-4/3)<0.0001:
            size.set("type","screen4x3")
            screen = "On-screen Show (4:3)"
        else:
            size.set("type","custom")
            screen = "Custom"
    else:
        screen = "Custom"
    # python-pptx creates notes relationships lazily but may omit the explicit list.
    ids = [r.rId for r in prs.part.rels.values() if r.reltype==RT.NOTES_MASTER and not r.is_external]
    old = root.find(qn("p:notesMasterIdLst"))
    if ids:
        if old is None:
            old = OxmlElement("p:notesMasterIdLst")
            master = root.find(qn("p:sldMasterIdLst"))
            root.insert(root.index(master)+1 if master is not None else 0,old)
        registered = {x.get(qn("r:id")) for x in old}
        for rid in ids:
            if rid not in registered:
                item=OxmlElement("p:notesMasterId")
                item.set(qn("r:id"),rid)
                old.append(item)
    package = prs.part.package
    part = next((r.target_part for r in package._rels.values()
                 if r.reltype==RT.EXTENDED_PROPERTIES and not r.is_external),None)
    if part is None:
        meta = etree.Element("{%s}Properties"%EP,nsmap={None:EP})
        part = Part(PackURI("/docProps/app.xml"),CT.OFC_EXTENDED_PROPERTIES,package)
        package.relate_to(part,RT.EXTENDED_PROPERTIES)
    else:
        meta = etree.fromstring(part.blob)
    def set_prop(name,value):
        node=meta.find("{%s}%s"%(EP,name))
        if node is None:
            node=etree.SubElement(meta,"{%s}%s"%(EP,name))
        node.text=str(value)
    set_prop("Slides",len(prs.slides))
    set_prop("Notes",sum(s.has_notes_slide for s in prs.slides))
    set_prop("HiddenSlides",sum(s._element.get("show") in ("0","false") for s in prs.slides))
    set_prop("PresentationFormat",screen)
    # Template-sample titles/heading counts describe the old deck, not this one.
    for name in ("HeadingPairs","TitlesOfParts"):
        node=meta.find("{%s}%s"%(EP,name))
        if node is not None: meta.remove(node)
    part._blob=etree.tostring(meta,encoding="UTF-8",xml_declaration=True,standalone=True)


def validate_archive(z,expected):
    """Check the actual slide relationship graph, not just the archive CRC."""
    names=z.namelist()
    members=set(names)
    if len(names)!=len(members):raise ValueError("Duplicate PPTX parts")
    if not {"[Content_Types].xml","_rels/.rels","ppt/presentation.xml","ppt/_rels/presentation.xml.rels"}<=members:
        raise ValueError("Incomplete PPTX")
    def xml(name):
        if z.getinfo(name).file_size>8*1024*1024:raise ValueError("Oversized slide XML")
        return etree.fromstring(z.read(name),parser=etree.XMLParser(resolve_entities=False,no_network=True))
    root=xml("ppt/presentation.xml")
    rels={r.get("Id"):r for r in xml("ppt/_rels/presentation.xml.rels")}
    slides=root.find(qn("p:sldIdLst"))
    if slides is None or len(slides)!=expected:raise ValueError("Slide count mismatch")
    seen=set()
    for slide in slides:
        rel=rels.get(slide.get(qn("r:id")))
        if rel is None or rel.get("Type")!=RT.SLIDE or rel.get("TargetMode")=="External":raise ValueError("Missing slide relationship")
        target=rel.get("Target","")
        name=posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join("ppt",target))
        if name in seen or name not in members or not name.startswith("ppt/slides/"):raise ValueError("Invalid slide target")
        seen.add(name)
        page=xml(name)
        tree=page.find(qn("p:cSld"))
        shapes=tree.find(qn("p:spTree")) if tree is not None else None
        if page.tag!=qn("p:sld") or page.get("show") in ("0","false") or shapes is None or not any(x.tag in {qn("p:sp"),qn("p:pic"),qn("p:graphicFrame"),qn("p:grpSp"),qn("p:cxnSp")} for x in shapes):
            raise ValueError("Hidden or empty slide")

def save(prs,path):
    if not len(prs.slides): raise ValueError("Empty presentation")
    normalize(prs)
    prs.save(path)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("Invalid PPTX archive")
        validate_archive(z,len(prs.slides))
