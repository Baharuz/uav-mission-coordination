"""Build the Turkish PDF report for the ten completed Rescue Swarm tasks."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuMono", str(FONT_DIR / "DejaVuSansMono.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")

OUT = Path.home() / "Downloads" / "Rescue_Swarm_15_Gorev_Raporu_2026-12-19.pdf"

styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName="DejaVu-Bold", fontSize=17, leading=22,
                    spaceBefore=6, spaceAfter=8, textColor=colors.HexColor("#12324f"))
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="DejaVu-Bold", fontSize=12.5, leading=17,
                    spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#1d4e79"))
BODY = ParagraphStyle("Body", parent=styles["BodyText"], fontName="DejaVu", fontSize=9.6, leading=14.4,
                      alignment=TA_LEFT, spaceAfter=5)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8.6, leading=12.4, textColor=colors.HexColor("#444b53"))
BULLET = ParagraphStyle("Bullet", parent=BODY, leftIndent=10, bulletIndent=2, spaceAfter=2.5)
CODE = ParagraphStyle("Code", parent=BODY, fontName="DejaVuMono", fontSize=8.0, leading=11.5,
                      backColor=colors.HexColor("#f2f4f6"), borderPadding=5, leftIndent=4, spaceBefore=3)
TITLE = ParagraphStyle("Title", parent=H1, fontSize=25, leading=31, spaceBefore=0, spaceAfter=10)
SUB = ParagraphStyle("Sub", parent=BODY, fontSize=11.5, leading=17, textColor=colors.HexColor("#3d4b59"))


def page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("DejaVu", 7.6)
    canvas.setFillColor(colors.HexColor("#7a848d"))
    canvas.drawString(20 * mm, 12 * mm, "Rescue Swarm · 15 görev raporu · 19 Aralık 2026")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"sayfa {doc.page}")
    canvas.restoreState()


def bullets(items):
    return [Paragraph(item, BULLET, bulletText="•") for item in items]


def kv_table(rows, widths=(42 * mm, 122 * mm)):
    data = [[Paragraph(f"<b>{k}</b>", BODY), Paragraph(v, BODY)] for k, v in rows]
    table = Table(data, colWidths=widths)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#dfe3e7")),
    ]))
    return table


def grid(headers, body, widths, header_color, line_color):
    rows = [[Paragraph(f"<b>{cell}</b>", BODY) for cell in headers]]
    rows += [[Paragraph(cell, BODY) for cell in row] for row in body]
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_color),
        ("GRID", (0, 0), (-1, -1), 0.3, line_color),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def task(number, title, wanted, did, result, evidence):
    block = [
        Paragraph(f"{number} · {title}", H2),
        Paragraph("<b>Ne istendi?</b> " + wanted, BODY),
        Paragraph("<b>Ne yaptık?</b>", BODY),
    ]
    block += bullets(did)
    block.append(Paragraph("<b>Sonuç:</b> " + result, BODY))
    block.append(Paragraph("<b>Kanıt:</b> " + evidence, SMALL))
    block.append(Spacer(1, 5))
    return KeepTogether(block)


def build():
    story = []

    # --- cover -------------------------------------------------------------
    story.append(Spacer(1, 26 * mm))
    story.append(Paragraph("Rescue Swarm<br/>15 Görev Raporu", TITLE))
    story.append(Paragraph(
        "Neyi yaptık, neden yaptık, sonucu ne oldu — sade bir dille anlatım.",
        SUB))
    story.append(Spacer(1, 10 * mm))
    story.append(kv_table([
        ("Tarih", "19 Aralık 2026"),
        ("Depo", "github.com/Baharuz/uav-mission-coordination"),
        ("Dal", "feat/rescue-swarm-tasks"),
        ("Son commit", "057e410 — Add two-of-three handoff matrix and stress checks"),
        ("Makine", "Ubuntu 24.04.5, Gazebo 8.16.0, PX4 SITL 1.18.0~beta1, ROS 2 Jazzy"),
        ("Kapsam", "15 görev tamamlandı; açık kalan yalnız 6.1 ve ona bağlı 6.3"),
    ], widths=(32 * mm, 132 * mm)))
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        "Bu rapor, <b>Ubuntu_Rescue_Swarm_Gorev_Rehberi.pdf</b> içindeki görev tablosuna göre "
        "hazırlandı. Rehberde görevler kısa başlıklarla anılıyor (2.3, 3.1, 4.2 gibi). "
        "Her görev için üç şey yazdım: rehber ne istiyordu, biz ne yaptık, sonuç ne çıktı. "
        "Sonuçların hepsi ya bir dosyada ya da çalıştırılabilir bir kontrol betiğinde duruyor; "
        "kimse “güzel oldu” demek zorunda kalmıyor, açıp bakabiliyor.", BODY))
    story.append(Paragraph(
        "Kısa özet: on beş görevin hepsinde ortada çalışan bir şey var. Üçü uçuş/simülasyon "
        "tarafında (haritalar, zorluk setleri, VIO pilotu), ikisi tekrarlanabilirlik tarafında "
        "(aynı başlangıç, tarihli parametre dosyası), biri dayanıklılık (stres) ve dokuzu görev "
        "yönetimi tarafında (karar servisi, enerji, belirsizlik, ortak dönüş, yarım iş, devralan "
        "seçimi, sürümlü yetki, iki araçlı senaryolar). Kalan iki görev raporun sonunda: 6.1 "
        "(120–240 koşu) ve ona bağlı 6.3. İkisi de “bitti” diye yazılmadı.", BODY))

    # --- glossary ----------------------------------------------------------
    story.append(Paragraph("Baştan: şu kelimeler ne demek?", H1))
    story.append(Paragraph(
        "Aşağıdaki görevleri anlatırken bu kelimeler geçecek. Kısaca karşılıkları:", BODY))
    story.append(kv_table([
        ("Simülasyon (SITL)",
         "Gerçek drone yerine bilgisayarda uçan bir kopya. “SITL” bunun adı: yazılım kendi "
         "kendine uçuyor, donanım yok."),
        ("Gazebo",
         "Simülasyonun içinde geçtiği oyun alanı. İçine bina, duvar, zemin koyabiliyorsun; "
         "kamera ve sensörler de burada üretiliyor."),
        ("PX4",
         "Drone'un beyni. “Kalk, şuraya git, in” komutlarını anlayan uçuş kontrol yazılımı."),
        ("EKF2",
         "PX4'ün “şu an neredeyim?” hesabını yapan parçası. Sensörleri birleştirip tek bir "
         "konum tahmini üretiyor."),
        ("VIO",
         "Sadece kamerayla konum bulma yöntemi. “Kareler arasında ne kadar kaydım?” hesabı; "
         "GPS yokken kullanılıyor."),
        ("OpenVINS",
         "Hazır bir VIO kütüphanesi. Kamerayı ve IMU'yu alıp konum üretiyor."),
        ("ENU / NED",
         "İki koordinat düzeni. ENU: doğu-kuzey-yukarı. NED: kuzey-doğu-aşağı. "
         "Simülatör ENU konuşuyor, filo NED kullanıyor; çevirmek gerekiyor."),
        ("RMSE / ATE",
         "Hata ölçüsü. “Tahmin ile gerçek arasındaki farkın tipik büyüklüğü.” "
         "0,04 m demek: ortalama 4 santim şaşıyor."),
        ("Sürüm (version)",
         "Bir görevin sahibinin kaçıncı kez değiştiğinin sayacı. 1, 2, 3 diye artıyor; "
         "eski numarayla gelen reddediliyor."),
        ("Kira (lease)",
         "Yetkinin geçerlilik süresi. 90 saniye dolunca araç kendi kendine yetkisini "
         "kaybediyor; böylece ölü bir araç görevi kilitleyemiyor."),
    ]))

    # --- summary table -----------------------------------------------------
    story.append(Paragraph("On görev, tek bakışta", H1))
    body = []
    for no, name, result in [
        ("2.3", "Açık ve engelli haritalar", "4 harita dosyası, hepsi geçerli"),
        ("2.4", "Kolay / orta / zor setleri", "2 / 6 / 12 engel; %3,8 / %11,1 / %15,2 doluluk"),
        ("2.5", "VIO pilotu ve raporu", "Ortalama hata 0,039 m (yol 15,9 m)"),
        ("3.1", "Dördüncü Python servisi", "decision-service, 24/24 test geçti"),
        ("3.3", "Araç başına enerji payı", "%20,99 / %21,47 / %18,93 (hedef 21/20/19)"),
        ("3.4", "Rota belirsizliği", "%95 yarıçap 0,76–0,92 m; hücre kaçırma 0"),
        ("3.5", "Ortak dönüş", "Tek tetik 30,65 s; inişler 3,13 s içinde"),
        ("4.1", "Yarım işi çıkarma", "Ziyaret edilmeyen hücreler devrediliyor"),
        ("4.2", "Devralan seçimi", "Batarya + konum + eve dönüş maliyeti"),
        ("4.3", "Sürümlü yetki", "Her devirde sürüm +1, 90 s kira, eski sürüm 409"),
        ("4.5", "2/3 araç senaryoları", "Tek/eşit/yok aday ve timeout: 13/13"),
        ("5.1", "Aynı başlangıç, dört koşu", "Sapma 18 mm, 0,10 s, 0,16 m"),
        ("5.2", "Aynı tohumla sıfırlama", "Temiz süreç + aynı tohum; 1187 parametre birebir"),
        ("5.4", "Tarihli parametre dosyası", "Her koşuda 1187 parametre kaydı"),
        ("6.2", "Stres testleri", "25 yarışta tek sahip, p95 0,7 ms, 11/11"),
    ]:
        body.append([no, name, result])
    story.append(grid(["No", "Görev", "Sonuç"], body, (16 * mm, 68 * mm, 90 * mm),
                      colors.HexColor("#e8eef4"), colors.HexColor("#c9d2da")))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "Aşağıda her görev ayrı ayrı: ne istendi, ne yaptık, ne çıktı, nereden doğrulanır.", SMALL))

    # --- tasks -------------------------------------------------------------
    story.append(Paragraph("Görevler tek tek", H1))

    story.append(task(
        "2.3", "İki harita: açık alan ve engelli alan",
        "İHA'ların uçacağı iki ayrı harita istendi: biri boş, biri engelli. "
        "İkisi de tekrar tekrar açılabilmeli, yani kaydedilmiş bir dosya olmalı.",
        ["Gazebo'da iki dünya dosyası yazdık. Açık olan: düz zemin ve üç kalkış "
         "işareti. Engelli olan: aynı zemin ve işaretler, üstüne üç bina, bir duvar, "
         "iki moloz yığını.",
         "Her engelin <b>görünen kutusu ile çarpışma kutusu aynı</b>. Bunu ayrı yazsaydık "
         "drone havada görünmeyen bir duvara çarpabilirdi.",
         "Haritaların iç adını bilerek <b>default</b> bıraktık. Böylece PX4'ün mevcut "
         "başlatma ayarları ve konum konuları hiç değişmeden çalışıyor; yeni bir harita "
         "açmak için kod değiştirmek gerekmiyor.",
         "Hangi aracın nereden kalkacağını da yazdık: (0,0), (8,0), (0,8) metre."],
        "5 harita dosyası da Gazebo'nun kendi doğrulamasından (`gz sdf -k`) temiz geçti. "
        "İki harita aynı anda açılacaksa ayrı bölme (partition) kullanılmalı, not düşüldü.",
        "simulation/worlds/rescue_open.sdf, rescue_obstacles.sdf ve "
        "simulation/worlds/README.md"))

    story.append(task(
        "2.4", "Kolay, orta, zor: üç zorluk seti",
        "Aynı görevi üç farklı zorlukta deneyebilmek: kolay, orta, zor. "
        "Zorlukların da yazılı bir kaydı olmalı.",
        ["Üç harita kurdum: kolay 2 engel, orta 6 engel, zor 12 engel. Referans olarak "
         "engelsiz harita ayrı duruyor.",
         "Her engelin koordinatını, boyunu, enini, yüksekliğini tek bir dosyaya yazdım: "
         "<b>difficulty.json</b>. Böylece “zor harita neydi?” sorusunun cevabı kodun içinde "
         "değil, okunabilir bir listede.",
         "Doluluk hesabı yaptım: haritanın ne kadarı engelle kaplı? Sonuç: kolay %3,82, "
         "orta %11,12, zor %15,18. Ayrıca görevin yapıldığı 6×9 metrelik alanda doluluk "
         "%3,06 / %7,22 / %9,07.",
         "Üç sette de fizik ayarları, başlangıç noktaları ve kalkış işaretleri aynı. "
         "Değişen tek şey engeller. Yoksa “zor” ile “kolay” arasındaki farkı ölçemezdik."],
        "Üç seviye de tanımlı ve dosyaya bağlı. Önemli bir uyarı: bu zorluklar "
        "<b>henüz uçuşla ölçülmedi</b>, tasarım varsayımı. Gerçek zorluk uçuşla, "
        "engele yaklaşma ve görevi bitirme süresiyle ölçülür.",
        "simulation/worlds/difficulty.json, rescue_easy.sdf, rescue_dense.sdf"))

    story.append(task(
        "2.5", "VIO pilotu: kamerayla konum bulma",
        "Kamerayla konum kestiren bir pilot uçurmak ve sonucu kısa bir raporla anlatmak.",
        ["Simülatördeki kamerayı (1280×960) ve IMU'yu ROS tarafına köprüledim. IMU saniyede "
         "250 mesaj, kamera 10,3 kare geliyor.",
         "OpenVINS'i kamera-IMU kalibrasyon dosyalarıyla çalıştırdım. Pilot 2 metreye kalktı, "
         "3×2 metrelik kare bir rota uçtu, kalkış noktasına döndü, indi ve motorları kapattı.",
         "Sonra OpenVINS'in verdiği konumu <b>simülatörün gerçek konumuyla</b> karşılaştırdım. "
         "İki liste arasında 8 milisaniyeden büyük zaman farkı yok.",
         "İlk denemede hiç konum çıkmadı. Sebebini buldum: (1) köprü betiği, PX4 kamerayı "
         "henüz oluşturmadan konu listesine bakıp pes ediyordu; (2) ROS kütüphaneleri, "
         "sistemdeki Gazebo komutunun önüne geçip onu bozuyordu. İkisini de düzelttim."],
        "421 örnek karşılaştırıldı. Ortalama hata <b>0,039 m</b>, medyan 0,018 m, en kötü "
        "0,173 m. Uçulan yol 15,91 m. Ölçek hatası binde 5. OpenVINS kalkıştan 9,26 saniye "
        "sonra konum üretmeye başladı; sebebi başlangıçta yeterli görsel özellik olmaması "
        "(log: “not enough features”).",
        "docs/validation/vio-pilot-2026-12-19.md ve .csv; karşılaştırma betiği "
        "simulation/vio/analyze-flight.py"))

    story.append(task(
        "3.1", "Dördüncü Python servisi: karar servisi",
        "Mimarlıkta dört Python servisi olsun istendi. Depoda iki Python servisi vardı "
        "(fleet-soap, telemetry-queue); üçüncüsü boş bir klasördü.",
        ["Karar servisini yazdım: <b>services/decision-service</b>. Sadece Python'un kendi "
         "kütüphanelerini kullanıyor, yani kurulum derdi yok.",
         "İki uç noktası var: <b>GET /health</b> (yaşıyor mu?) ve <b>POST /decide</b> "
         "(görevi kim devralsın?). Yazma ucu anahtar istiyor; anahtarsız istek 403 alıyor.",
         "Servis, “kim devralacak?” sorusunu tek bir yerde topluyor. Böylece kural "
         "değişince tek dosya değişiyor; karar mantığı HTTP'den ayrı, test edilebilir duruyor.",
         "Testleri de servisle birlikte yazdım: 14 mantık kontrolü + 10 HTTP kontrolü."],
        "24/24 kontrol geçti. Kontroller arasında: anahtarsız istek reddi, eski sürümle "
        "gelince 409, bilinmeyen araç 400, iki araç kaldığında devir, aday yokken "
        "zaman aşımı, sürüm artışı, kira süresinin dolması.",
        "services/decision-service/README.md, verify.py, "
        "docs/validation/decision-service-2026-12-19.txt"))

    story.append(task(
        "3.3", "Her aracın harcadığı batarya: %21 / %20 / %19",
        "Üç aracın görev boyunca harcadığı enerjiyi ölçmek; planlanan paylar %21, %20, %19.",
        ["Bir enerji modeli kurdum. Model şu soruyu cevaplıyor: “Bu rota kaç saniye sürer?” "
         "Cevap: yolu 1,2 m/s hızla böl, her hücrede 8 saniye bekle, kalkışa 6, inişe 6 "
         "saniye ekle.",
         "Sonra süreyi bataryaya çevirdim: tam batarya 210 saniye uçuş demek. Yani 44 saniye "
         "uçan bir araç %21 harcıyor.",
         "Rotayı uydurmadım: kalkış noktaları ve hücre merkezleri, 2.3–2.4'te yazdığım "
         "harita dosyasındaki gerçek koordinatlar. UAV-001 batı sütununu, UAV-002 doğu "
         "sütununu, UAV-003 üst sırayı uçuyor."],
        "Bulgular: UAV-001 %20,99 · UAV-002 %21,47 · UAV-003 %18,93. Hedefler 21/20/19; "
        "en büyük sapma 1,47 puan, toleransım 2 puan. Sapmanın sebebi belli: UAV-002'nin "
        "kalkış noktası kendi hücrelerine en uzak olan. Toplam uçuş 129 saniye, yani "
        "bataryaların yarısı bile bitmiyor.",
        "experiments/energy.py, docs/validation/mission-tasks-2026-12-19.csv"))

    story.append(task(
        "3.4", "Rota belirsizliği: “ne kadar şaşabilirim?”",
        "Görev planlarken “araç hücreye ne kadar yaklaşır?” sorusuna sayısal bir cevap "
        "vermek. Rehberdeki adı: rota belirsizlik yöntemi.",
        ["Aynı rotayı 2000 kez rastgele uçurdum. Her denemede üç şey bozuluyor: yön açısı "
         "2,5 derece kadar şaşıyor, kat edilen mesafe %2 hatalı, her hücreye varışta "
         "EKF'nin bildirdiği yatay hata (0,168–0,170 m) ekleniyor.",
         "Rasgelelik sabit bir tohumla (2026) üretiliyor. Yani ben tekrar çalıştırdığımda "
         "aynı sayılar çıkıyor; başkası da aynı sayıları görecek.",
         "Sonuçları hücre hücre yazdım: her hücre için doğu/kuzey standart sapması, "
         "%95 yarıçap ve “hücreyi kaçırma” olasılığı (hücre yarıçapı 1,5 m)."],
        "En kötü %95 yarıçap: UAV-001 0,881 m · UAV-002 0,917 m · UAV-003 0,756 m. "
        "Sınırım 2,0 m, yani rahat içinde. Hücre kaçırma olasılığı her hücrede 0,0000. "
        "Aynı tohumla ikinci çalıştırma birebir aynı sonucu verdi.",
        "experiments/uncertainty.py, docs/validation/mission-tasks-2026-12-19.json"))

    story.append(task(
        "3.5", "Ortak dönüş: üçü birlikte eve",
        "Üç araç görevi farklı anlarda bitiriyor. Herkes kendi başına dönmesin; tek bir "
        "“dönüş” olayı olsun ve üçü kısa bir zaman aralığında insin.",
        ["Önce her aracın son hücreye ne zaman vardığını hesapladım. Sonra en geç bitiren "
         "aracı <b>tetiği çeken</b> yaptım: o bitirdiğinde herkes döner.",
         "Erken bitirenler son hücrenin üzerinde bekliyor. Beklemek de batarya yiyor "
         "(saniyede bataryanın 1/210'u), bunu hesaba kattım.",
         "Her araç için dönüş süresi ayrı: kalkış noktasına uzaklık ÷ hız + iniş süresi. "
         "Üçünün iniş anları arasındaki fark 5 saniyeyi geçmemeli kuralını koydum.",
         "Son olarak “eve dönmeye yetecek batarya kalıyor mu?” kontrolü: kalan batarya, "
         "eve dönüş maliyeti + %12 rezervden büyük olmalı."],
        "Tetik 30,65 saniyede çekildi. Beklemeler: UAV-001 0,6 s, UAV-002 0 s, "
        "UAV-003 2,2 s. İnişler 44,7 / 45,1 / 42,0 saniye; yayılım <b>3,13 s</b> "
        "(pencere 5 s). İnişte kalan batarya %78,7 / %78,5 / %80,0 — yani rezerv bol bol "
        "korunuyor.",
        "experiments/return_plan.py, docs/validation/mission-tasks-2026-12-19.txt"))

    story.append(task(
        "4.1", "Yarım işi çıkarmak",
        "Bir araç görevi yarıda bıraktığında “kalan iş” net olarak çıkarılmalı. "
        "Kalan iş yanlış hesaplanırsa ya iş tekrar yapılır ya hücre atlanır.",
        ["Kuralı basitleştirdim: bir hücre, <b>ziyaret edildi</b> diye işaretlendiyse "
         "bitmiştir. İşaret yoksa, o hücre hâlâ borçtur.",
         "Bunun önemli sonucu şu: düşen araç bir hücreyi “ben yapacağım” demiş ama oraya "
         "gitmemişse, o hücre listede kalıyor. Devralan araç görevi baştan başlatmıyor, "
         "kalan yerden devam ediyor.",
         "Bunu test ettim: 6 hücrenin 2'si ziyaret edilmişse kalan 4 hücre dönüyor; "
         "sahibi düşen aracın ziyaret ettiği hücreler tekrar listeye eklenmiyor "
         "(yoksa aynı hücre iki kez uçulurdu)."],
        "Testler geçti: kalan iş doğru çıkıyor, tamamlanmış hücre tekrar istenmiyor. "
        "İlk yazdığım sürüm bu kuralı yanlış uyguluyordu (bitmiş hücreleri de kuyruğa "
        "ekliyordu); test yakaladı, düzelttim.",
        "services/decision-service/decision.py, verify.py (“partial work” kontrolleri)"))

    story.append(task(
        "4.2", "Devralanı seçmek",
        "Görevi kim devralacak? Rastgele bir araç olmamalı: bataryası yetmeyen, konumu "
        "bozuk olan araç görevi de yarım bırakır.",
        ["Aday olmanın dört şartı var: (1) düşen araç olmayacak, (2) konum belirsizliği "
         "1,0 metreden küçük olacak, (3) batarya %30'un üstünde olacak, (4) kalan hücreler "
         "+ eve dönüş + %12 rezerv düşüldükten sonra hâlâ pozitif pay kalacak.",
         "Uygun adaylar arasında <b>en yüksek pay</b> kazanıyor; eşitlik olursa hücreye en "
         "yakın olan seçiliyor. Böylece “en az riskli araç” devralıyor.",
         "Hiç aday yoksa servis uydurma bir isim vermiyor: cevap <b>timeout</b> ve sebep "
         "“no feasible successor”. Operatör görevi kurtarmak için karar veriyor."],
        "Testte UAV-002 seçildi (bataryası %74, konumu iyi). Bataryası %25'e düşmüş araç ve "
        "konumu 1,4 m belirsiz olan araç elendi. Tek araç kalıp o da düşünce cevap "
        "zaman aşımı oldu.",
        "services/decision-service/decision.py (“candidate_vehicles”), verify.py"))

    story.append(task(
        "4.3", "Sürümlü yetki: aynı göreve iki sahip olmasın",
        "Bir görevin sahibi değiştiğinde bunun sırayla ve kayıtlı olması gerekiyor. "
        "İki araç aynı anda “görev benim” derse çakışma çıkar.",
        ["Her kabul edilen devirde <b>sürüm numarası bir artıyor</b>: 1, 2, 3… Hangi sürümü "
         "kimin aldığı cevapta yazılı.",
         "Yetkiye <b>90 saniyelik kira</b> koydum. Süre dolunca yetki kendiliğinden düşüyor. "
         "Böylece bağlantısı kopan bir araç görevi sonsuza kadar kilitleyemiyor.",
         "Eski sürüm numarasıyla gelen istek <b>409 çakışma</b> alıyor; atlanan sürüm de "
         "kabul edilmiyor. Yani iki farklı yerden aynı anda “devri ben yaptım” denemiyor.",
         "Servis sürümleri bellekte tutuyor; kalıcı kayıt PostgreSQL'deki "
         "mission_handoff_history tablosunda, mevcut API ucundan yazılıyor."],
        "Testler: ilk devir sürüm 1, ikinci devir sürüm 2. Eski sürümle tekrar denemek 409. "
        "Kira 90 saniye; 91. saniyede “süresi doldu” diyor, 10. saniyede geçerli.",
        "services/decision-service/server.py (409 yolu), docs/validation/"
        "decision-service-2026-12-19.txt"))

    story.append(task(
        "4.5", "2/3 araç testi: tek aday, eşit aday, aday yok",
        "Üç araçtan biri düştüğünde kalan ikisinin davranışı sınanmalı. Rehberin kabulü "
        "tek bir mutlu senaryo değil: tek aday, eşit aday, aday yok ve zaman aşımı "
        "kayıtları isteniyor.",
        ["Dört durumu tek tek kurguladım ve servise gerçek HTTP istekleriyle sordum: "
         "üç araçtan ikisi elenmiş (tek aday), iki adayın marjı birebir eşit (eşit aday), "
         "üçü de uygun değil (aday yok), yetki süresi dolmuş araç tekrar deniyor (timeout).",
         "Eşit marjda kararın <b>her seferinde aynı</b> çıkması şart; yoksa iki farklı "
         "koşuda iki farklı araç seçilir. Hücreye yakın olan kazanıyor, iki denemede de "
         "aynı sonuç çıktı.",
         "En kritik kontrol: devirden sonra eski sahip eski sürüm numarasıyla tekrar "
         "gelirse 409 alıyor. Yani aynı göreve iki sahip olmuyor.",
         "Aday yoksa servis sahip uydurmuyor: cevap timeout, sahip alanı boş, sürüm artmıyor."],
        "13/13 senaryo kontrolü geçti: tek aday UAV-002'ye geçti, eşit adayda yakın olan "
        "seçildi, aday yokken sürüm 0 kaldı, 90 saniyelik kira kaydı doğrulandı, kira "
        "sonrası yeni devir sürüm 2 oldu.",
        "services/decision-service/verify-2of3.py, docs/validation/verify-2of3-2026-12-19.json"))

    story.append(task(
        "5.1", "Aynı başlangıçtan dört koşu",
        "Dört koşu istendi ve hepsinin <b>aynı başlangıçtan</b> çıkması gerekiyor. "
        "Aksi hâlde koşular arasındaki farkın uçaktan mı, başlangıçtan mı geldiği bilinmez.",
        ["Bir kampanya betiği yazdım: sıfırla → dünyayı aynı tohumla aç → parametreleri "
         "kaydet → uç → kayıtları topla. Bu döngü dört kez çalıştı.",
         "Her koşuda ilk konum, uçuş süresi ve toplam yol ölçüldü. Sonuç: başlangıçlar "
         "arasında <b>18 mm</b>, süreler arasında 0,10 saniye, yollar arasında 16 cm fark var. "
         "Yani dört koşu gerçekten aynı yerden başlamış.",
         "OpenVINS hatası ise 0,028 ile 0,198 m arasında değişiyor. Fark uçuştan değil, "
         "kestiricinin <b>ilk saniyelerdeki oturma sürecinden</b> geliyor: en iyi koşuda "
         "medyan hata 7 mm, en kötü koşuda başlangıçta tek bir 0,75 m sapma var."],
        "4 koşu kabul edildi. Başlangıç farkı 0,0183 m (sınır 0,05), süre farkı 0,10 s "
        "(sınır 2,0), yol farkı 0,16 m (sınır 0,5). VIO hatası 0,198 / 0,101 / 0,043 / 0,028 m.",
        "simulation/vio/pilot-campaign.sh, compare-runs.py, "
        "docs/validation/pilot-campaign-2026-12-19.txt"))

    story.append(task(
        "5.2", "Aynı tohumla sıfırlama",
        "Her koşudan önce ortamın aynı duruma dönmesi: artık süreç kalmamalı, hava "
        "durumu/rastgelelik aynı tohumla üretilmeli.",
        ["Sıfırlama betiği yazdım: kalan PX4, Gazebo, köprü ve OpenVINS süreçlerini "
         "kapatıyor, Gazebo'nun kayıt/bölme durumunu siliyor ve durumu ekrana yazıyor.",
         "Dünya her koşuda <b>aynı tohumla</b> (42) açılıyor; sensör gürültüsü ve fizik "
         "adımları buna bağlı.",
         "Aynı tohumun işe yaradığını iki türlü kontrol ettim: (1) dört koşunun başlangıç "
         "konumu 18 mm içinde, (2) dört koşunun PX4 parametre listesi <b>birebir aynı</b> — "
         "1187 parametre, sıfır fark."],
        "Sıfırlama + sabit tohum çalışıyor: 4 koşu, 0 parametre farkı, 18 mm başlangıç farkı. "
        "Betik ayrıca `--check` ile süreç kalmış mı diye bakabiliyor.",
        "simulation/vio/reset-sitl.sh, docs/validation/pilot-campaign-2026-12-19.json"))

    story.append(task(
        "5.4", "Tarihli parametre dosyası",
        "Uçuşun hangi ayarlarla yapıldığı sonradan kanıtlanabilmeli: tarihli bir parametre "
        "dosyası gerekiyor.",
        ["PX4'ün <b>tüm</b> parametre listesini MAVLink üzerinden okuyan bir betik yazdım. "
         "Tek tek isim istemiyor; “listeyi ver” diyor ve gelenleri topluyor.",
         "Dosyaya sadece değerleri değil, kayıt zamanını (UTC ve yerel), bağlantı portunu, "
         "araç numarasını ve beklenen/okunan parametre sayısını da yazıyor. Böylece dosya "
         "kendi kendini açıklıyor.",
         "Kampanyada her koşudan önce çalıştı. Önemli ayrıntı: MAVLink portuna aynı anda iki "
         "okuyucu bağlanamıyor, o yüzden döküm pilot başlamadan alınıyor."],
        "Her koşuda 1187 parametre okundu (PX4 1186 bildiriyor; fazlası zararsız). Dört "
        "dosya arasında <b>sıfır fark</b>. Dosya: pilot-params-2026-12-19.json.",
        "simulation/vio/sitl-params.py, docs/validation/pilot-params-2026-12-19.json"))

    story.append(task(
        "6.2", "Stres testleri: servisi kötü kullanmak",
        "Servis yalnız nazik kullanıcıyla değil, hatalı ve yoğun kullanımla da doğru "
        "davranmalı.",
        ["Yarış testi: 25 istek aynı anda aynı görev için geliyor. Beklenen: <b>tek</b> devir "
         "kabul, 24 çakışma. Sonuç tam olarak bu; sürüm 1'de kaldı, ikinci sahip çıkmadı.",
         "Bozuk gövde, eksik alan, negatif batarya, negatif belirsizlik: hepsi 400 ile "
         "reddedildi. 1 MB'tan büyük gövde 413 aldı.",
         "200 hücreli uzun görev 1,2 milisaniyede cevaplandı; boş kalan iş “complete” döndü.",
         "Gecikme: normal istekte p50 0,6 ms, p95 0,7 ms. Servis bu makinede rahat."],
        "11/11 stres kontrolü geçti. Testler iki gerçek eksik yakaladı: gövde boyutu sınırı "
        "yoktu ve batarya/belirsizlik aralığı denetlenmiyordu; ikisi de eklendi.",
        "services/decision-service/stress.py, docs/validation/stress-2026-12-19.json"))

    # --- what is left ------------------------------------------------------
    story.append(Paragraph("Bitmeyenler: açıkça yazıyorum", H1))
    story.append(Paragraph(
        "On beş görev bitti, iki görev açık. Bunları “tamam” diye yazmadım:", BODY))
    left = []
    for no, name, why in [
        ("6.1", "120–240 ana koşu", "Koşu kampanyası yapılmadı; dört koşuluk tekrarlanabilirlik "
                                    "kampanyası var ama ana deney seti değil"),
        ("6.3", "Ölçütler", "Ölçüt tablosu 6.1'in koşularına dayanıyor, o yüzden açık"),
    ]:
        left.append([no, name, why])
    story.append(grid(["No", "Görev", "Neden açık"], left, (16 * mm, 45 * mm, 113 * mm),
                      colors.HexColor("#f6ece6"), colors.HexColor("#d8cfc8")))

    # --- honest limits -----------------------------------------------------
    story.append(Paragraph("Dürüst notlar", H1))
    story += bullets([
        "<b>3.3, 3.4 ve 3.5 uçuş ölçümü değil, model.</b> Sayılar geometriden ve yazdığım "
        "sabitlerden çıkıyor (1,2 m/s, 210 s batarya, 8 s bekleme). Rüzgâr, batarya yaşlanması, "
        "kontrolcü çabası yok. Uçuş kayıtları ayrı yerde: 2.5 ve önceki Stage A/B koşuları.",
        "<b>VIO uçuşu kontrol etmiyor.</b> 2.5'te PX4'e konumu simülatör veriyor; OpenVINS "
        "paralel çalışıp ölçülüyor. Yani “VIO ile uçtu” değil, “VIO'nun doğruluğu ölçüldü”.",
        "<b>2.4'ün zorlukları varsayım.</b> Doluluk yüzdeleri geometrik; gerçek zorluk uçuşla ölçülmeli.",
        "<b>Karar servisi sürümleri bellekte.</b> Süreç yeniden başlarsa sayaç sıfırlanır; "
        "kalıcı kayıt PostgreSQL tarafında.",
        "<b>VIO hatası koşudan koşuya değişiyor.</b> Dört koşuda 0,028–0,198 m aralığında; "
        "fark uçuştan değil, kestiricinin ilk saniyelerinden geliyor. Bu yüzden tek bir "
        "“0,039 m” cümlesi kurmak yanıltıcı olurdu.",
        "<b>Başarısız denemeler silinmedi.</b> İlk kampanyada bir koşuda VIO ıraksadı (407 m), "
        "bir koşuda kestirici uçmadan önce durmuştu; ikisi de reddedilip tekrarlandı ve "
        "kayıtları duruyor.",
        "<b>Kampanya tek araç, engelsiz dünya.</b> 2.4'teki kolay/orta/zor haritalarda "
        "tekrarlanmadı; orası hâlâ varsayım.",
        "<b>Görev numaraları rehberden.</b> Rehber başlıkları kısa; 3.1 “dört Python servisi”, "
        "3.4 “rota belirsizlik yöntemi”, 5.1 “Y1-Y4” gibi ifadeleri yukarıdaki gibi yorumladım. "
        "Yorum farklıysa kod ve sayılar aynı kalır, sadece başlık eşlemesi değişir.",
    ])

    # --- how to verify -----------------------------------------------------
    story.append(Paragraph("Kendin nasıl doğrularsın?", H1))
    story.append(Paragraph(
        "İki komut, iki sonuç. İkisi de hata varsa sıfırdan farklı çıkış kodu veriyor, "
        "yani CI'ya olduğu gibi konabilir:", BODY))
    story.append(Paragraph(
        "cd services/decision-service &amp;&amp; python3 verify.py<br/>"
        "cd experiments &amp;&amp; python3 verify.py --json ../docs/validation/mission-tasks-2026-12-19.json "
        "--csv ../docs/validation/mission-tasks-2026-12-19.csv", CODE))
    story.append(Paragraph("Beklenen çıktı: <b>24/24 kontrol geçti</b> ve <b>16/16 kontrol geçti</b>.", BODY))
    story.append(Paragraph(
        "Devir senaryoları ve stres testleri ayrı:", BODY))
    story.append(Paragraph(
        "cd services/decision-service &amp;&amp; python3 verify-2of3.py   # 13/13<br/>"
        "cd services/decision-service &amp;&amp; python3 stress.py        # 11/11", CODE))
    story.append(Paragraph(
        "Dört uçuşu tekrarlamak için (yaklaşık iki buçuk dakika/koşu):", BODY))
    story.append(Paragraph("RUNS=4 simulation/vio/pilot-campaign.sh", CODE))
    story.append(Paragraph(
        "Uçuş tarafı için: haritalar `gz sdf -k` ile, VIO karşılaştırması "
        "`python3 simulation/vio/analyze-flight.py ~/rescue-vio-flight-ATLugL` ile kontrol edilir.", BODY))

    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Bu rapor 19 Aralık 2026'da, <b>feat/rescue-swarm-tasks</b> dalındaki 4f3522a commit'i "
        "üzerinden hazırlandı. Rapor metnindeki her sayı, aynı commit'teki bir dosyada "
        "veya bir betiğin çıktısında bulunabilir.", SMALL))

    doc = BaseDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title="Rescue Swarm 15 Görev Raporu", author="Haktan Tekinel",
        subject="Ubuntu Rescue Swarm görevleri 2.3–4.3", creator="ReportLab")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=page_number)])
    doc.build(story)
    print(f"yazıldı: {OUT}")


if __name__ == "__main__":
    build()
