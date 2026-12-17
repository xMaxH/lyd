import struct
import unittest
import zlib
from unittest.mock import patch

import documents


def sample(rotation=0):
    """A cropped PDF with a color swatch and a word spanning two lines."""
    content=(b'1 0 0 rg 10 20 16 16 re f 0 0 0 rg '
             b'BT /F 12 Tf 25 90 Td (A com-) Tj 0 -18 Td (puter reads.) Tj ET')
    objects=[
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Count 1 /Kids [3 0 R] >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 180] /CropBox [10 20 210 120] '
        b'/Rotate %d /Resources << /Font << /F 4 0 R >> >> /Contents 5 0 R >>' % rotation,
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Length %d >>\nstream\n' % len(content)+content+b'\nendstream',
    ]
    pdf=b'%PDF-1.4\n'
    xref=b'xref\n0 6\n0000000000 65535 f \n'
    for i,body in enumerate(objects,1):
        xref+=b'%010d 00000 n \n' % len(pdf)
        pdf+=b'%d 0 obj\n' % i+body+b'\nendobj\n'
    return pdf+xref+b'trailer << /Root 1 0 R /Size 6 >>\nstartxref\n%d\n%%%%EOF\n' % len(pdf)


class PdfViewer(unittest.TestCase):
    def test_page_alignment(self):
        for rotation in (0,90,180,270):
            with self.subTest(rotation=rotation):
                data=sample(rotation)
                page=documents.read('pdf',data)[0]
                words=documents.pdf_words(data,1)
                self.assertEqual([w for w,_ in words],['A','computer','reads.'])
                self.assertEqual(len(words[1][1]),2)
                png=documents.pdf_image(data,1)
                self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
                width,height=struct.unpack('>II',png[16:24])
                self.assertEqual(width/height,page[2]/page[3])
                length=struct.unpack('>I',png[33:37])[0]
                pixels=zlib.decompress(png[41:41+length])
                stride=width*3+1
                self.assertEqual(len(pixels),height*stride)
                self.assertIn(b'\xff\x00\x00'*4,pixels)
                for _,boxes in words:
                    for x,y,w,h in boxes:
                        # Each rectangle should cover actual black ink after rotation.
                        x1,x2=int(x*width/100),int((x+w)*width/100)
                        y1,y2=int(y*height/100),int((y+h)*height/100)
                        ink=sum(pixels[j*stride+1+x1*3:j*stride+1+x2*3:3].count(0)
                                for j in range(y1,y2))
                        self.assertGreater(ink,30)

    def test_invalid_page(self):
        for number in (-1,0,2,True,1.5):
            with self.assertRaises(ValueError):
                documents.pdf_words(sample(),number)

    def test_scan_coordinates(self):
        tsv=(b'5\t1\t1\t1\t1\t1\t10\t20\t20\t30\t96\tHei\n'
             b'5\t1\t1\t1\t1\t2\t40\t20\t15\t30\t95\tder\n')
        with patch.object(documents.shutil,'which',return_value='tesseract'), \
             patch.object(documents,'raster',return_value=(100,200,b'')), \
             patch.object(documents,'run',return_value=tsv):
            self.assertEqual(documents.ocr_words(b'',1),
                             [['Hei',[[10,10,20,15]]],['der',[[40,10,15,15]]]])
