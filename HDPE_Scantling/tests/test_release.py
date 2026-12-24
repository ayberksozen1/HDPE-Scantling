"""The release identity is stated once in version.py. Every file that repeats it must agree."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import version


def text(name):
    return (ROOT/name).read_text(encoding='utf-8-sig')


class Release(unittest.TestCase):
    def test_headers_state_the_current_version(self):
        tag = f'HDPE Scantling v{version.VERSION}'
        for name in ('NOTICE.txt', '00_START_HERE.txt', 'README.md', 'CHANGELOG.md'):
            self.assertIn(tag, text(name).splitlines()[0], name)
        for name in ('RULES.md', 'CLASS_PRESSURE.md', 'ISO_PRESSURE.md'):
            self.assertIn(tag, text(name), name)

    def test_no_file_names_another_scantling_version_as_current(self):
        for name in ('NOTICE.txt', '00_START_HERE.txt', 'README.md', 'RULES.md', 'CLASS_PRESSURE.md',
                     'ISO_PRESSURE.md', 'web/index.html', 'web/help.js'):
            found = set(re.findall(r'HDPE Scantling v(\d+\.\d+(?:\.\d+)?)', text(name)))
            self.assertLessEqual(found, {version.VERSION}, name)

    def test_interface_states_version_author_and_citation(self):
        page = text('web/index.html')
        self.assertIn(f'Research software · Version {version.VERSION}', page)
        self.assertIn(f'<p id="citeText">{version.CITATION}</p>', page)
        for item in (version.AUTHOR, version.AFFILIATION, version.ORCID, version.LICENSE):
            self.assertIn(item, page)
        self.assertIn(f'HDPE Scantling v{version.VERSION}', text('web/help.js'))

    def test_licence_and_citation_files(self):
        licence = text('LICENSE')
        self.assertTrue(licence.startswith('MIT License'))
        self.assertIn(f'Copyright (c) {version.YEAR} {version.AUTHOR}', licence)
        cff = text('CITATION.cff')
        self.assertIn(f'version: "{version.VERSION}"', cff)
        self.assertIn(f'license: {version.LICENSE}', cff)
        self.assertIn(version.ORCID, cff)
        self.assertIn('family-names: "Sözen"', cff)

    def test_short_guide_states_the_version(self):
        import shutil, subprocess
        guide = ROOT/'docs'/'HDPE_Scantling_Manual.pdf'
        self.assertTrue(guide.is_file())
        self.assertTrue(guide.read_bytes().startswith(b'%PDF-'))
        reader = shutil.which('pdftotext')
        if reader:
            words = subprocess.run([reader, '-enc', 'UTF-8', str(guide), '-'], check=True,
                                   capture_output=True).stdout.decode('utf-8')
            self.assertIn(f'Version {version.VERSION}', words)
            self.assertIn(version.CITATION, ' '.join(words.split()))
            self.assertIn('Research use only.', words)

    def test_verification_files_are_shipped(self):
        for name in ('verify.py', 'verification.py', 'study_cases.py', 'reference/ccx/linear.dat',
                     'reference/ccx/nonlinear_p2.dat', 'reference/validation/yan23.csv',
                     'reference/verification/stored.json', 'reference/verification/external.json',
                     'reference/study_cases.json', 'web/verify.js', 'web/verify.css', 'web/cases.js'):
            self.assertTrue((ROOT/name).is_file(), name)

    def test_citation_follows_the_version(self):
        self.assertIn(f'(Version {version.VERSION})', version.CITATION)
        self.assertIn(str(version.YEAR), version.CITATION)


if __name__ == '__main__':
    unittest.main()
