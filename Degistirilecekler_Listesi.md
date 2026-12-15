# Otonom Klasik Müzik Orkestrası (MAS) — Değiştirilecekler, Hatalar ve İyileştirmeler Listesi

> **Amaç:** Bu belge, `autonomous-orchestra-mas` (`v1.3.0`) kod tabanı ve teknik rapor üzerinde yapılan inceleme sonucunda tespit edilen tüm çalışma zamanı hatalarını, mimari eksiklikleri, rapor–kod tutarsızlıklarını, uygulanan kararları ve **değişiklikler sonrası hâlâ mevcut veya yeni ortaya çıkan eksiklikleri** kayıt altına alır.  
> **Durum:** **Grup A (26 madde) + Grup B (10 madde / 9 karar) = 36/39 madde implemente edildi ve doğrulandı** (`pytest 18/18`, `javac 21` 6/6 Java dosyası, canlı JaCaMo 1.3.1 JVM açılış testi, `node --check`). Aşağıda alınan kararlar ve kalan/yeni ortaya çıkan eksiklikler listelenmiştir.

### Uygulama ve Karar Takip Özeti
* **Grup A — Tamamlandı (26 Madde):** `JCM-01`, `JCM-02`, `JCM-03`, `JCM-04`, `JCM-05`, `JCM-08`, `JCM-09`, `ORG-02`, `ORG-05`, `MUS-01`, `MUS-02`, `MUS-03`, `MUS-04`, `MUS-05`, `MUS-06`, `MUS-07`, `LLM-01`, `LLM-02`, `LLM-04`, `LLM-05`, `SYNC-03`, `SYNC-04`, `SYNC-05`, `SYNC-07`, `QUAL-01`, `QUAL-02`
* **Grup B — Karar Verildi & Tamamlandı (10 Madde / 9 Karar):**
  * **1-A (`JCM-06 + JCM-07`):** `SheetMusicArtifact.java` CArtAgO'ya eklendi; her müzisyenin kendi `.asl` dosyasında BDI telafi stratejisi (`comp_strategy`) tanımlandı.
  * **2-A (`ORG-01`):** `orchestra-os.xml` ve `moise_org.py` norm/mission/rol yapısı 1-to-1 hizalandı (`canon_leader`, ayrı `m_cadenza` permission mission'ı); Jason ajanları Cadenza iznini canlı `play(Ag, concertmaster, _)` inancıyla sorguluyor.
  * **3-B (`ORG-03`):** 2 ölçülük vuruş-bazlı kademeli crescendo/diminuendo rampası + ulaşılan dinamik platoda (`+16` forte / `-14` piano) `Normal` veya karşıt direktife kadar kalma.
  * **4-A (`ORG-04`):** `Dramatic` kalıcı ruh hâli modu + UI segmented butonlarının backend `conductor_mood` ile otomatik senkronizasyonu.
  * **5-B (`MUS-08`):** 28 adet MIT lisanslı FluidR3_GM akustik piyano/keman/çello MP3 örneği (`684.4 KB`) `prototype/frontend/samples/` içine offline gömüldü + canlı `Acoustic Samples (Offline)` / `Web Audio Oscillators` geçiş seçicisi eklendi.
  * **6-A (`LLM-03`):** Sahte `HAS_MUSIC21` kontrolü kaldırıldı; `HarmonyGuardian` dürüstçe `FastTheory ChordSnap` olarak raporlanıyor.
  * **7-B (`SYNC-01`):** Dekoratif `heapq` `priority_queue` kaldırıldı; mimari dürüstçe **Measure-Batched Timestamped MIDI Stream** olarak sadeleştirildi.
  * **8-A (`SYNC-02`):** İstemci tarafında EWMA filtreli ölçü-sınırı `audioStartTime` mikro-hizalaması (`±15 ms`/ölçü, `40 ms` deadband, çoklu izleyici uyumlu).
  * **9-A (`SYNC-06`):** Ensemble Minimum Quorum = **2 sağlıklı enstrüman**; 3+ arızada `MaestroAgent` `HOLD/STANDBY` ile ölçü sayacını dondurur, 2+ enstrüman onarılınca saat çıpasını hizalayarak kaldığı ölçüden devam eder.
* **Henüz Bekleyen / Değişiklikler Sonrası Ortaya Çıkan Eksiklikler:** Bkz. aşağıdaki **Bölüm 7 (`[DOC-01..03]` + `[NEW-01..09]`)**.

---

## Özet Durum Tablosu

| Kategori | Madde Sayısı | Kritik / Yüksek |
| --- | :---: | :---: |
| 1. JaCaMo 1.3.1 JVM Köprüsü, Platform ve BDI Mimarisi | 9 | 7 |
| 2. Moise+ Organizasyon, Normlar ve Direktifler | 5 | 4 |
| 3. Müzikal Doğruluk, Telafi Matrisi ve Ses Motoru | 8 | 4 |
| 4. LLM Entegrasyonu (`LLMInterpreter`) ve `HarmonyGuardian` | 5 | 3 |
| 5. Canlı Senkronizasyon, Kuyruk, Oturum ve Edge Case'ler | 7 | 5 |
| 6. Dokümantasyon, Diyagram ve Güvenlik / Test Kalitesi | 5 | 2 |
| **TOPLAM** | **39** | **25** |

---

## 1. JaCaMo 1.3.1 JVM Köprüsü, Platform ve BDI Mimarisi

### [JCM-01] `maestro_decision` → `set_measure_context` Yarış Durumu (Race Condition)
* **Öncelik:** Kritik
* **İlgili Dosyalar:** `jacamo/src/env/orchestra/env/AcousticSpaceArtifact.java:166-174`, `prototype/backend/main.py:76-80`, `prototype/backend/sync_scheduler.py:305-312, 610-622`
* **Mevcut Durum:** Java tarafı `/api/jacamo/maestro_decision` gönderip HTTP 200 alır almaz `maestro_ready` observable property'sini güncelleyip 4 Jason müzisyen ajanını uyandırır. Ancak `main.py` yalnızca future'ı resolve edip hemen yanıt döner; `sync_scheduler.py` içindeki `set_measure_context(seq, ...)` bir sonraki `asyncio` event-loop turunda çalışır. Hızlı yanıt veren (özellikle arızalı olup LLM beklemeyen) bir müzisyen ajanı `context` henüz yazılmadan `/api/jacamo/musician_decision` gönderirse `get_measure_context(seq)` `None` döner ve karar sessizce çöpe atılır.
* **Gerekçe:** Arıza anlarında veya düşük gecikmeli koşularda ajan kararlarının kaybolmasına ve `wait_musicians` zaman aşımına (sahte fallback) yol açar.
* **Önerilen Çözüm:** `process_jacamo_musician_decision` içinde `context` hazır olana kadar per-`seq` bir `asyncio.Event` (kısa timeout ile) beklenmeli veya `maestro_decision` endpoint'i `set_measure_context` tamamlanmadan HTTP 200 dönmemelidir.

### [JCM-02] FastAPI Yeniden Başlatıldığında JaCaMo `lastSeq` Kilitlenmesi
* **Öncelik:** Kritik
* **İlgili Dosyalar:** `jacamo/src/env/orchestra/env/MetronomeArtifact.java:17, 85`, `prototype/backend/jacamo_bridge.py:20, 85-97`
* **Mevcut Durum:** FastAPI yeniden başlatıldığında Python `self._seq` sıfırlanır (`0`), ancak JVM açık kaldığı için `MetronomeArtifact.lastSeq` önceki oturumdan yüksek bir sayıda kalır. `seq > lastSeq` koşulu artık hiç sağlanmaz. Heartbeat gitmeye devam ettiği için arayüzde *"JaCaMo 1.3.1 JVM"* yeşil görünür ama her ölçü 1.5 sn timeout yiyip Python fallback'e düşer.
* **Gerekçe:** Geliştirme ve canlı demo sırasında sunucu `--reload` ile yeniden başladığında sistem sessizce bozulur ve kullanıcı bunu fark etmez.
* **Önerilen Çözüm:** `JaCaMoBridge` başlangıçta benzersiz bir `boot_id` (UUID) üretmeli ve `/api/jacamo/wait_tick` yanıtına eklemeli; `MetronomeArtifact.java` `boot_id` değiştiğini gördüğünde `lastSeq = 0` yaparak kendini sıfırlamalıdır.

### [JCM-03] `maestro.asl` 1. Ölçüde `reset_hall_levels` → `?acoustic_levels` Percept Yarışı
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `jacamo/src/agt/maestro.asl:20-28, 30-32`, `jacamo/src/env/orchestra/env/AcousticSpaceArtifact.java:39-46`
* **Mevcut Durum:** 1. ölçüde `reset_hall_levels` çağrıldıktan hemen bir sonraki satırda `?acoustic_levels(_, V1, V2, P, C)` okunur. CArtAgO observable property değişiminin Jason inanç tabanına (BB) yansıması asenkron olduğu için önceki oturumun arızalı (`0`) değerleri okunabilir.
* **Gerekçe:** Yeni başlatılan bir konserde 1. ölçüde hayalet kriz tetiklenebilir.
* **Önerilen Çözüm:** `reset_hall_levels` çıkış parametreleriyle güncel seviyeleri doğrudan döndürmeli veya 1. ölçüde `compute_compensation_plan` kesinlikle temiz başlangıç seviyeleriyle (76, 68, 66, 74) çalışmalıdır.

### [JCM-04] JaCaMo Fallback'inde Deadline Kaçmışken İkinci Kez LLM Çağrılması
* **Öncelik:** Kritik
* **İlgili Dosyalar:** `prototype/backend/sync_scheduler.py:662-694`, `prototype/backend/agents.py:388-406`
* **Mevcut Durum:** `wait_musicians`, `remaining_deadline_ms + 80 ms` bekler; bir Jason ajanı kaçırırsa fallback olarak `musician.compute_measure(..., deadline_ms=160.0)` çağrılır. Bu metot ise gidip tekrar `self.llm.interpret()` çağırır ve `remaining_budget_sec = max(0.15, ...)` nedeniyle 150 ms daha bekler.
* **Gerekçe:** Zaten son teslim tarihi (deadline) aşılmışken ikinci bir LLM çağrısı yapmak Look-Ahead güvenlik payını tamamen tüketip seste kesintiye yol açar.
* **Önerilen Çözüm:** `MusicianAgent` içine LLM çağırmadan <1 ms'de güvenli temel partisyon üreten `build_safe_fallback_measure(...)` metodu eklenmeli ve deadline kaçıran Jason ajanları için doğrudan bu çağrılmalıdır.

### [JCM-05] İşletim Sistemi Bağımsız (Windows/macOS/Linux) JaCaMo Başlatıcı ve Zorunlu JVM Modu
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `jacamo/run_jacamo.sh`, `prototype/backend/sync_scheduler.py:83-85`
* **Mevcut Durum:** `run_jacamo.sh` yalnızca Unix/Bash uyumludur (`:` classpath ayracı, `curl`, `unzip`). Windows'ta doğrudan çalışmaz. Ayrıca FastAPI, işletim sistemi ne olursa olsun JaCaMo'nun kurulu olup olmadığını kontrol etmez; JVM ayrı başlatılmadıysa sessizce Python MAS modunda çalışır.
* **Gerekçe:** Projenin temel akademik hedefi **JaCaMo tabanlı MAS + LLM** sistemidir; Windows dahil tüm işletim sistemlerinde JaCaMo kuruluysa sistem doğrudan JaCaMo JVM ile demo yapabilmeli ve akademik deneylerde sessiz fallback'e düşmemelidir.
* **Önerilen Çözüm:** (1) Windows için `jacamo/run_jacamo.ps1` veya işletim sisteminden bağımsız tek bir `run_orchestra.py` başlatıcısı yazılmalı (`os.pathsep` ile Windows `;` / Unix `:`, Java kontrolü, JaCaMo 1.3.1 otomatik indirimi, JVM + FastAPI birlikte başlatma), (2) `--require-jacamo` (katı mod) seçeneği eklenerek akademik testlerde sessizce Python MAS'a düşülmesi engellenmelidir.

### [JCM-06] `SheetMusicArtifact`'ın Java/CArtAgO Tarafında Eksik Olması
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `jacamo/orchestra.jcm:29-32`, `prototype/backend/artifacts.py:61-80`, `prototype/backend/score_canon_d.py`
* **Mevcut Durum:** Raporda 3 CArtAgO Artifact (`MetronomeArtifact`, `SheetMusicArtifact`, `AcousticSpaceArtifact`) anlatılmasına rağmen, gerçek JaCaMo JVM çalışma alanında (`concert_hall`) yalnızca 2 artifact vardır; `SheetMusicArtifact` Java'da hiç yoktur. Partisyon ve telafi notaları tamamen Python'da okunur.
* **Gerekçe:** "Partisyon dışsal bir CArtAgO nesnesidir ve kriz anında diğer ajanlar bu nesneden arkadaşının partisyonunu okur" akademik iddiasının gerçek JaCaMo JVM tarafında da karşılığı olmalıdır.
* **Önerilen Çözüm:** `jacamo/src/env/orchestra/env/SheetMusicArtifact.java` oluşturulmalı (Canon in D akor/ölçü/cadenza ve partisyon sorgulama operasyonlarıyla) ve `orchestra.jcm` workspace'ine eklenmelidir.

### [JCM-07] Telafi ve Müzikal Strateji Kararlarının Müzisyen `.asl` Ajanlarına Taşınması
* **Öncelik:** Orta-Yüksek (Akademik/Yayın için Yüksek)
* **İlgili Dosyalar:** `jacamo/src/agt/musician_common.asl`, `violin1.asl`, `violin2.asl`, `piano.asl`, `cello.asl`, `prototype/backend/sync_scheduler.py:378`
* **Mevcut Durum:** 4 Jason müzisyen ajanı aynı `musician_common.asl` dosyasını paylaşır; telafi notalarının nasıl kurulacağına (`PIANO_SIMPLIFIED_LEFT_4BAR` vs çift-ses vs oktav bas) ajanların BDI planları değil Python'daki `musician._build_compensation_notes()` karar verir.
* **Gerekçe:** BDI ajanlarının gerçek otonomisini ve rol-özgü plan kütüphanelerini göstermek için her enstrümanın kendi `.asl` dosyasında kendi telafi/yorum planı bulunmalıdır (örn. `piano.asl` krizde `simplify_left_hand` + `take_over_melody` planını seçer).
* **Önerilen Çözüm:** `SheetMusicArtifact.java` ile birlikte rol-özgü BDI telafi planları ilgili `.asl` dosyalarına dağıtılmalı; Python tarafı yalnızca düşük seviyeli MIDI zaman damgalama, `HarmonyGuardian` ve ses yayını yapmalıdır.

### [JCM-08] `consult_llm.java` ve `AcousticSpaceArtifact.java` Bloklayıcı HTTP Çağrıları
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `jacamo/src/env/orchestra/consult_llm.java:68`, `jacamo/src/env/orchestra/env/AcousticSpaceArtifact.java:166, 216`
* **Mevcut Durum:** `consult_llm.java` senkron `HttpClient.send()` kullanır (Jason ajan thread'ini bloklar; `suspendIntention()` yok). `AcousticSpaceArtifact.submit_musician_decision` ise CArtAgO `@OPERATION` içinde senkron HTTP POST yapar; CArtAgO artifact operasyonları monitör kilitli (tek iş parçacıklı) olduğu için 4 müzisyenin gönderimleri birbirini sırayla bekler.
* **Gerekçe:** Gerçek Ollama yüksek gecikmesinde Jason reasoning thread pool'unun veya CArtAgO artifact monitörünün tıkanmasına neden olur.
* **Önerilen Çözüm:** `consult_llm.java` içinde `suspendIntention()` + `HttpClient.sendAsync()` kullanılmalı; karar gönderimi CArtAgO artifact kilidini tutmadan asenkron yürütülmelidir.

### [JCM-09] `BridgeHttp.parseFlatJson()` Özel JSON Ayrıştırıcısının Kırılganlığı
* **Öncelik:** Orta
* **İlgili Dosyalar:** `jacamo/src/env/orchestra/env/BridgeHttp.java:70-128`
* **Mevcut Durum:** Elle yazılmış düz JSON parser nested objeleri, dizileri ve `\uXXXX` unicode kaçış karakterlerini (ör. Türkçe karakterler veya `→` oku) doğru çözemez.
* **Gerekçe:** Ollama veya gelecekteki zengin JSON mesajları geldiğinde Java tarafında sessiz veri bozulmasına yol açar.
* **Önerilen Çözüm:** `\uXXXX` çözümü ve temel nested/dizi desteği eklenmeli veya JaCaMo classpath'inde hâlihazırda bulunan standart bir JSON kütüphanesi (örn. Gson / Jackson / org.json) kullanılmalıdır.

---

## 2. Moise+ Organizasyon, Normlar ve Direktifler

### [ORG-01] `orchestra-os.xml` ile `moise_org.py` Arasındaki İşlev ve Norm Uyuşmazlığı
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `jacamo/src/org/orchestra-os.xml:64-90`, `prototype/backend/moise_org.py:121-194`, `jacamo/src/agt/maestro.asl:14-17`, `musician_common.asl:45-54`
* **Mevcut Durum:**
  1. `orchestra-os.xml` norm ID'leri (`n_conduct`, `n_lead_melody`, `n_harmony_backup`, `n_bass_duty`, `n_cadenza_perm`) ile `moise_org.py` norm ID'leri (`n_sync_all`, `n_crescendo_obey`, `n_diminuendo_obey`, `n_crisis_recover`, `n_cadenza_perm`) birbirini tutmuyor.
  2. `orchestra-os.xml`'de `n_lead_melody` (`obligation`) ve `n_cadenza_perm` (`permission`) aynı `m_lead_melody` mission'ına bağlı (Moise+ semantiğinde çelişkili).
  3. `violin2`, `section_leader` rolü yüzünden `m_harmony_and_backup` (`provide_bass`) mission'ını alıyor, ama kanonik melodi çalıyor.
  4. JaCaMo ajanları başlangıçta tüm Moise+ hedeflerini bir kez `.print` basıp `goalAchieved` diyerek bitiriyor; konser süresince Moise+ çalışma zamanı (SchemeBoard/NormativeBoard) aktif norm denetimi yapmıyor; Cadenza izni bile düz string eşleştirmesiyle kontrol ediliyor.
* **Gerekçe:** Akademik yayında Moise+ organizasyonunun gerçekten çalıştığı ve normları denetlediği kanıtlanabilmelidir.
* **Önerilen Çözüm:** `orchestra-os.xml` ve `moise_org.py` norm/mission isimleri birebir hizalanmalı, `cadenza_ornament` ayrı bir `m_cadenza` mission'ına alınıp yalnız `permission` olarak tanımlanmalı, `violin2` için kanon rolü/mission'ı ayrılmalı ve Jason ajanları Cadenza/kriz sırasında gerçek Moise+ `permission(...)`/`obligation(...)` inançlarını sorgulamalıdır.

### [ORG-02] `crescendo` / `diminuendo` Süre Hatası (3 Ölçü vs 2 Ölçü) ve Mod Tutarsızlığı
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/backend/moise_org.py:94-103, 114-119`, `prototype/backend/sync_scheduler.py:201-206, 601-602`
* **Mevcut Durum:** `trigger_crescendo(next_m)` `crescendo_until_measure = next_m + 2` yapıyor ve `measure <= crescendo_until_measure` koşuluyla 3 ölçü (`M, M+1, M+2`) aktif kalıyor. Arayüz *"2 ölçü (`M–M+1`)"* yazıyor, JaCaMo mirror'ı ise `upcoming_m + 1` (2 ölçü) kullanıyor.
* **Gerekçe:** Rapor, UI mesajı, Python modu ve JaCaMo modu birbiriyle çelişiyor.
* **Önerilen Çözüm:** Tek bir sabit (`DYNAMIC_OBLIGATION_MEASURES = 2`) tanımlanıp bitiş ölçüsü her iki modda da `start_measure + DYNAMIC_OBLIGATION_MEASURES - 1` (`+1`) olarak hesaplanmalıdır.

### [ORG-03] `crescendo` / `diminuendo` Bitişinde Ani Şiddet Düşüşü ve Düz Blok Artış
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/backend/moise_org.py:114-119`, `prototype/backend/agents.py:433-437, 486`
* **Mevcut Durum:** 2 ölçü boyunca tüm notalara sabit `+16` ekleniyor (gerçek kademeli artış değil, ani yükseliş / *subito forte*), süre dolunca bir sonraki ölçüde aniden `0`'a düşüyor.
* **Gerekçe:** Gerçekçi crescendo/diminuendo kademeli rampa gerektirir ve bitişte kulağı tırmalayan ani ses düşüşü kullanıcı deneyimini bozar.
* **Önerilen Çözüm:** 2 ölçü boyunca vuruş/ölçü bazlı kademeli rampa (`0 → +8 → +16`) uygulanmalı; bitişte de ya 1–2 ölçülük yumuşak dönüş rampası (`+16 → +8 → 0`) ya da yeni dinamik platoda kalma seçeneği getirilmelidir.

### [ORG-04] `dramatic` Direktifinin Sadece 1 Ölçü Sürmesi ve UI Butonunun Aktif Kalması
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/backend/moise_org.py:104-105`, `prototype/backend/agents.py:149-154`, `prototype/frontend/app.js:1083-1095`
* **Mevcut Durum:** Kullanıcı `Dramatic` butonuna bastığında efekt yalnızca 1 ölçü uygulanıp sıfırlanıyor, ancak arayüzdeki `Dramatic` butonu kullanıcı başka butona basana kadar görsel olarak `active` kalıyor.
* **Gerekçe:** Müzikal olarak dramatik ifade tek bir 3 saniyelik ölçüde bitmez (en az 4 ölçülük armonik cümle sürer veya `Normal`'e basılana kadar aktif kalır); ayrıca UI ile backend durumu uyumsuz görünür.
* **Önerilen Çözüm:** `Dramatic` ya 4 ölçülük armonik cümle boyunca (veya `Normal` seçilene kadar) aktif kalacak şekilde yeniden tasarlanmalı ve backend'den gelen aktif `conductor_mood` bilgisine göre arayüzdeki buton `active` durumu otomatik senkronize edilmelidir.

### [ORG-05] Saf Stigmergy İhlali (Merkezi `faulted_agents` / `FaultedCsv` Bağımlılığı)
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/backend/moise_org.py:75`, `prototype/backend/agents.py:118, 321`, `jacamo/src/env/orchestra/env/AcousticSpaceArtifact.java:72-81`
* **Mevcut Durum:** Arıza telafisi yalnızca `AcousticSpaceArtifact`'taki `velocity = 0` gözlemine değil, aynı zamanda merkezi `faulted_agents` / `FaultedCsv` listesine doğrudan bakarak çalışıyor.
* **Gerekçe:** Raporun "ajanlar yalnızca paylaşılan akustik ortamdan birbirini duyar" (dolaylı koordinasyon) prensibiyle kısmen çelişiyor.
* **Önerilen Çözüm:** Arıza enjeksiyonu yalnızca ilgili ajanın kendi içsel arıza inancını (`self_faulted`) tetiklemeli; diğer ajanlar ve Maestro yalnızca `AcousticSpaceArtifact` üzerindeki akustik seviye ve geri dönüş sinyali üzerinden karar vermelidir.

---

## 3. Müzikal Doğruluk, Telafi Matrisi ve Ses Motoru

### [MUS-01] `PianoAgent`'ın `audio_engine.js`'de `articulation` Parametresini Hiç Almaması
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/frontend/audio_engine.js:170-171, 195-231`
* **Mevcut Durum:** `_synthPiano()` fonksiyonuna `ev.articulation` parametresi geçilmiyor; piyano sesindeki tek tını değişimi `ev.compensated` boolean bayrağından geliyor. `cantabile_expressive`, `soft_arpeggio`, `rich_arpeggio`, `baroque_arpeggio` gibi kararlar piyano sentezinde fark yaratmıyor.
* **Gerekçe:** Piyano ajanının LLM/BDI tarafından seçtiği artikülasyon kararlarının gerçekten duyulabilir akustik karşılığı olmalıdır.
* **Önerilen Çözüm:** `ev.articulation` parametresi `_synthPiano`'ya aktarılmalı; `cantabile`/`rich` için daha uzun pedal/release ve parlak 2. harmonik, `soft`/`dolce` için daha yumuşak atak ve düşük lowpass kesim frekansı, `staccato`/`marcato` için keskin atak ve kısa damper sönümü uygulanmalıdır.

### [MUS-02] `Piano → Cello` Telafisinde Kök-Ses Bozulması (`D2 → A1`)
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/backend/agents.py:263-265`
* **Mevcut Durum:** `midi=max(33, n.midi - 12)` satırı, Çello'nun `D2 (38)` notasını `26` yerine `33 (A1)`'e kırpar. D Majör akorunun kök bası olan **D** notası yanlışlıkla **A** notasına dönüşür.
* **Gerekçe:** Akorun kök basını başka bir notaya değiştirmek armonik temel hatasıdır.
* **Önerilen Çözüm:** Kırpma (`max`) yerine oktav koruyan kontrol kullanılmalıdır: `low_midi = n.midi - 12 if (n.midi - 12) >= 33 else n.midi` (veya piyanonun gerçek `A0=21` sınırına kadar inilip `D1=26` korunabilir; nota sınıfı asla değişmemelidir).

### [MUS-03] `Violin2 → Cello` Telafisinde Fiziksel Keman Sınırının (`G3`) Altına İnme
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/backend/agents.py:275-277`
* **Mevcut Durum:** `midi = n.midi + 12` hesabı `D2 (38) → D3 (50)` ve `F#2 (42) → F#3 (54)` üretir. Gerçek bir kemanın en pes teli **G3 (MIDI 55)**'tir.
* **Gerekçe:** Fiziksel olarak çalınamayacak enstrüman dışı notalar üretir.
* **Önerilen Çözüm:** Enstrüman fiziksel ses aralıkları (`violin_1: 55..96`, `violin_2: 55..91`, `cello: 36..76`, `piano: 21..108`) tanımlanıp nota sınıfını koruyan **oktav katlama (octave folding)** uygulanmalıdır (`while midi < min_midi: midi += 12`).

### [MUS-04] Arıza Onarımı (`heal_fault`) Sonrası 1 Ölçülük Çift Melodi Çakışması
* **Öncelik:** Kritik
* **İlgili Dosyalar:** `prototype/backend/agents.py:81-125, 321`, `jacamo/src/env/orchestra/env/AcousticSpaceArtifact.java:65-70`
* **Mevcut Durum:** M12'de `violin_1` bozulur (`vel=0`), M13'te `piano` telafi eder. M13 sırasında `violin_1` onarılır. M14 başında Maestro `AcousticSpaceArtifact(13)` içinde `violin_1 == 0` gördüğü için M14'te `piano` telafisini sürdürür; aynı anda `violin_1` de onarıldığı için M14'te kendi melodisini çalar. Sonuç: 1 ölçü boyunca iki enstrüman üst üste aynı melodiyi (+18 boost ile) çalar.
* **Gerekçe:** Krizden çıkışta belirgin müzikal çakışma ve ses patlaması yaratır.
* **Önerilen Çözüm:** Temiz devir-teslim (handoff) protokolü eklenmeli: onarılan ajan `AcousticSpaceArtifact`'a `agent_ready` / geri dönüş sinyali bırakmalı, Maestro bunu algılayıp bir sonraki ölçü başında telafiyi sıfırlayarak partisyonu çakışmasız geri vermelidir.

### [MUS-05] Telafide Çift Velocity Artışı (`+10` + `+8` = `+18`) ve Tablo Eksikleri
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/backend/llm_interpreter.py:145`, `prototype/backend/agents.py:486`, Rapor Bölüm 5
* **Mevcut Durum:** Telafi yapan ajan `_constrained_reasoning` içinde `+10`, telafi notalarında ise ek `+8` (toplam `+18`) velocity artışı alır; crescendo (`+16`) ile birleşince tüm notalar `122` tavanına yapışır. Ayrıca Bölüm 5 tablosunda `PianoAgent` 2. önceliği `Violin2Agent`'ın yaptığı akor dolgusu (`agents.py:278-281`) hiç anlatılmamış.
* **Gerekçe:** Dinamik kontrastı yok eder ve rapor–kod uyumsuzluğu oluşturur.
* **Önerilen Çözüm:** Telafi ses artışı tek bir yerde (örn. `+8` yalnız devralınan ana melodi notalarına) uygulanmalı; Bölüm 5 tablosu güncellenmelidir.

### [MUS-06] Cadenza Süsleme Çapasının Yanlış Vuruştan Alınması
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/backend/agents.py:446-461`, `prototype/backend/sync_scheduler.py:391-406`
* **Mevcut Durum:** `anchor = working_notes[-1][0]` (4. vuruştaki son nota) baz alınarak tek ölçülerde `orn_beat = 1.5` (2. vuruşun yarısı — farklı bir akorun içi!) konumuna süsleme eklenir.
* **Gerekçe:** Farklı bir akor bölgesinden alınan nota yüksekliği müzikal olarak alakasızdır ve yapay disonans yaratır.
* **Önerilen Çözüm:** Süsleme çapası, `orn_beat`'ten hemen önceki aktif notadan seçilmelidir.

### [MUS-07] Enstrüman Başına Kalıcı `GainNode + StereoPannerNode` Bus'ı (0 ms Anlık Mute + Performans)
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/frontend/audio_engine.js:163-187, 243-292`
* **Mevcut Durum:** Her tekil nota için yeni `StereoPannerNode` yaratılıyor (keman notası başına ~10 node) ve `Mute` yalnızca bir sonraki tamponlanan ölçüde etkili oluyor.
* **Gerekçe:** Anlık 0 ms Mute/Solo sağlanır ve Web Audio GC/CPU baskısı önemli ölçüde düşer.
* **Önerilen Çözüm:** `ensureContext()` içinde 4 enstrüman için kalıcı `channelGains[agent]` ve `channelPanners[agent]` oluşturulup `toggleMuteAgent` doğrudan `gain.setTargetAtTime(0/1, now, 0.015)` ile anlık susturma yapmalıdır.

### [MUS-08] Tarayıcı Tabanlı Hafif SoundFont / Örneklenmiş Ses Bankasına Geçiş (Faz B)
* **Öncelik:** Orta (Sunum Kalitesi İçin Yüksek)
* **İlgili Dosyalar:** `prototype/frontend/audio_engine.js`
* **Mevcut Durum:** Yalnızca matematiksel osilatör sentezi kullanılıyor; akustik keman/çello/piyano tınısına göre sentetik duyuluyor.
* **Gerekçe:** Sunumda gerçek klasik orkestra hissi verir. Sunucu tarafı `FluidSynth` yerine tarayıcı tarafı hafif SoundFont (`smplr` / `WebAudioFont`) kullanmak sıfır kurulum ve donanım DAC saati (`AudioContext.currentTime`) avantajını korur.
* **Önerilen Çözüm:** `OrchestraAudioEngine` içine opsiyonel SoundFont örnekleyici (varsayılan osilatör fallback'i korunarak) eklenmelidir.

---

## 4. LLM Entegrasyonu (`LLMInterpreter`) ve `HarmonyGuardian`

### [LLM-01] Ollama Modu İçin Arayüz (UI) Kontrolü Eksikliği
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/frontend/index.html`, `prototype/frontend/app.js`, `prototype/backend/main.py:115-119`
* **Mevcut Durum:** Backend `use_ollama` ve `ollama_model` parametrelerini desteklese de arayüzde bunu açıp kapatacak veya model seçecek hiçbir kontrol yoktur (`use_ollama` hep `False` kalır).
* **Gerekçe:** Gerçek LLM entegrasyonunun canlı demoda tek tıkla test edilebilmesi için gereklidir.
* **Önerilen Çözüm:** Kontrol paneline `Ollama LLM` açma/kapama anahtarı, model seçici (`qwen2.5:3b`, `llama3.2:3b` vb.) ve bağlantı durumu rozeti eklenmelidir.

### [LLM-02] `_query_ollama` Eksikleri: `velocity_obligation`, Sabit 2.2s Timeout, Client Pooling ve Çift Gecikme Bug'ı
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/backend/llm_interpreter.py:56-122`
* **Mevcut Durum:** (1) `_query_ollama` prompt'una `velocity_obligation` geçilmiyor; (2) `timeout=2.2` sn sabit ve her çağrıda yeni `httpx.AsyncClient()` açılıyor; (3) Ollama hata/timeout verirse `except Exception: pass` sonrası **üstüne bir de `simulated_latency_ms` kadar uyuyor**.
* **Gerekçe:** Gerçek LLM modunda hem norm farkındalığını bozar hem de hata anında gereksiz yere `DeadlineGuard`'ı tetikler.
* **Önerilen Çözüm:** `velocity_obligation` prompt'a eklenmeli, paylaşımlı tek `httpx.AsyncClient` kullanılmalı, timeout dinamik olarak `remaining_budget_sec`'e bağlanmalı ve Ollama hata verdiğinde simüle uyku atlanarak anında kural tabanlı karar dönülmelidir.

### [LLM-03] `HAS_MUSIC21` Sahte / Ölü Kontrolünün Giderilmesi
* **Öncelik:** Yüksek (Akademik Dürüstlük)
* **İlgili Dosyalar:** `prototype/backend/harmony_guardian.py:7-24`
* **Mevcut Durum:** `music21` yalnızca `try: import music21` ile kontrol edilip `engine_name` etiketini `"music21 + ChordSnap"` yapmak için kullanılıyor; dosyanın geri kalanında hiç çağrılmıyor.
* **Gerekçe:** Raporda "opsiyonel `music21` adaptörü" olarak sunulması ancak kodda kullanılmaması jüri/hakem incelemesinde ciddi eleştiri doğurur.
* **Önerilen Çözüm:** Ya gerçekten `music21` tabanlı analiz/MusicXML yükleme eklenmeli ya da sahte `HAS_MUSIC21` kontrolü kaldırılıp saf Python `FastTheory ChordSnap` motoru dürüstçe raporlanmalıdır.

### [LLM-04] `harmony_guardian.py` Ölü Dal (`strong_beat and is_ornament`)
* **Öncelik:** Düşük
* **İlgili Dosyalar:** `prototype/backend/harmony_guardian.py:66-68`
* **Mevcut Durum:** Süsleme notaları yalnızca `1.5` ve `3.5` vuruşlarına eklendiği için `beat in (0, 2)` koşulu mevcut akışta hiç tetiklenmiyor.
* **Gerekçe:** Ölü kod bakım karmaşıklığı yaratır (ileride gerçek LLM serbest vuruş süslemesi önerirse anlamlı hâle gelir).
* **Önerilen Çözüm:** LLM'in önerdiği süsleme vuruşlarıyla birlikte test kapsamına alınmalı veya belgelenmelidir.

### [LLM-05] Deterministik Yorumlayıcıda Tohum (`seed`) Eksikliği ve `octave_shift` Kullanılmaması
* **Öncelik:** Düşük
* **İlgili Dosyalar:** `prototype/backend/llm_interpreter.py:72, 140, 193-227`
* **Mevcut Durum:** "Deterministik" denmesine rağmen `random.choice` ve `random.uniform` tohumsuz (`seed`) kullanıldığı için deneyler birebir tekrarlanabilir (reproducible) değil; `octave_shift` simülasyon modunda hep `0`.
* **Gerekçe:** Akademik deneylerde tekrarlanabilirlik (reproducibility) önemlidir.
* **Önerilen Çözüm:** Opsiyonel `random_seed` parametresi eklenmelidir.

---

## 5. Canlı Senkronizasyon, Kuyruk, Oturum ve Edge Case'ler

### [SYNC-01] `PriorityQueue (heapq)`'nun Kodda Tüketilmemesi (Dekoratif Kalması)
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/backend/sync_scheduler.py:73, 517-524, 702-706, 781-785`, `prototype/frontend/app.js:738-739`
* **Mevcut Durum:** Olaylar `all_events.sort(...)` ile sıralanıp doğrudan `MeasureBundle` içine konuyor; `self.priority_queue` heap'ine eklenen olaylar hiçbir zaman yayın/çalım için çekilmiyor, yalnızca süresi geçince siliniyor ve `len()` sayısı UI rozetinde gösteriliyor.
* **Gerekçe:** Raporun başlığında bile geçen temel bir bileşenin veri akışında fiilen rol oynamaması mimari tutarsızlıktır.
* **Önerilen Çözüm:** İki net seçenekten biri uygulanmalı: (a) Ajanlardan asenkron biten notalar doğrudan `heapq` öncelik kuyruğuna atılıp `MeasureBundle` (veya zaman-pencereli dispatcher) bu kuyruktan kronolojik olarak `heappop` ile üretilmeli (gerçek kullanım), **veya** (b) `heapq` kaldırılıp mimari dürüstçe "MeasureBundle Batching + Client Hardware Clock Queue" olarak tanımlanmalıdır. *(Tavsiye: a seçeneği.)*

### [SYNC-02] Saat Sapması (`clock_ping`/`clock_pong`) İçin Otomatik Telafi (Auto-Resync) Eksikliği
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/frontend/app.js:375-385`, `prototype/backend/sync_scheduler.py:824-866`
* **Mevcut Durum:** 2 saniyede bir `drift` ölçülüyor ama yalnızca UI'da gösteriliyor; hiçbir düzeltme prosedürü yok.
* **Gerekçe:** Uzun performanslarda (15–30 dk) CPU saati ile ses kartı DAC kristali ayrışarak ses kopmasına neden olabilir.
* **Önerilen Çözüm:** EWMA/medyan filtreli drift takibi eklenmeli: `|drift| < 40 ms` → dokunma; `40–2000 ms` → ses akışını kesmeden ölçü sınırında sunucu `_server_t0` / uyuma hedefine yumuşak kademeli düzeltme (veya istemci `audioStartTime` mikro-hizalama); `|drift| >= 2000 ms` → uyku/kesinti olarak algılayıp temiz duraklatma.

### [SYNC-03] Tekil (Singleton) Sunucu Oturumu → Hibrit Oturum / İzleyici Mimarisi
* **Öncelik:** Orta-Yüksek
* **İlgili Dosyalar:** `prototype/backend/main.py:48-49, 98-151`
* **Mevcut Durum:** Tek bir global `scheduler` ve `manager` var; ikinci bir tarayıcı sekmesi açıldığında aynı oturumu paylaşıp birbirinin kontrollerini bozuyor.
* **Gerekçe:** Çoklu kullanıcı ve jüri sunumlarında oturum izolasyonu ve kontrol güvenliği gerekir.
* **Önerilen Çözüm (Kararlaştırılan Hibrit Model):**
  * **Python MAS modunda:** `session_id` bazlı tam izolasyon (her oturuma bağımsız `LookAheadSyncScheduler`, bağlantı kopunca TTL sonrası bellek temizliği).
  * **JaCaMo JVM bağlıyken:** Tekil JVM üzerinde tek bir **Yönetici (Controller)** sahipliği + diğer bağlanan sekmelere **salt-okunur İzleyici (Spectator)** modu (aynı canlı orkestrayı dinleyip izleyebilir ama kontrol komutları gönderemez).

### [SYNC-04] Edge Case 4 — Tarayıcı Arka Plana Alınma / Bilgisayar Uykusu
* **Öncelik:** Orta-Yüksek
* **İlgili Dosyalar:** `prototype/frontend/app.js`, `prototype/frontend/audio_engine.js`, `prototype/backend/sync_scheduler.py`
* **Mevcut Durum:** Bilgisayar uyku moduna geçip çıkarsa veya `AudioContext` askıya alınırsa saatler kopar ve ses bozulur.
* **Gerekçe:** Arka planda sekmeler arası geçişte müzik kesilmemeli, ancak gerçek OS uykusunda bozuk/atlamalı devam etmek yerine temiz duraklatılmalıdır.
* **Önerilen Çözüm (Kararlaştırılan Hibrit Model):**
  * Sekme arka plana alındığında (`document.hidden`) ses çalmaya devam eder; öne dönünce görseller `audio.getElapsedMs()` ile yakalar.
  * Kademeli saat sapmasında (`80–2000 ms`) ölçü sınırında sessiz **auto-resync** uygulanır.
  * Büyük sıçrama (`> 2000 ms`) veya `AudioContext.state !== "running"` (OS uykusu) tespitinde oturum **otomatik duraklatılır** ve kullanıcıya *"Devam Et (Resync)"* butonu sunulur.

### [SYNC-05] Edge Case 5 — WebSocket Kopması & Oturuma Ortadan Katılma (Mid-Stream Join)
* **Öncelik:** Orta-Yüksek
* **İlgili Dosyalar:** `prototype/backend/main.py:98-103`, `prototype/backend/sync_scheduler.py:81`, `prototype/frontend/app.js:238-259, 290-305`
* **Mevcut Durum:** Bağlantı kopup yeniden bağlanınca veya yeni sekme ortadan katılınca `session_started` alınmadığı için `audioStartTime` hizasız kalır ve eldeki ölçüler çalınmaz.
* **Gerekçe:** Ağ dalgalanmasında veya izleyici (Spectator) katılımında kesintisiz senkronizasyon gerekir.
* **Önerilen Çözüm (Kararlaştırılan Model):**
  1. `scheduler.running == True` iken bağlanan istemciye sunucu `session_sync` paketi (`server_elapsed_ms` + `_buffered_bundles` içindeki `[playing_measure, buffered_measure]` paketleri) göndermeli.
  2. İstemci 1 hızlı `clock_ping`/`pong` ile `RTT` ölçüp `audioStartTime = ctx.currentTime - (server_elapsed_ms + RTT/2) / 1000` çıpasını kurmalı ve kalan notaları zamanlamalı (`audio_engine.js:145` geçmiş notaları zaten otomatik atlar).
  3. Yeni sekmede tarayıcı Autoplay politikası nedeniyle `AudioContext` kilitliyse tek tık *"Sesi Aç & Canlı Senkronize Ol"* butonu gösterilmelidir.

### [SYNC-06] Edge Case 6 — Yetersiz Sağlıklı Enstrümanda `MaestroAgent` Tarafından Konserin Duraklatılması (`HOLD / STANDBY`)
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `prototype/backend/agents.py:113-116`, `prototype/backend/sync_scheduler.py:839-872`, `jacamo/src/agt/maestro.asl`, `prototype/frontend/audio_engine.js`
* **Mevcut Durum:** Tüm enstrümanlar (veya 3/4 enstrüman) arızalandığında sistem sessiz boş ölçülerle ilerlemeye devam eder.
* **Gerekçe:** Gerçek hayatta yeterli icracı kalmayan bir orkestra boş ölçü saymaz; Moise+ otoritesi olan `MaestroAgent` performansı duraklatmalı ve onarım olunca kaldığı ölçüden devam ettirmelidir. *(Eşik kararı: Quorum = en az 2 sağlıklı enstrüman önerilmektedir — bkz. chat değerlendirmesi.)*
* **Önerilen Çözüm ve Kritik 2 Teknik Gereksinim:**
  1. **Ölçü İlerlemeden Onarım Algılama:** `MaestroAgent` `HOLD / STANDBY` moduna geçtiğinde `MetronomeArtifact` ölçü sayacı dondurulmalı; `_run_loop()` ölçü tüketmek yerine bir `asyncio.Event` (`fault_changed`) veya 250 ms'lik hafif bir standby döngüsüyle sağlıklı enstrüman sayısı eşiğe ulaşana kadar beklemelidir.
  2. **Devam Anında Saat Çıpasının Yeniden Hizalanması:** Bekleme süresince duvar saati (`time.monotonic()`) ve `AudioContext.currentTime` ilerlemiş olacağından, devam anında `self._server_t0` yeniden hesaplanmalı (`time.monotonic() + pre_roll - resume_offset_ms/1000`) ve tarayıcıya `session_resumed` mesajı gönderilerek `audioStartTime` aynı oranda kaydırılmalıdır (aksi hâlde devam notaları "geçmişte kaldı" diye atlanır).

### [SYNC-07] Görsel Senkronizasyonda `playingBundle` Seçimi ve Yay Faz Sıçraması
* **Öncelik:** Düşük-Orta
* **İlgili Dosyalar:** `prototype/frontend/app.js:850, 884`
* **Mevcut Durum:** `renderFrame()` aktif bundle'ı `audio.getElapsedMs()` yerine sunucunun `state.playingMeasure` paketinden seçiyor; yay animasyonu `elapsedMs * playingBundle.bpm` kullandığı için BPM değişince yay aniden sıçrıyor.
* **Gerekçe:** Tam donanım saati kilitlenmesi ve pürüzsüz 60fps sahne animasyonu sağlar.
* **Önerilen Çözüm:** Aktif bundle `elapsedMs` aralığına göre seçilmeli; yay animasyonu her frame `deltaTime * (bpm / 60)` kümülatif faz integrasyonuyla sürülmelidir.

---

## 6. Dokümantasyon, Diyagram, Güvenlik ve Test Kalitesi

### [DOC-01] "Bilişsel Katman" Terminoloji Muğlaklığının Giderilmesi
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `Otonom_Orkestra_MAS_Teknik_Analiz_Raporu.pdf` (Sayfa 1 & Sayfa 2 Şekil 1)
* **Mevcut Durum:** Rapor Sayfa 1'de "Bilişsel Katman" ile 2. katmandaki LLM'i kastediyor, Şekil 1'de ise 1. katmana "1. BİLİŞSEL & ORGANİZASYONEL" diyor.
* **Gerekçe:** Akademik metinde katman sorumlulukları tek anlamlı ve net olmalıdır.
* **Önerilen Çözüm:** Tüm dokümantasyonda 1. Katman **"Organizasyonel & BDI Ajan Katmanı"**, 2. Katman **"LLM Yorum, Teori & Zamanlama Katmanı"** olarak standartlaştırılmalıdır.

### [DOC-02] Şekil 1 Mimari Diyagramının v1.2.0'a Güncellenmesi
* **Öncelik:** Yüksek
* **İlgili Dosyalar:** `Otonom_Orkestra_MAS_Teknik_Analiz_Raporu.pdf` (Sayfa 2 Şekil 1)
* **Mevcut Durum:** 1. Kutu ile 2. Kutu arasında çalışan `JaCaMoBridge` (HTTP Long-Poll köprüsü: `jacamo_bridge.py ↔ BridgeHttp.java + consult_llm.java`) ve çift modlu Python MAS fallback oku diyagramda eksik.
* **Gerekçe:** Güncel çift modlu mimarinin görsel olarak doğru anlatılması gerekir.
* **Önerilen Çözüm:** Şekil 1, `JaCaMoBridge` HTTP katmanını ve otomatik fallback akışını gösterecek şekilde yeniden çizilmelidir.

### [DOC-03] Bileşenlerin Gerçek Hayattaki Orkestra Karşılıklarının Rapora Eklenmesi
* **Öncelik:** Orta
* **İlgili Dosyalar:** Tüm teknik rapor / sunum dokümanları
* **Mevcut Durum:** `HarmonyGuardian`, `LookAheadSyncScheduler`, `AcousticSpaceArtifact`, `Moise+` gibi teknik birimlerin gerçek konser salonundaki somut karşılıkları sistematik bir tablo hâlinde verilmemiş.
* **Gerekçe:** Hem teknik hem müzik dışı okuyucuların (jüri/hakem) sistemi hızla kavramasını sağlar.
* **Önerilen Çözüm:** Kapsamlı anlatım raporuna eklendiği gibi, teslim raporuna da "Teknik Bileşen ↔ Gerçek Orkestra Karşılığı" eşleme tablosu eklenmelidir.

### [QUAL-01] `app.js` `innerHTML` XSS / DOM Güvenliği ve Pydantic Şema Kapsamı
* **Öncelik:** Orta
* **İlgili Dosyalar:** `prototype/frontend/app.js:678-736`, `prototype/backend/models.py:21-58`, `prototype/backend/main.py:65-93`
* **Mevcut Durum:** LLM'den gelen `reasoning` vb. metinler escape edilmeden `innerHTML` içine basılıyor; `ScheduledMidiEvent` ve `/api/jacamo/*` uç noktaları Pydantic doğrulaması kullanmıyor.
* **Gerekçe:** Gerçek Ollama açıldığında hatalı/HTML etiketli model çıktıları arayüzü bozabilir; köprü uç noktalarında tip güvenliği eksiktir.
* **Önerilen Çözüm:** Frontend'de `escapeHtml()` veya `textContent` kullanılmalı; `models.py` ve `/api/jacamo/*` uç noktalarına tam Pydantic v2 giriş modelleri eklenmelidir.

### [QUAL-02] Otomatik Test Paketi (`pytest`) Eksikliği
* **Öncelik:** Orta
* **İlgili Dosyalar:** Depo geneli (hiç `tests/` klasörü yok)
* **Mevcut Durum:** Senkronizasyon matematiği, telafi matrisi, `HarmonyGuardian`, Moise+ süreleri ve JaCaMo köprüsü için otomatik birim/entegrasyon testi bulunmuyor.
* **Gerekçe:** Bug'ların (3 ölçü crescendo, kök-ses kırpması, onarım çakışması gibi) geri dönmesini önlemek ve akademik doğrulama için zorunludur.
* **Önerilen Çözüm:** `tests/` altında `pytest` + `pytest-asyncio` ile temel birim ve senaryo testleri eklenmelidir. *(Durum: 20 test ile uygulandı — `tests/test_orchestra_core.py`.)*

---

## 7. Grup A & B Sonrası Kalan ve Yeni Ortaya Çıkan Eksiklikler (Sonraki Fazlar İçin Takip Listesi)

Aşağıdaki maddeler, 36 iyileştirme uygulandıktan sonra **hâlâ açık kalan** veya **alınan kararlar sonucunda yeni ortaya çıkan** eksikliklerdir:

### [REM-01] ~~Nihai Teslim PDF Raporunun (`Otonom_Orkestra_MAS_Teknik_Analiz_Raporu.pdf`) v1.3.0'a Güncellenmesi (`DOC-01`, `DOC-02`, `DOC-03`)~~ ✅ ÇÖZÜLDÜ
* **Öncelik:** Yüksek *(Tamamlandı)*
* **Durum:** Hem `Otonom_Orkestra_MAS_Teknik_Analiz_Raporu.pdf` hem `Proje_Kapsamli_Anlatim_Raporu.md` ve `README.md` güncel `v1.3.0` koduyla (yenilenmiş Şekil 1 & Şekil 2, 3 CArtAgO artifact, 1-to-1 Moise+, Measure-Batched MIDI, Seçenek B Pre-emptive Re-Buffer, 28 offline FluidR3_GM örneği, Quorum=2 HOLD, EWMA Auto-Resync, gerçek konser salonu eşleme tablosu ve 20/20 `pytest`) %100 hizalandı.

### [REM-02] Gerçek JaCaMo JVM + FastAPI + Canlı Ollama Uçtan Uca (E2E) Performans Benchmark'ı ve CSV/JSON Deney Dışa Aktarımı
* **Öncelik:** Yüksek (Akademik Yayın İçin)
* **Durum:** Birim testleri (18/18), Java derlemesi ve canlı JaCaMo 1.3.1 JVM açılışı doğrulandı; ancak FastAPI + JaCaMo JVM + yerel Ollama (`qwen2.5:3b` / `llama3.2:3b`, `OLLAMA_NUM_PARALLEL=4`) birlikte 60–110 BPM'de koşturulup gerçek gecikme, headroom, `DeadlineGuard` oranı ve norm uyum yüzdelerini CSV/JSON olarak kaydeden deney aracı (Faz C & Faz E) henüz yazılmadı.

### [REM-03] ~~3-B Kararı Sonrası 16 Ölçülük Döngü Başında Otomatik Ölçü 8 Crescendo Platosu Davranışı~~ ✅ ÇÖZÜLDÜ
* **Öncelik:** Düşük-Orta *(Tamamlandı)*
* **Durum:** `moise_org.py`'ye `dynamic_plateau_source` (`"auto"` vs `"manual"`) ve `maybe_reset_auto_plateau()` eklendi; `maestro.asl`'de `forte_plateau`/`piano_plateau` önceliği `dramatic` (M13–14) ve `cadenza` (M15–16) altına alındı. Artık otomatik M8 crescendo sonrası M13–14'te `Dramatic` ve M15–16'da `Cadenza` normal uyanıyor, M17'de (yeni 16'lık döngü başı) otomatik plato sıfırlanıp `Normal (serene)` moduna dönüyor; kullanıcının elle bastığı `Crescendo`/`Diminuendo` platosu ise kullanıcı değiştirene kadar korunuyor.

### [REM-10] Seçenek B (Pre-emptive Re-Buffer) İçin `< 750 ms` Ölçü Sonu Güvenlik Eşiği ve Canlı İnce Ayar
* **Öncelik:** Düşük (İzleme / İnce Ayar)
* **Durum:** Seçenek B (`0 ms` anlık arıza susturması + `>= 750 ms` kalan sürede `Ölçü N+1`'in atomik yeniden tamponlanması + `AcousticSpaceArtifact.java` `sync_live_levels`) uygulandı. Arıza `Ölçü N+1` başlamasına `< 750 ms` kala tıklanırsa ses kesintisi (glitch) riskini önlemek için `N+1` korunup telafi `N+2`'ye bırakılır (arızalı enstrüman o arada zaten `0 ms`'de susturulmuştur). Gerçek Ollama altında bu `750 ms` eşiği canlı benchmark ([REM-02]) sonuçlarına göre optimize edilebilir.

### [REM-04] 5-B Offline Ses Örnekleri İyileştirmeleri (Uzun Yaylı Notada Sustain/Loop + 2. Keman Tını Ayrışması)
* **Öncelik:** Düşük-Orta
* **Durum:** `prototype/frontend/samples/` içine 28 adet FluidR3_GM MP3 (`684.4 KB`) gömüldü.
  1. `violin_1` ve `violin_2` aynı `violin/` ses bankasını paylaşıp yalnızca lowpass kesim frekansı (`6800 Hz` vs `4200 Hz`) ve stereo panla ayrılıyor; ileride 2. Keman için ayrı bir yaylı/viyola bankası eklenebilir.
  2. Çok yavaş BPM'lerde (örn. 52 BPM, yarım nota ≈ 2.3 sn) tekil MP3 örneğinin uzunluğu notadan kısa kalırsa ses hafifçe erken sönümleyebilir; `AudioBufferSourceNode` için yumuşak döngü (loop-point) veya hibrit sustain katmanı eklenebilir.
  3. İkili `.mp3` dosyalarının Git deposuna commit edileceği unutulmamalıdır (~684 KB oldukça küçüktür, sorun yaratmaz).

### [REM-05] 1-A Sonrası Partisyon Çift-Katman Sınırı ve Tek Eser Kısıtı
* **Öncelik:** Orta
* **Durum:** `SheetMusicArtifact.java` akor, ölçü, cadenza ve ses-rolü meta-bilgisini CArtAgO'da sunuyor ve `.asl` ajanları stratejiyi (`comp_strategy`) kendileri seçiyor; ancak ham MIDI nota dizileri hâlâ Python `score_canon_d.py` içinde sabit (yalnızca *Pachelbel — Canon in D*, 4/4, D Majör).
* **Gerekçe:** Farklı eserler (3/4 vals, farklı tonaliteler, MusicXML/MIDI içe aktarma) için dinamik partisyon yükleyici henüz yoktur (Faz D).

### [REM-06] 2-A Sonrası Dinamik Moise+ Norm İhlal Tespiti / Yaptırım (Sanction)
* **Öncelik:** Orta (Yayın Hakemi İçin Artı Değer)
* **Durum:** `orchestra-os.xml` ve `moise_org.py` 1-to-1 hizalandı ve Jason ajanları canlı `play(Ag, concertmaster, _)` inancını sorguluyor; ancak çalışma zamanında bir ajan normu ihlal ederse (ör. deadline kaçırırsa veya crescendo alt sınırının altında kalırsa) Ora4Mas `NormativeBoard` üzerinde otomatik yaptırım/ihlal kaydı oluşturma henüz eklenmedi.

### [REM-07] 9-A Quorum HOLD Tetiklenmesinin JaCaMo Modunda Önce `MaestroAgent`'tan Geçmesi
* **Öncelik:** Düşük-Orta
* **Durum:** `sync_scheduler.py` içindeki `_wait_for_ensemble_quorum()` sağlıklı enstrüman sayısı `< 2` olduğunda bir sonraki tick'i göndermeden doğrudan donduruyor. Bu çok hızlı ve güvenli olsa da, JaCaMo JVM modunda `maestro.asl`'deki `CASE 2A` (`SilentCount >= 3 → quorum_hold`) kararının gerçekten JVM tarafından onaylanarak HOLD'a geçilmesi MAS mimari saflığını daha da güçlendirir.

### [REM-08] 8-A İstemci EWMA Drift Auto-Resync İçin Telemetri Sayacı
* **Öncelik:** Düşük
* **Durum:** `app.js` ölçü sınırında `±15 ms` yumuşak drift hizalaması yapıyor; ancak arayüzde toplam kaç kez / toplam kaç ms auto-resync düzeltmesi uygulandığını gösteren küçük bir telemetri göstergesi (veya log kaydı) henüz yok.

### [REM-09] `orchestra.jcm` Jason 3.2 `class-path` Bilgi Mesajı ve Çoklu Müzik Teorisi Kuralları
* **Öncelik:** Düşük
* **Durum:** (1) Canlı JVM açılışında `orchestra.jcm` son satırındaki `class-path: build/classes` satırı Jason 3.2'nin zararsız *"remove 'classpath' from your .mas2j file"* uyarısını basıyor. (2) `HarmonyGuardian` yalnızca D Majör gamı ve üçlü akor (triad) m2 çarpışmasını denetliyor; 7'li/9'lu akorlar, geçici modülasyon ve kontrpuan (paralel 5'li/8'li voice-leading) kuralları henüz yok.

