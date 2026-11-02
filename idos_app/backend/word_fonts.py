"""Embed an OFL subset for portable existing Word text, never flatten to images."""
import io
import uuid
import logging

def embed(document):
    try:
        from fontTools.ttLib import TTFont
        from fontTools import subset
        from docx.opc.part import Part
        from docx.opc.packuri import PackURI
        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        from docx.oxml import parse_xml,OxmlElement
        from docx.oxml.ns import qn
        from report_fonts import FONT_PATH
        font=TTFont(FONT_PATH)
        try:
            if font['OS/2'].fsType & 0x0002:raise ValueError('Font embedding restricted')
            text=''.join(document.element.itertext())
            options=subset.Options();options.name_IDs=['*'];options.recalc_timestamp=False
            reducer=subset.Subsetter(options=options);reducer.populate(text=text+'IDOS 0123456789')
            reducer.subset(font);buffer=io.BytesIO();font.save(buffer)
        finally:font.close()
        guid=uuid.uuid4();key=guid.bytes[::-1];data=bytearray(buffer.getvalue())
        for i in range(32):data[i]^=key[i%16]
        part=document.part.part_related_by(RT.FONT_TABLE)
        embedded=Part(PackURI('/word/fonts/idos-regular.odttf'),'application/vnd.openxmlformats-officedocument.obfuscatedFont',bytes(data),part.package)
        relation=part.relate_to(embedded,RT.FONT)
        root=parse_xml(part.blob);entry=OxmlElement('w:font');entry.set(qn('w:name'),'IDOS Research Sans SC')
        regular=OxmlElement('w:embedRegular');regular.set(qn('r:id'),relation);regular.set(qn('w:fontKey'),'{'+str(guid).upper()+'}');regular.set(qn('w:subsetted'),'true');entry.append(regular);root.append(entry)
        from lxml import etree
        part._blob=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
        for name in ('Normal','Title','Heading 1','Heading 2','Heading 3','List Bullet'):
            style=document.styles[name];style.font.name='IDOS Research Sans SC';style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'IDOS Research Sans SC')
        # Links have their own run font rather than inheriting Normal.
        for node in document.element.iter(qn('w:rFonts')):
            for attr in ('ascii','hAnsi','eastAsia','cs'):node.set(qn('w:'+attr),'IDOS Research Sans SC')
        return True
    except Exception as error:
        logging.getLogger(__name__).warning('Word font embedding unavailable: %s',type(error).__name__)
        return False
