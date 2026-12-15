# Otonom Klasik Müzik Orkestrası (MAS) — Kapsamlı Sistem Anlatım ve Teknik Referans Raporu

> **Bu belgenin amacı nedir?**  
> Bu rapor, **sistemi sıfırdan anlamak isteyen herhangi bir okuyucunun** (müzik, Çok Etmenli Sistemler veya bu kod tabanı hakkında hiçbir ön bilgisi olmasa dahi) yalnızca bu belgeyi okuyarak projenin tamamını, her bir bileşenin gerçek konser salonundaki karşılığını, sunucu–tarayıcı–JaCaMo iş bölümünü ve **kodda fiilen neyin nasıl çalıştığını** şeffaf biçimde kavraması için hazırlanmıştır.  
> **Doğrulama ilkesi:** Bu belgedeki her ifade, `autonomous-orchestra-mas` (**`v1.3.0`**) deposundaki güncel kaynak kodlarla (`prototype/backend/`, `prototype/frontend/`, `jacamo/`, `tests/`, `run_orchestra.py`) tek tek doğrulanmıştır. 36 teknik iyileştirme + canlı test kalibrasyonları + Seçenek B Önleyici Yeniden Tamponlama (`Pre-emptive Re-Buffer`) dahil güncel çalışan sistemi yansıtır.

---

## 1. Proje Nedir? Büyük Resim

**Otonom Klasik Müzik Orkestrası**, Johann Pachelbel'in meşhur ***Canon in D*** eserini canlı olarak icra eden **5 etmenli (multi-agent) bir oda orkestrası** sistemidir:
1. **`MaestroAgent` (Şef — `Conductor`)** — Enstrüman çalmaz; tempoyu, dinamik ifadeyi, kriz anındaki görev dağılımını ve minimum yeter sayı (`Quorum = 2`) güvenliğini yönetir.
2. **`Violin1Agent` (1. Keman — `Concertmaster`)** — Ana melodiyi çalar; özel bölümlerde (`Cadenza`) süsleme yapma iznine sahip tek müzisyendir.
3. **`Violin2Agent` (2. Keman — `CanonLeader`)** — 1. Keman'ın 4 ölçü gerisinden gelen kanon (takip) melodisini taşır.
4. **`PianoAgent` (Piyano — `SectionLeader`)** — Armonik arpej eşliğini taşır ve kriz anında birincil yedek sorumludur.
5. **`CelloAgent` (Çello — `Instrumentalist`)** — Parçanın temelini oluşturan kalın (*ostinato*) bas yürüyüşünü tutar.

### Neden Sıradan Bir Müzik Çalar Değil?
Sıradan bir müzik oynatıcı önceden yazılmış notaları sabit biçimde çalar. Bu projede ise:
* Her müzisyen **kendi karar döngüsüne sahip bağımsız bir BDI etmenidir** (`Jason` / `.asl`).
* Ajanlar birbirini mesaj yağmuruna tutmak yerine **paylaşılan konser salonu ortamı (`CArtAgO` Artifacts)** üzerinden algılar (*stigmergy*).
* Kimin hangi kurala uymak zorunda olduğu ve kimin doğaçlama izni olduğu **kurumsal bir organizasyon şemasıyla (`Moise+`)** yönetilir.
* Notaların nasıl ifadeli çalınacağı (ses şiddeti, yumuşaklık/sertlik, süsleme) **LLM yorum katmanından (`LLMInterpreter`)** geçer.
* LLM'in yüzlerce milisaniyelik düşünme gecikmesine rağmen müziğin **hiç takılmadan akması** için **Ölçü Bazlı İleri Tamponlama (`Look-Ahead Measure Buffering`)** kullanılır.
* Canlı performans sırasında bir enstrümanın "teli koptuğunda" ses **0 ms'de anında kesilir**, sistem bir sonraki ölçüyü **önleyici olarak yeniden tamponlar (`Pre-emptive Re-Buffer`)** ve diğer müzisyenler eksik partiyi otonom biçimde devralır.

---

## 2. Sıfırdan Kavramlar ve Gerçek Konser Salonu Karşılıkları

Sistemi hiç bilmeyen birinin yazılım bileşenlerini zihninde oturtabilmesi için, projedeki her teknik birimin gerçek bir konser salonundaki karşılığı aşağıdadır:

