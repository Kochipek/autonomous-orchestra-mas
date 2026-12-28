# Sunum Notları ve Soru–Cevap Rehberi
**Proje:** Otonom Klasik Müzik Orkestrası (Çok Etmenli Sistem — MAS)  
**Ders:** Çok Etmenli Yapay Zekâ (Yüksek Lisans) — Proje Öneri Sunumu  
**Sunumu Hazırlayanlar:** İpek Koçhisarlı & Ece Savran  
**Sunum Dosyası:** `Otonom_Orkestra_MAS_Proje_Oneri_Sunumu_v2.pptx`  
**Hedef Süre:** **~4.5 – 5.0 dakika** (6 slayt — uçtan uca görsel mimari akış slaytı dahil)

---

## 1. Sunum Yapısı ve Konuşmacı Paylaşımı

### Konuşmacı Paylaşımı İçin Esnek Akış
Konuşmacı notlarında bilerek isim ayrımı yazılmamıştır; tüm metin *"biz / projemizde"* diliyle akıcıdır:
* **Tek kişi sunacaksa:** Slayt 1'den Slayt 6'ya kesintisiz okunabilir.
* **İki kişi bölüşecekse:** Doğal bölünme noktası **Slayt 1–4** (Kapak, Problem, JaCaMo/BDI, Uçtan Uca Mimari Akış) ve **Slayt 5–6** (AI Destekli Metodoloji, Değerlendirme & Geri Bildirim) şeklindedir.

### Süre Planı (6 Slayt)

| Slayt | Başlık | Hedef Süre |
| --- | --- | --- |
| **Slayt 1** | Kapak — Otonom Klasik Müzik Orkestrası | ~25 sn |
| **Slayt 2** | Problem ve Motivasyon *(+ 1 cümle 3 katmanlı mimari özeti)* | ~45 sn |
| **Slayt 3** | BDI Ajan Yapısı, CArtAgO Çevresi ve Moise+ | ~65 sn |
| **Slayt 4** | Bir Ölçü Nasıl Çalınır? (Uçtan Uca Basit Akış) | ~45 sn |
| **Slayt 5** | İnsan Denetimli AI Destekli Geliştirme Yaklaşımı | ~40 sn |
| **Slayt 6** | Değerlendirme Metrikleri ve Hocamızdan Geri Bildirim *(2 başlık)* | ~40 sn |
| **TOPLAM** | **6 Slayt** | **~4 dk 20 sn – 5 dk** |

---

## 2. Slayt Bazlı Tam Konuşmacı Notları (Birebir Sunum Metni)

*(Aşağıdaki metinlerin tamamı `.pptx` dosyasındaki ilgili slaytların Konuşmacı Notları alanına da birebir gömülüdür.)*

### Slayt 1 — Kapak (~25 sn)
> Merhaba hocam, merhaba arkadaşlar. İpek Koçhisarlı ve Ece Savran olarak Çok Etmenli Yapay Zekâ dersi için önerdiğimiz "Otonom Klasik Müzik Orkestrası" projesini sunacağız. Bu kısa sunumda seçtiğimiz problemi, JaCaMo tabanlı BDI yapımızı, LLM ve zamanlama yaklaşımımızı, geliştirme metodolojimizi ve sizden görüş almak istediğimiz noktaları paylaşacağız.

### Slayt 2 — Problem ve Motivasyon (~50 sn)
> Klasik oda orkestrası, çok etmenli sistemler için zorlu bir gerçek zamanlı koordinasyon problemidir. Pachelbel'in *Canon in D* eserinde bir şef ve dört enstrümandan oluşan beş etmenli bir orkestra öneriyoruz.
>
> Bu problemde iki temel gerilim var: LLM yorumları yüzlerce milisaniye sürerken insan kulağı 15–20 milisaniye üzeri ritim sapmasını anında fark eder; ayrıca canlı performans sırasında örneğin 1. Keman'ın teli koptuğunda orkestra durmamalı, sağlıklı ajanlar sessizliği algılayıp eksik partiyi armoniyi bozmadan otonom devralmalıdır.
>
> Bu zorluğu çözmek için projemizi **JaCaMo** (BDI ve organizasyon çekirdeği), **Python FastAPI** (LLM entegrasyonu, armoni kontrolü ve zamanlama) ve **Tarayıcı Web Audio API** (gerçek zamanlı ses ve sahne görselleştirmesi) olmak üzere **3 katmanlı bir mimari** olarak kurguluyoruz.

