import io
import posixpath
import re
import subprocess
import shutil
import threading

pdf_lock=threading.Lock()
from urllib.parse import unquote
from zipfile import ZipFile

from bs4 import BeautifulSoup
from defusedxml import ElementTree


def clean(text):
    text = re.sub(r'(?<=\w)[-\u00ad]\s*\n\s*(?=[a-zæøå])', '', text)
    text = text.replace('\u00ad', '').replace('\x00','')
    return '\n\n'.join(' '.join(p.split()) for p in re.split(r'\n\s*\n',text) if p.strip())


def run(args, data):
    p = subprocess.run(args, input=data, capture_output=True, timeout=90)
    if p.returncode:
        raise ValueError('Could not read PDF. Check for a password or damaged pages.')
    return p.stdout


def ocr(data, page):
    if not shutil.which('tesseract'):
        raise ValueError('Scanned page. Install Tesseract OCR and reopen Lyd.')
    if not shutil.which('pdftoppm'):
        import pypdfium2 as pdfium
        with pdf_lock, pdfium.PdfDocument(data) as pdf:
            p=pdf[page-1]
            bitmap=p.render(scale=min(4,2400/max(p.get_size())),grayscale=True)
            image=f'P5\n{bitmap.width} {bitmap.height}\n255\n'.encode()+bitmap.to_numpy().tobytes()
    else:
        image = run(['pdftoppm','-f',str(page),'-l',str(page),'-singlefile','-scale-to','2400','-gray','-'], data)
    return clean(run(['tesseract','stdin','stdout','--tessdata-dir','voices','-l','nor+eng'], image).decode())


def epub(data):
    sections=[]
    with ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 600_000_000:
            raise ValueError('This EPUB is too large.')
        def xml(name):
            return ElementTree.fromstring(z.read(name))
        package=xml('META-INF/container.xml').find('.//{*}rootfile').get('full-path')
        root=xml(package)
        paths={i.get('id'): i.get('href') for i in root.findall('.//{*}manifest/{*}item')}
        for ref in root.findall('.//{*}spine/{*}itemref'):
            href=paths[ref.get('idref')].split('#')[0]
            path=posixpath.normpath(posixpath.join(posixpath.dirname(package),unquote(href)))
            soup=BeautifulSoup(z.read(path),'html.parser',from_encoding='utf-8')
            for item in soup.select('head, script, style, svg, nav, aside[hidden]'):
                item.decompose()
            heading=soup.select_one('h1,h2,h3')
            label=heading.get_text(' ',strip=True)[:90] if heading else ''
            for item in soup.select('p,h1,h2,h3,h4,h5,h6,li,br,div,tr'):
                item.insert_after('\n\n')
            body=clean((soup.body or soup).get_text())
            if body:
                sections.append([label or f'Section {len(sections)+1}',body])
    return sections


def read(kind,data):
    if kind=='pdf':
        if not shutil.which('pdftotext'):
            import pypdfium2 as pdfium
            with pdf_lock,pdfium.PdfDocument(data) as pdf:
                pages=[]
                for i in range(len(pdf)):
                    page=pdf[i]
                    pages.append([f'Page {i+1}',clean(page.get_textpage().get_text_bounded().replace('\r\n','\n'))])
                    page.close()
                return pages
        raw=run(['pdftotext','-enc','UTF-8','-','-'],data).decode()
        pages=raw.split('\f')
        if pages and not pages[-1].strip():
            pages.pop()
        return [[f'Page {i}',clean(p)] for i,p in enumerate(pages,1)]
    if kind=='epub':
        return epub(data)
    if kind=='txt':
        try:
            body=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
        except UnicodeError:
            body=data.decode('cp1252',errors='replace')
        return [['Text',clean(body.replace('\r\n','\n'))]] if body.strip() else []
    raise ValueError('Choose a PDF, TXT or EPUB file.')