| Yazılım Bileşeni | Gerçek Konser Salonundaki Karşılığı | Sistemdeki Görevi |
| --- | --- | --- |
| **BDI Ajanları** (`Maestro`, `Violin1`, `Violin2`, `Piano`, `Cello`) | Sahnede oturan 5 gerçek müzisyen (Şef + 4 icracı) | Çevreyi algılar (*Belief*), müzikal hedefine bakar (*Desire*) ve strateji/ifade kararı verir (*Intention*). |
| **CArtAgO Workspace** (`concert_hall`) | Konser salonunun fiziksel sahnesi | Tüm ajanların ve paylaştıkları nesnelerin içinde bulunduğu ortak çalışma ortamı. |
| **`MetronomeArtifact`** | Şefin podyumundaki ortak metronom / saat | Tüm orkestranın ortak hız (`BPM`) ve kümülatif ölçü zaman damgası referansı. |
| **`SheetMusicArtifact`** | Nota sehpalarındaki basılı partisyon (nota kâğıdı) | Hangi ölçüde hangi akorun, temel notaların, cadenza penceresinin ve enstrüman rolünün olduğunu tutar. |
| **`AcousticSpaceArtifact`** | Konser salonunun havası / akustiği | Her müzisyenin anlık ses şiddetini (veya tel kopunca `velocity = 0` sessizliğini) ve onarım hazırlık sinyalini (`ready_agents`) paylaşan ortam hafızası. |
| **Moise+ Organizasyon** (`orchestra-os.xml` ↔ `moise_org.py`) | Orkestra tüzüğü, görev dağılımı ve şef otoritesi | Rolleri, grupları, zorunluluk (`Obligation`), izin (`Permission`), dinamik platoları ve kriz telafi yetkisini belirler. |
| **`LLMInterpreter`** | Müzisyenin anlık sanatsal yorumu ve ifade sezgisi | Notaları sıfırdan yazmak yerine "bu ölçüyü biraz daha coşkulu, bağlı ve vurgulu çalalım" kararını JSON olarak üretir. |
| **`HarmonyGuardian`** | Eğitimli müzisyenin içsel müzik teorisi kulağı | Doğaçlama sırasında akorla çarpışacak (m2 veya gam dışı) bir nota önerilirse çalınmadan önce en yakın uyumlu akor sesine yuvarlar. |
| **`LookAheadSyncScheduler`** | Müzisyenin gözünün bir sonraki ölçüyü önceden okuması (*sight-reading*) | Ölçü `N` hoparlörden çalarken Ölçü `N+1`'i arka planda önceden hazırlayıp zaman damgalı paket hâlinde gönderir; kriz anında `N+1`'i önleyici olarak yeniler. |
| **`DeadlineGuard`** | "Düşünmeye vakit kalmadı, düz notayı tam zamanında çal!" refleksi | LLM çok yavaş kalırsa zaman sınırında kesip `0 ms` LLM maliyetiyle güvenli temel/telafi notalarını göndererek ritmin bozulmasını engeller. |
| **`OrchestraAudioEngine`** | Enstrümanların fiziksel gövdeleri, akustik tını ve salon yankısı | Zaman damgalı notaları 28 yerel FluidR3_GM akustik ses örneği, 4 kanallı mikser, stereo pan ve konser salonu yankısıyla tarayıcıda çalar. |

### Bilinmesi Gereken 6 Temel Müzik Terimi (Hızlı Özet)
* **BPM & Ölçü:** `72 BPM` = dakikada 72 vuruş (1 vuruş ≈ `833 ms`). Bu parça **4/4'lüktür**; yani **1 ölçü = 4 vuruş** (72 BPM'de 1 ölçü ≈ `3333 ms`).
* **MIDI & Oktav:** Bilgisayar notaları tam sayılarla tutar (`C4 = 60` orta Do; sayı büyüdükçe ses incelir). `+12` veya `-12` eklemek aynı notanın bir üst/alt **oktav**ıdır.
* **Velocity (`0–127`):** Ses şiddeti. `0` = tamamen sessiz (arıza işareti), `65–85` = normal, `100+` = güçlü (*forte*).
* **Crescendo / Diminuendo & Dinamik Plato:** Sesin 2 ölçü (8 vuruş) boyunca vuruş vuruş kademeli yükselmesi / yumuşaması ve klasik notasyon gereği ulaşılan *forte* (`+16`) veya *piano* (`-14`) düzeyinde kalması.
* **Akor & Gam (D Majör):** *Canon in D*, 7 izinli sesten oluşan D Majör gamında (`D, E, F#, G, A, B, C#`) ve her 4 ölçüde bir tekrar eden 8 akorluk döngüde (`D → A → Bm → F#m → G → D → G → A`) ilerler.
* **Disonans (m2) & Cadenza:** Bir akor sesiyle 1 yarım ton mesafedeki çarpışmaya **küçük ikili (m2) disonansı** denir. **Cadenza** (15–16. ölçüler), 1. Keman'a süsleme notası ekleme izni verilen kısa özgürlük penceresidir. *(Daha fazla müzik terimi için bkz. `Muzik_Kavramlari_Rehberi.pdf`.)*

---

## 3. Sistem Mimarisi: 3 Katmanlı ve Çift Modlu Yapı