### Slayt 3 — BDI Ajan Yapısı, CArtAgO Çevresi ve Moise+ Organizasyonu (~80 sn)
> Sistemin çok etmenli çekirdeğini **JaCaMo JVM** üzerinde kurguluyoruz: Şef (`MaestroAgent`) ile dört müzisyenden oluşan beş **Jason BDI** ajanı, ortak çevreden inançlarını (**Belief**) günceller; partisyon ve norm hedeflerine (**Desire**) göre o ölçüdeki ifade ve kriz telafi stratejisi niyetini (**Intention**) seçer.
>
> Ajanlar doğrudan mesaj yağdırmak yerine üç **CArtAgO Artifact** üzerinden stigmerjik iletişim kurar: ortak saat için `MetronomeArtifact`, akor ve partisyon için `SheetMusicArtifact`, ses şiddeti ve tel kopmasındaki sıfır sessizliği için `AcousticSpaceArtifact`. **Moise+** katmanı ise rolleri, `crescendo` ve kriz telafisi zorunluluklarını ve yalnızca başkemancıya verilen `cadenza` süsleme iznini çalışma zamanında denetler.
>
> **Python** tarafı ise bu BDI ajanlarına yerel **Ollama** üzerinden LLM yorumu ve zamanlama desteği sağlar. LLM'i doğrudan ham nota ürettirmek yerine, her müzisyenin ses şiddeti, artikülasyon ve süsleme gibi sanatsal yorum parametrelerini bağlama göre belirlemesi için **kısıtlı doğaçlama** amacıyla kullanıyoruz; ardından `HarmonyGuardian` olası disonansları eliyor.
>
> LLM'in yüzlerce milisaniyelik düşünme süresinin müziği kesmemesi için de **Look-Ahead (ileri tamponlama)** stratejisi uyguluyoruz: tarayıcı *Ölçü N*'i çalarken beş ajan paralel olarak *Ölçü N+1*'i önceden hazırlayıp zaman damgalı paket olarak gönderiyor, böylece ritim hiç bozulmuyor.

### Slayt 4 — Bir Ölçü Nasıl Çalınır? (Uçtan Uca Basit Akış) (~45 sn)
> Bu slaytta bir ölçünün baştan sona nasıl çalındığını beş basit adımda gösterdik.
>
> 1. adımda ortak **CArtAgO** ortamı var: `Metronome` tempoyu ve `tick` sinyalini veriyor, `SheetMusic` akor ve partisyonu tutuyor, `AcousticSpace` ise salondaki ses seviyelerini ve arıza anındaki sıfır sessizliğini yansıtıyor.
>
> 2. adımda `tick` sinyali geldiğinde `Maestro` ile 4 enstrüman ajanı (`1. Keman`, `2. Keman`, `Piyano`, `Çello`) **Moise+** kurallarına uyarak paralel uyanıyor.
>
> 3. adımda dört müzisyen aynı anda yerel **Ollama LLM**'e danışıyor. LLM girdi olarak rol, akor, şef direktifi, diğerlerinin sesi ve kriz durumunu alıyor; çıktı olarak ham nota değil, **5 JSON** yorum parametresi (şiddet, stil, oktav, süsleme ve gerekçe) döndürüyor. Eğer LLM süre sınırını aşarsa alttaki **DeadlineGuard** devreye girip isteği kesiyor ve 0 ms'de güvenli temel notayı doğrudan 4. adıma gönderiyor.
>
> 4. adımda **HarmonyGuardian** olası disonansları en yakın akor sesine yuvarlıyor ve **Look-Ahead** `N+1` paketi hazırlanıyor. 5. adımda bu paket **WebSocket** ile tarayıcıya ulaşıp 28 offline MP3 ve 60 fps sahne üzerinde çalınıyor.
>
> En alttaki zaman çizelgesinde gördüğünüz gibi: hoparlör *Ölçü N*'i çalarken ajanlar *Ölçü N+1*'i yaklaşık yarım saniyede bitirip ~2.8 saniye önceden hazır ediyor; bu yüzden müzik hiç takılmıyor.

