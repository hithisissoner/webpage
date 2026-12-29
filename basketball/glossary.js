(function (global) {
  "use strict";

  var HIGHER = "Yüksek olması daha iyidir";
  var LOWER = "Düşük olması daha iyidir";
  var CONTEXT = "Yüksek ya da düşük olması oyun temposuna ve role bağlıdır";

  function entry(name, body, dir) {
    return { name: name, body: body, dir: dir };
  }

  var METRICS = {
    "Derece": entry("Galibiyet-mağlubiyet derecesi", "Takımın kazandığı ve kaybettiği maç sayısıdır. 14-5, 14 galibiyet ve 5 mağlubiyet demektir.", HIGHER),
    "İç saha": entry("İç saha derecesi", "Ev sahibi olarak oynanan maçlardaki galibiyet ve mağlubiyet sayısıdır.", HIGHER),
    "Deplasman": entry("Deplasman derecesi", "Rakip sahada oynanan maçlardaki galibiyet ve mağlubiyet sayısıdır.", HIGHER),
    "Mağlubiyet": entry("Mağlubiyet sayısı", "Kaybedilen maç sayısıdır. Bu örneklemde 5 mağlubiyetin tamamı deplasmanda geldi.", LOWER),
    "ORtg": entry("Hücum reytingi", "Takımın veya oyuncunun sahada olduğu sürede 100 hücum pozisyonu başına ürettiği sayıdır. Tempo farkını ortadan kaldırır.", HIGHER),
    "On ORtg": entry("Sahadayken hücum reytingi", "Oyuncu sahadayken takımın 100 hücum başına ürettiği sayıdır.", HIGHER),
    "Off ORtg": entry("Dışarıdayken hücum reytingi", "Oyuncu kenardayken takımın 100 hücum başına ürettiği sayıdır. On değeriyle birlikte oyuncunun hücuma etkisini gösterir.", CONTEXT),
    "DRtg": entry("Savunma reytingi", "Takımın 100 savunma pozisyonu başına yediği sayıdır. Düşük değer, rakibin daha az sayı ürettiği anlamına gelir.", LOWER),
    "On DRtg": entry("Sahadayken savunma reytingi", "Oyuncu sahadayken takımın 100 savunma başına yediği sayıdır.", LOWER),
    "Off DRtg": entry("Dışarıdayken savunma reytingi", "Oyuncu kenardayken takımın 100 savunma başına yediği sayıdır.", CONTEXT),
    "Galibiyet DRtg": entry("Galibiyetlerde savunma reytingi", "Kazanılan maçlarda 100 savunma pozisyonu başına yenilen sayıdır.", LOWER),
    "Mağlubiyet DRtg": entry("Mağlubiyetlerde savunma reytingi", "Kaybedilen maçlarda 100 savunma pozisyonu başına yenilen sayıdır.", LOWER),
    "Net": entry("Net rating", "Hücum reytingi eksi savunma reytingidir. 100 pozisyon başına net sayı farkını gösterir.", HIGHER),
    "Net Rating": entry("Net rating", "Hücum reytingi eksi savunma reytingidir. Pozitif değer, takımın 100 pozisyonda rakipten daha fazla sayı ürettiğini gösterir.", HIGHER),
    "NetRtg": entry("Net rating", "Hücum reytingi eksi savunma reytingidir. 100 pozisyon başına net sayı farkıdır.", HIGHER),
    "Net fark": entry("On/Off net rating farkı", "Oyuncu sahadayken takımın net ratingi ile oyuncu dışarıdayken net rating arasındaki farktır. Pozitif değer, oyuncu sahadayken takımın daha iyi oynadığını gösterir.", HIGHER),
    "G Net": entry("Galibiyetlerdeki Net Rating", "Oyuncu sahadayken, kazanılan maçlarda takımın 100 hücum başına ürettiği sayı ile yediği sayı arasındaki farktır.", HIGHER),
    "M Net": entry("Mağlubiyetlerdeki Net Rating", "Oyuncu sahadayken, kaybedilen maçlarda takımın 100 hücum başına ürettiği sayı ile yediği sayı arasındaki farktır.", HIGHER),
    "Δ Net": entry("Net rating farkı, galibiyet eksi mağlubiyet", "Oyuncunun galibiyetlerdeki On Net Rating değeri ile mağlubiyetlerdeki On Net Rating değeri arasındaki farktır.", HIGHER),
    "Pace": entry("Tempo", "48 dakikaya göre tahmini pozisyon sayısıdır. Yüksek tempo daha fazla hücum, düşük tempo daha az hücum demektir.", CONTEXT),
    "On Pace": entry("Sahadayken tempo", "Oyuncu sahadayken takımın 48 dakikaya göre tahmini pozisyon sayısıdır.", CONTEXT),
    "Off Pace": entry("Dışarıdayken tempo", "Oyuncu kenardayken takımın 48 dakikaya göre tahmini pozisyon sayısıdır.", CONTEXT),
    "ATO PPP": entry("Mola dönüşü pozisyon başına sayı", "Mola sonrası ilk hücumlarda pozisyon başına üretilen sayıdır. Set hücumunun ne kadar verimli bittiğini gösterir.", HIGHER),
    "ATO": entry("Mola dönüşü hücumu", "Mola sonrası ilk hücumdur. After timeout hücumlarının verimi PPP ile ölçülür.", HIGHER),
    "PPP": entry("Pozisyon başına sayı", "Kullanılan her hücum pozisyonunda üretilen ortalama sayıdır.", HIGHER),
    "Maç başı sayı": entry("Maç başı atılan sayı", "Takımın maç başına ürettiği ortalama sayıdır.", HIGHER),
    "Maç başı fark": entry("Maç başı sayı farkı", "Maç başına atılan sayı ile yenilen sayı arasındaki ortalama farktır.", HIGHER),
    "Pozisyon": entry("Hücum ve savunma pozisyonu", "Topa sahip olunan hücum ve savunma sayısıdır. Reytingler bu pozisyonlar üzerinden 100'e ölçeklenir.", CONTEXT),
    "PPG": entry("Maç başı sayı", "Oyuncunun veya takımın maç başına attığı ortalama sayıdır.", HIGHER),
    "G PPG": entry("Galibiyetlerde maç başı sayı", "Oyuncunun kazanılan maçlarda maç başına attığı ortalama sayıdır.", HIGHER),
    "M PPG": entry("Mağlubiyetlerde maç başı sayı", "Oyuncunun kaybedilen maçlarda maç başına attığı ortalama sayıdır.", HIGHER),
    "Δ PPG": entry("Maç başı sayı farkı", "Galibiyetlerdeki maç başı sayı ile mağlubiyetlerdeki maç başı sayı arasındaki farktır.", HIGHER),
    "Rakip PPG": entry("Rakibin maç başı sayısı", "Rakibin maç başına attığı ortalama sayıdır.", LOWER),
    "Önde süre": entry("Önde geçirilen süre oranı", "Maç süresinin yüzde kaçında takımın skorda önde olduğudur.", HIGHER),
    "Geride süre": entry("Geride geçirilen süre oranı", "Maç süresinin yüzde kaçında takımın skorda geride olduğudur.", LOWER),
    "GP": entry("Oynanan maç", "Oyuncunun forma giydiği maç sayısıdır.", CONTEXT),
    "G GP": entry("Galibiyetlerde oynanan maç", "Oyuncunun kazanılan maçlarda forma giydiği maç sayısıdır.", CONTEXT),
    "M GP": entry("Mağlubiyetlerde oynanan maç", "Oyuncunun kaybedilen maçlarda forma giydiği maç sayısıdır.", CONTEXT),
    "MIN": entry("Toplam dakika", "Oyuncunun veya kadronun sahada geçirdiği toplam süredir.", CONTEXT),
    "On MIN": entry("Sahadaki dakika", "Oyuncunun sahada geçirdiği toplam süredir. On/Off reytingleri bu süre üzerinden hesaplanır.", CONTEXT),
    "MPG": entry("Maç başı dakika", "Oyuncunun maç başına sahada kaldığı ortalama süredir.", CONTEXT),
    "PTS": entry("Toplam sayı", "Oyuncunun ürettiği toplam sayıdır.", HIGHER),
    "PTS/40": entry("40 dakikada sayı", "Oyuncunun 40 dakikalık süreye ölçeklenmiş sayı üretimidir. Dakika farkını azaltır.", HIGHER),
    "REB/40": entry("40 dakikada ribaund", "40 dakikaya ölçeklenmiş toplam ribaund sayısıdır.", HIGHER),
    "AST/40": entry("40 dakikada asist", "40 dakikaya ölçeklenmiş asist sayısıdır.", HIGHER),
    "STL/40": entry("40 dakikada top çalma", "40 dakikaya ölçeklenmiş top çalma sayısıdır.", HIGHER),
    "BLK/40": entry("40 dakikada blok", "40 dakikaya ölçeklenmiş blok sayısıdır.", HIGHER),
    "TOV/40": entry("40 dakikada top kaybı", "40 dakikaya ölçeklenmiş top kaybı sayısıdır.", LOWER),
    "PIR": entry("Performans endeksi", "EuroLeague kutu skorundan üretilen bileşik verim puanıdır. Sayı, ribaund ve asist eklenir; kaçan şut, top kaybı ve faul düşülür.", HIGHER),
    "PIR/40": entry("40 dakikada PIR", "40 dakikaya ölçeklenmiş performans endeksidir.", HIGHER),
    "TS%": entry("Gerçek şut yüzdesi", "İki sayılık, üç sayılık ve serbest atışları birlikte tartan şut verimidir. Sadece saha içi isabet oranından daha bütünlüklüdür.", HIGHER),
    "G TS%": entry("Galibiyetlerde gerçek şut yüzdesi", "Oyuncunun kazanılan maçlardaki gerçek şut yüzdesidir.", HIGHER),
    "M TS%": entry("Mağlubiyetlerde gerçek şut yüzdesi", "Oyuncunun kaybedilen maçlardaki gerçek şut yüzdesidir.", HIGHER),
    "Δ TS%": entry("TS% farkı, galibiyet eksi mağlubiyet", "Galibiyetlerdeki TS% ile mağlubiyetlerdeki TS% arasındaki farktır.", HIGHER),
    "eFG%": entry("Efektif saha içi isabet", "Üç sayılık isabeti 1.5 sayılık gibi tartan şut yüzdesidir. Üçlüğün ekstra değerini hesaba katar.", HIGHER),
    "Rakip eFG%": entry("Rakibin efektif saha içi isabeti", "Rakibin üçlükleri ağırlıklı saha içi isabet yüzdesidir. Savunma için düşük değer daha iyidir.", LOWER),
    "Opp eFG%": entry("Rakibin efektif saha içi isabeti", "Kadro sahadayken rakibin efektif saha içi isabet yüzdesidir.", LOWER),
    "3PAr": entry("Üç sayı deneme oranı", "Tüm saha içi şutlar içinde üç sayılık denemelerin payıdır. Oyuncunun ne kadar dış şuta yöneldiğini gösterir.", CONTEXT),
    "FTr": entry("Serbest atış oranı", "Serbest atış denemesinin saha içi şut denemesine oranıdır. Çembere gitme ve faul alma sıklığını gösterir.", HIGHER),
    "Rakip FTr": entry("Rakibin serbest atış oranı", "Rakibin serbest atış denemesinin saha içi şuta oranıdır. Düşük değer, rakibin daha az çizgiye gittiğini gösterir.", LOWER),
    "USG%": entry("Kullanım oranı", "Oyuncu sahadayken takım hücumlarının yüzde kaçının o oyuncunun şutu, serbest atışı veya top kaybıyla bittiğidir.", CONTEXT),
    "G USG%": entry("Galibiyetlerde kullanım oranı", "Oyuncunun kazanılan maçlardaki kullanım oranıdır.", CONTEXT),
    "M USG%": entry("Mağlubiyetlerde kullanım oranı", "Oyuncunun kaybedilen maçlardaki kullanım oranıdır.", CONTEXT),
    "Assisted%": entry("Asistli isabet oranı", "Oyuncunun veya takımın isabetlerinin yüzde kaçının bir asistten geldiğidir.", CONTEXT),
    "Unassisted%": entry("Asistsiz isabet oranı", "Oyuncunun isabetlerinin yüzde kaçını asist almadan, kendi yarattığı pozisyonla bulduğudur.", CONTEXT),
    "Ast% 2P": entry("Asistli 2 sayı isabet oranı", "Oyuncunun 2 sayılık isabetlerinin yüzde kaçının asistle geldiğidir.", CONTEXT),
    "Unast% 2P": entry("Asistsiz 2 sayı isabet oranı", "Oyuncunun 2 sayılık isabetlerinin yüzde kaçını asist almadan bulduğudur.", CONTEXT),
    "Ast% 3P": entry("Asistli 3 sayı isabet oranı", "Oyuncunun 3 sayılık isabetlerinin yüzde kaçının asistle geldiğidir.", CONTEXT),
    "Unast% 3P": entry("Asistsiz 3 sayı isabet oranı", "Oyuncunun 3 sayılık isabetlerinin yüzde kaçını asist almadan bulduğudur.", CONTEXT),
    "Asistli %": entry("Asistli isabet oranı", "Takım isabetlerinin yüzde kaçının asist üzerinden geldiğidir. Top paylaşımını gösterir.", HIGHER),
    "Rim": entry("Çember dibi bölgesi", "Çembere en yakın şut bölgesidir. Tabloda bu bölgedeki şutların payı veya isabeti gösterilir.", HIGHER),
    "Paint": entry("Boyalı alan", "Çember dibi dışındaki boyalı alan şutlarıdır. Kısa mesafe bitiriciliği anlatır.", CONTEXT),
    "Mid": entry("Orta mesafe", "Boyalı alan ile üç sayı çizgisi arasındaki şut bölgesidir.", CONTEXT),
    "Mid-Range": entry("Orta mesafe", "Boyalı alan ile üç sayı çizgisi arasındaki şut bölgesidir.", CONTEXT),
    "3P": entry("Üç sayılık şut", "Üç sayı çizgisinin gerisinden kullanılan şutlardır. Frekans veya isabet olarak okunur.", CONTEXT),
    "3P%": entry("Üç sayı isabet yüzdesi", "Üç sayılık denemelerde isabet oranıdır.", HIGHER),
    "G 3P%": entry("Galibiyetlerde üç sayı yüzdesi", "Oyuncunun kazanılan maçlardaki üç sayı isabet yüzdesidir.", HIGHER),
    "M 3P%": entry("Mağlubiyetlerde üç sayı yüzdesi", "Oyuncunun kaybedilen maçlardaki üç sayı isabet yüzdesidir.", HIGHER),
    "FG%": entry("Saha içi isabet yüzdesi", "İki ve üç sayılık şutlarda isabet oranıdır. Serbest atışları içermez.", HIGHER),
    "FT%": entry("Serbest atış yüzdesi", "Serbest atış çizgisindeki isabet oranıdır.", HIGHER),
    "AST%": entry("Asist oranı", "Oyuncu sahadayken takım arkadaşlarının isabetlerinin yüzde kaçına asist yaptığıdır.", HIGHER),
    "TOV%": entry("Top kaybı oranı", "Oyuncunun veya takımın kullandığı pozisyonlarda top kaybıyla bitenlerin yüzdesidir.", LOWER),
    "Rakip TOV%": entry("Rakibin top kaybı oranı", "Rakibin pozisyonlarında top kaybıyla bitenlerin yüzdesidir. Savunma baskısı için yüksek değer daha iyidir.", HIGHER),
    "AST/TO": entry("Asist / top kaybı", "Asist sayısının top kaybına oranıdır. Topu ne kadar temiz dolaştırıldığını gösterir.", HIGHER),
    "Points Created": entry("Yaratılan sayı", "Oyuncunun kendi sayıları ile asistlerinden doğan sayıların toplamıdır.", HIGHER),
    "Ast 2P": entry("2 sayılık asistle yaratılan sayı", "Oyuncunun 2 sayılık asistlerinden doğan toplam sayıdır.", HIGHER),
    "Ast 3P": entry("3 sayılık asistle yaratılan sayı", "Oyuncunun 3 sayılık asistlerinden doğan toplam sayıdır.", HIGHER),
    "AST": entry("Asist", "Takım arkadaşının isabetine giden pas sayısıdır.", HIGHER),
    "TOV": entry("Top kaybı", "Hücum hakkının rakibe geçmesine yol açan top kaybı sayısıdır.", LOWER),
    "STL": entry("Top çalma", "Rakibin topunu kazanma sayısıdır.", HIGHER),
    "BLK": entry("Blok", "Rakip şutunu engelleme sayısıdır.", HIGHER),
    "ORB%": entry("Hücum ribaundu oranı", "Takımın kendi kaçan şutlarından aldığı hücum ribaundlarının yüzdesidir.", HIGHER),
    "Rakip ORB%": entry("Rakibin hücum ribaundu oranı", "Rakibin kendi kaçan şutlarından aldığı hücum ribaundu yüzdesidir. Savunma ribaundu için düşük değer daha iyidir.", LOWER),
    "DRB%": entry("Savunma ribaundu oranı", "Rakibin kaçan şutlarından alınan savunma ribaundlarının yüzdesidir.", HIGHER),
    "TRB%": entry("Toplam ribaund oranı", "Oyuncu sahadayken mevcut ribaundların yüzde kaçını aldığıdır.", HIGHER),
    "STL%": entry("Top çalma oranı", "Oyuncu sahadayken rakip pozisyonlarının yüzde kaçında top çaldığıdır.", HIGHER),
    "BLK%": entry("Blok oranı", "Oyuncu sahadayken rakibin 2 sayılık denemelerinin yüzde kaçını blokladığıdır.", HIGHER),
    "PF": entry("Yapılan faul", "Oyuncunun yaptığı kişisel faul sayısıdır.", LOWER),
    "PFD": entry("Alınan faul", "Oyuncunun rakibe yaptırdığı faul sayısıdır.", HIGHER),
    "And-1": entry("And-1", "İsabetli şutun ardından ek serbest atış kazanılan pozisyon sayısıdır.", HIGHER),
    "Second-Chance": entry("İkinci şans sayısı", "Hücum ribaundundan sonra üretilen sayıdır.", HIGHER),
    "2. Şans": entry("İkinci şans sayısı", "Hücum ribaundundan sonra üretilen sayıdır.", HIGHER),
    "2. şans PPG": entry("Maç başı ikinci şans sayısı", "Hücum ribaundundan sonra maç başına üretilen ortalama sayıdır.", HIGHER),
    "Points off TOV": entry("Top kaybından sayı", "Rakip top kaybından sonra üretilen sayıdır.", HIGHER),
    "POT": entry("Top kaybından sayı", "Rakibin top kaybından sonra üretilen sayıdır. Points off turnovers kısaltmasıdır.", HIGHER),
    "POT PPG": entry("Maç başı top kaybından sayı", "Rakip top kayıplarından maç başına üretilen ortalama sayıdır.", HIGHER),
    "Fastbreak PPG": entry("Maç başı hızlı hücum sayısı", "Geçiş hücumlarından maç başına üretilen ortalama sayıdır.", HIGHER),
    "Clutch": entry("Clutch bölümü", "4. çeyreğin son 2 dakikası ve tüm uzatmalar, skor farkı 5 sayı veya daha azken oynanan süredir.", CONTEXT),
    "Clutch +/-": entry("Clutch artı eksi", "Clutch süresinde atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER),
    "+/-": entry("Artı eksi", "Oyuncu veya kadro sahadayken takımın attığı sayı ile yediği sayı arasındaki farktır.", HIGHER),
    "Poss": entry("Hücum pozisyonu", "Kadronun sahada olduğu sürede kullanılan hücum sayısıdır.", CONTEXT),
    "Q1": entry("1. çeyrek artı eksi", "İlk çeyrekte atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER),
    "Q2": entry("2. çeyrek artı eksi", "İkinci çeyrekte atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER),
    "Q3": entry("3. çeyrek artı eksi", "Üçüncü çeyrekte atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER),
    "Q4": entry("4. çeyrek artı eksi", "Dördüncü çeyrekte atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER),
    "OT": entry("Uzatma artı eksi", "Uzatmada atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER),
    "PIE": entry("Oyuncu etki tahmini", "Oyuncunun sayı, ribaund, asist, top çalma, blok ve benzeri olumlu olaylardaki payını, olumsuz olayları düşerek ölçer.", HIGHER),
    "Ort. Game Score": entry("Ortalama Game Score", "John Hollinger Game Score formülünün maç başı ortalamasıdır. Tek maçlık kutu skor etkisini özetler.", HIGHER),
    "Toplam Game Score": entry("Toplam Game Score", "Sezon boyunca biriken Game Score toplamıdır.", HIGHER),
    "Game Score": entry("Game Score", "Kutu skorundan üretilen tek maçlık etki puanıdır. Sayı, şut, ribaund ve asist eklenir; kaçan şut, top kaybı ve faul düşülür.", HIGHER),
    "GmSc": entry("Game Score", "Kutu skorundan üretilen tek maçlık etki puanıdır.", HIGHER),
    "Off RAPM": entry("Hücum RAPM", "Ridge düzenlileştirmeli artı eksi modelinin hücum tarafıdır. Oyuncunun 100 pozisyonda takım hücumuna tahmini katkısıdır.", HIGHER),
    "Def RAPM": entry("Savunma RAPM", "Ridge düzenlileştirmeli artı eksi modelinin savunma tarafıdır. Pozitif değer, oyuncunun rakip hücumunu baskıladığını gösterir.", HIGHER),
    "RAPM": entry("Düzenlileştirmeli artı eksi", "Oyuncunun sahada olduğu kadroları ayırarak 100 pozisyon başına net etkisini tahmin eden modeldir. Bu örneklem 19 maç olduğu için On/Off ile birlikte okunmalıdır.", HIGHER),
    "On/Off": entry("Sahada / kenarda karşılaştırması", "Oyuncu sahadayken ve kenardayken takım reytinglerinin farkıdır. Oyuncunun takım oyununa etkisini kabaca gösterir.", HIGHER),
    "Four Factors": entry("Dört faktör", "Dean Oliver'ın hücum ve savunmayı özetleyen dört ölçüsüdür: eFG%, TOV%, ORB% ve FTr.", CONTEXT),
    "Fark": entry("Maç farkı filtresi", "Galibiyetleri tek haneli veya çift haneli skor farkına göre ayırır.", CONTEXT),
    "G": entry("Galibiyet", "Eşik tablosunda kazanılan maç sayısıdır.", HIGHER),
    "M": entry("Mağlubiyet", "Eşik tablosunda kaybedilen maç sayısıdır.", LOWER),
    "Galibiyet %": entry("Galibiyet yüzdesi", "O eşik gerçekleştiğinde kazanılan maçların oranıdır.", HIGHER),
    "Durum": entry("Eşik durumu", "Belirli bir istatistik eşiğinin tuttuğu maç grubudur. Örneğin DRtg 110 altında kalınan maçlar.", CONTEXT),
    "Faktör": entry("Dört faktör ölçüsü", "eFG%, TOV%, ORB% veya FTr satırıdır. Takım ve rakip değerleri yan yana okunur.", CONTEXT),
    "Bu maç": entry("Bu maçın değeri", "Karşılaştırılan maçtaki ölçümdür. Canlı kesitte yalnızca oynanan süreye aittir.", CONTEXT),
    "Sezon": entry("Sezon ortalaması", "Önceki 19 maçın ortalamasıdır. Canlı ilk yarı karşılaştırmasında aynı pencere kullanılır.", CONTEXT),
    "Delta": entry("Maç eksi sezon farkı", "Bu maçın değeri ile sezon ortalaması arasındaki farktır. İşaret, ölçünün yönüne göre okunur.", CONTEXT),
    "Sıra": entry("20 maç içindeki sıra", "Bu maçın, sezonun 20 maçı içindeki sırasıdır. 1 en iyi veya en yüksek değerdir.", HIGHER),
    "Yüzdelik": entry("Yüzdelik dilim", "Bu maçtan daha kötü kalan maçların yüzdesidir. 100, örneklemin en iyi ucudur.", HIGHER),
    "Asist oranı": entry("Asist oranı", "İsabetli saha içi şutların yüzde kaçının asistle geldiğidir.", HIGHER),
    "İlk beş": entry("Maça başlayan beş", "Maçın başında sahada olan beş oyuncudur.", CONTEXT),
    "Yedekler": entry("Yedek oyuncular", "Maça yedekten giren oyunculardır. Dakika, sayı ve artı eksi bu grup için toplanır.", CONTEXT),
    "Rakip sayı": entry("Rakibin attığı sayı", "Rakibin ilgili çeyrekte veya maçta ürettiği sayıdır.", LOWER),
    "Sayı": entry("Atılan sayı", "Takımın ilgili kesitte ürettiği sayıdır.", HIGHER),
    "Hafta": entry("EuroLeague haftası", "Normal sezon hafta numarasıdır.", CONTEXT),
    "DNP": entry("Oynamadı", "Oyuncu kadroda yer alır ancak henüz süre almamıştır.", CONTEXT),
    "Ölçü": entry("Karşılaştırılan ölçü", "Bu maç ile sezon ortalamasının yan yana okunduğu istatistiktir.", CONTEXT),
    "Maç farkı": entry("Maç farkı", "Bu kesitte atılan sayı ile yenilen sayı arasındaki farktır.", HIGHER)
  };

  var ALIASES = {
    "NetRtg": "Net Rating",
    "GmSc": "Game Score",
    "2. Şans": "Second-Chance",
    "POT": "Points off TOV",
    "ATO": "ATO PPP",
    "Mid-Range": "Mid"
  };

  function resolve(key) {
    if (!key) return null;
    if (METRICS[key]) return METRICS[key];
    var alias = ALIASES[key];
    if (alias && METRICS[alias]) return METRICS[alias];
    return null;
  }

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/\u2014/g, ", ")
      .replace(/\u2013/g, "-");
  }

  function label(text, key) {
    var metricKey = key || text;
    if (!resolve(metricKey) && !resolve(text)) {
      return escapeHtml(text);
    }
    return '<span class="metric-tip" data-metric="' + escapeHtml(metricKey) + '" tabindex="0">' +
      escapeHtml(text) + "</span>";
  }

  function head(text, key) {
    var metricKey = key || text;
    if (!resolve(metricKey) && !resolve(text)) {
      return escapeHtml(text);
    }
    return '<span class="th-metric">' +
      '<span class="metric-tip" data-metric="' + escapeHtml(metricKey) + '">' + escapeHtml(text) + "</span>" +
      '<button type="button" class="metric-info" data-metric="' + escapeHtml(metricKey) +
      '" aria-label="' + escapeHtml(text) + ' açıklaması">i</button></span>';
  }

  var tip = null;
  var activeAnchor = null;
  var hideTimer = null;
  var lastTouchAt = 0;

  function recentTouch() {
    return Date.now() - lastTouchAt < 900;
  }

  function ensureTip() {
    if (tip) return tip;
    tip = document.createElement("div");
    tip.id = "bb-tooltip";
    tip.className = "bb-tooltip";
    tip.setAttribute("role", "tooltip");
    tip.hidden = true;
    document.body.appendChild(tip);
    return tip;
  }

  function dirClass(dir) {
    if (dir === LOWER) return "is-lower";
    if (dir === CONTEXT) return "is-context";
    return "is-higher";
  }

  function fill(metric, key) {
    var node = ensureTip();
    node.innerHTML =
      '<div class="bb-tip-kicker">' + escapeHtml(key) + "</div>" +
      '<div class="bb-tip-title">' + escapeHtml(metric.name) + "</div>" +
      '<p class="bb-tip-body">' + escapeHtml(metric.body) + "</p>" +
      '<div class="bb-tip-dir ' + dirClass(metric.dir) + '">' + escapeHtml(metric.dir) + "</div>";
  }

  function place(anchor) {
    var node = ensureTip();
    var rect = anchor.getBoundingClientRect();
    var pad = 10;
    node.style.left = "0px";
    node.style.top = "0px";
    var tw = node.offsetWidth;
    var th = node.offsetHeight;
    var left = rect.left + rect.width / 2 - tw / 2;
    var top = rect.top - th - 10;
    if (top < pad) top = rect.bottom + 10;
    if (left < pad) left = pad;
    if (left + tw > window.innerWidth - pad) left = window.innerWidth - tw - pad;
    if (top + th > window.innerHeight - pad) top = Math.max(pad, window.innerHeight - th - pad);
    node.style.left = Math.round(left) + "px";
    node.style.top = Math.round(top) + "px";
  }

  function show(anchor) {
    if (!anchor) return;
    var key = anchor.getAttribute("data-metric");
    var metric = resolve(key);
    if (!metric) return;
    clearTimeout(hideTimer);
    activeAnchor = anchor;
    fill(metric, key);
    var node = ensureTip();
    node.hidden = false;
    node.classList.add("is-on");
    place(anchor);
    anchor.setAttribute("aria-describedby", "bb-tooltip");
  }

  function hide() {
    clearTimeout(hideTimer);
    if (!tip) return;
    tip.hidden = true;
    tip.classList.remove("is-on");
    if (activeAnchor) activeAnchor.removeAttribute("aria-describedby");
    activeAnchor = null;
  }

  function scheduleHide() {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hide, 80);
  }

  function anchorFrom(node) {
    if (!node || !node.closest) return null;
    return node.closest("[data-metric]");
  }

  function headerAnchor(node) {
    var anchor = anchorFrom(node);
    if (anchor) return anchor;
    if (!node || !node.closest) return null;
    var th = node.closest("th");
    return th ? th.querySelector("[data-metric]") : null;
  }

  function onPointerOver(ev) {
    var anchor = headerAnchor(ev.target);
    if (!anchor) return;
    show(anchor);
  }

  function onPointerOut(ev) {
    var anchor = headerAnchor(ev.target);
    if (!anchor) return;
    if (recentTouch()) return;
    var next = ev.relatedTarget;
    if (next && (anchor.contains(next) || (anchor.closest("th") && anchor.closest("th").contains(next)))) return;
    if (next && tip && tip.contains(next)) return;
    scheduleHide();
  }

  function onFocusIn(ev) {
    var anchor = anchorFrom(ev.target);
    if (anchor) show(anchor);
  }

  function onFocusOut(ev) {
    var anchor = anchorFrom(ev.target);
    if (!anchor) return;
    if (recentTouch()) return;
    scheduleHide();
  }

  function onClick(ev) {
    var info = ev.target.closest && ev.target.closest(".metric-info");
    if (info) {
      ev.preventDefault();
      ev.stopPropagation();
      show(info);
      return;
    }
    var tipLabel = ev.target.closest && ev.target.closest(".metric-tip");
    if (tipLabel && !tipLabel.closest("th[data-table], th[data-sort]")) {
      ev.preventDefault();
      show(tipLabel);
      return;
    }
    if (tip && !tip.hidden && !(ev.target.closest && ev.target.closest("#bb-tooltip, [data-metric]"))) {
      hide();
    }
  }

  function onKey(ev) {
    if (ev.key === "Escape") hide();
  }

  function onReposition() {
    if (activeAnchor && tip && !tip.hidden) place(activeAnchor);
  }

  function init() {
    ensureTip();
    document.addEventListener("touchstart", function () { lastTouchAt = Date.now(); }, true);
    document.addEventListener("mouseover", onPointerOver);
    document.addEventListener("mouseout", onPointerOut);
    document.addEventListener("focusin", onFocusIn);
    document.addEventListener("focusout", onFocusOut);
    document.addEventListener("click", onClick, true);
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", onReposition, true);
    window.addEventListener("resize", onReposition);
  }

  global.BB = {
    metrics: METRICS,
    resolve: resolve,
    label: label,
    head: head,
    show: show,
    hide: hide,
    init: init
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})(window);