Tek bir yazılım teknolojisi bu problemin tamamını çözemez:
* **LLM'ler** milisaniye hassasiyetinde ritim tutamaz ve ham nota yazarken ölçü sınırını/armoniyi bozar.
* **Saf Java / JaCaMo** (JVM Garbage Collection duraklamaları, eski JavaSound sürücü gecikmeleri ve CArtAgO kilitli operasyon yapısı nedeniyle) düşük gecikmeli, sıfır kurulumlu çok kanallı ses sentezi için uygun değildir.
* **Saf ses motorları (Web Audio)** ise ajan rolü, norm veya kriz muhakemesi bilmez.

Bu yüzden sistem **3 net sorumluluk katmanına** ayrılmıştır:

```mermaid
flowchart LR
    subgraph L1["1. Organizasyonel & BDI Ajan Katmanı"]
        direction TB
        JCM["JaCaMo 1.3.1 JVM<br/>5 Jason BDI Ajanı (.asl) · Moise+ (orchestra-os.xml)<br/>3 CArtAgO Artifact (Metronome · SheetMusic · AcousticSpace)<br/>Non-blocking consult_llm.java & submit_decision.java"]
        PYFB["Python MAS Fallback<br/>agents.py · artifacts.py · moise_org.py"]
    end

    subgraph BR["HTTP/1.1 Long-Poll Köprüsü"]
        BRIDGE["JaCaMoBridge<br/>jacamo_bridge.py ↔ BridgeHttp.java<br/>boot_id Sıfırlama · Context Bariyeri"]
    end

    subgraph L2["2. LLM Yorum, Teori & Zamanlama Katmanı (Python FastAPI)"]
        direction TB
        SCHED["LookAheadSyncScheduler + SessionHub<br/>Measure-Batched MIDI · Option B Pre-emptive Re-Buffer<br/>DeadlineGuard · Ensemble Quorum=2 HOLD"]
        SCORE["SheetMusicArtifact (Python)<br/>score_canon_d.py (Canon in D 16-Bar)"]
        LLM["LLMInterpreter<br/>Gerçek Ollama API (Varsayılan) + Kısıtlı AI Yedeği"]
        HG["HarmonyGuardian (FastTheory ChordSnap)<br/>Akor Uyumu · m2 & Gam Dışı Düzeltme"]
    end

    subgraph L3["3. Gerçek Zamanlı Ses & Sahne Katmanı (Tarayıcı)"]
        direction TB
        AUDIO["OrchestraAudioEngine (Web Audio API)<br/>28 Offline FluidR3_GM MP3 + Sessiz Osilatör Yedeği<br/>4 Kanallı 0 ms Mute/FaultMute · cancelMeasure · EWMA Resync"]
        UI["Konser Sahnesi (SVG 60fps) · Piano Roll<br/>Controller/Spectator · Queued Direktifler · Waterfall"]
    end

    JCM <-->|"HTTP/1.1 /api/jacamo/*"| BRIDGE
    BRIDGE <--> SCHED
    PYFB -.->|"JVM yoksa/timeout<br/>otomatik fallback"| SCHED
    SCHED <--> SCORE
    SCHED <--> LLM
    SCHED <--> HG
    SCHED <-->|"WebSocket /ws/orchestra<br/>MeasureBundle + clock_ping/pong"| AUDIO
    AUDIO <--> UI
```

### Çift Modlu Çalışma Zamanı ve OS Bağımsız Başlatma (`run_orchestra.py`)
Proje kökündeki `run_orchestra.py`, işletim sisteminden bağımsız (Windows / Linux / macOS) tek komutlu başlatıcıdır: Java 17+ kontrolü yapar, yoksa JaCaMo 1.3.1 paketini `.jacamo_runtime/` içine otomatik indirir, 6 Java kaynak dosyasını UTF-8 ile derler, FastAPI sunucusunu ve gerçek **JaCaMo 1.3.1 JVM**'i aynı anda başlatır (`--require-jacamo` bayrağı ile akademik deneylerde Python fallback'e sessiz düşüş tamamen engellenebilir). Windows için `jacamo/run_jacamo.ps1`, Unix için `jacamo/run_jacamo.sh` da sağlanır.

1. **`jacamo_jvm` Modu (Birincil Akademik Mod — Gerçek JaCaMo 1.3.1 JVM):**
   * `MetronomeArtifact.java` her 2 saniyede bir `HTTP/1.1` üzerinden FastAPI'ye `POST /api/jacamo/heartbeat` gönderir (`6.5 sn` TTL).
   * Her ölçüde `MaestroAgent` ve 4 müzisyen ajan gerçek **Jason BDI** döngüsüyle (`+tick/10`, `+maestro_ready/11`) çalışır, CArtAgO `SheetMusicArtifact.java`'dan akor/rol bilgisini sorgular, Moise+ `play(Ag, concertmaster, _)` inancıyla cadenza yetkisini doğrular, kendi `.asl` dosyasında BDI telafi stratejisini (`comp_strategy`) seçer ve kilitsiz (`suspendIntention()`) `consult_llm.java` + `submit_decision.java` iç eylemleriyle paralel haberleşir.
   * **Mimari iş bölümü:** JaCaMo JVM aktifken bile Python FastAPI yalnızca yedek değildir — Look-Ahead ana döngüsü (`_run_loop`), mutlak kümülatif saat, ham nota iskeleti/telafi inşası, `LLMInterpreter`, `HarmonyGuardian` ve WebSocket/HTTP yayını Python katmanında yürütülür.
