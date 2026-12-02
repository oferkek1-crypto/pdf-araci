import os
import sys

import pymupdf
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def ornek_pdf(yol, n=5, etiket="Sayfa"):
    d = pymupdf.open()
    for i in range(n):
        p = d.new_page()
        p.insert_text((72, 100), f"{etiket} {i + 1} merhaba", fontsize=16)
    d.save(yol)
    d.close()
    return yol


@pytest.fixture
def pdf5(tmp_path):
    return ornek_pdf(str(tmp_path / "ornek.pdf"), 5)


@pytest.fixture
def pdf3(tmp_path):
    return ornek_pdf(str(tmp_path / "ikinci.pdf"), 3, "Ek")
