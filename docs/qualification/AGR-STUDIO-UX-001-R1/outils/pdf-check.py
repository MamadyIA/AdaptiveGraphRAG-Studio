from hashlib import sha256
import json
from pathlib import Path
import sys
import unicodedata

root=Path.cwd()
sys.path.insert(0,str(root/'.cache/agr-ux-r1/python-audit'))
from pypdf import PdfReader

def dimensions(page):
    return [round(float(page.mediabox.width),2),round(float(page.mediabox.height),2)]

def normalized(page):
    return ' '.join(unicodedata.normalize('NFKC',page.extract_text()).split())

history=PdfReader(root/'docs/qualification/ux/after/rapport-a4.pdf')
final=PdfReader(root/'.cache/agr-ux-r1/evidence/browser/rapport-a4.pdf')
assert len(history.pages)==len(final.pages)==6
records=[]
for old,new in zip(history.pages,final.pages,strict=True):
    assert all(abs(given-expected)<1 for given,expected in zip(dimensions(new),(595.28,841.89)))
    baseline,latest=normalized(old),normalized(new)
    assert latest==baseline
    assert 'Navigation scientifique' not in latest and 'Présentation' not in latest
    records.append({'A4_pt':dimensions(new),'characters':len(latest),
                    'same_text_as_reference':True,'text_sha256':sha256(latest.encode()).hexdigest()})
(root/'.cache/agr-ux-r1/evidence/pdf-check.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print('Six pages A4, texte extrait identique sur chaque page, navigation masquée.')