2. **`python_mas` Modu (Otomatik Yedek / Fallback):**
   * JaCaMo JVM çalışmıyorsa (ve `--require-jacamo` kapalıysa) sistem sıfır kesintiyle `_compute_measure_via_python()` yolunu kullanır. Python modundaki `MaestroAgent` ve `MusicianAgent` sınıfları `asyncio.gather` ile paralel çalışan nesne yönelimli coroutine'lerdir; hızlı geliştirme ve birim test (`pytest`) için idealdir, **akademik deney ve sunumlarda birincil `jacamo_jvm` modu** kullanılır.

---

## 4. Sunucu ve Tarayıcı İş Bölümü: Zamanlama, Seçenek B ve Saat Senkronu

Sistemde fiziksel olarak **iki ayrı süreç dünyası** ve **iki ayrı donanım saati** vardır:

| Boyut | Sunucu Tarafı (Python FastAPI + JaCaMo JVM) | Tarayıcı Tarafı (JavaScript + Web Audio API) |
| --- | --- | --- |
| **Çalıştırdığı İşler** | Look-Ahead döngüsü, BDI kararları, Option B `Pre-emptive Re-Buffer`, LLM yorumu, `HarmonyGuardian`, `MeasureBundle` paketleme, `SessionHub` | 28 yerel akustik örnekle 4 kanallı ses motoru, stereo pan, reverb, `cancelMeasure`, 0 ms `Mute`/`FaultMute`, EWMA drift hizalaması, 60fps SVG sahne, Canvas Piano Roll |
| **Kullandığı Saat** | İşletim sistemi monotonik saati (`time.monotonic()`, CPU kristali) | Ses kartı donanım DAC saati (`AudioContext.currentTime`, 44.1/48 kHz örnek sayacı) |
| **Hata Koruması** | `DeadlineGuard` (0 ms LLM yedek), `Quorum = 2 HOLD`, kümülatif matematiksel ofset | EWMA kayma filtresi + ölçü sınırında `±15 ms` yumuşak `nudgeAnchorMs()`, `>2000 ms` OS uykusu tespitiyle otomatik `Pause / Resume (Resync)` |

### Adım Adım Canlı Ölçü Yaşam Döngüsü (Measure-Batched Look-Ahead)
1. **Başlatma ve Pre-Roll (`400 ms`):**
   * Kullanıcı **Start**'a bastığında sunucu önce **Ölçü 1**'i tamamen hazırlar (`bundle_1`), `server_t0 = time.monotonic() + 0.40` çıpasını kurar ve `session_started` + `bundle_1` gönderir.
   * Tarayıcı `audioStartTime = audioCtx.currentTime + 0.40` çıpasını kilitler ve notaları donanım saatine yerleştirir.
2. **Ölçü N Çalarken Ölçü N+1'in Hazırlanması (`sync_scheduler.py`):**
   * **Kümülatif mutlak zaman damgası (0 birikimli kayma):**
     $$\text{duration\_ms}(M) = \frac{60}{\text{BPM}(M)} \times 4 \times 1000, \qquad \text{offset\_ms}(M+1) = \text{offset\_ms}(M) + \text{duration\_ms}(M)$$
   * **Önce `MaestroAgent` çalışır:** `AcousticSpaceArtifact` akustik seviyelerine (`sync_live_levels`) ve `ready_agents` onarım sinyallerine bakar; kriz varsa tempoyu `-%4` (1 arıza) veya `-%7` (2 arıza) düşürür ve telafi planını yayınlar.
   * **Sonra 4 müzisyen paralel çalışır:** `asyncio.gather` (Python) veya `maestro_ready` + non-blocking `suspendIntention()` (JaCaMo) sayesinde 4 LLM çağrısı seri değil eşzamanlı yürür.
   * **`DeadlineGuard` (`SAFETY_MARGIN_MS = 240 ms`):** Zaman aşımı olursa ajan ikinci bir LLM çağrısı yapmadan `build_safe_fallback_measure()` ile `< 1 ms` içinde güvenli temel/telafi notalarını basar.
   * **Measure-Batched MIDI Akışı:** Eskiden tüketilmeden tutulan dekoratif `heapq` kuyruğu kaldırılmıştır (`7-B`). Ölçü olayları `(timestamp_ms, channel, midi)` sırasıyla tek atomik `MeasureBundle` paketi hâlinde tarayıcıya iletilir ve tarayıcı doğrudan `AudioContext.currentTime` donanım kuyruğuna yerleştirir.
