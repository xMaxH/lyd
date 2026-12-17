import io
import math
import posixpath
import re
import subprocess
import shutil
import struct
import threading
import unicodedata
import zlib

from urllib.parse import unquote
from zipfile import ZipFile

from bs4 import BeautifulSoup
from defusedxml import ElementTree


pdf_lock=threading.Lock()


def clean(text):
    text = re.sub(r'(?<=\w)[-\u00ad][ \t]*\r?\n[ \t]*(?=[a-zæøå])', '', text)
    text = text.replace('\u00ad', '').replace('\x00','')
    return '\n\n'.join(' '.join(p.split()) for p in re.split(r'\n(?:[ \t\r]*\n)+',text) if p.strip())


def run(args, data):
    p = subprocess.run(args, input=data, capture_output=True, timeout=90)
    if p.returncode:
        raise ValueError('Could not read PDF. Check for a password or damaged pages.')
    return p.stdout


def page_size(page):
    width,height=page.get_size()
    if not all(math.isfinite(x) and x>0 for x in (width,height)):
        raise ValueError('Invalid PDF page dimensions.')
    return width,height


def pdf_page(pdf,number):
    if type(number) is not int or not 1<=number<=len(pdf):
        raise ValueError('Invalid PDF page number.')
    return pdf[number-1]


def raster(data,number,gray=False):
    import pypdfium2 as pdfium
    with pdf_lock,pdfium.PdfDocument(data) as pdf:
        page=pdf_page(pdf,number)
        scale=min(4,(2400 if gray else 2800)/max(page_size(page)))
        bitmap=page.render(scale=scale,grayscale=gray,rev_byteorder=not gray,draw_annots=True)
        try:
            pixels=bitmap.to_numpy()
            if gray:
                return bitmap.width,bitmap.height,pixels.tobytes()
            # PNG scanlines start with filter type 0. Discard any padding channel.
            return bitmap.width,bitmap.height,b''.join(b'\0'+row[:,:3].tobytes() for row in pixels)
        finally:
            bitmap.close()


def pdf_image(data,number):
    def chunk(tag,payload):
        return (struct.pack('>I',len(payload))+tag+payload+
                struct.pack('>I',zlib.crc32(tag+payload)))
    width,height,rows=raster(data,number)
    header=struct.pack('>IIBBBBB',width,height,8,2,0,0,0)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+
            chunk(b'IDAT',zlib.compress(rows,1))+chunk(b'IEND',b''))


def add_word(words,token,box,newline):
    # Keep a separate rectangle on each line of a hyphenated word.
    token=unicodedata.normalize('NFC',token).replace('\u00ad','')
    if not token:
        return
    if (newline and words and words[-1][0].endswith('-') and token[0].islower()
            and len(words[-1][0])+len(token)<=350):
        words[-1][0]=words[-1][0][:-1]+token
        words[-1][1].append(box)
    else:
        words.append([token,[box]])