### Slayt 5 — İnsan Denetimli AI Destekli Geliştirme Yaklaşımı (~40 sn)
> Hocamızın yönergesi doğrultusunda geliştirme sürecimizi şeffaf biçimde paylaşmak istiyoruz. Kod üretimini hızlandırmak için yapay zekâ destekli kodlamadan (*vibe coding*) faydalanıyor, ancak mimari tasarım, MAS sınırları ve doğrulama sorumluluğunu tamamen kendimiz yürütüyoruz.
>
> İlk yapay zekâ taslaklarında ortaya çıkan bloklayıcı JaCaMo çağrıları, tüketilmeyen dekoratif kuyruk, enstrüman aralığı ve Moise+ şema uyumsuzluğu gibi eksikleri tek tek kod denetimi ve otomatik testlerle tespit edip revize ediyoruz. İsterseniz soru–cevap kısmında bu revizyonların somut örneklerini de paylaşabiliriz.

### Slayt 6 — Değerlendirme Metrikleri ve Hocamızdan Geri Bildirim (~40 sn)
> Sistemi 60–110 BPM aralığında paralel Ollama gecikmesi, `DeadlineGuard` oranı, kriz telafi süresi, `HarmonyGuardian` düzeltmeleri ve Moise+ norm uyumu metrikleriyle ölçeceğiz.
>
> İlerleyen adımlarımıza yön vermesi için sizden özellikle **iki konuda** geri bildirim almak isteriz:
> 1. Önerdiğimiz bu değerlendirme metrikleri ve yerel LLM kıyaslama düzeneği ders kapsamı için yeterli mi, eklememizi istediğiniz bir ölçüt var mı?
> 2. Moise+ organizasyonunda mevcut zorunluluk ve izinlere ek olarak çalışma zamanı **norm ihlali ve yaptırım (*sanction*)** mekanizması eklememizi önerir misiniz?
>
> Dinlediğiniz için teşekkür ederiz, sorularınızı ve önerilerinizi bekliyoruz.

---

## 3. Sunumda Gelebilecek Muhtemel Sorular ve Hazır Cevaplar (Soru–Cevap Bankası)

### S1. "Bu proje neden gerçekten BDI (JaCaMo) gerektiriyor? Düz `if-else` veya Python fonksiyonlarıyla da yapılmaz mıydı?"
* **Net Cevap:** Düz `if-else` ile yalnızca sabit senaryolar yazılabilir; ancak bu problemde her enstrümanın **kendi inanç tabanı** (salonda kimi duyduğu, kendi rolü, cadenza yetkisi), **rekabet eden hedefleri** (kendi partisini çalmak vs. bozulan arkadaşını telafi etmek vs. şefin `crescendo` zorunluluğuna uymak) ve **bağlama göre değişen plan seçimi** (`!select_bdi_comp_strategy`) vardır. Ayrıca ajanların hangi normlara tabi olduğu Moise+ organizasyon şemasıyla ajan kodundan ayrıştırılmıştır; yeni bir kural veya rol eklemek tüm ajan kodunu baştan yazmayı gerektirmez.

### S2. "Neden her şeyi saf JaCaMo (Java) veya saf Python yapmadınız da iki dilli hibrit mimari kurdunuz?"
* **Net Cevap:** İki somut teknik kısıt yüzünden:
  1. **Neden saf Python değil?** Dersimizin odağı olan gerçek **Jason BDI motoru**, **CArtAgO artifact çalışma alanı** ve **Moise+ organizasyonel altyapısı** standart ve doğrulanmış biçimde JaCaMo JVM üzerinde çalışır. Saf Python yalnızca JVM bulunmayan ortamlar için yedek (fallback) olarak tutulur.
  2. **Neden saf Java/JaCaMo değil?** JVM çöp toplayıcı (GC) duraklamaları ve JavaSound sürücü gecikmeleri milisaniye hassasiyetinde çok kanallı ses sentezi için elverişli değildir. Ayrıca yerel Ollama LLM REST entegrasyonu, müzik teorisi doğrulaması ve tarayıcıya WebSocket akışı Python `asyncio` + FastAPI ile çok daha temiz ve düşük gecikmeli yönetilir. Ses sentezi ise tarayıcının donanım DAC saatine (`AudioContext.currentTime`) kilitli **Web Audio API** üzerinde yapılır.

