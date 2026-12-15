# v1.3.0 Değişiklik Özeti (Ekip Paylaşım Listesi)

Bu sürümle (`v1.3.0`) **Autonomous Classical Orchestra MAS** projesindeki 36 teknik/mimari iyileştirme, canlı test kalibrasyonları ve **Seçenek B Önleyici Yeniden Tamponlama (Pre-emptive Re-Buffer)** tamamlanarak tüm raporlar ve testler güncel kodla eşitlenmiştir.

---

## 1. JaCaMo 1.3.1 JVM, CArtAgO & Moise+ İyileştirmeleri
- **OS Bağımsız Tek Komutlu Başlatıcı (`run_orchestra.py` & `jacamo/run_jacamo.ps1`):** Windows/Linux/macOS fark etmeksizin Java 17+ kontrolü yapar, JaCaMo 1.3.1'i otomatik kurar, 6 Java dosyasını derler, FastAPI + gerçek JaCaMo JVM'i birlikte başlatır (`--require-jacamo` katı akademik mod destekli).
- **3. CArtAgO Artifact Eklendi (`SheetMusicArtifact.java`):** Akor, armoni, cadenza ve enstrüman rol bilgileri artık JVM ortamında da CArtAgO artifact'ı olarak çalışıyor.
- **Kilitsiz Paralel İletişim (`consult_llm.java` & `submit_decision.java`):** Jason `suspendIntention()` + Java 21 `HttpClient.sendAsync()` (zorunlu `HTTP/1.1`) ile 4 müzisyen ajanı CArtAgO kilidine takılmadan tam paralel çalışıyor.
- **Köprü Dayanıklılığı (`jacamo_bridge.py`, `MetronomeArtifact.java`, `BridgeHttp.java`):** `boot_id` ile FastAPI restart algılama (`lastSeq=0` sıfırlama) ve `wait_measure_context` yarış bariyeri eklendi.
- **1-to-1 Moise+ & BDI Stratejileri (`orchestra-os.xml` ↔ `moise_org.py`, `*.asl`):** `CanonLeader` rolü, `min="5" max="5"` kardinalite, ayrı `m_cadenza` izni, Jason'da canlı `play(Ag, concertmaster, _)` kontrolü ve her enstrümanın kendi `.asl` dosyasında `!select_bdi_comp_strategy` planı eklendi.

## 2. Zamanlama, Kriz Telafisi ve Dayanıklılık
- **Seçenek B — Önleyici Yeniden Tamponlama (`Pre-emptive Re-Buffer`) + `0 ms` Anlık Susturma:**
  - Bir enstrümana arıza verildiğinde sesi `0 ms`'de (8 ms anti-click rampayla) anında kesilir ve sahne/mikser görselleri sesle %100 eşzamanlı güncellenir.
  - `AcousticSpaceArtifact.java` (`sync_live_levels`) + `sync_scheduler.py`: Sıradaki `Ölçü N+1`'in başlamasına `>= 750 ms` varsa `N+1` yerinde yeniden hesaplanır (`rebuffered: true`) ve tarayıcı `cancelMeasure(N+1)` ile yalnızca gelecek `N+1` notalarını atomik olarak değiştirir (çalmakta olan `Ölçü N` kesilmez). Kriz telafi süresi ~6–9 sn'den **~1–2.5 sn**'ye düşürüldü.
- **Ensemble Quorum = 2 (`Maestro HOLD / STANDBY`):** 3+ enstrüman aynı anda bozulduğunda (`sağlıklı < 2`) boş ölçüler ilerlemez; Maestro parçayı dondurur ve en az 2 müzisyen onarılınca saatleri yeniden hizalayıp kaldığı ölçüden devam eder.
- **Dekoratif `heapq` Kaldırıldı:** Tüketilmeyen öncelik kuyruğu kaldırılarak temiz **Measure-Batched Timestamped MIDI** akışına geçildi.
- **İstemci EWMA Drift Auto-Resync & OS Uykusu Koruması:** `clock_ping/pong` ile ölçülen sapmalar `RTT < 150 ms` EWMA filtresinden geçirilerek ölçü sınırında `±15 ms` yumuşak `nudgeAnchorMs()` ile hizalanır; `> 2000 ms` OS uykusunda veya `AudioContext` askıya alınmasında otomatik `Pause / Resume (Resync)` devreye girer.
- **Hibrit Oturum Yönetimi (`SessionHub`):** Python modunda sekme bazlı tam izolasyon; JaCaMo JVM bağlıyken ilk sekme `Controller`, diğer sekmeler salt-okunur `Spectator` + `session_sync` (oturuma ortadan katılma).