def pdf_words(data,number):
    import pypdfium2 as pdfium
    with pdf_lock,pdfium.PdfDocument(data) as pdf:
        page=pdf_page(pdf,number)
        # Extract in the original line order. Applying the display rotation
        # before extraction can reverse adjacent lines in PDFium.
        rotation=page.get_rotation()
        if rotation:
            page.set_rotation(0)
        text=page.get_textpage()
        count=text.count_chars()
        if count>100_000:
            raise ValueError('Too much PDF text.')
        # Use PDFium's render transform for crop boxes and page rotation.
        # Coordinates are percentages, independent of the displayed zoom.
        coords=pdfium.PdfPosConv(page,(0,0,100000,100000,rotation//90))
        words=[]
        token=''
        newline=False
        left=bottom=math.inf
        right=top=-math.inf

        def flush():
            if not token or right<=left or top<=bottom:
                return
            x1,y1=coords.to_bitmap(left,bottom)
            x2,y2=coords.to_bitmap(right,top)
            x,y=max(0,min(x1,x2)),max(0,min(y1,y2))
            w,h=min(100000,max(x1,x2))-x,min(100000,max(y1,y2))-y
            if w>0 and h>0:
                add_word(words,token,[x/1000,y/1000,w/1000,h/1000],newline)

        for i in range(count):
            code=pdfium.raw.FPDFText_GetUnicode(text,i)
            if not code or code>0x10ffff or 0xd800<=code<=0xdfff:
                continue
            # PDFium can replace a soft line ending with STX and omit the newline.
            hyphen=code==2 and pdfium.raw.FPDFText_IsHyphen(text,i)==1
            char='-' if hyphen else chr(code)
            if char.isspace() or len(token)>=350:
                flush()
                if token:
                    newline=False
                newline |= char in '\r\n'
                token=''
                left=bottom=math.inf
                right=top=-math.inf
                if char.isspace():
                    continue
            if not char.isprintable() and char!='\u00ad':
                continue
            l,b,r,t=text.get_charbox(i)
            if r>l and t>b and all(map(math.isfinite,(l,b,r,t))):
                left,bottom=min(left,l),min(bottom,b)
                right,top=max(right,r),max(top,t)
            token+=char
            if hyphen:
                flush()
                token=''
                newline=True
                left=bottom=math.inf
                right=top=-math.inf
        flush()
        return words


def ocr_words(data,number):
    if not shutil.which('tesseract'):
        raise ValueError('Scanned page. Install Tesseract OCR and reopen Lyd.')
    width,height,pixels=raster(data,number,gray=True)
    image=f'P5\n{width} {height}\n255\n'.encode()+pixels
    tsv=run(['tesseract','stdin','stdout','--tessdata-dir','voices','-l','nor+eng',
             '-c','tessedit_create_tsv=1'],image)
    words=[]
    line=None
    for row in tsv.decode().splitlines():
        fields=row.split('\t',11)
        if len(fields)!=12 or fields[0]!='5':
            continue
        x,y,w,h=map(int,fields[6:10])
        box=[round(100*v/d,3) for v,d in zip((x,y,w,h),(width,height,width,height))]
        for token in re.findall(r'\S{1,350}',fields[11]):
            add_word(words,token,box,fields[2:5]!=line)
            line=fields[2:5]
    return words


def ocr(data,page):
    return ' '.join(token for token,_ in ocr_words(data,page))


def epub(data):
    sections=[]
    seen=set()
    total=0
    remaining=48_000_000
    with ZipFile(io.BytesIO(data)) as z:
        if len(z.infolist())>10000 or sum(i.file_size for i in z.infolist()) > 600_000_000:
            raise ValueError('This EPUB is too large.')
        def xml(name):
            if z.getinfo(name).file_size>2_000_000:
                raise ValueError("EPUB metadata too large.")
            return ElementTree.fromstring(z.read(name))
        package=xml('META-INF/container.xml').find('.//{*}rootfile').get('full-path')
        root=xml(package)
        paths={i.get('id'): i.get('href') for i in root.findall('.//{*}manifest/{*}item')}
        for ref in root.findall('.//{*}spine/{*}itemref'):
            href=paths[ref.get('idref')].split('#')[0]
            path=posixpath.normpath(posixpath.join(posixpath.dirname(package),unquote(href)))
            if path in seen:
                continue
            seen.add(path)
            size=z.getinfo(path).file_size
            remaining-=size
            if size>4_000_000 or remaining<0 or len(seen)>3000:
                raise ValueError('EPUB exceeds the safe chapter limits.')
            soup=BeautifulSoup(z.read(path),'html.parser',from_encoding='utf-8')
            for item in soup.select('head, script, style, svg, nav, aside[hidden]'):
                item.decompose()
            heading=soup.select_one('h1,h2,h3')
            label=heading.get_text(' ',strip=True)[:90] if heading else ''
            for item in soup.select('p,h1,h2,h3,h4,h5,h6,li,br,div,tr'):
                item.insert_after('\n\n')
            body=clean((soup.body or soup).get_text())
            total+=len(body)
            if total>12_000_000:
                raise ValueError('Too much EPUB text.')
            if body:
                sections.append([label or f'Section {len(sections)+1}',body])
    return sections


def read(kind,data):
    if kind=='pdf':
        import pypdfium2 as pdfium
        with pdf_lock,pdfium.PdfDocument(data) as pdf:
            if len(pdf)>5000:
                raise ValueError('PDF exceeds 5,000 pages.')
            pages=[]
            total=0
            for i in range(len(pdf)):
                page=pdf[i]
                try:
                    text=page.get_textpage()
                    count=text.count_chars()
                    total+=count
                    if count>100_000 or total>12_000_000:
                        raise ValueError('Too much PDF text.')
                    body=text.get_text_bounded().replace('\r\n','\n')
                    if len(body)>200_000:
                        raise ValueError('Too much text on one page.')
                    pages.append([f'Page {i+1}',clean(body),*page_size(page)])
                finally:
                    page.close()
            return pages
    if kind=='epub':
        return epub(data)
    if kind=='txt':
        if len(data)>12_000_000:
            raise ValueError('TXT exceeds 12 MB.')
        try:
            body=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
        except UnicodeError:
            body=data.decode('cp1252',errors='replace')
        return [['Text',clean(body.replace('\r\n','\n'))]] if body.strip() else []
    raise ValueError('Choose a PDF, TXT or EPUB file.')