### S3. "LLM notaları üretmiyorsa LLM'in sistemdeki gerçek katkısı nedir?"
* **Net Cevap:** Klasik müzikte icracılar bestecinin yazdığı notaları baştan yazmaz, **yorumlar**. Bizim **Kısıtlı Doğaçlama** yaklaşımımızda `SheetMusicArtifact` bestecinin notasını (ritim ve akor iskeletini) garanti ederken, her müzisyenin LLM katmanı o anki akustik geri bildirime (ör. diğer kemanın veya piyanonun ses şiddetine), şefin ruh hâline, Moise+ zorunluluklarına ve kriz durumuna bakarak **ifade parametrelerini** (`velocity_adjustment`, `articulation`, `octave_shift`, `ornamentation` ve doğal dilde `reasoning`) üretir. Böylece LLM yaratıcılık/bağlamsal uyum sağlarken müzikal bütünlük bozulmaz.

### S4. "Yerel Ollama 1–2 saniye gecikirse veya 4 ajan aynı anda istek atınca yavaşlarsa müzik kesilmez mi?"
* **Net Cevap:** Kesilmez, üç katmanlı koruma vardır:
  1. **Look-Ahead Penceresi:** 72 BPM'de 1 ölçü `3333 ms` sürer. Ölçü `N` çalarken `N+1` paralel olarak hesaplanır (~3000 ms bütçe).
  2. **Gerçek Paralellik:** JaCaMo tarafında `suspendIntention()` kullanan kilitsiz `consult_llm.java` ve Python'da paylaşımlı `httpx.AsyncClient` sayesinde 4 ajan seri (4×süre) değil paralel (1×süre) çalışır.
  3. **`DeadlineGuard` (240 ms güvenlik payı):** Herhangi bir ajanın LLM yanıtı son teslim sınırına yetişemezse istek kesilir ve ikinci bir LLM çağrısı yapılmadan `< 1 ms` içinde güvenli temel/telafi notaları (`build_safe_fallback_measure`) gönderilir. Ses akışı asla durmaz.

### S5. "Ajanlar birbirleriyle doğrudan mesajlaşmıyor mu? Neden CArtAgO kullandınız?"
* **Net Cevap:** Gerçek bir konser salonunda 1. Keman'ın teli koptuğunda diğer 4 müzisyene tek tek *"telim koptu"* diye mesaj atmaz; salondaki ses kesildiği için herkes bunu ortamdan duyar. Biz de ajanlar arası $N^2$ mesaj karmaşasını önlemek için **stigmerjik (ortam üzerinden dolaylı) etkileşim** tasarladık. Arızalanan ajan `AcousticSpaceArtifact`'ta `velocity = 0` bırakır; `MaestroAgent` ve diğer müzisyenler bu çevre durumunu gözlemleyerek tepki verir. Onarılan ajan da `ready_agents` sinyaliyle temiz devir yapar.

### S6. "Moise+ organizasyonu sadece XML dosyası olarak mı duruyor, yoksa çalışma zamanında gerçekten aktif mi?"
* **Net Cevap:** Çalışma zamanında aktif ve Python tarafıyla 1-to-1 hizalıdır. `orchestra-os.xml` içinde 5 rol (`conductor`, `concertmaster`, `canon_leader`, `section_leader`, `instrumentalist`), 3 grup, zorunlu görevler (`m_sync`, `m_dynamics`, `m_crisis`) ve ayrı cadenza izni (`m_cadenza`) tanımlıdır. Jason ajanları çalışma zamanında kendi organizasyonel inançlarını (`play(Ag, concertmaster, _)`) sorgular; örneğin yalnızca `concertmaster` rolündeki 1. Keman süsleme yetkisi alabilir. Çalışma zamanında yaptırım (*sanction*) mekanizmasını ekleyip eklememeyi ise bugün hocamızın geri bildirimine göre netleştirmek istiyoruz.