3. **Seçenek B — Olay Güdümlü Önleyici Yeniden Tamponlama (`Pre-emptive Re-Buffer`) & `0 ms` Anlık Susturma:**
   * Ölçü `N` çalarken Ölçü `N+1` zaten tamponlanmış olsa bile kullanıcı bir enstrümana arıza verdiğinde (`Snap String` vb.):
     * **0 ms'de (anında):** Tarayıcı `audio.setFaultMuted(agent, true)` ile o enstrümanın Web Audio kanalını `8 ms`'lik tıkırtısız rampayla anında susturur; sahnedeki kırmızı `X` ve sağ karttaki `Faulted (vel=0)` **sesle %100 eşzamanlı** güncellenir.
     * **Arka uçta:** `Ölçü N+1`'in başlamasına **`>= 750 ms`** kaldıysa sunucu `MetronomeArtifact.reallocate_current_measure()` ile aynı `N+1` başlangıç zaman damgasını koruyarak `N+1`'i kriz telafili (veya onarımlı) hâliyle **yerinde yeniden hesaplar** (`rebuffered: true`).
     * **Tarayıcıda atomik takas:** Yeni `MeasureBundle(rebuffered: true)` geldiğinde `audio.cancelMeasure(N+1)` yalnızca gelecek `N+1`'e ait ses düğümlerini iptal eder (o an çalan `Ölçü N`'e hiç dokunmaz!) ve telafili `N+1` notalarını yerleştirir. Böylece telafi 2 ölçü (~6–9 sn) yerine **hemen sıradaki ölçü başında (~1–2.5 sn)** devreye girer. `< 750 ms` kaldıysa glitch riskine girilmeden `N+1` korunur ve telafi `N+2`'ye bırakılır.
4. **Saat Sapması Otomatik Hizalaması (`EWMA Drift Auto-Resync`) ve Oturum İzolasyonu (`SessionHub`):**
   * Tarayıcı her 2 saniyede `clock_ping` atar. `RTT < 150 ms` ölçümleri EWMA filtresinden (`α = 0.35`) geçirilir; `|smoothedDrift| >= 40 ms` olursa bir sonraki ölçü sınırında `audio.nudgeAnchorMs()` ile en fazla `±15 ms` yumuşak hizalama uygulanır.
   * Bilgisayar uykusu / sekme askıya alınması gibi `|rawDrift| > 2000 ms` veya `AudioContext !== "running"` durumlarında sistem otomatik `session_paused` yapar ve kullanıcıya **`Resume (Resync)`** butonu sunar.
   * **Hibrit `SessionHub` (`main.py`):** `python_mas` modunda her sekme kendi `session_id`'si ile tamamen izole orkestra yönetir. `jacamo_jvm` bağlıyken ilk sekme **`Controller`**, sonraki sekmeler salt-okunur **`Spectator`** olarak bağlanır ve `session_sync` + `Unlock Audio & Sync` ile canlı performansa ortadan eksiksiz katılır.

---

## 5. Ajanlar, CArtAgO ve Moise+: Kodda 1-to-1 Eşleşme

| Özellik | Python Modu (`prototype/backend/`) | JaCaMo 1.3.1 JVM Modu (`jacamo/`) |
| --- | --- | --- |
| **Ajan Motoru** | `agents.py` — `MaestroAgent`, `MusicianAgent` (paralel `asyncio` coroutine) | Gerçek Jason BDI motoru: `maestro.asl`, `musician_common.asl`, `violin1.asl`, `violin2.asl`, `piano.asl`, `cello.asl` |
| **`MetronomeArtifact`** | `artifacts.py` — Kümülatif saat, `reallocate_current_measure`, `rollback_to_measure` | `MetronomeArtifact.java` — HTTP/1.1 long-poll, `boot_id` restart algılama, `tick/10` obs. property |
| **`SheetMusicArtifact`** | `artifacts.py` + `score_canon_d.py` — 16 ölçülük *Canon in D* | `SheetMusicArtifact.java` — Ölçü bazlı akor, armoni, cadenza penceresi ve enstrüman rolü sorguları (`read_part_meta`) |
| **`AcousticSpaceArtifact`** | `artifacts.py` — `history`, `latest_summary`, stigmerjik `ready_agents` | `AcousticSpaceArtifact.java` — `sync_live_levels`, `compute_compensation_plan`, `parse_agent_duty`, `maestro_ready/11`, kilitsiz `record_agent_level` |
| **BDI Telafi Stratejisi** | `agents.py` `_build_compensation_notes(..., comp_strategy)` | Her `.asl` dosyasında role özgü `!select_bdi_comp_strategy` planı → Python nota inşasına yönlendirilir |
| **Moise+ Organizasyon** | `moise_org.py` — `CanonLeader` dahil 5 rol, 2 bar kademeli rampa + plato, kalıcı `dramatic`, `Quorum = 2` | `orchestra-os.xml` — `canon_leader`, `min="5" max="5"` (`m_sync`, `m_dynamics`), ayrı `m_cadenza` izni, Jason'da canlı `play(Ag, concertmaster, _)` kontrolü |

