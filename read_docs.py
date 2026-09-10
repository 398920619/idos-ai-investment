import sys, os, re, glob
from docx import Document

def read_docx(path):
    try:
        d = Document(path)
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        # tables
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    except Exception as e:
        return f"[docx error: {e}]"

def read_doc(path):
    """Extract text from legacy .doc (OLE2) using piece table."""
    try:
        import olefile
        ole = olefile.OleFileIO(path)
        if not ole.exists('WordDocument'):
            return "[no WordDocument stream]"
        word = ole.openstream('WordDocument').read()
        # FIB: fcClx at 0x01A2, lcbClx at 0x01A6
        fcClx = int.from_bytes(word[0x01A2:0x01A6], 'little')
        lcbClx = int.from_bytes(word[0x01A6:0x01AA], 'little')
        clx = word[fcClx:fcClx+lcbClx]
        # find Pcdt (starts with 0x02)
        i = 0
        while i < len(clx) and clx[i] != 0x02:
            # Grpprl: 1 byte type + 2 byte size
            if clx[i] == 0x01:
                i += 1 + int.from_bytes(clx[i+1:i+3], 'little')
            else:
                i += 1
        if i >= len(clx):
            return "[no Pcdt]"
        # PlcPcd: n+1 CPs (4 bytes each) then n PCDs (8 bytes each)
        n = (len(clx) - i - 1) // (4 + 8)  # rough
        # Actually: after 0x02 byte, first 4*n+4 bytes are CPs, then 8*n PCDs
        pcdt = clx[i+1:]
        # determine n from total length
        # length = 4*(n+1) + 8*n = 12n + 4  -> n = (len-4)/12
        nn = (len(pcdt) - 4) // 12
        cps = [int.from_bytes(pcdt[4*j:4*j+4], 'little') for j in range(nn+1)]
        pcds = []
        base = 4*(nn+1)
        for j in range(nn):
            pcd = pcdt[base+8*j: base+8*j+8]
            fc = int.from_bytes(pcd[2:6], 'little')
            fCompressed = (fc & 0x40000000) != 0
            fcReal = fc & 0x3FFFFFFF
            pcds.append((fcReal, fCompressed))
        out = []
        for j in range(nn):
            start, end = cps[j], cps[j+1]
            fcReal, fCompressed = pcds[j]
            length = end - start
            if fCompressed:
                # 1 byte per char, ANSI (cp1252)
                txt = word[fcReal: fcReal + length]
                try:
                    out.append(txt.decode('cp1252', errors='ignore'))
                except:
                    out.append(txt.decode('latin-1', errors='ignore'))
            else:
                txt = word[fcReal: fcReal + length*2]
                try:
                    out.append(txt.decode('utf-16-le', errors='ignore'))
                except:
                    out.append(txt.decode('utf-16', errors='ignore'))
        return "\n".join(out)
    except Exception as e:
        return f"[doc error: {e}]"

def main(root):
    files = glob.glob(os.path.join(root, "**", "*.docx"), recursive=True) + \
            glob.glob(os.path.join(root, "**", "*.doc"), recursive=True)
    # exclude temp ~$ files
    files = [f for f in files if not os.path.basename(f).startswith('~$')]
    for f in sorted(files):
        print("="*80)
        print("FILE:", f)
        print("="*80)
        if f.lower().endswith('.docx'):
            txt = read_docx(f)
        else:
            txt = read_doc(f)
        # collapse excessive whitespace
        txt = re.sub(r'\n{3,}', '\n\n', txt)
        print(txt)
        print()

if __name__ == '__main__':
    main(sys.argv[1])
