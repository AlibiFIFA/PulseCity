"""Check generated local laboratory pages, report links and canonical evidence."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import hashlib
import json
import re
import argparse

ROOT=Path(__file__).resolve().parent.parent
DOCS=ROOT/'docs'
EXPECTED=['index','board','presentation','defense']+[f'lab{n:02}' for n in range(8,16)]

class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.lang=None;self.titles=0;self.h1=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='html':self.lang=attrs.get('lang')
        if tag=='title':self.titles+=1
        if tag=='h1':self.h1+=1
        for key in ['href','src']:
            if key in attrs:self.links.append((tag,attrs[key]))

def strings(value):
    if isinstance(value,str):yield value
    elif isinstance(value,list):
        for item in value:yield from strings(item)
    elif isinstance(value,dict):
        for item in value.values():yield from strings(item)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--version',default='0.15')
    args=parser.parse_args()
    expected=EXPECTED+[path.stem for path in sorted(DOCS.glob('release-*.html'))]
    data=json.loads((DOCS/'native-project.json').read_text(encoding='utf-8'))
    issues=[];pending=[];pages=[];targets=set()
    for name in expected:
        path=DOCS/(name+'.html')
        if not path.is_file():issues.append({'page':name,'error':'missing page'});continue
        raw=path.read_text(encoding='utf-8');parser=Links();parser.feed(raw)
        if parser.lang!='ru' or parser.titles!=1 or parser.h1!=1:issues.append({'page':name,'error':'document landmarks/language'})
        if '\ufffd' in raw or re.search(r'<(?:img|script)[^>]+(?:src|href)="https?://',raw):issues.append({'page':name,'error':'replacement character or remote dependency'})
        for tag,href in parser.links:
            parsed=urlsplit(href)
            if parsed.scheme or not parsed.path:continue
            target=(path.parent/unquote(parsed.path)).resolve()
            try:relative=target.relative_to(ROOT).as_posix()
            except ValueError:issues.append({'page':name,'target':href,'error':'link escapes project'});continue
            targets.add(relative)
            if not target.is_file():issues.append({'page':name,'target':relative,'error':'missing linked file'})
            elif target.suffix.lower()=='.docx' and target.stat().st_size<1024:pending.append({'target':relative,'error':'report export placeholder'})
        pages.append({'page':name+'.html','bytes':path.stat().st_size,'links':len(parser.links),'sha256':hashlib.sha256(raw.encode()).hexdigest()})
    # The renderer only links existing files. Check prose references as well.
    refs=set()
    for text in strings(data):
        for match in re.finditer(r'(?:native/|docs/|tests/|ai/|game/|assets/)[A-Za-z0-9_./-]+',text):
            value=match.group().rstrip('.')
            if re.search(r'\.[A-Za-z0-9]{2,5}$',value):refs.add(value)
    missing_refs=[name for name in sorted(refs) if not (ROOT/name).is_file()]
    issues.extend({'target':name,'error':'missing canonical evidence reference'} for name in missing_refs)
    if [l['number'] for l in data['labs']]!=list(range(8,16)):issues.append({'error':'laboratory range'})
    if len(data['wbs'])!=32:issues.append({'error':'WBS count'})
    lab14=next(l for l in data['labs'] if l['number']==14)
    cases=next(s for s in lab14['sections'] if s['heading']=='Test Cases')['table']['rows']
    bugs=next(s for s in lab14['sections'] if s['heading']=='Bug Report: реальные исправления 0.12')['table']['rows']
    if len(cases)!=22 or len(bugs)!=6:issues.append({'error':'test/bug count'})
    for lab in data['labs']:
        for section in lab['sections']:
            if 'table' in section and any(len(row)!=len(section['table']['headers']) for row in section['table']['rows']):issues.append({'lab':lab['number'],'error':'table column mismatch'})
    report={'version':args.version,'pages_checked':len(pages),'linked_files':len(targets),'canonical_evidence_files':len(refs),'issues':issues,'pending_report_exports':pending,'pages':pages,'scope':'Local HTML structure and every explicit link/evidence path. Word visual rendering, human testing and finished archive verification are separate.'}
    output=ROOT/('native/tests/native-docs-qa-'+args.version+'.json');output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ['pages_checked','linked_files','canonical_evidence_files','issues','pending_report_exports']},ensure_ascii=True))
    return 1 if issues or pending else 0

if __name__=='__main__':raise SystemExit(main())