---

## 6. LLM Yorum Katmanı (`LLMInterpreter`) ve Kısıtlı Doğaçlama

### Neden Ham Nota Değil, "Kısıtlı Doğaçlama"?
LLM'ler metni olasılıksal olarak soldan sağa üretir; dahili bir aritmetik toplayıcı veya müzik teorisi denetleyicisi yoktur. Ham MIDI/ABC nota dizisi üretmeye bırakıldıklarında (1) ölçü içi vuruş toplamı 4/4 sınırını taşar veya eksik kalır, (2) akor geçişleriyle uyumsuz kakofonik sesler çıkar. Bu yüzden `SheetMusicArtifact` nota iskeletini sabit tutar; **`LLMInterpreter`** (`llm_interpreter.py`) ise yalnızca 5 yapılandırılmış JSON parametresi döndürür (`velocity_adjustment`, `articulation`, `octave_shift`, `ornamentation`, `reasoning`).

### İki Çalışma Modu (Arayüzden Canlı Değiştirilebilir)
1. **Gerçek Yerel Ollama API (`use_ollama=True` — Varsayılan):**
   * Akademik kullanım gereği **varsayılan açık** gelir (`qwen2.5:3b` veya `llama3.2:3b`, arayüzden canlı seçilebilir).
   * Tek paylaşımlı `httpx.AsyncClient` bağlantı havuzu kullanır, `velocity_obligation` normunu doğrudan prompt içine enjekte eder ve kalan Look-Ahead süresine göre dinamik timeout uygular.
   * Ollama erişilemezse veya zaman aşımına uğrarsa yapay uyku (`simulated_latency_ms`) yapmadan **anında (`0 ms` ek bekleme)** deterministik kural tabanlı yedeğe (`ollama_fallback`) geçer.
2. **Kısıtlı Yapay Zekâ Simülatörü (`use_ollama=False`):**
   * Arayüzdeki gecikme sürgüsüne (`50–3500 ms`) göre gerçekçi LLM gecikmesi simüle edip `_constrained_reasoning()` ile akustik geri bildirim, kriz telafisi, cadenza izni ve Moise+ normlarına göre yapılandırılmış JSON üretir. `random_seed` parametresi ile deney tekrarlanabilirliği sağlar.

---

## 7. Armoni Bekçisi (`HarmonyGuardian` — `FastTheory ChordSnap`)

`HarmonyGuardian` (`harmony_guardian.py`), Python içinde çalışan **`< 0.2 ms` hızında saf deterministik (`FastTheory ChordSnap`) bir armoni doğrulayıcıdır** (eski kullanılmayan `HAS_MUSIC21` kontrolü kaldırılmıştır). Ölçü `N+1` hazırlanırken her nota şu 5 adımdan geçer:
1. **Aktif akoru bul:** `beat 0.0–1.99` → ilk akor, `beat 2.0–3.99` → ikinci akor.
2. **Pitch class hesapla:** `pc = midi % 12`.
3. **Akor sesi mi?** Zaten aktif akordaysa nota hiç değiştirilmez.
4. **3 tehlike kontrolü:** D Majör gamı dışı (`out_of_key`), aktif akor sesiyle tam 1 yarım ton çarpışma (**küçük ikili — m2** `harsh_clash`) veya güçlü vuruşa (`beat 0/2`) düşen süsleme notası.
5. **Chord-Tone Snapping (`_nearest_chord_tone`):** Tehlike varsa ±6 yarım ton içindeki en yakın akor sesine yuvarlanır ve arayüzde gösterilmek üzere `HarmonyCorrectionLog` kaydedilir. Ayrıca süsleme notaları `select_ornament_anchor()` ile her zaman ilgili vuruşun hemen öncesindeki notaya referanslanarak üretilir.

---

## 8. Çoklu Arıza, Kriz Telafi Matrisi ve Ensemble Quorum = 2

| Arızalanan Ajan | 1. Öncelik Yedek | 2. Öncelik Yedek | BDI Stratejisi (`comp_strategy`) ve Uygulanan Müzikal Aksiyon |
| --- | --- | --- | --- |
| **`Violin1Agent`** | `PianoAgent` | `Violin2Agent` | **Piyano (`simplify_left_take_v1`):** Sol eli 4 notalık sade bas/akora indirir, sağ elde 1. Keman lider melodisini çalar. **2. Keman (`promote_to_v1_lead`):** Kanon partisini bırakıp lider melodiyi devralır. |
| **`Violin2Agent`** | `PianoAgent` | `Violin1Agent` | **Piyano (`layer_v2_canon`):** Kendi eşliğini korur, 2. Keman kanonunu ekler. **1. Keman (`double_stop_v2_support`):** Güçlü vuruşlarda (`beat 0, 2`) çift-ses destek ekler. |
| **`CelloAgent`** | `PianoAgent` | `Violin2Agent` | **Piyano (`double_cello_bass_octave`):** Kök-sesi koruyarak (`pitch-class` bozulmadan) alt oktav bas katmanı ekler. **2. Keman (`transpose_cello_above_g3`):** Çello basını kemanın fiziksel alt sınırı olan `G3 (55)` üstüne oktav katlayarak (`fold_to_instrument_range`) taşır. |
| **`PianoAgent`** | `CelloAgent` | `Violin2Agent` | **Çello (`broken_chord_arpeggio`):** Bas üzerine `+0.5` vuruşta 5'li ve `+1.0` vuruşta oktav kırık akor ekler. **2. Keman (`harmonic_third_fill`):** Her akorun `+0.5` vuruşuna uzun akor 3'lüsü dolgu ekler. |