### S7. "Birden fazla enstrüman aynı anda bozulursa (2, 3 veya 4 arıza) ne olur?"
* **Net Cevap:**
  * **1 veya 2 arıza:** Öncelik tabanlı telafi matrisi 4 enstrümandan tekli (4/4) ve ikili (6/6) **tüm 10 kombinasyonu eksiksiz** kapsar; Maestro tempoyu 1 arızada `-%4`, 2 arızada `-%7` düşürür ve sağlıklı ajanlar eksik sesleri devralır.
  * **3 veya 4 arıza (`sağlıklı < 2`):** Gerçek bir oda orkestrasında tek bir enstrümanla 4 partiyi birden çalmak müzikal olarak anlamsızdır. Bu yüzden **Ensemble Minimum Quorum = 2** kuralı devreye girer: `MaestroAgent` `HOLD/STANDBY` moduna geçer, boş ölçüler akıtılmaz; en az 2 enstrüman onarılınca sunucu ve tarayıcı saatleri yeniden hizalanarak parça kaldığı ölçüden devam eder.

### S8. "Kriz anında bir sonraki ölçüyü beklemek çok uzun sürmüyor mu? 6–9 saniye gecikme olmaz mı?"
* **Net Cevap:** Standart Look-Ahead'de Ölçü `N+1` önceden tamponlandığı için telafi `N+2`'ye (6–9 sn) kalıyordu. Bunu çözmek için Look-Ahead penceresini küçültmek yerine (ki o 4 paralel Ollama'da LLM bütçesini boğardı) **Olay Güdümlü Önleyici Yeniden Tamponlama (Pre-emptive Re-Buffer)** tasarladık:
  * Arıza tıklandığı **0 ms** anında ilgili enstrümanın sesi anında susturulur.
  * `Ölçü N+1`'in başlamasına `>= 750 ms` varsa önceden tamponlanmış `N+1` geçersiz kılınıp telafili olarak yeniden hesaplanır ve tarayıcıda **yalnızca** gelecek `N+1` notaları atomik olarak değiştirilir (çalmakta olan `Ölçü N` kesilmez). Böylece telafi **~1–2.5 saniye** içinde hemen sıradaki ölçü başında devreye girer.

### S9. "Vibe coding / yapay zekâ kullanırken AI tam olarak nerelerde eksik kaldı, siz neyi revize ettiniz?"
* *(Bu soru gelirse kendinden emin, somut 4–5 gerçek örnekle cevap verin — hocaların en çok takdir ettiği kısım budur!)*
  1. **Dekoratif / yanıltıcı kod tespiti:** AI ilk taslakta raporda yazsın diye tüketilmeyen bir `heapq` öncelik kuyruğu ve gerçekte hiç çağrılmayan sahte bir `HAS_MUSIC21` bayrağı koymuştu. Kod incelemesiyle bunları yakalayıp kaldırdık; dürüst **Measure-Batched MIDI** akışı ve saf Python **`FastTheory ChordSnap`** mimarisine geçtik.
  2. **JaCaMo eşzamanlılık ve protokol hatası:** AI'ın ilk yazdığı Java köprüsünde müzisyenlerin HTTP gönderimi CArtAgO artifact kilidi içindeydi (4 ajan seri bekliyordu) ve Java 21 `HttpClient` HTTP/2 yükseltmesi Uvicorn'da `422` hatası veriyordu. Bunu `HTTP/1.1` zorunluluğu ve Jason `suspendIntention()` kullanan kilitsiz `submit_decision.java` ile gerçek paralele çevirdik.
  3. **Müzik teorisi ve fiziksel enstrüman sınırları:** Piyano Çello'yu telafi ederken `max(33, midi - 12)` satırı `D2` notasını `A1`'e kırpıp akor kök sesini bozuyordu; 2. Keman Çello'yu telafi ederken kemanın fiziksel alt sınırı olan `G3`'ün altına iniyordu; onarım sonrası 1 ölçülük çift melodi çakışması oluyordu. Bunları oktav katlama (`fold_to_instrument_range`) ve stigmerjik `ready_agents` devir mekanizmasıyla düzelttik.
  4. **Moise+ XML ↔ kod ve dinamik öncelik uyumsuzluğu:** `orchestra-os.xml`'deki roller/kardinaliteler ile Python tarafı tam örtüşmüyordu (`CanonLeader` eksikti, `m_sync` kardinalitesi yanlıştı) ve `maestro.asl`'deki `forte_plateau` kuralı 13–14. ölçüdeki otomatik `dramatic` zirvesini gölgeliyordu. Bunları birebir hizalayıp 20 otomatik `pytest` testiyle güvenceye aldık.

### S10. "Neden `music21` gibi hazır bir müzik teorisi kütüphanesi yerine kendi `HarmonyGuardian`'ınızı yazdınız?"
* **Net Cevap:** `music21` statik skor analizi için harikadır ama ağır nesne oluşturma maliyeti nedeniyle canlı, her ölçüde onlarca nota doğrulanan gerçek zamanlı akışta gereksiz gecikme ve ağır bağımlılık getirir. Bizim *Canon in D* (D Majör, üçlü akorlar) için ihtiyacımız olan m2 disonans, gam dışı ve güçlü vuruş süslemesi doğrulaması saf Python mod-12 aritmetiğiyle **`< 0.2 ms`** içinde deterministik olarak yapılabilmektedir.

### S11. "Sunucu saati ile tarayıcının ses kartı saati zamanla kayarsa ne oluyor?"
* **Net Cevap:** Sunucu CPU kristali (`time.monotonic()`) ile tarayıcının ses kartı DAC kristali (`AudioContext.currentTime`) uzun sürede milisaniye düzeyinde ayrışabilir. Tarayıcı her 2 saniyede `clock_ping / clock_pong` ile sapmayı ölçer; `RTT < 150 ms` ölçümleri EWMA filtresinden geçirilerek sapma `40 ms`'yi aştığında ölçü sınırında en fazla `±15 ms` yumuşak hizalama uygulanır. Bilgisayar uykusu gibi `> 2000 ms` sıçramalarda ise oturum güvenle duraklatılıp yeniden hizalanır.

### S12. "Neden yerel Ollama seçtiniz? Bulut LLM (GPT / Gemini) kullansanız ne değişirdi?"
* **Net Cevap:** Bulut API'ler değişken ağ gecikmesi, hız limiti (rate limit) ve maliyet nedeniyle 4 paralel ajanın her 3 saniyede bir sorgu attığı gerçek zamanlı müzik deneylerinde kararsızlık yaratır. Yerel Ollama (`qwen2.5:3b` / `llama3.2:3b`) sıfır maliyetli, tekrarlanabilir, çevrimdışı çalışabilen ve akademik deneylerde gecikmesi kontrollü biçimde ölçülebilen bir altyapı sunar.

### S13. "Ses kalitesini nasıl sağlıyorsunuz? İnternet olmadan çalışıyor mu?"
* **Net Cevap:** Başlangıçta yalnızca sentetik osilatörler vardı; ses doğallığını artırmak için 28 adet MIT lisanslı **FluidR3_GM** akustik enstrüman örneğini (`~684 KB` toplam) doğrudan projeye gömdük. Harici CDN veya internet bağlantısı gerektirmez; tarayıcıda `< 150 ms`'de yüklenir. Olası bir decode hatası için osilatörler arka planda sessiz yedek olarak durur.

### S14. "Sadece *Canon in D* üzerinde mi çalışıyor? Başka eserlere genellenebilir mi?"
* **Net Cevap:** Mimari (BDI ajanları, CArtAgO, Moise+, Look-Ahead, `HarmonyGuardian`) eserden bağımsızdır; şu an partisyon verisi *Canon in D* (4/4, D Majör) için tanımlıdır. `SheetMusicArtifact` üzerinden MusicXML veya MIDI dosyası okuyacak şekilde genişletilebilir — bu noktada tek eserde derin deneysel analiz mi yoksa çoklu eser desteği mi öncelikli olmalı konusunda hocamızın yönlendirmesini almak istiyoruz.
