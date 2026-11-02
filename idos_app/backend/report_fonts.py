"""Packaged OFL font: portable PDF embedding and offline chart labels."""
from pathlib import Path
import logging

FONT_PATH = Path(__file__).with_name('fonts') / 'IDOSResearchSansSC-Regular.ttf'

def pdf_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    name='IDOSResearchSansSC'
    try:
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name,str(FONT_PATH)))
            pdfmetrics.registerFontFamily(name,normal=name,bold=name,italic=name,boldItalic=name)
        return name
    except Exception as error:
        # Keep the old PDF feature usable if a partial installation omits fonts.
        logging.getLogger(__name__).warning('Packaged PDF font unavailable; reader font fallback: %s',type(error).__name__)
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
        return 'STSong-Light'