### Kapsama Gücü ve Güvenlik Garantileri
* **10/10 Tam Kapsama:** Tekli (4/4) ve ikili (6/6) tüm arıza kombinasyonları eksiksiz telafi edilir.
* **Ensemble Quorum = 2 (`Maestro HOLD / STANDBY`):** 3 veya 4 enstrüman aynı anda bozulduğunda (`sağlıklı < 2`) `MaestroAgent` parçayı boş ölçü akıtmadan dondurur (`quorum_hold`); en az 2 enstrüman onarıldığında sunucu ve tarayıcı saatleri yeniden hizalanarak (`session_resumed`) kaldığı ölçüden devam eder.
* **0 Çakışmalı Onarım Devri:** Onarılan ajan `AcousticSpaceArtifact`'ta `ready_agents` sinyali bırakır; `MaestroAgent` aynı anda hem telafi eden ajanı normal partisine döndürür hem onarılan ajanı tekrar devreye alır.

---

## 9. Arayüz, Kontroller ve Offline Akustik Ses Motoru (`OrchestraAudioEngine`)

* **Offline Akustik Ses Örnekleri (`prototype/frontend/samples/`):** MIT lisanslı **28 adet FluidR3_GM MP3 örneği** (Piyano: 12, Keman: 8, Çello: 8 — toplam `684.4 KB`) doğrudan projeye gömülüdür; internet veya harici CDN gerektirmez, `< 150 ms`'de yüklenir. Kod içinde olası decode hatalarına karşı sıfır maliyetli sessiz osilatör yedeği korunur.
* **Ses Dengesi & Artikülasyon:** Tüm enstrümanlar ses şiddeti açısından dengelenmiştir (`piano: 1.38/1.62`, `violin_1: 1.28`, `violin_2: 0.98`, `cello: 1.48`). Piyano dahil tüm enstrümanlar `staccato`, `marcato`, `legato`, `cantabile`, `soft/dolce` artikülasyonlarını hem süre çarpanı hem filtre/zarf ile uygular.
* **4 Kanallı Kalıcı Ses Veriyolu:** Her enstrümanın sabit `GainNode + StereoPannerNode` hattı (`K1: -0.28`, `Piyano: -0.14`, `K2: +0.24`, `Çello: +0.32`) ve prosedürel konser salonu yankısı (`1.85 sn` `ConvolverNode`) + `DynamicsCompressorNode` vardır. Hem kullanıcı **`Mute`** butonu hem **`FaultMute`** (Seçenek B) `0 ms` anlık tepki verir.
* **Direktifler ve 16 Ölçülük Dinamik Akış:**
  * `Crescendo` / `Diminuendo` tam **2 ölçü (8 vuruş)** boyunca vuruş vuruş kademeli rampa uygular ve ulaştığı *forte* (`+16`) / *piano* (`-14`) platosunda kalır.
  * 8. ölçüdeki **otomatik** crescendo 10–12'de *forte* platosunu korur, **13–14. ölçülerde otomatik `Dramatic`** zirvesi ve **15–16'da `Cadenza`** penceresi açılır, **17. ölçüde (yeni döngü)** otomatik plato sıfırlanarak sakin `Normal` başlangıca döner. Kullanıcının **elle** seçtiği `Crescendo`, `Diminuendo` ve `Dramatic` direktifleri kullanıcı değiştirene kadar korunur.
  * Arayüzde `Cadenza` veya kriz anında alttaki aktif dinamik plato korunur; yeni tıklanan direktif uygulandığı ölçü çalana kadar kesikli amber kenarlıkla **`(Queued...)`** gösterir.

---

## 10. Güncel Dosya Bazlı Kod Haritası (`v1.3.0`)

