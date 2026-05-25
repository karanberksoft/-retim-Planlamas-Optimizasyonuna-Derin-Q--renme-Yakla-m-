import zipfile
import xml.etree.ElementTree as ET

def extract_text(docx_path):
    try:
        with zipfile.ZipFile(docx_path) as z:
            xml_content = z.read('word/document.xml')
            root = ET.fromstring(xml_content)
            
            # Namespaces
            ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            
            paragraphs = []
            for p in root.findall('.//w:p', ns):
                p_text = "".join(t.text for t in p.findall('.//w:t', ns) if t.text)
                if p_text.strip():
                    paragraphs.append(p_text)
            
            if not paragraphs:
                # fallback: just print all text elements
                paragraphs = [t.text for t in root.findall('.//w:t', ns) if t.text]
                
            return "\n\n".join(paragraphs)
    except Exception as e:
        return f"Error parsing docx: {e}"

docx_path = r"c:\Users\Xaser\Desktop\dql\Üretim Planlaması Optimizasyonuna Derin Q-Öğrenme Yaklaşımı.docx"
text = extract_text(docx_path)
with open(r"c:\Users\Xaser\Desktop\dql\extracted_docx.txt", "w", encoding="utf-8") as f:
    f.write(text)
print("Done! Extracted characters:", len(text))
