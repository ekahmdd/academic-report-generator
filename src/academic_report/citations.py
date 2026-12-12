"""CSL formatting only. Verification of source existence belongs to the pipeline."""
from citeproc import Citation, CitationItem, CitationStylesBibliography, CitationStylesStyle
from citeproc import formatter
from citeproc.source.json import CiteProcJSON
from citeproc_styles import get_style_filepath
from .models import Paragraph, CitationInline, walk_blocks


def csl_source(source):
    data = {"id": source.id, "type": source.type, "title": source.title,
            "author": [a.model_dump(exclude_none=True) for a in source.authors]}
    if source.year:
        data["issued"] = {"date-parts": [[source.year]]}
    for field, key in [("publisher", "publisher"), ("container_title", "container-title"),
                       ("volume", "volume"), ("issue", "issue"), ("page", "page"),
                       ("doi", "DOI"), ("url", "URL")]:
        if getattr(source, field):
            data[key] = getattr(source, field)
    return data


class Citations:
    def __init__(self, report):
        self.sources = {s.id: s for s in report.sources}
        self.citations = {}
        self.display = {}
        self.style = report.options.citation_style
        style = CitationStylesStyle(get_style_filepath(self.style.lower()), validate=False)
        self.bib = CitationStylesBibliography(style, CiteProcJSON([csl_source(s) for s in report.sources]), formatter.html)
        for b in walk_blocks(report):
            if isinstance(b, Paragraph):
                for i, item in enumerate(b.inlines):
                    if isinstance(item, CitationInline):
                        citation = Citation([CitationItem(sid) for sid in item.source_ids])
                        self.bib.register(citation)
                        self.citations[b.id, i] = citation
        self.bib.sort()
        for key, citation in self.citations.items():
            result = str(self.bib.cite(citation, lambda _: None))
            if any(self.sources[item.key].verification != "verified" for item in citation.cites):
                result += " [perlu diverifikasi]"
            self.display[key] = result

    def bibliography(self):
        entries = self.bib.bibliography()
        result = []
        for i, (key, entry) in enumerate(zip(self.bib.keys, entries), 1):
            text = str(entry)
            if self.sources[key].verification != "verified":
                text += " [perlu diverifikasi]"
            result.append(text)
        return result