| Dosya / Dizin | Sorumluluk |
| --- | --- |
| `run_orchestra.py` | OS bağımsız (Windows/Linux/macOS) tek komutlu başlatıcı: JaCaMo 1.3.1 otomatik kurulum, Java 17+ derleme, FastAPI + JVM yönetimi (`--require-jacamo`) |
| `prototype/backend/models.py` | Katı Pydantic v2 şema ve sınır doğrulamaları (`NoteSpec`, `ScheduledMidiEvent`, `MeasureBundle` + `rebuffered`, `/api/jacamo/*` istek modelleri) |
| `prototype/backend/score_canon_d.py` | 16 ölçülük *Canon in D* partisyonu, 4 ölçülük akor döngüsü ve 4 ölçü gecikmeli kanon üretici |
| `prototype/backend/artifacts.py` | Python tarafı `MetronomeArtifact` (`reallocate_current_measure`, `rollback_to_measure`), `SheetMusicArtifact`, `AcousticSpaceArtifact` (`ready_agents`) |
| `prototype/backend/moise_org.py` | `orchestra-os.xml` ile 1-to-1 hizalı rol/grup, 2 bar vuruş-vuruş rampa + auto/manual plato, kalıcı `dramatic`, `Quorum = 2` ve telafi matrisi |
| `prototype/backend/harmony_guardian.py` | Saf Python `FastTheory ChordSnap` akor, gam dışı ve m2 disonans doğrulayıcı |
| `prototype/backend/llm_interpreter.py` | Paylaşımlı `httpx.AsyncClient` Ollama istemcisi (varsayılan açık), dinamik timeout, `velocity_obligation` enjeksiyonu, `random_seed` ve kısıtlı AI yedeği |
| `prototype/backend/agents.py` | Fiziksel enstrüman aralığı (`fold_to_instrument_range`), kök-ses korumalı telafi, `select_ornament_anchor`, 0 ms LLM `build_safe_fallback_measure` |
| `prototype/backend/jacamo_bridge.py` | FastAPI ↔ JaCaMo 1.3.1 JVM HTTP/1.1 Long-Poll köprüsü, `boot_id` sıfırlama ve `wait_measure_context` bariyeri |
| `prototype/backend/sync_scheduler.py` | Çift modlu Measure-Batched Look-Ahead döngüsü, **Seçenek B Pre-emptive Re-Buffer**, `Quorum = 2 HOLD`, `Pause/Resume` ve `session_sync` |
| `prototype/backend/main.py` | FastAPI sunucusu, Hibrit `SessionHub` (Python sekme izolasyonu + JaCaMo Controller/Spectator), `/api/status`, `/api/jacamo/*`, `/ws/orchestra` |
| `prototype/frontend/audio_engine.js` | 28 offline FluidR3_GM MP3 motoru, 4 kanallı 0 ms `Mute`/`FaultMute`, `cancelMeasure`, `nudgeAnchorMs` EWMA resync, pan/reverb/kompresör |
| `prototype/frontend/samples/` | MIT lisanslı 28 adet offline akustik ses örneği (`piano/`, `violin/`, `cello/`, `LICENSE.txt`) |
| `prototype/frontend/index.html`, `app.js`, `styles.css` | 3 satırlı ortalanmış üst bar, 60fps SVG konser sahnesi, Piano Roll, Waterfall, `(Queued...)` direktifler, XSS-güvenli `escapeHtml` telemetri |
| `jacamo/orchestra.jcm`, `run_jacamo.ps1`, `run_jacamo.sh` | JaCaMo 1.3.1 proje tanımı (3 artifact, 5 ajan) ve Windows/Unix başlatıcıları |
| `jacamo/src/org/orchestra-os.xml` | Moise+ 1.1 şeması (`canon_leader`, `min="5" max="5"`, ayrı `m_cadenza` izni, `n_crisis_canon`) |
| `jacamo/src/agt/*.asl` | Jason BDI ajan planları (`maestro.asl`, `musician_common.asl`, 4 enstrümanın role özgü `!select_bdi_comp_strategy` planları) |
| `jacamo/src/env/orchestra/*.java` & `env/*.java` | `MetronomeArtifact.java`, `SheetMusicArtifact.java`, `AcousticSpaceArtifact.java` (`sync_live_levels`), `BridgeHttp.java` (HTTP/1.1), non-blocking `consult_llm.java` & `submit_decision.java` |
| `tests/test_orchestra_core.py` | 20 otomatik `pytest` birim ve senaryo testi (dinamik rampa/plato, M13–14/M17 döngü, aralık/kök-ses, Option B re-buffer, Quorum HOLD, SessionHub, Pydantic, offline örnekler) |

---

## 11. Doğrulama Durumu ve Kalan Yol Haritası

* **Otomatik doğrulama:** `pytest` **20/20 PASSED**, 6/6 Java dosyası Java 21 ile **0 hata** derlendi, `node --check` ile tüm ön yüz JS dosyaları temiz doğrulandı ve canlı **JaCaMo 1.3.1 JVM + FastAPI** uçtan uca test edildi.
* **Kalan ileri faz maddeleri (akademik benchmark, çoklu eser/MusicXML, yaptırım/sanction, telemetri):** Ayrıntılı takip için bkz. `Degistirilecekler_Listesi.md` — Bölüm 7 (`[REM-02]`, `[REM-04]` .. `[REM-10]`).