## 3. LLM Yorum, Armoni ve Müzikal Doğruluk
- **Gerçek Ollama Varsayılan Açık (`llm_interpreter.py`):** `use_ollama=True` (`qwen2.5:3b` / `llama3.2:3b`, UI'dan canlı değiştirilebilir), paylaşımlı `httpx.AsyncClient`, dinamik timeout, `velocity_obligation` prompt enjeksiyonu, hata durumunda yapay uykusuz `0 ms` yedek, `random_seed` tekrarlanabilirlik.
- **Saf `FastTheory ChordSnap` (`harmony_guardian.py`):** Kullanılmayan sahte `HAS_MUSIC21` kaldırıldı; `select_ornament_anchor` ile süsleme notaları zaman-hizalı hâle getirildi.
- **Müzikal Hata Düzeltmeleri (`agents.py`, `moise_org.py`, `maestro.asl`):**
  - Fiziksel enstrüman aralığı (`fold_to_instrument_range`), `Piano → Cello` kök-ses koruması, `Violin2 → Cello` keman alt sınırı (`G3=55`) düzeltildi.
  - Onarım sonrası 1 ölçülük çift melodi çakışması `ready_agents` stigmerjik devir sinyaliyle giderildi.
  - `Crescendo` / `Diminuendo`: tam 2 ölçü (8 vuruş) vuruş-vuruş kademeli rampa + klasik *forte* (`+16`) / *piano* (`-14`) platosu (otomatik M8 crescendo M17'de temiz sıfırlanır; manuel kullanıcı platosu korunur; M13–14 otomatik `Dramatic` ve M15–16 `Cadenza` sırasında alttaki plato doğru gösterilir).

## 4. Ses Motoru, Arayüz ve Kalite Güvencesi
- **28 Offline Akustik Örnek (`prototype/frontend/samples/`):** MIT lisanslı FluidR3_GM MP3 ses bankası (`684 KB`, sıfır CDN bağımlılığı) gömüldü, enstrüman ses düzeyleri dengelendi, 4 kanallı `0 ms` anlık `Mute` ve tam Piyano artikülasyonu eklendi; arayüzdeki osilatör seçicisi kaldırılıp sessiz yedek olarak bırakıldı.
- **Arayüz İyileştirmeleri (`index.html`, `styles.css`, `app.js`):** 3 satırlı ortalanmış sabit üst bar, `MaestroAgent` direktif butonlarında `(Queued...)` göstergesi, canlı ses–sahne kilidi ve XSS güvenli `escapeHtml` eklendi.
- **Testler & Doğrulama (`tests/test_orchestra_core.py`, `models.py`):** Katı Pydantic v2 sınır kontrolleri + **20/20 geçen `pytest` test paketi** eklendi.
- **Güncellenen Raporlar:** `Otonom_Orkestra_MAS_Teknik_Analiz_Raporu.pdf` (v1.3.0, yenilenmiş Şekil 1 & 2), `Proje_Kapsamli_Anlatim_Raporu.md`, `Degistirilecekler_Listesi.md`, `Muzik_Kavramlari_Rehberi.pdf` ve `README.md`.

---

## Çalıştırma ve Test Komutları
```bash
pip install -r requirements.txt
python run_orchestra.py                 # FastAPI + JaCaMo 1.3.1 JVM birlikte başlar
pytest -v tests/test_orchestra_core.py  # 20 otomatik test
```
