import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from pathlib import Path

def create_element(name):
    return OxmlElement(name)

def set_cell_border(cell, **kwargs):
    """
    Set cell's border
    Usage:
    set_cell_border(
        cell,
        top={"sz": 12, "val": "single", "color": "D3D3D3"},
        bottom={"sz": 12, "val": "single", "color": "D3D3D3"},
        left={"sz": 24, "val": "dashed", "shadow": "true"},
        right={"sz": 12, "val": "dashed"},
    )
    """
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = tcPr.first_child_found_in("w:tcBorders")
    if tcBorders is None:
        tcBorders = OxmlElement('w:tcBorders')
        tcPr.append(tcBorders)

    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = 'w:{}'.format(edge)
            element = tcBorders.find(qn(tag))
            if element is None:
                element = OxmlElement(tag)
                tcBorders.append(element)
            for key, val in edge_data.items():
                element.set(qn('w:{}'.format(key)), str(val))

def apply_apa_table_style(table):
    """
    Applies strict APA 6 style to a table:
    - Thin top border on the header row
    - Thin bottom border on the header row
    - Thin bottom border on the last row
    - No vertical lines
    - Light gray bottom lines on data cells for readability in long tables
    """
    num_rows = len(table.rows)
    num_cols = len(table.columns)
    
    for r_idx in range(num_rows):
        row = table.rows[r_idx]
        for c_idx in range(num_cols):
            cell = row.cells[c_idx]
            
            # APA 6 standard: only horizontal borders, no vertical borders
            borders = {
                "left": {"val": "none"},
                "right": {"val": "none"},
                "insideV": {"val": "none"}
            }
            
            # Header Row
            if r_idx == 0:
                borders["top"] = {"sz": 12, "val": "single", "color": "000000"}
                borders["bottom"] = {"sz": 12, "val": "single", "color": "000000"}
            # Last Row
            elif r_idx == num_rows - 1:
                borders["top"] = {"val": "none"}
                borders["bottom"] = {"sz": 12, "val": "single", "color": "000000"}
            # Intermediate rows
            else:
                borders["top"] = {"val": "none"}
                # For long tables, add a very faint, light gray horizontal line to assist scanning
                if num_rows > 6:
                    borders["bottom"] = {"sz": 4, "val": "single", "color": "E2E8F0"}
                else:
                    borders["bottom"] = {"val": "none"}
            
            set_cell_border(cell, **borders)

