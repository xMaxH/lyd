import io
import json
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
import documents
import reader
import setup_assets


class Security(unittest.TestCase):
    def test_initial_file_limits(self):
        file=Mock(suffix='.txt')
        file.stat.return_value.st_size=12_000_001
        with self.assertRaises(ValueError):
            reader.read_initial(file)
        file.open.assert_not_called()
        file.stat.return_value.st_size=1
        stream=file.open.return_value=io.BytesIO(b'a'*12_000_001)
        with self.assertRaises(ValueError):
            reader.read_initial(file)
        self.assertTrue(stream.closed)

    def test_initial_file_type(self):
        for suffix,regular in [('.pdf',False),('.exe',True)]:
            file=Mock(suffix=suffix)
            file.is_file.return_value=regular
            with self.assertRaises(ValueError):
                reader.read_initial(file)
            file.open.assert_not_called()

    def test_repeated_chapter(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('META-INF/container.xml','<root><rootfile full-path="a.opf"/></root>')
            z.writestr('a.opf','<book><manifest><item id="i" href="a.html"/></manifest><spine>'+100*'<itemref idref="i"/>'+'</spine></book>')
            z.writestr('a.html','<p>Once</p>')
        self.assertEqual(documents.epub(buf.getvalue()),[['Section 1','Once']])

    def test_txt_limit(self):
        with self.assertRaises(ValueError):
            documents.read('txt',b'a'*12000001)

    def test_whitespace(self):
        self.assertEqual(documents.clean('re-\nflow\n \ntext'),'reflow\n\ntext')
        self.assertEqual(documents.clean('word-'+100000*'\n'+'next'),'word-\n\nnext')

    def test_private_launch(self):
        def launch(args):
            self.assertNotIn(reader.TOKEN,' '.join(args))
            self.assertTrue(args[1].startswith('--app=file:'))
            raise RuntimeError('test')
        with patch.object(reader,'make_server', **{'return_value.host':'127.0.0.1:48623'}),patch.object(reader.platform_app,'browser_path',return_value='chrome'),patch.object(reader.subprocess,'Popen',side_effect=launch):
            with self.assertRaisesRegex(RuntimeError,'test'):
                reader.main()

    def test_locked_assets(self):
        for item in json.loads(Path('packaging/assets.json').read_text()).values():
            self.assertRegex(item['sha256'],r'^[0-9a-f]{64}$')
            self.assertTrue(item['url'].startswith('https://'))

    def test_symlink_is_not_trusted(self):
        with patch.object(Path,'is_symlink',return_value=True):
            with self.assertRaisesRegex(ValueError,'symbolic link'):
                setup_assets.download(('sample',{}))