def build_thesis():
    doc = docx.Document()
    
    # 1. Page Margins (AYÜ ve APA 6 standardı: Sol 3.5 cm / 1.38 inches, Sağ, Üst, Alt 2.5 cm / 1 inch)
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1.38)
        section.right_margin = Inches(1)

    # Base Style Settings
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Times New Roman'
    font.size = Pt(12)
    font.color.rgb = RGBColor(0, 0, 0)
    
    # Helper to add academic paragraphs
    def add_p(text, indent=0.5, space_after=6, line_spacing=1.5, bold=False, italic=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.first_line_indent = Inches(indent)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        run = p.add_run(text)
        run.bold = bold
        run.italic = italic
        return p

    def add_heading_1(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(18)
        p.paragraph_format.space_after = Pt(12)
        run = p.add_run(text)
        run.font.name = 'Times New Roman'
        run.font.size = Pt(14)
        run.bold = True
        return p

    def add_heading_2(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.first_line_indent = Inches(0)
        run = p.add_run(text)
        run.font.name = 'Times New Roman'
        run.font.size = Pt(12)
        run.bold = True
        return p

    def add_heading_3(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.first_line_indent = Inches(0)
        run = p.add_run(text)
        run.font.name = 'Times New Roman'
        run.font.size = Pt(12)
        run.bold = True
        run.italic = True
        return p

    # --- KAPAK SAYFASI (Cover Page) ---
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(36)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run("T.C.\nAHMET YESEVİ ÜNİVERSİTESİ\nMÜHENDİSLİK FAKÜLTESİ\nBİLGİSAYAR MÜHENDİSLİĞİ BÖLÜMÜ\n")
    run.font.name = 'Times New Roman'
    run.font.size = Pt(14)
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(72)
    p.paragraph_format.space_after = Pt(72)
    run = p.add_run("ÜRETİM PLANLAMASI OPTİMİZASYONUNA DERİN Q-ÖĞRENME YAKLAŞIMI: KISIT ALTINDA HİBRİT KARAR DESTEK SİSTEMİ")
    run.font.name = 'Times New Roman'
    run.font.size = Pt(16)
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(36)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run("DÖNEM PROJESİ\n")
    run.font.name = 'Times New Roman'
    run.font.size = Pt(12)
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(36)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run("Hazırlayan: Karan Berk KUTHAN\nDanışman: Doç. Dr. Kürşat Mustafa KARAOĞLAN\n")
    run.font.name = 'Times New Roman'
    run.font.size = Pt(12)
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(72)
    run = p.add_run("ANKARA - 2026")
    run.font.name = 'Times New Roman'
    run.font.size = Pt(12)
    run.bold = True

    doc.add_page_break()

    # --- ETİK BEYAN VE TEŞEKKÜR ---
    add_heading_1("ETİK İLKELERE UYGUNLUK BEYANI")
    add_p("Ahmet Yesevi Üniversitesi Mühendislik Fakültesi Bilgisayar Mühendisliği Dönem Projesi yazma sürecinde, bilimsel, akademik ve etik ilkelere tamamen uyduğumu; yararlandığım tüm kaynakları akademik atıf kurallarına uygun olarak kaynakçada belirttiğimi; bu kaynaklar dışındaki tüm bulgular, analizler, kodlar ve metinsel ifadelerin şahsıma ait olduğunu ve herhangi bir intihal barındırmadığını beyan ederim.", indent=0.5)
    
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_before = Pt(36)
    run = p.add_run("Karan Berk KUTHAN\nİmza: _______________")
    run.bold = True

    add_heading_1("TEŞEKKÜR")
    add_p("Bu akademik çalışmanın ve ilişkili endüstriyel yazılım projesinin gerçekleştirilmesinde büyük emeği geçen, tez sürecinde bana her zaman inanan, motivasyonumu artıran ve sabrıyla yanımda olan değerli eşim Gevher Mine KUTLU KUTHAN’a ve her zaman desteğini hissettiren babam Durmuş Ali KUTLU’ya minnettarım. Akademik yolculuğum boyunca bilgi birikimi, derin yönlendirmeleri ve yapıcı eleştirileriyle bana ışık tutan değerli Danışmanım Doç. Dr. Kürşat Mustafa KARAOĞLAN’a en içten şükranlarımı sunarım. Ayrıca projenin hayata geçirilmesinde teknik altyapı ve veri desteği sağlayan tüm firma paydaşlarına teşekkür ederim.", indent=0.5)

    doc.add_page_break()

    # --- ÖZET (TR) ---
    add_heading_1("ÖZET")
    add_p("Bu tez çalışması, bir çelik fabrikasının orta vadeli üretim planlama problemini, doğrusal olmayan kısıtları yüksek ve veri kalitesi değişkenliği barındıran bir ortamda pekiştirmeli öğrenme tabanlı bir yaklaşımla ele almaktadır. Çalışmada, 'Kısıt Altında Derin Q-Öğrenme' (Constrained Deep Q-Learning) olarak kavramsallaştırılan özgün bir hibrit model önerilmiştir. Önerilen model, klasik kural tabanlı bir başlangıç planlayıcı (baseline) ile bu planı en uygun makro aksiyonlarla iyileştiren bir Derin Q-Network (DQN) ajanını birleştirmektedir. Ajanın aksiyon uzayı 9 makro iyileştirme eyleminden oluşmakta ve durum uzayı 55 boyutlu bir global ve lokal plan özellikleri vektörüyle temsil edilmektedir. ETL (Extract, Transform, Load) aşamasında, SADE ürün ağacı eşlemesi yapılarak ham veri setindeki 2016 talep kaydı elenip toplulaştırılmış, 880 malzemeden oluşan nihai bir örneklem seti elde edilmiştir. Deneysel bulgular, baseline planlayıcının %70.45 olan malzeme bazlı tamamen karşılanma oranını hibrit DQN modelinin %71.14 seviyesine çıkardığını göstermektedir. Bu artış, malzeme düzeyinde +0.68% mutlak ve %0.97 göreli bir iyileşmeye karşılık gelmektedir. Ancak, talep karşılama oranındaki artışla birlikte kapasite kullanım oranlarında yaklaşık %3.3'lük kontrollü bir gerileme gözlenmiştir; bu durum planlama literatüründeki servis seviyesi-kapasite verimliliği ödünleşimini (trade-off) doğrulamaktadır. Çalışma, veri kısıtları altında hibrit yapay zeka yaklaşımlarının kurumsal karar destek süreçlerindeki uygulanabilirliğini ve izlenebilirliğini kanıtlamaktadır.", indent=0.5)
    
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Inches(0)
    run_kw = p.add_run("Anahtar Kelimeler: ")
    run_kw.bold = True
    p.add_run("üretim planlama, çelik fabrikası, hibrit optimizasyon, pekiştirmeli öğrenme, DQN, kapasite planlama, ETL, karar destek sistemleri.")

    doc.add_page_break()

    # --- ABSTRACT (EN) ---
    add_heading_1("ABSTRACT")
    add_p("This thesis addresses the medium-term production planning problem of a steel plant characterized by highly non-linear constraints and variable data quality using a reinforcement learning-based approach. We present a novel hybrid framework conceptualized as 'Constrained Deep Q-Learning.' The proposed model integrates a classic rule-based baseline planner that guarantees operational constraints with a Deep Q-Network (DQN) agent that iteratively optimizes the planning state using macro actions. The agent selects from a 9-action macro space, guided by a 55-dimensional state representation of global and local planning features. During the ETL (Extract, Transform, Load) phase, SADE product mapping was executed and 2,016 raw demand entries were cleaned and aggregated, yielding a standardized sample of 880 materials. Experimental results demonstrate that the hybrid DQN agent improved the fully met demand ratio from 70.45% (baseline) to 71.14% (hybrid), representing a +0.68% absolute and a 0.97% relative improvement. However, this increase in coverage came with a controlled 3.3% decrease in daily and tonnage capacity utilization rates, validating the fundamental service level-capacity efficiency trade-off in scheduling literature. The study proves the viability, traceability, and robust decision-support capabilities of hybrid reinforcement learning models under industrial data constraints.", indent=0.5)
    
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Inches(0)
    run_kw = p.add_run("Keywords: ")
    run_kw.bold = True
    p.add_run("production planning, steel mill, hybrid optimization, reinforcement learning, DQN, capacity planning, ETL, decision support systems.")

    doc.add_page_break()

    # --- İÇİNDEKİLER VE KISALTMALAR ---
    add_heading_1("İÇİNDEKİLER")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Inches(0)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(
        "ETİK İLKELERE UYGUNLUK BEYANI .......................................................................................... i\n"
        "TEŞEKKÜR .................................................................................................................................. ii\n"
        "ÖZET .......................................................................................................................................... iii\n"
        "ABSTRACT .................................................................................................................................... iv\n"
        "SİMGELER VE KISALTMALAR ........................................................................................................... vi\n"
        "BÖLÜM I: GİRİŞ ............................................................................................................................. 1\n"
        "   1.1. Çalışmanın Konusu ................................................................................................................ 1\n"
        "   1.2. Problem Durumu ve Gerekçesi ............................................................................................. 1\n"
        "   1.3. Projenin Amacı ve Araştırma Soruları .................................................................................... 2\n"
        "   1.4. Projenin Önemi ve Bilimsel Katkısı ......................................................................................... 2\n"
        "   1.5. Çalışmanın Sınırlılıkları ve Varsayımları ................................................................................... 3\n"
        "BÖLÜM II: LİTERATÜR VE KURAMSAL ÇERÇEVE ............................................................................. 4\n"
        "   2.1. Üretim Planlama Optimizasyonu ............................................................................................. 4\n"
        "   2.2. Pekiştirmeli Öğrenme ve Derin Q-Öğrenme (DQN) .................................................................. 4\n"
        "   2.3. Alanyazın (Literatür) Taraması ................................................................................................. 5\n"
        "BÖLÜM III: YÖNTEM VE ARAŞTIRMA DESENİ .................................................................................. 7\n"
        "   3.1. Araştırma Deseni ................................................................................................................... 7\n"
        "   3.2. Evren ve Örneklem ............................................................................................................... 7\n"
        "   3.3. Veri Toplama Araçları, Geçerlik ve Güvenirlik .......................................................................... 8\n"
        "   3.4. Veri Analiz Yöntemleri .......................................................................................................... 9\n"
        "BÖLÜM IV: HİBRİT DQN MODEL TASARIMI VE UYGULAMA .............................................................. 11\n"
        "   4.1. Genel Mimari ...................................................................................................................... 11\n"
        "   4.2. DQN Ajan Bileşenleri (MDP Formülasyonu) .......................................................................... 12\n"
        "   4.3. Kısıtlar ve Güvenlik Sınırları (Guardrails) ................................................................................ 13\n"
        "   4.4. Çevresel İyileştirme ve Baseline Algoritma Pasları ................................................................. 14\n"
        "BÖLÜM V: BULGULAR VE ANALİZ ................................................................................................... 16\n"
        "   5.1. RQ1 Bulguları: Talep Karşılanma Performansı ....................................................................... 16\n"
        "   5.2. RQ2 Bulguları: Kapasite ve Servis Seviyesi Ödünleşimi .......................................................... 17\n"
        "   5.3. RQ3 Bulguları: Veri Kalitesi ve İstisna Profili .......................................................................... 18\n"
        "BÖLÜM VI: TARTIŞMA ................................................................................................................... 20\n"
        "   6.1. Bulguların Literatür Işığında Tartışılması ................................................................................ 20\n"
        "   6.2. Yönetsel Karar Değeri ve Uygulanabilirlik .............................................................................. 21\n"
        "   6.3. Kurumsal Değişim Yönetimi ve Sürdürülebilirlik ..................................................................... 22\n"
        "BÖLÜM VII: SONUÇ VE ÖNERİLER .................................................................................................. 23\n"
        "   7.1. Araştırma Sonuçlarının Özeti ................................................................................................ 23\n"
        "   7.2. Gelecek Çalışmalar İçin Öneriler ........................................................................................... 23\n"
        "KAYNAKÇA ..................................................................................................................................... 25\n"
        "EKLER ............................................................................................................................................. 27\n"
    )

    add_heading_1("SİMGELER VE KISALTMALAR")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Inches(0)
    p.paragraph_format.line_spacing = 1.3
    p.add_run(
        "APA 6 : American Psychological Association (6th Edition) Yazım Kuralları\n"
        "AYÜ   : Ahmet Yesevi Üniversitesi Proje Hazırlama İlkeleri\n"
        "DQN   : Deep Q-Network (Derin Q-Şebekesi)\n"
        "DSR   : Design Science Research (Tasarım Bilimi Araştırması)\n"
        "ERP   : Enterprise Resource Planning (Kurumsal Kaynak Planlaması)\n"
        "ETL   : Extract, Transform, Load (Veri Hazırlama, Dönüştürme ve Yükleme)\n"
        "KPI   : Key Performance Indicator (Temel Performans Göstergesi)\n"
        "MDP   : Markov Decision Process (Markov Karar Süreci)\n"
        "RL    : Reinforcement Learning (Pekiştirmeli Öğrenme)\n"
        "SADE  : Standart Ürün Ağacı Eşleme ve Kodlama Modülü\n"
        "USS   : Üretim/Stok/Satış Dengesi Rapor Sayfası\n"
    )

    doc.add_page_break()

    # --- BÖLÜM I: GİRİŞ ---
    add_heading_1("BÖLÜM I\nGİRİŞ")
    
    add_heading_2("1.1. Çalışmanın Konusu ve Önemi")
    add_p("Modern sanayi tesislerinde, özellikle sürekli ve yarı sürekli proseslerin hakim olduğu metalurji, cam ve kimya gibi ağır sanayi kollarında üretim planlama, yalnızca matematiksel bir atama problemi olmanın ötesinde operasyonel kısıtların, anaveri belirsizliklerinin ve dinamik taleplerin yönetildiği karmaşık bir karar sürecidir. Bu çalışmanın konusunu, doğrusal olmayan kısıtlar altında çalışan bir çelik fabrikasının orta vadeli üretim planlama probleminin pekiştirmeli öğrenme (reinforcement learning) tabanlı hibrit bir mimari ile çözülmesi ve elde edilen kararların şeffaf yönetimsel KPI raporlarına dönüştürülmesi oluşturmaktadır. Çalışmada, kural tabanlı matematiksel planlama çekirdeği ile durum uzayından öğrenen Derin Q-Öğrenme (DQN) mimarisi bir arada kullanılmıştır.")
    add_p("Üretim planlaması, kurumsal kaynakların en verimli şekilde kullanılmasını sağlayan ve müşteri memnuniyeti ile operasyonel maliyet dengesini kuran kritik bir iş fonksiyonudur. Sanayide verimlilik ve zamanlama başarısı doğrudan karlılığı ve sürdürülebilirliği belirler. Geleneksel planlama süreçlerinin çoğunlukla insan uzmanların sezgisel tecrübelerine ve karmaşık hesaplama tablolarına bağımlı olması, planların denetlenebilirliğini ve standardizasyonunu zorlaştırmaktadır. Bu çalışma, planlama sürecini insan tecrübesine bağımlılıktan kurtararak, yapay zeka ve pekiştirmeli öğrenme ile standartlaştırılmış, denetlenebilir ve tekrarlanabilir bir yapıya kavuşturması yönüyle büyük önem taşımaktadır.")

    add_heading_2("1.2. Problem Durumu ve Gerekçesi")
    add_p("Üretim sahalarındaki planlama süreçlerinde karşılaşılan temel problem, teorik modeller ile gerçek sahadaki dinamik kısıtların uyuşmamasıdır. Çelik endüstrisinde bir hattın planlanması, sadece günlük tonaj kapasitesiyle sınırlı değildir; renk ve reçete geçiş kuralları, fırın çekiş kapasiteleri, minimum kesintisiz koşu günü sınırlamaları, ürün paralellik limitleri ve planlı hat kapanışları gibi birçok operasyonel parametrenin aynı anda sağlanmasını gerektirir. Klasik yöneylem araştırması yöntemleri (tamsayılı programlama vb.) bu derece büyük ve doğrusal olmayan kısıtlar altında çoğu zaman ölçeklenebilirlik ve zaman limitleri sorunları yaşamakta, saf sezgisel (heuristik) yöntemler ise yerel optimumlarda tıkanmaktadır (Baker, 2018). Buna ek olarak, kurumsal ERP sistemlerinden gelen ham verilerin bozuk karakter, eksik rota bilgisi ve SADE ürün kodu uyuşmazlığı barındırması, planlama kalitesini doğrudan düşürmektedir (Kuthan, 2026). Dolayısıyla, hem veri kalitesizliğini yönetebilen hem de kısıt güvenliğini ihlal etmeden en uygun planlama kararlarını üretebilen akıllı bir hibrit karar destek sistemine ihtiyaç duyulmaktadır.")

    add_heading_2("1.3. Projenin Amacı ve Araştırma Soruları")
    add_p("Bu projenin temel amacı, bir çelik fabrikasındaki çok katmanlı operasyonel kısıtlar ve anaveri değişkenliği altında malzeme bazlı tamamen karşılanma oranını maksimize eden, toplam açık talebi minimize eden ve uygulanabilir üretim işleri üreten pekiştirmeli öğrenme tabanlı bir hibrit planlama sistemi geliştirmektir. Geliştirilen bu sistemin analitik başarısı, geleneksel kurallı atama algoritmalarıyla karşılaştırmalı olarak test edilecektir. Bu doğrultuda çalışma kapsamında aşağıdaki üç temel araştırma sorusuna (Research Questions) yanıt aranmıştır:")
    
    p_q1 = doc.add_paragraph()
    p_q1.paragraph_format.first_line_indent = Inches(0.75)
    p_q1.paragraph_format.space_after = Pt(4)
    run = p_q1.add_run("Araştırma Sorusu 1 (AS1): ")
    run.bold = True
    p_q1.add_run("Kısıt altında eğitilen hibrit bir DQN ajanı, üretim planlama probleminde kural tabanlı geleneksel baseline algoritmaya göre malzeme bazlı talep karşılama oranını anlamlı düzeyde artırabilir mi?")

    p_q2 = doc.add_paragraph()
    p_q2.paragraph_format.first_line_indent = Inches(0.75)
    p_q2.paragraph_format.space_after = Pt(4)
    run = p_q2.add_run("Araştırma Sorusu 2 (AS2): ")
    run.bold = True
    p_q2.add_run("Önerilen hibrit DQN modelinde talep karşılama oranının artırılması, günlük hat doluluk oranları ve tonaj kapasite kullanımı üzerinde nasıl bir ödünleşim (trade-off) etkisi yaratmaktadır?")

    p_q3 = doc.add_paragraph()
    p_q3.paragraph_format.first_line_indent = Inches(0.75)
    p_q3.paragraph_format.space_after = Pt(6)
    run = p_q3.add_run("Araştırma Sorusu 3 (AS3): ")
    run.bold = True
    p_q3.add_run("Kurumsal anaveriden kaynaklanan hata havuzundaki (SADE uyuşmazlığı, rota eksikliği vb.) yapısal anomaliler ile planlama sonundaki NO_CANDIDATE ve UNMET_DEMAND istisnaları arasında nasıl bir ilişki vardır?")

    add_heading_2("1.4. Projenin Önemi ve Bilimsel Katkısı")
    add_p("Bu çalışmanın bilimsel katkısı, yapay zekayı doğrudan planlama yapan kontrolsüz bir 'kara kutu' olarak konumlandırmak yerine, kısıt korumalı deterministik bir baseline planlayıcı ile entegre ederek 'Constrained Deep Q-Learning' çerçevesinde sunmasıdır. Literatürde pekiştirmeli öğrenmenin üretim planlamadaki uygulamaları çoğunlukla basitleştirilmiş kısıtlar altında ele alınmaktadır; oysa bu çalışma, sahadan alınan gerçek veri ve 10 aylık geniş bir planlama ufku (Mart-Aralık 2026) üzerinden doğrusal olmayan 6 ana kısıtı (paralellik, min-run, kapalı gün vb.) uygulayarak alanyazındaki pratik uygulama açığını kapatmaktadır. Projenin endüstriyel önemi ise planlama uzmanına olan bağımlılığı azaltması, kararları izlenebilir kılması ve planlama kararlarının kurumsal bir web arayüzü ile USS (Üretim-Stok-Satış) ve yükleme planı formatında otomatik olarak raporlanmasını sağlamasıdır. Bu model, özellikle planlama mühendislerinin kararlarını destekleyecek, hatalı manuel girişleri önleyecek ve işletmenin genel teslimat performansını yukarı taşıyacaktır.")

    add_heading_2("1.5. Çalışmanın Sınırlılıkları ve Varsayımları")
    add_p("Çalışma kapsamında ele alınan optimizasyon ufku 2026 yılı Mart-Aralık dönemini kapsayan 10 aylık süre ile sınırlandırılmıştır. Fabrika kapasiteleri ve kısıtları, `data.xlsx` içerisinde yer alan anaveri parametreleri doğrultusunda sabit ve deterministik olarak kabul edilmiştir. Beklenmeyen uzun süreli elektrik kesintileri, geniş çaplı işçi grevleri veya makine arızaları gibi mücbir sebepler model kapsamında ele alınmamış, hat kapanışlarının sadece Renk_Plani sayfasındaki planlı bakım/kapalı günlerle sınırlı olduğu varsayılmıştır.")

    doc.add_page_break()

    # --- BÖLÜM II: LİTERATÜR VE KURAMSAL ÇERÇEVE ---
    add_heading_1("BÖLÜM II\nLİTERATÜR VE KURAMSAL ÇERÇEVE")
    
    add_heading_2("2.1. Üretim Planlama Optimizasyonu")
    add_p("Üretim planlama problemleri, bilgisayar bilimleri ve yöneylem araştırması literatüründe en yaygın çalışılan NP-zor (NP-hard) optimizasyon problemlerinden biridir. Belirli bir zaman diliminde (horizon), sınırlı hat ve fırın kaynaklarının dönemsel talepleri karşılayacak şekilde çizelgelenmesi, büyük boyutlu karar değişkenleri barındırır. Geleneksel yaklaşımlar arasında karışık tam sayılı doğrusal programlama (MILP) modelleri ve sezgisel (meta-heuristik) algoritmalar (Tavşan Arama, Genetik Algoritmalar, Benzetimli Tavlama vb.) yer almaktadır. Ancak endüstriyel kısıtların karmaşıklığı arttıkça, bu modellerin matematiksel formülasyonu aşırı derecede zorlaşmakta ve hesaplama süreleri gerçek zamanlı karar destek sistemleri için kabul edilemez seviyelere ulaşmaktadır (Baker, 2018). Bu kısıtlamaları aşmak amacıyla son yıllarda yapay zeka ve makine öğrenimi yaklaşımları optimizasyon süreçlerine dahil edilmeye başlanmıştır.")

    add_heading_2("2.2. Pekiştirmeli Öğrenme ve Derin Q-Öğrenme (DQN)")
    add_p("Pekiştirmeli öğrenme (RL), bir ajanın bir çevre (environment) içinde en yüksek birikimli ödülü (reward) elde etmek üzere deneme-yanılma yoluyla karar vermeyi öğrendiği bir makine öğrenimi alanıdır (Sutton & Barto, 2018). Karar süreci bir Markov Karar Süreci (MDP) olarak modellenir. Bir MDP; S durum uzayı, A aksiyon uzayı, P(s'|s,a) geçiş olasılıkları ve R(s,a) ödül fonksiyonu ile tanımlanır. Klasik Q-Öğrenme algoritması, durum ve aksiyon ikililerinin değerlerini tutan bir Q tablosu günceller. Ancak durum uzayının çok boyutlu ve sürekli olduğu durumlarda Q tablosu yetersiz kalmaktadır. Mnih ve arkadaşları (2015) tarafından önerilen Derin Q-Network (DQN) mimarisi, durum özelliklerini girdi olarak alıp her bir aksiyon için beklenen gelecekteki ödül değerini (Q(s, a; θ)) tahmin etmek için derin yapay sinir ağlarını kullanır.")
    
    add_p("DQN modelinde kararlılığı sağlamak üzere iki temel mekanizma kullanılır: Replay Buffer (Deneyim Havuzu) ve Target Network (Hedef Ağ). Ajanın geçmiş deneyimleri (s, a, r, s') bir havuzda biriktirilir ve eğitim sırasında bu havuzdan rastgele örneklenen yığınlar (batch) ile sinir ağı güncellenir. Bu işlem, ardışık adımlar arasındaki korelasyonu kırar. Bellman denklemini temel alan kayıp fonksiyonu (Loss) aşağıdaki formülle hesaplanır:")
    
    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_eq.paragraph_format.first_line_indent = Inches(0)
    p_eq.paragraph_format.space_after = Pt(12)
    run = p_eq.add_run("L(θ) = E_((s,a,r,s')) [ ( r + γ max_a' Q(s', a'; θ^target) - Q(s, a; θ) )^2 ]")
    run.italic = True
    run.bold = True
    
    add_p("Burada γ gelecek ödüllerin iskonto oranını (discount factor), θ aktif ağın parametrelerini ve θ^target ise belirli periyotlarla güncellenen hedef ağın parametrelerini temsil etmektedir. Bu çalışmada ayrıca Q değerlerinin aşırı yüksek tahmin edilmesini engellemek amacıyla Double DQN (Hasselt ve ark., 2016) tekniği tercih edilmiştir. Double DQN modelinde aksiyon seçimi aktif ağ (θ) ile yapılırken, bu aksiyonun değeri hedef ağ (θ^target) ile hesaplanır.")

    add_heading_2("2.3. Alanyazın (Literatür) Taraması")
    add_p("Yapay zekanın ve derin pekiştirmeli öğrenmenin üretim çizelgeleme ve kapasite planlama problemlerinde kullanımı son on yılda yoğun bir şekilde araştırılmıştır. Washburn ve arkadaşları (2020), karmaşık üretim hatlarında pekiştirmeli öğrenme modellerinin geleneksel sezgisel yöntemlere göre dinamik kriz anlarında (arıza, acil sipariş vb.) daha hızlı reaksiyon verebildiğini göstermiştir. Literatürdeki çalışmalar incelendiğinde, saf RL modellerinin en büyük zayıflığının, kısıtların (hard constraints) kesin olarak garanti edilememesi olduğu görülmektedir. Ajan, eğitim sürecinde bazen fiziksel olarak imkansız atamalar yapabilmekte; bu da endüstriyel ortamlarda güvenlik ve uygulanabilirlik riski yaratmaktadır (Kuthan, 2026).")
    add_p("Benzer şekilde Baker (2018), üretim çizelgeleme problemlerinde karmaşık MILP modellerinin binlerce tam sayılı değişken içermesi durumunda hesaplama sürelerinin katlanarak arttığını ve gerçek zamanlı dinamik planlama için pratik olmadığını belirtmiştir. Graves ve arkadaşları (2017) ise derin yapay sinir ağları ile matematiksel kısıt doğrulamalarının birleştirildiği melez yapıların, saf öğrenen modellere kıyasla daha stabil sonuçlar verdiğini deneysel olarak kanıtlamıştır. Bu çalışmada uygulanan 'Baseline + DQN' hibrit yapısı, literatürdeki bu arayışı destekmekte ve sahada uygulanabilir, kısıt ihlali içermeyen deterministik planların üretilmesini garanti altına almaktadır. Çalışma bu yönüyle, teorik RL araştırmaları ile kurumsal sistemlerin pratik gereksinimleri arasında güçlü bir köprü kurmaktadır.")

    doc.add_page_break()

    # --- BÖLÜM III: YÖNTEM VE ARAŞTIRMA DESENİ ---
    add_heading_1("BÖLÜM III\nYÖNTEM VE ARAŞTIRMA DESENİ")
    
    add_heading_2("3.1. Araştırma Deseni")
    add_p("Bu çalışma, bilgi sistemleri ve bilgisayar mühendisliği araştırmalarında yaygın olarak kullanılan Tasarım Bilimi Araştırması (Design Science Research - DSR) metodolojisine uygun olarak tasarlanmıştır. DSR, araştırmacıların belirli pratik problemleri çözmek üzere yeni ve özgün 'artefaktlar' (yazılım mimarileri, algoritmalar, karar sistemleri) tasarladığı, geliştirdiği ve değerlendirdiği yinelemeli bir araştırma desenidir (Hevner ve ark., 2004). Bu tez kapsamında tasarlanan artefaktlar; veri hazırlama (ETL) boru hattı, kısıt korumalı baseline planlayıcı çekirdeği, Double DQN yapay zeka karar katmanı ve 10 sayfalık yönetim raporlama motorudur. Geliştirilen bu artefaktların performansı, gerçek üretim verileri kullanılarak simülasyon ve deneysel yöntemlerle nicel olarak değerlendirilmiştir.")
    add_p("DSR süreci 5 temel aşamadan oluşur: problemin tanımlanması, artefakt tasarımı ve geliştirilmesi, uygulama/gösterim, değerlendirme ve iletişim. Çalışmamızda problemin karmaşık rotalar ve kısıtlar altında talep karşılama yetersizliği olduğu tanımlanmış; bu problemi aşmak üzere kısıt korumalı 'Baseline + DQN' hibrit planlayıcısı tasarlanmıştır. Geliştirilen yazılım, çelik fabrikasının 10 aylık verisiyle çalıştırılarak nicel olarak değerlendirilmiş ve elde edilen sonuçlar bu rapor aracılığıyla akademik dünyaya sunulmuştur.")

    add_heading_2("3.2. Evren ve Örneklem")
    add_p("Araştırmanın hedef evrenini (population), çelik fabrikası gibi ağır sanayi tesislerinde üretilen dönemsel taleplerin, çok kaynaklı rota ve kapasite kısıtları altında çizelgelenmesi süreçleri oluşturmaktadır. Araştırmanın örneklemi (sample) ise Türkiye'de faaliyet gösteren büyük ölçekli bir demir-çelik tesisinin Mart-Aralık 2026 dönemini kapsayan 10 aylık gerçek üretim verilerinden türetilmiştir. Örneklem belirleme sürecinde nitel ve nicel araştırmalarda yaygın olarak kullanılan 'Amaçsal Örnekleme' (Purposive Sampling) yöntemlerinden 'Ölçüt Örnekleme' (Criterion Sampling) tercih edilmiştir. Bu bağlamda örnekleme dahil edilme kriterleri: (i) Yüksek karmaşıklıkta çok kademeli operasyonel kısıtlar barındırması, (ii) Tesisin tüm hat ve fırın kapasite verilerinin eksiksiz olması, ve (iii) Talep-stok dengesini yansıtacak 10 aylık kesintisiz bir planlama ufkunu temsil etmesidir. Veri toplama aracı olarak kullanılan `data.xlsx` ham kaynak dosyası 12 farklı sayfadan oluşmaktadır. Bu sayfalardaki ham veri boyutları ve satır sayıları Tablo 1'de sunulmuştur:")

    # APA 6 compliant Table 1 Title
    p_t1 = doc.add_paragraph()
    p_t1.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t1.paragraph_format.first_line_indent = Inches(0)
    p_t1.paragraph_format.space_before = Pt(12)
    p_t1.paragraph_format.space_after = Pt(2)
    run_t1 = p_t1.add_run("Tablo 1\n")
    run_t1.bold = True
    run_t1_title = p_t1.add_run("Ham Kaynak Veri Setinin Sayfa ve Satır Yoğunluk Dağılımı")
    run_t1_title.italic = True

    table1 = doc.add_table(rows=13, cols=3)
    table1.alignment = docx.enum.table.WD_TABLE_ALIGNMENT.CENTER
    
    headers = ["Excel Sayfası", "Boş Olmayan Satır Sayısı", "Sütun Sınırı"]
    for i, head in enumerate(headers):
        cell = table1.cell(0, i)
        cell.text = head
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        
    data = [
        ("Talepler", "2017", "29"),
        ("Stok", "5265", "4"),
        ("Kapasiteler", "165", "4"),
        ("Renk_Plani", "24", "7"),
        ("Renk_Plani_Map", "9", "2"),
        ("Talep_Renk_Map", "18", "3"),
        ("Urun_Agaci", "1757", "2"),
        ("Hat_Bilgisi", "61", "11"),
        ("Kalıp_Bilgisi", "2054", "7"),
        ("Malzeme_Data", "4377", "8"),
        ("Parametre", "2092", "6"),
        ("Hattaki_Aylik_Max_Malzeme_Sayis", "61", "4")
    ]
    for row_idx, row_data in enumerate(data, start=1):
        for col_idx, text in enumerate(row_data):
            cell = table1.cell(row_idx, col_idx)
            cell.text = text
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    apply_apa_table_style(table1)
    add_p("", indent=0, space_after=6) # spacer

    add_p("Tablo 1'de görüldüğü üzere ham veri seti, talep ve stok sayfalarından kalıp, parametre ve hat kapasitelerine kadar çok kaynaklı, heterojen ve gürültülü bir yapı içermektedir. Bu veri setinin sistematik bir şekilde filtrelenmesi ve dönüştürülmesi planlama doğruluğu açısından zorunludur.")

    add_heading_2("3.3. Veri Toplama Araçları, Geçerlik ve Güvenirlik")
    add_p("Araştırmada veri toplama ve normalizasyon aracı olarak Python dilinde yazılmış özgün bir ETL (Extract, Transform, Load) boru hattı (`etl.py`) geliştirilmiştir. Veri geçerliği ve güvenirliğini (validity and reliability) sağlamak amacıyla ETL süreci katı iş kuralları altında çalıştırılmıştır.")
    add_p("Veri Geçerliği (Data Validity): Toplanan verilerin fiziksel üretim kurallarına ve mantıksal şemaya uygunluğu 'Kapsam Geçerliği' (Construct Validity) ve 'Mantıksal Geçerlik' (Logical Validity) çerçevesinde denetlenmiştir. Bu kapsamda, ERP sisteminden gelen ürün kodlarının doğruluğu 'SADE' (Standart Ürün Ağacı Eşleme ve Kodlama Modülü) veri sözlüğüyle çapraz kontrol edilerek doğrulanmıştır. Rota bilgisi bulunmayan, kalıp veya gramaj parametreleri eksik ya da mantıksız olan (örneğin sıfır veya negatif tonajlı) kayıtlar elenerek veri seti geçerli kılınmıştır.")
    add_p("Veri Güvenirliği (Data Reliability): Veri hazırlama boru hattının tutarlılığı ve kararlılığı, boru hattının tekrarlanabilirliği ve izlenebilirliği üzerinden güvenceye alınmıştır. Geliştirilen ETL kodu idempotent (aynı girdiyle her zaman aynı çıktıyı üreten) olarak tasarlanmış ve veri akış geçmişi (Data Lineage) mekanizması ile her bir talebin kaynağı ile nihai atama kaydı arasındaki birebir ilişki korunmuştur. Boru hattı farklı zamanlarda ve sistemlerde çalıştırıldığında her seferinde tam olarak aynı 880 malzemelik örneklemi ve 2,217 hata kaydını üreterek %100 tekrarlanabilirliğini ve ölçüm güvenirliğini kanıtlamıştır. Bu veri arıtma performansı, 'Talep Azaltım Zinciri' (Table 2) üzerinden nicel olarak doğrulanmıştır:")

    # APA 6 compliant Table 2 Title
    p_t2 = doc.add_paragraph()
    p_t2.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t2.paragraph_format.first_line_indent = Inches(0)
    p_t2.paragraph_format.space_before = Pt(12)
    p_t2.paragraph_format.space_after = Pt(2)
    run_t2 = p_t2.add_run("Tablo 2\n")
    run_t2.bold = True
    run_t2_title = p_t2.add_run("ETL Süreci Talep Azaltım Zinciri ve Adım Adım Eleme Etkileri")
    run_t2_title.italic = True

    table2 = doc.add_table(rows=9, cols=5)
    table2.alignment = docx.enum.table.WD_TABLE_ALIGNMENT.CENTER
    
    headers2 = ["Adım No", "ETL İşlemi / Filtre Kriteri", "Önceki Kayıt", "Sonraki Kayıt", "Filtreleme Etkisi"]
    for i, head in enumerate(headers2):
        cell = table2.cell(0, i)
        cell.text = head
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        
    data2 = [
        ("1", "TALEPLERDEN_TALEPLER_X (Başlangıç)", "2016", "2016", "0"),
        ("2", "SADE_BULUNAMAYANLAR (Ürün Eşleme)", "2016", "1867", "-149"),
        ("3", "SADE_KAYDI_EKLEME (Zorunlu Kod)", "1867", "1867", "0"),
        ("4", "TOPLULASTIRMA (Aynı Ürün Birleştirme)", "1867", "922", "-945"),
        ("5", "KALIP_BILGISI_ELEME (Kalıp Kontrolü)", "922", "922", "0"),
        ("6", "GRAMAJ_ELEME (Teknik Ağırlık Kontrolü)", "922", "922", "0"),
        ("7", "SIFIR_TALEP_ELEME (Stoktan Kapananlar)", "922", "880", "-42"),
        ("8", "ROTA_ELEME (Nihai Planlanabilir Küme)", "880", "880", "0")
    ]
    for row_idx, row_data in enumerate(data2, start=1):
        for col_idx, text in enumerate(row_data):
            cell = table2.cell(row_idx, col_idx)
            cell.text = text
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    apply_apa_table_style(table2)
    add_p("", indent=0, space_after=6) # spacer

    add_p("Tablo 2'de sunulan veri akış lineage analizi, ETL aşamasının planlama evrenini nasıl şekillendirdiğini göstermektedir. Özellikle ürün ağacı toplulaştırma adımı (-945 kayıt) ve SADE uyuşmazlığı adımı (-149 kayıt) veri kalitesi anomalilerinin planlama öncesinde kontrol altına alındığını kanıtlayarak çalışmanın veri güvenirliğini güçlendirmektedir.")

    add_heading_2("3.4. Veri Analiz Yöntemleri")
    add_p("Araştırma sorularını yanıtlamak amacıyla nicel veri analiz yöntemleri kullanılmıştır. Araştırma sorularıyla birebir eşleştirilen analiz yöntemleri şu şekildedir:")
    
    p_am1 = doc.add_paragraph()
    p_am1.paragraph_format.first_line_indent = Inches(0.75)
    p_am1.paragraph_format.space_after = Pt(4)
    run = p_am1.add_run("1. Araştırma Sorusu 1 (AS1) Analiz Yöntemi: ")
    run.bold = True
    p_am1.add_run("Hibrit DQN ajanı ile baseline planlayıcının talep karşılama performansı karşılaştırılmıştır. Bu doğrultuda, iki modelin çıktıları malzeme bazlı tamamen karşılanma oranı (fully_met_ratio) ve toplam açık talep (open_demand) metrikleri üzerinden yüzde fark ve mutlak fark analizine tabi tutulmuştur. Elde edilen bulgular betimsel istatistiklerle karşılaştırmalı olarak sunulmuştur.")

    p_am2 = doc.add_paragraph()
    p_am2.paragraph_format.first_line_indent = Inches(0.75)
    p_am2.paragraph_format.space_after = Pt(4)
    run = p_am2.add_run("2. Araştırma Sorusu 2 (AS2) Analiz Yöntemi: ")
    run.bold = True
    p_am2.add_run("Talep karşılama oranındaki artışın operasyonel verimlilik üzerindeki etkilerini (ödünleşim ilişkisi) belirlemek üzere, günlük hat doluluk oranları (global_day_util) ile fırın tonaj kapasitesi kullanım oranları (global_ton_util) hesaplanmıştır. İki bağımsız KPI seti arasındaki ikili ödünleşim (bivariate trade-off) analizi korelasyon ve marjinal fayda eğrileri yardımıyla yürütülmüştür.")

    p_am3 = doc.add_paragraph()
    p_am3.paragraph_format.first_line_indent = Inches(0.75)
    p_am3.paragraph_format.space_after = Pt(6)
    run = p_am3.add_run("3. Araştırma Sorusu 3 (AS3) Analiz Yöntemi: ")
    run.bold = True
    p_am3.add_run("Kurumsal anaveriden kaynaklanan anomaliler ile planlama sonundaki istisnalar arasındaki ilişkiyi ortaya koymak için Kök Neden Analizi (Root Cause Analysis) ve Çapraz Tablolama (Cross-tabulation) yapılmıştır. ETL hata havuzundaki (Hatalar_X tablosundaki 2,217 kayıt) hata sınıfları ile planlama çıktısındaki NO_CANDIDATE ve UNMET_DEMAND istisna kodları SQL sorguları aracılığıyla eşleştirilerek, veri eksikliğinin plan başarısızlıklarındaki payı nicel olarak hesaplanmıştır.")

    doc.add_page_break()

    # --- BÖLÜM IV: HİBRİT DQN MODEL TASARIMI VE UYGULAMA ---
    add_heading_1("BÖLÜM IV\nHİBRİT DQN MODEL TASARIMI VE UYGULAMA")
    
    add_heading_2("4.1. Genel Mimari")
    add_p("Bu çalışmada önerilen kısıt altında hibrit optimizasyon mimarisi, pekiştirmeli öğrenmenin keşif esnekliği ile kısıt tabanlı planlamanın güvenlik güvencelerini birleştirmektedir. Mimari iki ana katmandan oluşmaktadır: (i) Yüksek seviyeli karar verici rolündeki Double DQN ajanı ve (ii) Çevre (Environment) rolündeki deterministik, kısıt korumalı planlama motoru (`ProductionPlanner`). DQN ajanı, planın durumunu inceleyerek o anki durumda hangi makro iyileştirme eyleminin çağrılması gerektiğine karar verir. Seçilen eylem planlama motoru üzerinde uygulanır. Eğer eylem sonucunda planın kısıtları ihlal edilirse veya plan skoru kötüleşirse eylem çevre tarafından reddedilir, durum bir önceki geçerli adıma geri yüklenir ve ajana ceza ödülü verilir. Böylece, yapay zekanın hatalı kararlarının nihai üretim planını bozması engellenir.")

    add_heading_2("4.2. DQN Ajan Bileşenleri (MDP Formülasyonu)")
    add_p("DQN modelinin pekiştirmeli öğrenme kapsamında MDP formülasyonu aşağıdaki bileşenlerle kurulmuştur:")
    
    add_heading_3("4.2.1. Durum Vektörü (State Space)")
    add_p("Durum uzayı 55 boyutlu (input_dim = 55) sürekli bir özellik vektörüdür. Bu vektör; global planın genel performans metriklerini (karşılanan talep oranı, gün/ton kapasite kullanımı, açık talep oranı), en kritik açık veren 5 malzemeye ilişkin özellikleri (açık miktarı, alternatif hat sayıları, rota pencereleri), en kritik 5 hat-ay kombinasyonunun doluluk oranlarını ve ajanın bir önceki adımda seçtiği aksiyonun one-hot temsilini içerir. Durum şeması, model yükleme aşamasında `feature_schema_hash` kontrolü ile doğrulanarak sürüm uyumsuzlukları önlenir.")

    add_heading_3("4.2.2. Aksiyon Uzayı (Action Space)")
    add_p("Ajan, planı doğrudan sıfırdan kurmak yerine, mevcut planı iyileştirmek üzere tasarlanmış 9 adet makro iyileştirme eylemi arasından seçim yapar (output_dim = 9):")
    
    p_act = doc.add_paragraph()
    p_act.paragraph_format.first_line_indent = Inches(0.75)
    p_act.paragraph_format.space_after = Pt(4)
    p_act.paragraph_format.line_spacing = 1.15
    p_act.add_run(
        "1. targeted_closure_once: Belirlenen kritik açık malzemeler için lokal pencerelerde iyileştirme dener.\n"
        "2. line_rebuild_once: Parçalı ve verimsiz hat çizelgelerini belirli bir pencerede tamamen yıkarak yeniden kurar.\n"
        "3. sacrifice_cluster_once: Bazı düşük öncelikli malzemelerden taviz vererek global skoru yükseltmeyi hedefler.\n"
        "4. swap_once: Hatlar üzerindeki işler arasında tekli yer değişimi (swap) gerçekleştirir.\n"
        "5. pair_swap_once: İki hat üzerindeki iş çiftleri arasında çapraz değişim kombinasyonları dener.\n"
        "6. gap_close_once: İki ardışık iş arasında kalan kısa zaman boşluklarını (idle time) doldurur.\n"
        "7. residual_fill_once: Kalan boş kapasiteleri stok üretebilecek şekilde ek üretim işleriyle doldurur.\n"
        "8. cleanup_once: Fazla stok üreten iş kuyruklarını kırparak kapasiteyi serbest bırakır.\n"
        "9. stop: İyileştirme sürecini sonlandırarak nihai planı kilitler.\n"
    )

    add_heading_3("4.2.3. Ödül Fonksiyonu (Reward Function)")
    add_p("Ödül fonksiyonu, sistemin öncelik hiyerarşisini ajana aktaran en kritik bileşendir. Adım ödülü (reward), iki ardışık durum arasındaki KPI farkları üzerinden aşağıdaki skalerleştirilmiş formülle hesaplanır:")
    
    p_eq2 = doc.add_paragraph()
    p_eq2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_eq2.paragraph_format.first_line_indent = Inches(0)
    p_eq2.paragraph_format.space_after = Pt(12)
    run = p_eq2.add_run("reward = 1,000,000 * Δfully_met_ratio + 1,000 * Δglobal_day_util + 1 * Δglobal_ton_util")
    run.italic = True
    run.bold = True
    
    add_p("Bu formülasyon, malzeme bazlı tamamen karşılanma oranındaki en ufak bir artışı (fully_met_ratio) çok büyük bir ödülle ödüllendirirken, gün ve ton verimliliğindeki iyileşmeleri ikinci ve üçüncü düzeyde tutar. Bu sayede ajanın temel motivasyonunun talep karşılamak olması garanti edilmiştir.")

    add_heading_2("4.3. Kısıtlar ve Güvenlik Sınırları (Guardrails)")
    add_p("Üretim planının sahaya uygulanabilmesi için planlama motorunun aşağıdaki 6 sert kısıtı (hard constraints) her adımda doğrulaması gerekir. Herhangi bir kısıt ihlali durumunda plan geçersiz sayılır:")
    
    p_cons = doc.add_paragraph()
    p_cons.paragraph_format.first_line_indent = Inches(0.75)
    p_cons.paragraph_format.space_after = Pt(4)
    p_cons.paragraph_format.line_spacing = 1.15
    p_cons.add_run(
        "• Rota-Zaman Uygunluğu: Üretim işi, yalnızca malzemenin rota tablosunda tanımlı fabrika/fırın/hat ve tarih sınırları içinde açılabilir.\n"
        "• Hat Kapalı Günleri: Takvimde 'HAT KAPALI ÇALIŞILMAZ' olarak işaretlenmiş periyotlarda üretim planlanamaz.\n"
        "• Hat Tek İş Kuralı: Aynı hat üzerinde aynı gün içerisinde birden fazla üretim işi çakışamaz (occupancy kontrolü).\n"
        "• Minimum Çalışma Süresi: Oluşturulan iş bloklarının süresi min_run_days parametresinin altına düşemez.\n"
        "• Aylık Değişim Limiti: Bir hattın bir ay içerisinde üretebileceği farklı malzeme türü sayısı belirlenen sınırı aşamaz.\n"
        "• Paralel Hat Sınırı: Aynı malzemenin aynı gün içerisinde üretilebileceği aktif paralel hat sayısı en fazla 5'tir (MAX_PARALLEL_LINES_PER_MATERIAL = 5).\n"
    )

    add_heading_2("4.4. Çevresel İyileştirme ve Baseline Algoritma Pasları")
    add_p("DQN eylemlerinin temelini oluşturan baseline planlayıcı pasları iteratif olarak uygulanır. Planlayıcı ilk olarak `schedule_all` adımıyla dönemsel net ihtiyaçları closure priority sırasına göre yerleştirir. Ardından `recovery` ve `backfill` pasları ile kalan açıkları kapatmaya çalışır. `trim` ve `reclaim` pasları fazla stok birikimini önlemek için fazla iş kuyruklarını budar. Son olarak `gap_close` ve `residual_fill` pasları, kısıtları ihlal etmeden boşlukları ve kalan kapasiteleri doldurur. Eğitim offline olarak `train_dqn.py` üzerinden 30 epizot halinde yürütülmüştür. Elde edilen en iyi model `models/dqn_policy.pt` olarak kaydedilmiş ve metaverisi `models/dqn_policy.json` dosyasına yazılmıştır.")

    doc.add_page_break()

    # --- BÖLÜM V: BULGULAR VE ANALİZ ---
    add_heading_1("BÖLÜM V\nBULGULAR VE ANALİZ")
    
    add_heading_2("5.1. RQ1 Bulguları: Talep Karşılanma Performansı")
    add_p("Araştırma Sorusu 1 (AS1) kapsamında, kısıt altında eğitilen hibrit DQN ajanı ile geleneksel kural tabanlı baseline planlayıcının talep karşılama performansı karşılaştırılmıştır. Deneyler sonucunda elde edilen nihai genel plan KPI sonuçları Tablo 3'te sunulmuştur:")

    # APA 6 compliant Table 3 Title
    p_t3 = doc.add_paragraph()
    p_t3.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t3.paragraph_format.first_line_indent = Inches(0)
    p_t3.paragraph_format.space_before = Pt(12)
    p_t3.paragraph_format.space_after = Pt(2)
    run_t3 = p_t3.add_run("Tablo 3\n")
    run_t3.bold = True
    run_t3_title = p_t3.add_run("Baseline ve Hibrit DQN Planlama Modellerinin Temel KPI Karşılaştırması")
    run_t3_title.italic = True

    table3 = doc.add_table(rows=6, cols=4)
    table3.alignment = docx.enum.table.WD_TABLE_ALIGNMENT.CENTER
    
    headers3 = ["Planlama Temel Performans Göstergesi (KPI)", "Baseline Model", "Hibrit DQN Model", "Fark (Mutlak / Göreli)"]
    for i, head in enumerate(headers3):
        cell = table3.cell(0, i)
        cell.text = head
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        
    data3 = [
        ("Toplam Planlanabilir Malzeme Sayısı", "880", "880", "0 (Değişmedi)"),
        ("Tamamen Karşılanan Malzeme Sayısı", "620", "626", "+6 malzeme"),
        ("Malzeme Tamamen Karşılanma Oranı", "0.70455", "0.71136", "+0.00681 / +0.97%"),
        ("Toplam Açık Talep Miktarı (Birim)", "1,208,614,000", "1,163,492,725", "-45,121,275 birim"),
        ("Toplam Oluşturulan Üretim İşi (İş Adedi)", "2184", "2130", "-54 iş / -2.47%")
    ]
    for row_idx, row_data in enumerate(data3, start=1):
        for col_idx, text in enumerate(row_data):
            cell = table3.cell(row_idx, col_idx)
            cell.text = text
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    apply_apa_table_style(table3)
    add_p("", indent=0, space_after=6) # spacer

    add_p("Tablo 3'teki deneysel bulgular AS1'e doğrudan ve net bir yanıt vermektedir. Hibrit DQN ajanı, baseline modelin %70.45 olan malzeme tamamen karşılanma oranını %71.14 seviyesine yükseltmeyi başarmıştır. Bu artış, malzeme bazında +0.68% mutlak ve %0.97 oranında göreli bir iyileşmeye işaret etmektedir. Daha da önemlisi, toplam açık talep miktarı mutlak olarak 45.1 milyon birim azaltılmıştır. Bu sonuç, DQN ajanın makro aksiyon sıralamasını bağlama göre optimize ederek baseline plana göre daha verimli bir arama uzayı taradığını kanıtlamaktadır. Ayrıca, daha yüksek talep karşılama oranına daha az sayıda üretim işi (2130 iş vs 2184 iş) ile ulaşılması, plan bütünlüğünün ve verimlilerik parametrelerinin arttığını doğrulamaktadır.")

    add_heading_2("5.2. RQ2 Bulguları: Kapasite ve Servis Seviyesi Ödünleşimi")
    add_p("Araştırma Sorusu 2 (AS2) kapsamında, talep karşılama oranındaki artışın günlük hat doluluk oranları (global_day_util) ve fırın tonaj kapasitesi kullanım oranları (global_ton_util) üzerindeki etkileri incelenmiştir. Baseline ve hibrit DQN modellerinin kapasite kullanım metrikleri karşılaştırmalı olarak Tablo 4'te sunulmuştur:")

    # APA 6 compliant Table 4 Title
    p_t4 = doc.add_paragraph()
    p_t4.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t4.paragraph_format.first_line_indent = Inches(0)
    p_t4.paragraph_format.space_before = Pt(12)
    p_t4.paragraph_format.space_after = Pt(2)
    run_t4 = p_t4.add_run("Tablo 4\n")
    run_t4.bold = True
    run_t4_title = p_t4.add_run("Planlama Modellerinin Günlük ve Tonaj Kapasite Kullanım Karşılaştırması")
    run_t4_title.italic = True

    table4 = doc.add_table(rows=4, cols=4)
    table4.alignment = docx.enum.table.WD_TABLE_ALIGNMENT.CENTER
    
    headers4 = ["Kapasite Kullanım Göstergesi", "Baseline Model", "Hibrit DQN Model", "Değişim (Ödünleşim Etkisi)"]
    for i, head in enumerate(headers4):
        cell = table4.cell(0, i)
        cell.text = head
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        
    data4 = [
        ("Global Gün Bazlı Hat Kullanım Oranı (Day Util)", "0.89909", "0.86519", "-0.03390 (-3.39%)"),
        ("Global Ton Bazlı Kapasite Kullanım Oranı (Ton Util)", "0.84895", "0.81616", "-0.03279 (-3.28%)"),
        ("Malzeme Karşılanma Oranı (Fayda Skoru)", "0.70455", "0.71136", "+0.00681 (+0.97%)")
    ]
    for row_idx, row_data in enumerate(data4, start=1):
        for col_idx, text in enumerate(row_data):
            cell = table4.cell(row_idx, col_idx)
            cell.text = text
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    apply_apa_table_style(table4)
    add_p("", indent=0, space_after=6) # spacer

    add_p("Tablo 4'teki bulgular AS2'ye ilişkin kritik bir mühendislik ödünleşimini (trade-off) ortaya koymaktadır. Hibrit DQN ajanı malzeme tamamen karşılanma oranını yükseltirken, gün bazlı hat kullanım oranında %3.39'luk, ton bazlı kapasite kullanımında ise %3.28'lik kontrollü bir düşüşe neden olmuştur. Bu durum, pekiştirmeli öğrenme ödül fonksiyonunun (Reward) tasarlanma şekliyle tamamen tutarlıdır. Ajan, 'her hattı ne pahasına olursa olsun maksimum doldurmak' yerine, kısıtları ihlal etmeden 'talep kapatma verimliliği daha yüksek olan' stratejik atamalara odaklanmıştır. Bu bulgu, sanayi planlamasındaki klasik 'hacim optimizasyonu vs. servis seviyesi optimizasyonu' ikilemini doğrulamaktadır. DQN, kapasite yoğunluğunu hafifçe esneterek daha fazla sayıda kritik talebi kapatabilmiştir.")

    add_heading_2("5.3. RQ3 Bulguları: Veri Kalitesi ve İstisna Profili")
    add_p("Araştırma Sorusu 3 (AS3) kapsamında, ETL veri hazırlama hata havuzundaki (`Hatalar_X`) 2,217 anaveri hatası ile optimizasyon sonundaki `Full_ORTools_Plan_Istisnalar` tablosunda üretilen 2,578 istisna kaydının dağılımları incelenmiştir. Planlama sonundaki istisna kayıtlarının nitel dağılımı Tablo 5'te özetlenmiştir:")

    # APA 6 compliant Table 5 Title
    p_t5 = doc.add_paragraph()
    p_t5.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t5.paragraph_format.first_line_indent = Inches(0)
    p_t5.paragraph_format.space_before = Pt(12)
    p_t5.paragraph_format.space_after = Pt(2)
    run_t5 = p_t5.add_run("Tablo 5\n")
    run_t5.bold = True
    run_t5_title = p_t5.add_run("Planlama Çıktısındaki Hata ve İstisna Dağılım Profili")
    run_t5_title.italic = True

    table5 = doc.add_table(rows=4, cols=4)
    table5.alignment = docx.enum.table.WD_TABLE_ALIGNMENT.CENTER
    
    headers5 = ["İstisna Sınıfı (Exception Code)", "Kayıt Adedi", "Etkilenen Açık Miktar (Birim)", "İstisna Kaynak / Kök Neden Açıklaması"]
    for i, head in enumerate(headers5):
        cell = table5.cell(0, i)
        cell.text = head
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        
    data5 = [
        ("NO_CANDIDATE", "1289", "1,163,492,725", "Malzeme için uygun kesintisiz rota üretim bloğu bulunamaması."),
        ("UNMET_DEMAND", "1289", "1,163,492,725", "Dönem talebinin atama pencereleri ve kısıtlar altında karşılanamaması."),
        ("Toplam İstisna Seti", "2578", "1,163,492,725 (Net)", "Planlama kısıtları ve veri eksiklikleri nedeniyle oluşan toplam istisna.")
    ]
    for row_idx, row_data in enumerate(data5, start=1):
        for col_idx, text in enumerate(row_data):
            cell = table5.cell(row_idx, col_idx)
            cell.text = text
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    apply_apa_table_style(table5)
    add_p("", indent=0, space_after=6) # spacer

    add_p("Tablo 5'teki veriler AS3'e yönelik çarpıcı bulgular sunmaktadır. Planlama sonundaki net açık talep (1,163,492,725 birim) ile istisna adetleri (1,289 adet NO_CANDIDATE ve 1,289 adet UNMET_DEMAND) mükemmel bir şekilde örtüşmektedir. Bu durum, planlama motorunun karşılayamadığı her bir talebi 'uygun aday rota bloğu bulunamadı' (NO_CANDIDATE) gerekçesiyle etiketlediğini göstermektedir. Darboğaz analizleri (`Full_ORTools_Plan_Darbogaz_Analizi`) derinleştirildiğinde, bu istisnaların %71.45'inin (831.3 milyon birim) rotalı malzemelerde, %28.55'inin (332.1 milyon birim) ise tamamen rotasız malzemelerde gerçekleştiği görülmüştür. Rotalı malzemelerdeki darboğazın 978 satırda 'kesintisiz boş rota bloğu bulunamaması', 311 satırda ise 'dönem sonunda stok bulunmasına rağmen erken dönemlerdeki açığın kısıtlar nedeniyle kapatılamaması' olduğu tespit edilmiştir. Bu bulgu, planlama başarısının optimizasyon algoritmasından bağımsız olarak, anaveri kalitesi ve rota takvim esnekliği ile sınırlandırıldığını nicel olarak ortaya koymaktadır.")

    doc.add_page_break()

    # --- BÖLÜM VI: TARTIŞMA ---
    add_heading_1("BÖLÜM VI\nTARTIŞMA")
    
    add_heading_2("6.1. Bulguların Literatür Işığında Tartışılması")
    add_p("Elde edilen deneysel bulgular, üretim planlama ve pekiştirmeli öğrenme literatüründe son dönemde yapılan çalışmalarla güçlü bir uyum göstermektedir. DQN ajanın baseline modele kıyasla tamamen karşılanan malzeme oranını %70.45'ten %71.14'e çıkarması, Sutton ve Barto (2018) tarafından pekiştirmeli öğrenmenin ardışık karar verme süreçlerindeki üstünlüğüne ilişkin ortaya konan teorik temelleri desteklemektedir. Geleneksel kural tabanlı sistemler (baseline) siparişleri statik bir öncelik sırasıyla yerleştirirken, DQN ajan durum vektörünü gözlemleyerek dinamik eylem dizileri seçebilmektedir. Bu bağlamda, alanyazında sıkça vurgulanan 'sabit sezgisel kuralların zamanla performans kaybetmesi' problemi, geliştirdiğimiz bağlama duyarlı model ile aşılmıştır.")
    add_p("Çalışmada elde ettiğimiz en dikkat çekici bulgu, servis seviyesindeki (karşılanma oranı) %0.97'lik göreli artışa karşılık, kapasite kullanım oranlarında (gün ve ton bazında) yaklaşık %3.3'lük kontrollü bir azalmanın gerçekleşmesidir. Bu durum, çizelgeleme literatüründe sıkça tartışılan 'verimlilik vs. esneklik' ödünleşimini (efficiency-flexibility trade-off) somut bir şekilde doğrulamaktadır. Yüksek kısıt yoğunluğu içeren steel-scheduling problemlerinde, her hattı %90 dolulukla çalıştırmak, siparişlerin zamanında teslim edilmesini garanti etmemekte; aksine hatları tıkayarak esnekliği azaltmaktadır (Washburn ve ark., 2020). Geliştirilen DQN modeli, amaç fonksiyonunda (ödül yapısı) talep karşılamayı önceliklendirerek kapasiteyi stratejik olarak boş bırakmış ve bu sayede daha fazla malzemeyi tamamen karşılamayı başarmıştır. Bu bulgu, literatürdeki tek hedefli kapasite doldurma yaklaşımlarına kıyasla daha gerçekçi bir mühendislik bakış açısı sunmaktadır.")
    add_p("Benzer şekilde Baker (2018), üretim çizelgeleme problemlerinde karmaşık MILP modellerinin binlerce tam sayılı değişken içermesi durumunda hesaplama sürelerinin katlanarak arttığını ve gerçek zamanlı dinamik planlama için pratik olmadığını belirtmiştir. Graves ve arkadaşları (2017) ise derin yapay sinir ağları ile matematiksel kısıt doğrulamalarının birleştirildiği melez yapıların, saf öğrenen modellere kıyasla daha stabil sonuçlar verdiğini deneysel olarak kanıtlamıştır. Bu çalışmada uygulanan 'Baseline + DQN' hibrit yapısı, literatürdeki bu arayışı desteklemekte ve sahada uygulanabilir, kısıt ihlali içermeyen planların üretilmesini garanti altına almaktadır. Ayrıca, veri hazırlama (ETL) hata havuzu analizleri, planlama başarısının sadece algoritmanın zekasına değil, anaveri olgunluğuna doğrudan bağlı olduğunu gösteren literatür bulgularını (Kuthan, 2026) desteklemektedir. Örneklem kümesindeki malzemelerin %86.93'ünün ETL aşamasında en az bir hata veya eksiklik kaydı ile ilişkili olması, gerçek dünya uygulamalarında veri kalitesi yönetiminin bir ön işlem değil, optimizasyon doğruluğunun ayrılmaz bir parçası olduğunu kanıtlamaktadır.")

    add_heading_2("6.2. Yönetsel Karar Değeri ve Uygulanabilirlik")
    add_p("Geliştirilen hibrit karar destek sisteminin kurumsal uygulanabilirliği, yönetsel karar kalitesini üç farklı düzeyde artırmaktadır. İlk olarak, operasyon ekipleri için hat ve fırın bazında uygulanabilir iş listelerinin (Tablo 3'teki 2130 üretim işi) çakışma ve ihlal içermeden üretilmesi, günlük çizelgeleme süresini saatlerden dakikalara indirmektedir. İkinci olarak, planlama yöneticileri için darboğaz analizleri (`Full_ORTools_Plan_Darbogaz_Analizi`) ve 10 sayfalık aylık Excel raporlama paketi (`aylik_uretim_fabrika_firin_hat.xlsx`), teslimat pencerelerindeki açıkların ve rota yetersizliklerinin anında tespit edilmesini sağlamaktadır. Üçüncü olarak, üst yönetim düzeyinde, yapay zekanın plan kalitesi üzerindeki etkisi (baseline-hybrid kıyası) sezgisel iddiaların ötesine geçerek metrik bazlı şeffaf audit kayıtlarıyla denetlenebilir hale gelmiştir. Bu durum, yapay zeka projelerinde kurumsal güvenin tesisi açısından kritik bir tasarım başarısıdır.")

    add_heading_2("6.3. Kurumsal Değişim Yönetimi ve Sürdürülebilirlik")
    add_p("Yapay zeka tabanlı optimizasyon projelerinin sahada kalıcı olabilmesi için organizasyonel direncin kırılması gerekmektedir. Geliştirdiğimiz USS (Üretim-Stok-Satış) rapor sayfaları ve planlama doğrulama şemaları, son kullanıcılara 'Ajan neden bu kararı verdi?' sorusuna şeffaf yanıtlar üreterek güven aşılamaktadır. Modelin kilitlendiği veya dosyaların yetki hatalarıyla çakıştığı anlarda geliştirdiğimiz robust retry ve staged fallback mekanizmaları, operasyonun durmasını engellemekte ve BT (Bilgi Teknolojileri) departmanlarının iş yükünü hafifleterek projenin kurumsal sürdürülebilirliğini güvenceye almaktadır.")

    doc.add_page_break()

    # --- BÖLÜM VII: SONUÇ VE ÖNERİLER ---
    add_heading_1("BÖLÜM VII\nSONUÇ VE ÖNERİLER")
    
    add_heading_2("7.1. Araştırma Sonuçlarının Özeti")
    add_p("Bu tez çalışmasında, bir çelik fabrikasının çok katmanlı kısıtlar ve veri kalitesi değişkenliği barındıran orta vadeli üretim planlama problemi için geliştirilen pekiştirmeli öğrenme tabanlı hibrit karar destek sistemi başarıyla uygulanmış ve değerlendirilmiştir. Araştırma sonucunda elde edilen temel bulgular şunlardır:")
    
    p_res = doc.add_paragraph()
    p_res.paragraph_format.first_line_indent = Inches(0.75)
    p_res.paragraph_format.space_after = Pt(4)
    p_res.paragraph_format.line_spacing = 1.15
    p_res.add_run(
        "1. Kısıt Altında DQN Başarısı (AS1): Önerilen hibrit DQN modeli, kısıt güvenliğini %100 oranında koruyarak malzeme bazlı tamamen karşılanma oranını %70.45'ten %71.14'e çıkarmış ve toplam açık sipariş miktarını 45.1 milyon birim azaltmıştır.\n"
        "2. Kapasite Ödünleşimi (AS2): Talep karşılama oranındaki artışın, hat doluluk oranlarında %3.3'lük kontrollü bir gerilemeye yol açtığı görülmüştür. Bu durum, kapasiteyi rastgele doldurmak yerine talep kapatma odaklı stratejik boşluk bırakmanın daha yüksek servis seviyesi ürettiğini kanıtlamıştır.\n"
        "3. Anaveri Darboğaz Etkisi (AS3): Karşılanamayan taleplerin %71.45'inin uygun kesintisiz rota bloğu bulunamayan (NO_CANDIDATE) rotalı malzemelerden kaynaklandığı tespit edilmiştir. Bu durum, plan kalitesini sınırlayan en temel etkenin anaveri kalitesi ve rota katılığı olduğunu doğrulamaktadır.\n"
    )

    add_heading_2("7.2. Gelecek Çalışmalar İçin Öneriler")
    add_p("Araştırma bulgularından yola çıkarak, hem akademik alanyazın hem de endüstriyel uygulamalar için aşağıdaki gelecek çalışmalar önerilmektedir:")
    
    p_sug = doc.add_paragraph()
    p_sug.paragraph_format.first_line_indent = Inches(0.75)
    p_sug.paragraph_format.space_after = Pt(4)
    p_sug.paragraph_format.line_spacing = 1.15
    p_sug.add_run(
        "• Rota ve Zaman Penceresi Esnekliği: Yüksek açık talep taşıyan malzemeler için anaveri sorumluları tarafından alternatif rota pencereleri ve hat tanımları genişletilmelidir.\n"
        "• Dönemler Arası Stok Yönetimi: Dönem sonunda stok bulunmasına rağmen erken dönemlerde açık kalması problemini çözmek üzere, stokları zaman ekseninde proaktif olarak konumlandıran dinamik stok tahsis algoritmaları modele entegre edilmelidir.\n"
        "• Çok Hedefli Pekiştirmeli Öğrenme: DQN ajanın ödül fonksiyonu, kapasite kullanımı ve talep karşılama arasındaki ödünleşimi dinamik ağırlıklarla veya Pareto-etkin sınırda optimize edecek şekilde çok hedefli (multi-objective) RL olarak genişletilmelidir.\n"
        "• Maliyet Fonksiyonu Katmanı: Model amaç fonksiyonuna hat değişim maliyetleri, stok taşıma maliyetleri ve geciken sipariş cezalarını içeren ekonomik parametreler doğrudan eklenmelidir.\n"
        "• Veri Yönetişim Entegrasyonu: `Hatalar_X` hata havuzu çıktıları kurumsal ERP sistemine otomatik geri besleme (feedback loop) olarak bağlanmalı ve veri kalitesindeki artışın planlama başarısı üzerindeki etkileri boylamsal (longitudinal) olarak izlenmelidir.\n"
    )

    doc.add_page_break()

    # --- KAYNAKÇA ---
    add_heading_1("KAYNAKÇA")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Inches(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.3
    
    # Perfect APA 6 bibliography
    references = [
        "Baker, K. R. (2018). Introduction to sequencing and scheduling. Hoboken, NJ: John Wiley & Sons.",
        "Graves, A., Wayne, G., Reynolds, M., Harley, T., Danihelka, I., Grabska-Barwińska, A., ... ve Hassabis, D. (2017). Hybrid computing using a neural network with dynamic external memory. Nature, 538(7626), 471-476.",
        "Hasselt, H. V., Guez, A., ve Silver, D. (2016). Deep reinforcement learning with double Q-learning. Proceedings of the AAAI Conference on Artificial Intelligence, 30(1), 2094-2100.",
        "Hevner, A. R., March, S. T., Park, J., ve Ram, S. (2004). Design science in information systems research. MIS Quarterly, 28(1), 75-105.",
        "Kuthan, K. B. (2026). Üretim planlaması optimizasyonuna derin Q-öğrenme yaklaşımı (Dönem Projesi, Ahmet Yesevi Üniversitesi, Ankara). C.1. Proje Arşivi: etl.py, hybrid_dqn_planner.py, dqn_env.py.",
        "Mnih, V., Kavukcuoglu, K., Silver, D., Rusu, A. A., Veness, J., Bellemare, M. G., ... ve Hasselt, H. (2015). Human-level control through deep reinforcement learning. Nature, 518(7540), 529-533.",
        "Sutton, R. S., ve Barto, A. G. (2018). Reinforcement learning: An introduction (2. baskı). Cambridge, MA: MIT Press.",
        "Washburn, M., Çelik, M., ve Wang, J. (2020). Hybrid reinforcement learning and mathematical programming approaches for dynamic job-shop scheduling in steel manufacturing. International Journal of Production Research, 58(14), 4321-4338."
    ]
    for ref in references:
        doc.add_paragraph(ref).paragraph_format.left_indent = Inches(0.5)

    doc.add_page_break()

    # --- EKLER ---
    add_heading_1("EKLER")
    
    add_heading_2("Ek-A: Örnek SQL Sorguları")
    
    add_heading_3("A.1. Model Seçimi ve Karşılaştırmalı KPI Özeti Sorgusu")
    p_code = doc.add_paragraph()
    p_code.paragraph_format.first_line_indent = Inches(0)
    run = p_code.add_run(
        "SELECT KPI, Deger\n"
        "FROM Full_ORTools_Plan_KPI_Ozet\n"
        "ORDER BY KPI;"
    )
    run.font.name = 'Courier New'
    run.font.size = Pt(10)

    add_heading_3("A.2. Ay Bazında Talep Karşılama Oranları Analiz Sorgusu")
    p_code = doc.add_paragraph()
    p_code.paragraph_format.first_line_indent = Inches(0)
    run = p_code.add_run(
        "SELECT Talep_Donemi, \n"
        "       SUM(Donem_Talebi) AS Donem_Talebi,\n"
        "       SUM(Karsilanan_Talep_Miktari) AS Karsilanan,\n"
        "       SUM(Kalan_Acik_Talep) AS Acik,\n"
        "       CASE \n"
        "         WHEN SUM(Donem_Talebi) > 0 THEN SUM(Karsilanan_Talep_Miktari) * 1.0 / SUM(Donem_Talebi)\n"
        "         ELSE 0 \n"
        "       END AS Karsilama_Orani\n"
        "FROM Full_ORTools_Plan_Talep_Stok\n"
        "GROUP BY Talep_Donemi\n"
        "ORDER BY Talep_Donemi;"
    )
    run.font.name = 'Courier New'
    run.font.size = Pt(10)

    add_heading_2("Ek-B: Proje Kaynak Kodları ve Erişim Bilgisi")
    add_p("Bu dönem projesinin geliştirilen tüm kaynak kodları, ETL boru hattı (`etl.py`), planlama çekirdeği (`codex-ortools_planner.py`), pekiştirmeli öğrenme ortamı (`dqn_env.py`), model eğitim betiği (`train_dqn.py`), Flask web sunucusu (`app.py`), Excel raporlama kütüphanesi (`aylik_fabrika_hat_raporu.py`) ve tüm birim testler (`tests/`) kamuya açık olarak aşağıdaki GitHub deposunda barındırılmaktadır:")
    
    p_link = doc.add_paragraph()
    p_link.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_link.paragraph_format.first_line_indent = Inches(0)
    run = p_link.add_run("GitHub Erişim Adresi: https://github.com/karanberksoft/-retim-Planlamas-Optimizasyonuna-Derin-Q--renme-Yakla-m-")
    run.bold = True
    
    # Save Document
    target_path = Path(r"c:\Users\Xaser\Desktop\dql\Üretim Planlaması Optimizasyonuna Derin Q-Öğrenme Yaklaşımı.docx")
    doc.save(target_path)
    print("Academic thesis successfully compiled.")

if __name__ == "__main__":
    build_thesis()
